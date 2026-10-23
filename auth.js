/* ================================================================
   LENOG Project Hub v2 — sign-in
   ----------------------------------------------------------------
   The gate is on the server, not in the page. Without a valid session
   the Hub's HTML is never served and /api/state returns nothing — so
   the sign-in screen is a real boundary, not a screen someone can step
   around with the browser's developer tools or by fetching the API.

   Credentials live in their own table, hub_auth, and never in the
   app's own data. The browser can write to every register through
   /api/state; if password hashes sat there, anyone signed in could
   rewrite them. The Hub's user directory is a read-only mirror the
   server rebuilds from hub_auth on each page load.

   Passwords are hashed with scrypt (Node's own crypto — no extra
   dependency), each with its own salt. Sessions are signed cookies:
   HttpOnly, SameSite=Lax, and Secure whenever the request arrives
   over HTTPS, which it does on Replit.
   ================================================================ */
const crypto = require('crypto');
const oidc = require('./oidc');

const SESSION_HOURS = 12;
const COOKIE = 'lph_session';
const MIN_PW = 8;

/* Roles a person may register under. CPO is deliberately absent: the
   first account is the CPO, and further CPOs are promoted by a CPO. */
const ROLES = [
  'Project Manager', 'Project Engineer', 'Project Supervisor', 'Project Control',
  'Project Services Coordinator', 'HSE Officer', 'QAQC Engineer',
  'Procurement', 'Mechanical Tech/Fitter', 'HOD',
  'RA/WL/Task Leader', 'Workshop Foreman', 'Interim Supervisor', 'Intern',
  'Project Control + Engineer',
];

/* 23k — executive roles. Same access and control as the CPO (the Hub signs them in viewing as CPO — b_core.js
   EXEC_ROLES / permRole). Like CPO they are NOT self-registrable: a CPO or an executive assigns them. */
const EXEC_ROLES = ['CEO', 'COO', 'CCO', 'CFO', 'Finance Manager', 'Finance Exec.', 'Finance Non-Exec.'];
const CPO_TIER = ['CPO'].concat(EXEC_ROLES);

/* ---------- schema ---------- */
async function init(pool) {
  await pool.query(`
    CREATE TABLE IF NOT EXISTS hub_auth (
      email       text PRIMARY KEY,
      name        text NOT NULL,
      role        text NOT NULL,
      title       text,
      phone       text,
      status      text NOT NULL DEFAULT 'Pending',
      pw_hash     text NOT NULL,
      must_change boolean NOT NULL DEFAULT false,
      created_at  timestamptz NOT NULL DEFAULT now(),
      last_login  timestamptz
    );
    CREATE TABLE IF NOT EXISTS hub_secret (
      k text PRIMARY KEY,
      v text NOT NULL
    );
    CREATE TABLE IF NOT EXISTS hub_auth_log (
      id    bigserial PRIMARY KEY,
      at    timestamptz NOT NULL DEFAULT now(),
      email text,
      event text,
      note  text
    );
  `);
}

/* The signing key outlives a restart, so nobody is thrown out when the
   Repl sleeps. SESSION_SECRET wins if it is set; otherwise one is
   generated once and kept in the database. */
async function secret(pool) {
  if (process.env.SESSION_SECRET) return process.env.SESSION_SECRET;
  const { rows } = await pool.query("SELECT v FROM hub_secret WHERE k = 'session'");
  if (rows.length) return rows[0].v;
  const v = crypto.randomBytes(32).toString('hex');
  await pool.query("INSERT INTO hub_secret (k, v) VALUES ('session', $1) ON CONFLICT (k) DO NOTHING", [v]);
  const again = await pool.query("SELECT v FROM hub_secret WHERE k = 'session'");
  return again.rows[0].v;
}

/* ---------- passwords ---------- */
const hash = pw => new Promise((res, rej) => {
  const salt = crypto.randomBytes(16).toString('hex');
  crypto.scrypt(pw, salt, 64, (e, key) => e ? rej(e) : res(`scrypt$${salt}$${key.toString('hex')}`));
});

const verify = (pw, stored) => new Promise(res => {
  const [scheme, salt, key] = String(stored || '').split('$');
  if (scheme !== 'scrypt' || !salt || !key) return res(false);
  crypto.scrypt(pw, salt, 64, (e, out) => {
    if (e) return res(false);
    const a = Buffer.from(key, 'hex');
    res(a.length === out.length && crypto.timingSafeEqual(a, out));   /* constant time */
  });
});

/* ---------- sessions ---------- */
const sign = (data, key) => crypto.createHmac('sha256', key).update(data).digest('base64url');

