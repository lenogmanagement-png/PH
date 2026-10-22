/* ================================================================
   LENOG Project Hub v2 — data layer
   ----------------------------------------------------------------
   Stage 1 keeps each of the app's registers as one row of JSON, with
   a version number. That is deliberate: it puts the live data on the
   server tonight without re-implementing 47 modules, and it gives
   every write a version check so two people cannot silently overwrite
   each other.
   Stage 2 splits the busy registers into real columns. The API in
   front of this does not change when that happens.
   ================================================================ */
const { Pool } = require('pg');

if (!process.env.DATABASE_URL) {
  console.error('\nDATABASE_URL is not set. In Replit: Tools → Database → create one.\n');
  process.exit(1);
}
const pool = new Pool({ connectionString: process.env.DATABASE_URL });

/* Every register the app persists. Kept in one place so the server and
   the seed loader can never disagree about what is stored. */
const STORES = [
  'projects', 'hist', 'ms', 'wbs', 'claims', 'act', 'load', 'inv', 'metc', 'crew', 'mdrl',
  'risk2', 'cost', 'actions', 'prog', 'rec', 'upl', 'meet', 'issues', 'inc', 'ncr', 'vo',
  'lap', 'ulog', 'tbm', 'alloc', 'mhr', 'ucua', 'mh', 'sor', 'cb', 'ord', 'ccost', 'pos',
  'drepo', 'tools', 'nxlog', 'cfgSet', 'cfgLog', 'seq', 'lists', 'punch', 'lessons', 'iact', 'imeet', 'ilog', 'remset', 'ptodo',
  /* QAQC sub-system (bc_qa.js, 2026-10-19a): inspection registers — new rows in hub_store, no schema change */
  'qamat', 'qajoint', 'qadim', 'qapkg', 'qarpt', 'qarfi', 'qandt', 'qawel', 'qacons', 'qacfg',
  /* Internal > FTE Calculator (insert_fte.py) */
  'fte', 'fteCfg',
  /* Roles, RASCI & Access overrides — was missing, so access changes were lost on reload (AUTOSAVE2) */
  'acc',
  /* Workspace > Manpower Pool (install_mpool_store.py, 2026-10-22d) */
  'mpool', 'mpoolCfg',
];
/* 'users' is deliberately not here. The user directory is derived from hub_auth
   by the server on every page load, so it is never written through /api/state —
   otherwise anyone signed in could edit the account list from the browser. */

async function init() {
  await pool.query(`
    CREATE TABLE IF NOT EXISTS hub_store (
      name        text PRIMARY KEY,
      data        jsonb NOT NULL,
      version     integer NOT NULL DEFAULT 1,
      updated_at  timestamptz NOT NULL DEFAULT now(),
      updated_by  text
    );
    CREATE TABLE IF NOT EXISTS hub_audit (
      id          bigserial PRIMARY KEY,
      at          timestamptz NOT NULL DEFAULT now(),
      actor       text,
      store       text,
      rows_before integer,
      rows_after  integer,
      note        text
    );
    CREATE INDEX IF NOT EXISTS hub_audit_at ON hub_audit (at DESC);
  `);
}

/** Every store as one object, shaped exactly as the app's DB expects. */
async function readAll() {
  const { rows } = await pool.query('SELECT name, data, version FROM hub_store');
  const out = {}, ver = {};
  rows.forEach(r => { out[r.name] = r.data; ver[r.name] = r.version; });
  return { data: out, versions: ver };
}

/**
 * Write the stores that changed. Each carries the version the client last
 * saw; a mismatch means someone else saved first, so that store is refused
 * rather than overwritten and the caller is told to reload.
 */
async function writeSome(changes, versions, actor) {
  const client = await pool.connect();
  const conflicts = [], saved = {};
  try {
    await client.query('BEGIN');
    for (const [name, data] of Object.entries(changes)) {
      if (!STORES.includes(name)) continue;
      const seen = Number(versions?.[name] ?? 0);
      const cur = await client.query('SELECT version, data FROM hub_store WHERE name = $1 FOR UPDATE', [name]);
      /* AUTOSAVE2: a page that has never seen this register (version 0) must not overwrite one that now exists */
      if (cur.rowCount && cur.rows[0].version !== seen) { conflicts.push(name); continue; }
      const before = cur.rowCount && Array.isArray(cur.rows[0].data) ? cur.rows[0].data.length : null;
      const after = Array.isArray(data) ? data.length : null;
      const next = (cur.rowCount ? cur.rows[0].version : 0) + 1;
      await client.query(
        `INSERT INTO hub_store (name, data, version, updated_at, updated_by)
         VALUES ($1, $2, $3, now(), $4)
         ON CONFLICT (name) DO UPDATE SET data = $2, version = $3, updated_at = now(), updated_by = $4`,
        [name, JSON.stringify(data), next, actor || 'unknown']);
      saved[name] = next;
      if (before !== after) {
        await client.query(
          'INSERT INTO hub_audit (actor, store, rows_before, rows_after) VALUES ($1,$2,$3,$4)',
          [actor || 'unknown', name, before, after]);
      }
    }
    await client.query('COMMIT');
  } catch (e) { await client.query('ROLLBACK'); throw e; }
  finally { client.release(); }
  return { saved, conflicts };
}

/** Replace every store — used only by the seed loader. */
async function replaceAll(payload, actor, note) {
  const client = await pool.connect();
  try {
    await client.query('BEGIN');
    await client.query('DELETE FROM hub_store');
    for (const name of STORES) {
      const data = payload[name];
      if (data === undefined) continue;
      await client.query(
        'INSERT INTO hub_store (name, data, version, updated_by) VALUES ($1,$2,1,$3)',
        [name, JSON.stringify(data), actor || 'seed']);
    }
    await client.query('INSERT INTO hub_audit (actor, store, note) VALUES ($1,$2,$3)',
      [actor || 'seed', '*', note || 'full load']);
    await client.query('COMMIT');
  } catch (e) { await client.query('ROLLBACK'); throw e; }
  finally { client.release(); }
}

/** name -> version for every store: lets an open page see what others saved (AUTOSAVE2). */
async function versions() {
  const { rows } = await pool.query('SELECT name, version FROM hub_store');
  const out = {}; rows.forEach(r => { out[r.name] = r.version; }); return out;
}

async function isEmpty() {
  const { rows } = await pool.query('SELECT count(*)::int AS n FROM hub_store');
  return rows[0].n === 0;
}

async function stats() {
  const { rows } = await pool.query(
    `SELECT name, version, updated_at, updated_by,
            CASE WHEN jsonb_typeof(data) = 'array' THEN jsonb_array_length(data) ELSE NULL END AS rows
     FROM hub_store ORDER BY name`);
  return rows;
}

module.exports = { pool, init, readAll, writeSome, replaceAll, isEmpty, stats, versions, STORES };
