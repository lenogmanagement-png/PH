/* ================================================================
   LENOG Project Hub v2 — OIDC sign-in (LOS Portal single sign-on)
   ----------------------------------------------------------------
   An ADDITIVE sign-in path that lets an authorized LOS Portal user
   reach Project Hub without a second password. It does not replace
   the local email/password login in auth.js — that stays as the
   fallback. When OIDC is not configured (no env set) these routes
   politely report "not configured" and nothing else changes.

   The flow is OpenID Connect authorization-code with PKCE:

     /auth/oidc/login     — start: make a PKCE verifier + challenge,
                            a state and a nonce, remember them in a
                            short-lived signed cookie, and redirect to
                            the LOS Portal authorization endpoint.
     /auth/oidc/callback  — finish: check state, swap the code (with
                            the PKCE verifier) for tokens, verify the
                            ID token's signature (JWKS), issuer,
                            audience, expiry and nonce, then hand the
                            email to auth.js to open the normal Hub
                            session cookie.

   No new dependency: RS256 / ES256 verification uses Node's own crypto with
   the JWK imported directly, and discovery / token / JWKS calls use
   the built-in fetch (Node 18+).
   ================================================================ */
const crypto = require('crypto');

const TX_COOKIE = 'lph_oidc';     /* carries {v,s,n} between login and callback */
const TX_MINUTES = 10;            /* a login attempt must finish within this */
/* the only ID-token signatures we accept, each bound to the JWK type it needs.
   'none' and HMAC algs are absent on purpose, so they are always rejected. */
const ALGS = {
  RS256: { kty: 'RSA' },
  ES256: { kty: 'EC', crv: 'P-256', dsaEncoding: 'ieee-p1363', sigLen: 64 },
};
const SKEW_MS = 60 * 1000;        /* tolerate a minute of clock drift */

const b64url = b => Buffer.from(b).toString('base64url');
const fromB64url = s => Buffer.from(String(s), 'base64url');

/* ---------- configuration (names only; values live in Replit Secrets) ---------- */
function cfg() {
  return {
    issuer:       (process.env.OIDC_ISSUER || '').replace(/\/+$/, ''),
    clientId:     process.env.OIDC_CLIENT_ID || '',
    clientSecret: process.env.OIDC_CLIENT_SECRET || '',     /* omit for a public PKCE client */
    redirectUri:  process.env.OIDC_REDIRECT_URI || '',      /* if unset, derived from the request */
    scopes:       process.env.OIDC_SCOPES || 'openid email profile',
    /* used only if the provider has no discovery document */
    authEndpoint:  process.env.OIDC_AUTH_ENDPOINT || '',
    tokenEndpoint: process.env.OIDC_TOKEN_ENDPOINT || '',
    jwksUri:       process.env.OIDC_JWKS_URI || '',
  };
}
const enabled = () => !!(process.env.OIDC_ISSUER && process.env.OIDC_CLIENT_ID);

/* ---------- provider metadata + keys (fetched once, refetched on a key miss) ---------- */
let _meta = null, _jwks = null;

async function meta(c) {
  if (c.authEndpoint && c.tokenEndpoint && c.jwksUri) {
    return { issuer: c.issuer, authorization_endpoint: c.authEndpoint, token_endpoint: c.tokenEndpoint, jwks_uri: c.jwksUri };
  }
  if (_meta) return _meta;
  const r = await fetch(c.issuer + '/.well-known/openid-configuration');
  if (!r.ok) throw new Error('OIDC discovery failed (' + r.status + ')');
  return (_meta = await r.json());
}

async function jwksKeys(c, force) {
  if (_jwks && !force) return _jwks;
  const r = await fetch((await meta(c)).jwks_uri);
  if (!r.ok) throw new Error('JWKS fetch failed (' + r.status + ')');
  return (_jwks = ((await r.json()).keys) || []);
}

/* a JWK may sign tokens of `alg` only if its type/curve fit and it is not
   restricted to another alg or to encryption */
const keyFits = (k, alg) => {
  const a = ALGS[alg];
  return !!a && k.kty === a.kty && (!a.crv || k.crv === a.crv) &&
    (!k.alg || k.alg === alg) && (!k.use || k.use === 'sig');
};

/* pick a key from the JWKS set: by kid, or the single fitting key when the
   token carries no kid */
function pickKey(keys, kid, alg) {
  const fit = keys.filter(k => keyFits(k, alg));
  return kid ? fit.find(k => k.kid === kid) : (fit.length === 1 ? fit[0] : null);
}