function makeToken(email, key) {
  const body = Buffer.from(JSON.stringify({ e: email, x: Date.now() + SESSION_HOURS * 3600e3 })).toString('base64url');
  return body + '.' + sign(body, key);
}

function readToken(token, key) {
  const [body, sig] = String(token || '').split('.');
  if (!body || !sig) return null;
  const want = sign(body, key);
  if (sig.length !== want.length || !crypto.timingSafeEqual(Buffer.from(sig), Buffer.from(want))) return null;
  try {
    const p = JSON.parse(Buffer.from(body, 'base64url').toString());
    return p.x > Date.now() ? p.e : null;
  } catch (e) { return null; }
}

const cookieOf = (req, name) => {
  const raw = req.headers.cookie || '';
  for (const part of raw.split(';')) {
    const i = part.indexOf('=');
    if (i > 0 && part.slice(0, i).trim() === name) return decodeURIComponent(part.slice(i + 1));
  }
  return null;
};

const https = req => (req.headers['x-forwarded-proto'] || '').split(',')[0].trim() === 'https';

const setCookie = (req, res, token) => res.setHeader('Set-Cookie',
  `${COOKIE}=${encodeURIComponent(token)}; Path=/; HttpOnly; SameSite=Lax; Max-Age=${SESSION_HOURS * 3600}` + (https(req) ? '; Secure' : ''));

const clearCookie = (req, res) => res.setHeader('Set-Cookie',
  `${COOKIE}=; Path=/; HttpOnly; SameSite=Lax; Max-Age=0` + (https(req) ? '; Secure' : ''));

/* ---------- directory ---------- */
/* 2026-10-10c: "Mechanical Fitter" was renamed. Accounts registered under the old name are mapped on read — the
   database row is not rewritten (it takes the new name the next time the CPO / HOD changes the role). */
const LEGACY_ROLE = { 'Mechanical Fitter': 'Mechanical Tech/Fitter' };
const nrole = v => LEGACY_ROLE[v] || v;
const toUser = r => ({
  id: r.email, name: r.name, email: r.email, role: nrole(r.role),
  title: nrole(r.title || r.role), phone: r.phone || '', st: r.status,
  on: (r.created_at instanceof Date ? r.created_at : new Date(r.created_at)).toISOString().slice(0, 10),
  mustPw: r.must_change,
});

async function directory(pool) {
  const { rows } = await pool.query('SELECT * FROM hub_auth ORDER BY CASE role WHEN $1 THEN 0 ELSE 1 END, name', ['CPO']);
  return rows.map(toUser);
}

async function count(pool) {
  const { rows } = await pool.query('SELECT count(*)::int AS n FROM hub_auth');
  return rows[0].n;
}

const log = (pool, email, event, note) => pool
  .query('INSERT INTO hub_auth_log (email, event, note) VALUES ($1,$2,$3)', [email || null, event, note || null])
  .catch(() => { });

