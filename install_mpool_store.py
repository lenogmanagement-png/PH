"""Manpower Pool — server part (build 2026-10-22d).

Run once in the Replit Shell, from the folder that holds server.js and db.js:
    python3 install_mpool_store.py

Adds the two new registers the Manpower Pool saves into — 'mpool' and 'mpoolCfg' — to the
STORES list in db.js. Without this the server quietly ignores them and the pool is not kept.
Nothing else is changed, no table or column is added. A backup is kept as db.js.bak-mpool.
Safe to run twice."""
import re, sys, shutil

P = "db.js"
try:
    with open(P, "r", encoding="utf-8") as f:
        s = f.read()
except FileNotFoundError:
    print("ABORTED - db.js not found here. cd into the folder that holds server.js and db.js, then run again.")
    sys.exit(1)

m = re.search(r"const STORES = \[(.*?)\];", s, re.S)
if not m:
    print("ABORTED - could not find 'const STORES = [' in db.js. No changes written.")
    sys.exit(1)
if "'mpool'" in m.group(1):
    print("Already installed - db.js STORES already has 'mpool'. Nothing to do.")
    sys.exit(0)

body = m.group(1).rstrip()
if not body.endswith(","):
    body += ","
body += "\n  /* Workspace > Manpower Pool (install_mpool_store.py, 2026-10-22d) */\n  'mpool', 'mpoolCfg',\n"
s2 = s[:m.start(1)] + body + s[m.end(1):]

shutil.copyfile(P, P + ".bak-mpool")
with open(P, "w", encoding="utf-8") as f:
    f.write(s2)
print("OK - db.js STORES now has 'mpool', 'mpoolCfg'. Backup saved as db.js.bak-mpool.")
print("Next: replace public/index.html, then Publish -> Republish (the server must restart), then Ctrl+Shift+R.")
