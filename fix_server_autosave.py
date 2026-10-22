"""Autosave fix (build 2026-10-22b · AUTOSAVE2).
Run from the folder that holds server.js:   python3 fix_autosave.py
Patches server.js, db.js and auth.js (index.html is replaced as a whole file). Nothing is written
unless every anchor is found; a backup of each file is kept as <file>.bak-autosave."""
import sys, base64, os, shutil

MARK = "AUTOSAVE2"

def rd(p):
    with open(p, "r", encoding="utf-8") as f: return f.read()

files = {p: rd(p) for p in ["server.js", "db.js", "auth.js"]}
if MARK in files["db.js"]:
    print("ABORTED - the server part of the autosave fix is already installed. No changes written."); sys.exit(1)

edits = {
 "db.js": [
  ("  'fte', 'fteCfg',\n];",
   "  'fte', 'fteCfg',\n  /* Roles, RASCI & Access overrides — was missing, so access changes were lost on reload (AUTOSAVE2) */\n  'acc',\n];"),
  ("async function isEmpty() {",
   "/** name -> version for every store: lets an open page see what others saved (AUTOSAVE2). */\nasync function versions() {\n  const { rows } = await pool.query('SELECT name, version FROM hub_store');\n  const out = {}; rows.forEach(r => { out[r.name] = r.version; }); return out;\n}\n\nasync function isEmpty() {"),
  ("      if (cur.rowCount && seen && cur.rows[0].version !== seen) { conflicts.push(name); continue; }",
   "      /* AUTOSAVE2: a page that has never seen this register (version 0) must not overwrite one that now exists */\n      if (cur.rowCount && cur.rows[0].version !== seen) { conflicts.push(name); continue; }"),
  ("module.exports = { pool, init, readAll, writeSome, replaceAll, isEmpty, stats, STORES };",
   "module.exports = { pool, init, readAll, writeSome, replaceAll, isEmpty, stats, versions, STORES };"),
 ],
 "auth.js": [
  ("  return { guard, current, directory, count };",
   "  /* AUTOSAVE2: a save or a page load restarts the 12-hour session, so nobody is signed out mid-work */\n  async function renew(req, res) { try { if (req.user && req.user.email) setCookie(req, res, makeToken(req.user.email, await key())); } catch (e) { } }\n\n  return { guard, current, directory, count, renew };"),
 ],
 "server.js": [
  ("    data.users = await gate.directory(db.pool);\n",
   "    data.users = await gate.directory(db.pool);\n    if (gate.renew) await gate.renew(req, res);\n"),
  ("app.get('/api/state', gate.guard, async (_req, res) => {\n  try { res.json(await db.readAll()); }\n  catch (e) { res.status(500).json({ error: e.message }); }\n});",
   "app.get('/api/state', gate.guard, async (req, res) => {\n  try {\n    const all = await db.readAll();\n    /* ?only=a,b — just those registers (used to merge after a save conflict) */\n    if (req.query.only) {\n      const want = String(req.query.only).split(',');\n      const data = {}, versions = {};\n      want.forEach(k => { if (k in all.data) { data[k] = all.data[k]; versions[k] = all.versions[k]; } });\n      return res.json({ data, versions });\n    }\n    res.json(all);\n  }\n  catch (e) { res.status(500).json({ error: e.message }); }\n});\n\n/* name -> version only: an open page polls this to pick up what others saved (AUTOSAVE2) */\napp.get('/api/versions', gate.guard, async (_req, res) => {\n  try { res.set('Cache-Control', 'no-store'); res.json(await db.versions()); }\n  catch (e) { res.status(500).json({ error: e.message }); }\n});"),
  ("app.put('/api/state', gate.guard, async (req, res) => {",
   "/* PUT from the page; POST from older pages' sendBeacon on refresh, which used to be ignored (AUTOSAVE2) */\napp.post('/api/state', gate.guard, (req, res, next) => { req.method = 'PUT'; next(); });\napp.put('/api/state', gate.guard, async (req, res) => {"),
  ("    const out = await db.writeSome(changes, versions || {}, actor);\n    res.json(out);",
   "    const out = await db.writeSome(changes, versions || {}, actor);\n    if (gate.renew) await gate.renew(req, res);\n    res.json(out);"),
 ],
}
bad = []
for p, es in edits.items():
    s = files[p]
    for a, b in es:
        if s.count(a) != 1: bad.append((p, a[:70].replace("\n", "\\n"), s.count(a)))
        else: s = s.replace(a, b, 1)
    files[p] = s
if bad:
    print("ABORTED - could not find these anchors exactly once. No changes written:")
    for p, a, n in bad: print(f"  {p}: found {n}x  {a}")
    sys.exit(1)
for p, s in files.items():
    shutil.copyfile(p, p + ".bak-autosave")
    with open(p, "w", encoding="utf-8") as f: f.write(s)
print("OK - server side of autosave installed (server.js, db.js, auth.js). Backups saved as *.bak-autosave.")
print("Now: Publish -> Republish (the server must restart), then Ctrl+Shift+R.")