/* ---------- wiring ---------- */
function attach(app, pool, opts) {
  const loginPage = opts.loginPage;
  let KEY = null;
  const key = async () => KEY || (KEY = await secret(pool));

  /** the signed-in, active account for this request — or null */
  async function current(req) {
    const email = readToken(cookieOf(req, COOKIE), await key());
    if (!email) return null;
    const { rows } = await pool.query('SELECT * FROM hub_auth WHERE email = $1', [email]);
    if (!rows.length || rows[0].status !== 'Active') return null;   /* disabled mid-session = out */
    return rows[0];
  }

  const bad = (res, code, error) => res.status(code).json({ error });
  const clean = s => String(s == null ? '' : s).trim();
  const email = s => clean(s).toLowerCase();

  /* ---- who am I / is anyone set up yet ---- */
  app.get('/api/auth/me', async (req, res) => {
    try {
      const u = await current(req);
      res.json({ user: u ? toUser(u) : null, setup: (await count(pool)) === 0, roles: ROLES });
    } catch (e) { bad(res, 500, e.message); }
  });

  /* ---- the very first account: only possible while there are none ---- */
  app.post('/api/auth/setup', async (req, res) => {
    try {
      if (await count(pool)) return bad(res, 409, 'The first account already exists — sign in instead.');
      const b = req.body || {};
      const em = email(b.email), nm = clean(b.name), pw = String(b.pw || '');
      if (!nm || !em) return bad(res, 400, 'Name and email are required.');
      if (pw.length < MIN_PW) return bad(res, 400, `Password must be at least ${MIN_PW} characters.`);
      await pool.query(
        `INSERT INTO hub_auth (email, name, role, title, phone, status, pw_hash)
         VALUES ($1,$2,'CPO',$3,$4,'Active',$5)`,
        [em, nm, clean(b.title) || 'Chief Project Officer (CPO)', clean(b.phone), await hash(pw)]);
      await log(pool, em, 'setup', 'first account created');
      setCookie(req, res, makeToken(em, await key()));
      res.json({ ok: true });
    } catch (e) { bad(res, 500, e.message); }
  });

  /* ---- register: creates a Pending account, cannot sign in yet ---- */
  app.post('/api/auth/register', async (req, res) => {
    try {
      const b = req.body || {};
      const em = email(b.email), nm = clean(b.name), pw = String(b.pw || ''), role = clean(b.role);
      if (!nm || !em) return bad(res, 400, 'Name and email are required.');
      if (!ROLES.includes(role)) return bad(res, 400, 'Choose a role.');
      if (pw.length < MIN_PW) return bad(res, 400, `Password must be at least ${MIN_PW} characters.`);
      const dup = await pool.query('SELECT 1 FROM hub_auth WHERE email = $1', [em]);
      if (dup.rowCount) return bad(res, 409, 'That email is already registered.');
      await pool.query(
        `INSERT INTO hub_auth (email, name, role, title, phone, status, pw_hash)
         VALUES ($1,$2,$3,$4,$5,'Pending',$6)`,
        [em, nm, role, clean(b.title) || role, clean(b.phone), await hash(pw)]);
      await log(pool, em, 'register', role);
      res.json({ ok: true, pending: true });
    } catch (e) { bad(res, 500, e.message); }
  });

  /* ---- sign in ---- */
  app.post('/api/auth/login', async (req, res) => {
    try {
      const em = email((req.body || {}).email), pw = String((req.body || {}).pw || '');
      const { rows } = await pool.query('SELECT * FROM hub_auth WHERE email = $1', [em]);
      const u = rows[0];
      /* always run a verify so a wrong email and a wrong password take
         the same time and cannot be told apart */
      const ok = await verify(pw, u ? u.pw_hash : 'scrypt$00$00');
      if (!u || !ok) { await log(pool, em, 'login-failed'); return bad(res, 401, 'Email or password is not correct.'); }
      if (u.status === 'Pending') return bad(res, 403, 'Your account is awaiting approval by the CPO.');
      if (u.status !== 'Active') return bad(res, 403, `Your account is ${String(u.status).toLowerCase()}. Ask the CPO.`);
      await pool.query('UPDATE hub_auth SET last_login = now() WHERE email = $1', [em]);
      await log(pool, em, 'login');
      setCookie(req, res, makeToken(em, await key()));
      res.json({ ok: true, mustChange: u.must_change });
    } catch (e) { bad(res, 500, e.message); }
  });

  app.post('/api/auth/logout', async (req, res) => { clearCookie(req, res); res.json({ ok: true }); });

  /* ---- change my own password ---- */
  app.post('/api/auth/password', async (req, res) => {
    try {
      const u = await current(req);
      if (!u) return bad(res, 401, 'Sign in first.');
      const b = req.body || {};
      if (!await verify(String(b.current || ''), u.pw_hash)) return bad(res, 400, 'Current password is not correct.');
      const nw = String(b.next || '');
      if (nw.length < MIN_PW) return bad(res, 400, `Password must be at least ${MIN_PW} characters.`);
      await pool.query('UPDATE hub_auth SET pw_hash = $1, must_change = false WHERE email = $2', [await hash(nw), u.email]);
      await log(pool, u.email, 'password-changed');
      res.json({ ok: true });
    } catch (e) { bad(res, 500, e.message); }
  });

  /* ---- CPO / HOD: approve, reject, disable, reset, change role ---- */
  app.post('/api/auth/admin', async (req, res) => {
    try {
      const me = await current(req);
      if (!me) return bad(res, 401, 'Sign in first.');
      if (!CPO_TIER.concat('HOD').includes(me.role)) return bad(res, 403, 'Only the CPO, an executive or the HOD manage accounts.');
      const b = req.body || {}, em = email(b.email), act = clean(b.action);
      if (em === me.email && ['disable', 'reject'].includes(act)) return bad(res, 400, 'You cannot disable your own account.');
      const { rows } = await pool.query('SELECT * FROM hub_auth WHERE email = $1', [em]);
      if (!rows.length) return bad(res, 404, 'No such account.');

      if (act === 'approve') await pool.query("UPDATE hub_auth SET status = 'Active' WHERE email = $1", [em]);
      else if (act === 'reject' || act === 'disable') await pool.query("UPDATE hub_auth SET status = 'Disabled' WHERE email = $1", [em]);
      else if (act === 'role') {
        const r = clean(b.role);
        if (!ROLES.concat(CPO_TIER).includes(r)) return bad(res, 400, 'Unknown role.');
        if (me.role === 'HOD' && CPO_TIER.includes(r)) return bad(res, 403, 'Only a CPO or an executive may assign the ' + r + ' role.');
        await pool.query('UPDATE hub_auth SET role = $1 WHERE email = $2', [r, em]);
      } else if (act === 'reset') {
        const temp = crypto.randomBytes(6).toString('base64url');
        await pool.query('UPDATE hub_auth SET pw_hash = $1, must_change = true WHERE email = $2', [await hash(temp), em]);
        await log(pool, em, 'password-reset', 'by ' + me.email);
        return res.json({ ok: true, temp });     /* shown once, to hand over */
      } else return bad(res, 400, 'Unknown action.');

      await log(pool, em, 'admin-' + act, 'by ' + me.email);
      res.json({ ok: true });
    } catch (e) { bad(res, 500, e.message); }
  });

  /* ---- LOS Portal single sign-on (OIDC) ----
     An additive path: an authorized LOS user is handed to signInEmail,
     which opens the very same session cookie the password login uses, so
     everything downstream (current, guard, the directory) is unchanged.
     Local email/password login stays as the fallback. */

  /* open the normal Hub session for an already-authenticated email */
  async function signInEmail(req, res, em) {
    await pool.query('UPDATE hub_auth SET last_login = now() WHERE email = $1', [em]);
    await log(pool, em, 'login', 'via LOS Portal (OIDC)');
    setCookie(req, res, makeToken(em, await key()));
  }

  /* Find the hub_auth account for the verified LOS claims, or create one.
     An EXISTING account is returned untouched — its role and status are the
     Hub's to manage, never overwritten from the token. A NEW account is
     provisioned Active (LOS Portal governs who may reach the system) with a
     safe, non-admin default role that a CPO can later raise. */
  async function provisionFromClaims(claims) {
    const em = email(claims && (claims.email || claims.preferred_username));
    if (!em) return null;
    const { rows } = await pool.query('SELECT * FROM hub_auth WHERE email = $1', [em]);
    if (rows.length) return rows[0];

    const nm = clean(claims.name) || [claims.given_name, claims.family_name].filter(Boolean).join(' ').trim() || em;
    const claimed = clean(claims[process.env.OIDC_ROLE_CLAIM || '']);
    let role = process.env.OIDC_DEFAULT_ROLE || 'Intern';
    if (claimed && ROLES.includes(claimed)) role = claimed;
    if (!ROLES.includes(role)) role = 'Intern';
    /* pw_hash is NOT NULL; this sentinel can never verify, so an SSO account
       cannot be signed into with a password — it must come through LOS. */
    await pool.query(
      `INSERT INTO hub_auth (email, name, role, title, status, pw_hash)
       VALUES ($1,$2,$3,$4,'Active','sso$none')`,
      [em, nm, role, role]);
    await log(pool, em, 'oidc-provision', role);
    const again = await pool.query('SELECT * FROM hub_auth WHERE email = $1', [em]);
    return again.rows[0];
  }

  oidc.attach(app, {
    key,
    signIn: signInEmail,
    provision: provisionFromClaims,
    log: (em, event, note) => log(pool, em, event, note),
  });

  /* ---- the gate ---- */
  const wantsJson = req => (req.headers.accept || '').includes('application/json') || req.path.startsWith('/api/');

  async function guard(req, res, next) {
    try {
      const u = await current(req);
      if (u) { req.user = u; return next(); }
      if (wantsJson(req)) return bad(res, 401, 'Not signed in.');
      /* the sign-in screen must never be cached, or a stale copy (e.g. one
         without a newly added button) can linger in the browser / preview */
      res.set('Cache-Control', 'no-store, no-cache, must-revalidate');
      res.type('html').send(loginPage());
    } catch (e) { bad(res, 500, e.message); }
  }

  /* AUTOSAVE2: a save or a page load restarts the 12-hour session, so nobody is signed out mid-work */
  async function renew(req, res) { try { if (req.user && req.user.email) setCookie(req, res, makeToken(req.user.email, await key())); } catch (e) { } }

  return { guard, current, directory, count, renew };
}

module.exports = { attach, init, ROLES, EXEC_ROLES };
