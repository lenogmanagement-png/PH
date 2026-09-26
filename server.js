/* ================================================================
   LENOG Project Hub v2 — server
   ----------------------------------------------------------------
   Serves the Hub and holds its data in Postgres.

   The Hub boots synchronously, so the server injects the current data
   into the page before the app's own scripts run. Nothing inside the
   app had to become asynchronous, and the page is never briefly empty.
   ================================================================ */
const fs = require('fs');
const path = require('path');
const express = require('express');
const db = require('./db');

const app = express();
const PORT = process.env.PORT || 3000;
const HTML = path.join(__dirname, 'public', 'index.html');

app.use(express.json({ limit: '32mb' }));
app.disable('x-powered-by');

/* ---------- the page, with today's data already in it ---------- */
app.get(['/', '/index.html'], async (req, res) => {
  try {
    const { data, versions } = await db.readAll();
    let html = fs.readFileSync(HTML, 'utf8');
    const boot = '<script>window.__HUB = ' +
      JSON.stringify({ data, versions, at: new Date().toISOString() })
        .replace(/</g, '\\u003c') +          /* so nothing in the data can close this tag */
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
app.get('/api/state', async (_req, res) => {
  try { res.json(await db.readAll()); }
  catch (e) { res.status(500).json({ error: e.message }); }
});

app.put('/api/state', async (req, res) => {
  const { changes, versions, actor } = req.body || {};
  if (!changes || typeof changes !== 'object') return res.status(400).json({ error: 'no changes sent' });
  try {
    const out = await db.writeSome(changes, versions || {}, actor);
    res.json(out);                                   /* { saved: {store: version}, conflicts: [store] } */
  } catch (e) {
    console.error('save failed:', e.message);
    res.status(500).json({ error: e.message });
  }
});

/* ---------- housekeeping ---------- */
app.get('/api/health', async (_req, res) => {
  try { await db.pool.query('SELECT 1'); res.json({ ok: true, at: new Date().toISOString() }); }
  catch (e) { res.status(503).json({ ok: false, error: e.message }); }
});

app.get('/api/stats', async (_req, res) => {
  try { res.json(await db.stats()); }
  catch (e) { res.status(500).json({ error: e.message }); }
});

app.use(express.static(path.join(__dirname, 'public'), { index: false }));

(async () => {
  await db.init();
  if (await db.isEmpty()) {
    console.log('\n  The database is empty. Load the migrated data with:  npm run seed\n');
  }
  app.listen(PORT, '0.0.0.0', () => console.log(`LENOG Project Hub v2 listening on ${PORT}`));
})().catch(e => { console.error('startup failed:', e); process.exit(1); });
