/* ================================================================
   LENOG Project Hub v2 — server
   ----------------------------------------------------------------
   Serves the Hub and holds its data in Postgres.

   Nothing here is reachable without signing in: the page, the state
   and the statistics all sit behind the gate in auth.js. An unsigned
   request gets the sign-in screen, never the Hub and never the data.

   The Hub boots synchronously, so the server injects the current data
   into the page before the app's own scripts run. Nothing inside the
   app had to become asynchronous, and the page is never briefly empty.
   ================================================================ */
const fs = require('fs');
const path = require('path');
const express = require('express');
const db = require('./db');
const auth = require('./auth');

const app = express();
const PORT = process.env.PORT || 3000;
const HTML = path.join(__dirname, 'public', 'index.html');
const LOGIN = path.join(__dirname, 'login.html');

app.use(express.json({ limit: '32mb' }));
app.disable('x-powered-by');
app.set('trust proxy', 1);              /* Replit terminates TLS in front of us */

/* the sign-in screen is read once and held in memory */
let loginHtml = null;
const loginPage = () => (loginHtml = loginHtml || fs.readFileSync(LOGIN, 'utf8'));

const gate = auth.attach(app, db.pool, { loginPage });

/* ---------- the page, with today's data already in it ---------- */
app.get(['/', '/index.html'], gate.guard, async (req, res) => {
  try {
    const { data, versions } = await db.readAll();
    /* The user directory is rebuilt from the credentials table on every
       load, so the browser cannot promote itself by writing to the
       'users' register — whatever it saved there is replaced here. */
    data.users = await gate.directory(db.pool);
    let html = fs.readFileSync(HTML, 'utf8');
    const boot = '<script>window.__HUB = ' +
      JSON.stringify({
        data, versions, at: new Date().toISOString(),
        me: { id: req.user.email, name: req.user.name, role: req.user.role, mustPw: req.user.must_change },
      }).replace(/</g, '\\u003c') +          /* so nothing in the data can close this tag */
      ';</script>';
    /* the app reads window.__HUB in restore(), so this must come first */
    html = html.replace('<body>', '<body>\n' + boot);
    res.type('html').send(html);
  } catch (e) {
    console.error('page load failed:', e.message);
    res.status(500).send('<h1>Project Hub</h1><p>The database is not reachable. Check DATABASE_URL, then reload.</p>');
  }
});

/* ---------- state ---------- */
app.get('/api/state', gate.guard, async (_req, res) => {
  try { res.json(await db.readAll()); }
  catch (e) { res.status(500).json({ error: e.message }); }
});

app.put('/api/state', gate.guard, async (req, res) => {
  const { changes, versions } = req.body || {};
  if (!changes || typeof changes !== 'object') return res.status(400).json({ error: 'no changes sent' });
  /* the actor is whoever is signed in — not whatever the browser claims */
  const actor = req.user.name || req.user.email;
  try {
    delete changes.users;                            /* the directory is the server's to write */
    const out = await db.writeSome(changes, versions || {}, actor);
    res.json(out);                                   /* { saved: {store: version}, conflicts: [store] } */
  } catch (e) {
    console.error('save failed:', e.message);
    res.status(500).json({ error: e.message });
  }
});

/* ---------- housekeeping ---------- */
app.get('/api/health', async (_req, res) => {           /* open, so uptime checks work */
  try { await db.pool.query('SELECT 1'); res.json({ ok: true, at: new Date().toISOString() }); }
  catch (e) { res.status(503).json({ ok: false, error: e.message }); }
});

app.get('/api/stats', gate.guard, async (_req, res) => {
  try { res.json(await db.stats()); }
  catch (e) { res.status(500).json({ error: e.message }); }
});

/* Static files sit behind the gate too — index.html is the whole
   application, so serving it to an unsigned visitor would hand over
   everything the gate is there to protect. */
app.use(gate.guard, express.static(path.join(__dirname, 'public'), { index: false }));

(async () => {
  await db.init();
  await auth.init(db.pool);
  if (!(await gate.count(db.pool))) {
    console.log('\n  No accounts yet — open the app and create the first one (it becomes the CPO).\n');
  }
  app.listen(PORT, '0.0.0.0', () => console.log(`LENOG Project Hub v2 listening on ${PORT}`));
})().catch(e => { console.error('startup failed:', e); process.exit(1); });
