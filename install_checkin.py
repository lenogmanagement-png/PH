"""Public toolbox check-in — run ONCE from the folder that holds server.js:   python3 install_checkin.py
Needs checkin.js in the same folder. Adds one line to server.js (before the sign-in gate) so /checkin/<id>
opens without an account. A backup is kept as server.js.bak-checkin. Run again = no change."""
import sys, os, shutil
if not os.path.exists("server.js") or not os.path.exists("checkin.js"):
    print("ABORTED - put checkin.js next to server.js and run this from that folder."); sys.exit(1)
s = open("server.js", encoding="utf-8").read()
if "require('./checkin')" in s:
    print("Already installed - no change."); sys.exit(0)
anchor = "const gate = auth.attach(app, db.pool"
if s.count(anchor) != 1:
    print("ABORTED - could not find the line starting 'const gate = auth.attach(app, db.pool' exactly once. No change written."); sys.exit(1)
shutil.copy("server.js", "server.js.bak-checkin")
s = s.replace(anchor, "/* public toolbox check-in: /checkin/<id> works without an account (install_checkin.py) */\nrequire('./checkin').mount(app, db);\n\n" + anchor, 1)
open("server.js", "w", encoding="utf-8").write(s)
print("OK - public check-in installed. Now: Publish -> Republish (the server must restart), then Ctrl+Shift+R.")