async function keyFor(c, kid, alg) {
  let jwk = pickKey(await jwksKeys(c), kid, alg);
  if (!jwk) jwk = pickKey(await jwksKeys(c, true), kid, alg);   /* keys may have rotated */
  if (!jwk) throw new Error('no ' + alg + ' JWKS key for kid ' + kid);
  return crypto.createPublicKey({ key: jwk, format: 'jwk' });
}

/* ---------- the transaction cookie: signed, so it cannot be forged ---------- */
const sign = (data, key) => crypto.createHmac('sha256', key).update(data).digest('base64url');

function sealTx(payload, key) {
  const body = b64url(JSON.stringify({ ...payload, x: Date.now() + TX_MINUTES * 60 * 1000 }));
  return body + '.' + sign(body, key);
}

function openTx(token, key) {
  const [body, sig] = String(token || '').split('.');
  if (!body || !sig) return null;
  const want = sign(body, key);
  const a = Buffer.from(sig), b = Buffer.from(want);
  if (a.length !== b.length || !crypto.timingSafeEqual(a, b)) return null;
  try { const p = JSON.parse(fromB64url(body).toString()); return p.x > Date.now() ? p : null; }
  catch (e) { return null; }
}

/* ---------- ID-token verification ---------- */
function decodeJwt(token) {
  const [h, p, s] = String(token).split('.');
  if (!h || !p || !s) throw new Error('malformed JWT');
  return {
    header: JSON.parse(fromB64url(h).toString()),
    payload: JSON.parse(fromB64url(p).toString()),
    signingInput: h + '.' + p,
    signature: fromB64url(s),
  };
}

/**
 * Verify signature, then every claim the spec and our threat model require:
 * issuer, audience, expiry (with skew), not-issued-in-the-future, and the
 * nonce we sent at /login. getKey(kid, alg) returns a crypto public key.
 * `algs` (the provider's advertised list, if any) narrows ALGS further.
 */
async function verifyIdToken(idToken, { issuer, clientId, nonce, getKey, now, algs }) {
  const t = decodeJwt(idToken);
  const alg = t.header.alg, a = Object.prototype.hasOwnProperty.call(ALGS, alg) ? ALGS[alg] : null;
  if (!a || (Array.isArray(algs) && !algs.includes(alg))) throw new Error('unexpected token alg: ' + alg);
  const pub = await getKey(t.header.kid, alg);
  /* the key object itself must be of the alg's type, whatever getKey returned */
  if (pub.asymmetricKeyType !== a.kty.toLowerCase() ||
      (a.crv && pub.asymmetricKeyDetails.namedCurve !== 'prime256v1')) throw new Error('key does not match token alg');
  if (a.sigLen && t.signature.length !== a.sigLen) throw new Error('token signature invalid');
  const ok = crypto.verify('sha256', Buffer.from(t.signingInput),
    a.dsaEncoding ? { key: pub, dsaEncoding: a.dsaEncoding } : pub, t.signature);
  if (!ok) throw new Error('token signature invalid');
  const c = t.payload, t0 = now || Date.now();
  if (c.iss !== issuer) throw new Error('issuer mismatch');
  const aud = Array.isArray(c.aud) ? c.aud : [c.aud];
  if (!aud.includes(clientId)) throw new Error('audience mismatch');
  if (Array.isArray(c.aud) && c.azp && c.azp !== clientId) throw new Error('azp mismatch');
  if (typeof c.exp !== 'number' || t0 > c.exp * 1000 + SKEW_MS) throw new Error('token expired');
  if (typeof c.iat === 'number' && c.iat * 1000 > t0 + SKEW_MS) throw new Error('token issued in the future');
  if (nonce && c.nonce !== nonce) throw new Error('nonce mismatch');
  if (c.email_verified === false || c.email_verified === 'false') throw new Error('email not verified');
  return c;
}

const pkceChallenge = verifier => b64url(crypto.createHash('sha256').update(verifier).digest());

/* ---------- wiring ----------
   deps = {
     key()    -> Promise<string>   the app's HMAC signing key (from auth.js)
     signIn(req,res,email)         opens the normal Hub session cookie
     provision(claims) -> row|null looks up / creates the hub_auth account
     log(email,event,note)         audit line
   }
*/
function attach(app, deps) {
  const https = req => (req.headers['x-forwarded-proto'] || '').split(',')[0].trim() === 'https';
  const baseUrl = req => {
    const proto = (req.headers['x-forwarded-proto'] || 'https').split(',')[0].trim();
    const host = req.headers['x-forwarded-host'] || req.headers.host;
    return proto + '://' + host;
  };
  const redirectUri = req => cfg().redirectUri || (baseUrl(req) + '/auth/oidc/callback');

  const txHeader = (req, val, maxAge) =>
    `${TX_COOKIE}=${val}; Path=/auth/oidc; HttpOnly; SameSite=Lax; Max-Age=${maxAge}` + (https(req) ? '; Secure' : '');
  const setTx = (req, res, val) => res.setHeader('Set-Cookie', txHeader(req, encodeURIComponent(val), TX_MINUTES * 60));
  const clearTx = (req, res) => res.setHeader('Set-Cookie', txHeader(req, '', 0));
  const readTx = req => {
    for (const part of (req.headers.cookie || '').split(';')) {
      const i = part.indexOf('=');
      if (i > 0 && part.slice(0, i).trim() === TX_COOKIE) return decodeURIComponent(part.slice(i + 1));
    }
    return null;
  };
  const say = (res, code, text) => res.status(code).type('text').send(text);

  /* ---- start ---- */
  app.get('/auth/oidc/login', async (req, res) => {
    if (!enabled()) return say(res, 503, 'LOS Portal sign-in is not configured yet.');
    try {
      const c = cfg(), m = await meta(c);
      const verifier = b64url(crypto.randomBytes(32));
      const state = b64url(crypto.randomBytes(16));
      const nonce = b64url(crypto.randomBytes(16));
      setTx(req, res, sealTx({ v: verifier, s: state, n: nonce }, await deps.key()));
      const u = new URL(m.authorization_endpoint);
      u.searchParams.set('response_type', 'code');
      u.searchParams.set('client_id', c.clientId);
      u.searchParams.set('redirect_uri', redirectUri(req));
      u.searchParams.set('scope', c.scopes);
      u.searchParams.set('state', state);
      u.searchParams.set('nonce', nonce);
      u.searchParams.set('code_challenge', pkceChallenge(verifier));
      u.searchParams.set('code_challenge_method', 'S256');
      res.redirect(u.toString());
    } catch (e) {
      deps.log && deps.log(null, 'oidc-login-error', e.message);
      say(res, 500, 'LOS Portal sign-in could not start: ' + e.message);
    }
  });

  /* ---- finish ---- */
  app.get('/auth/oidc/callback', async (req, res) => {
    if (!enabled()) return say(res, 503, 'LOS Portal sign-in is not configured yet.');
    const c = cfg();
    let tx;
    try { tx = openTx(readTx(req), await deps.key()); }
    catch (e) { tx = null; }
    if (!tx) { clearTx(req, res); return say(res, 400, 'Sign-in session expired. Please start again.'); }

    if (req.query.error) { clearTx(req, res); return say(res, 401, 'LOS Portal declined sign-in: ' + String(req.query.error)); }
    if (!req.query.code || req.query.state !== tx.s) { clearTx(req, res); return say(res, 400, 'Invalid sign-in response.'); }

    try {
      const m = await meta(c);
      const body = new URLSearchParams({
        grant_type: 'authorization_code',
        code: String(req.query.code),
        redirect_uri: redirectUri(req),
        client_id: c.clientId,
        code_verifier: tx.v,
      });
      /* LOS Portal's API rejects POSTs without X-Requested-With (its CSRF guard) */
      const headers = { 'Content-Type': 'application/x-www-form-urlencoded', Accept: 'application/json', 'X-Requested-With': 'XMLHttpRequest' };
      if (c.clientSecret) headers.Authorization = 'Basic ' + Buffer.from(c.clientId + ':' + c.clientSecret).toString('base64');
      const tr = await fetch(m.token_endpoint, { method: 'POST', headers, body });
      if (!tr.ok) throw new Error('token endpoint ' + tr.status + ': ' + (await tr.text()).slice(0, 200));
      const tok = await tr.json();
      if (!tok.id_token) throw new Error('no id_token in token response');

      const claims = await verifyIdToken(tok.id_token, {
        issuer: m.issuer || c.issuer,
        clientId: c.clientId,
        nonce: tx.n,
        algs: m.id_token_signing_alg_values_supported,
        getKey: (kid, alg) => keyFor(c, kid, alg),
      });

      const user = await deps.provision(claims);
      clearTx(req, res);
      if (!user) return say(res, 403, 'This LOS account is not permitted to access Project Hub.');
      if (user.status !== 'Active') return say(res, 403, 'Your Project Hub account is ' + user.status + '. Ask the CPO.');

      await deps.signIn(req, res, user.email);     /* opens the normal Hub session cookie */
      res.append('Set-Cookie', txHeader(req, '', 0));
      res.redirect('/');
    } catch (e) {
      clearTx(req, res);
      deps.log && deps.log(null, 'oidc-callback-error', e.message);
      say(res, 500, 'LOS Portal sign-in failed: ' + e.message);
    }
  });
}

module.exports = {
  attach, enabled,
  /* exported for the non-production self-test in scratchpad */
  _internals: { sealTx, openTx, verifyIdToken, decodeJwt, pkceChallenge, pickKey },
};
