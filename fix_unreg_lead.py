import sys

PATH = "public/index.html"
with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

OLD = "const partyRoles = o => { const r = partiesOf(o).filter(x => x.k === 'role').map(x => x.v); if (leadOf(o).k === 'name') r.push('Project Manager'); return [...new Set(r)]; };"
NEW = "const partyRoles = o => { const P = partiesOf(o), r = P.filter(x => x.k === 'role').map(x => x.v); if (leadOf(o).k === 'name' && !P.some(x => !x.lead && (x.k === 'user' || x.k === 'role'))) r.push('Project Manager'); return [...new Set(r)]; };   /* unregistered Lead → the registered Support parties follow it up; the PM only if there are none */"

if NEW.split("   /*")[0] in src:
    print("ABORTED — this fix is already applied. No changes written."); sys.exit(1)
if src.count(OLD) != 1:
    print(f"ABORTED — expected the partyRoles line exactly once, found {src.count(OLD)}. No changes written."); sys.exit(1)
src = src.replace(OLD, NEW, 1)

# if the tag-by-person picker is installed, correct its help text too
H_OLD = "type their name (the PM tracks people outside the Hub)"
H_NEW = "type their name (someone outside the Hub can't log in, so the registered Support parties follow it up — the PM if there are none)"
hint = src.count(H_OLD)
src = src.replace(H_OLD, H_NEW)

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)
print("OK — unregistered Lead now goes to the registered Support parties (PM only if there are none)." + (" Picker help text updated." if hint else ""))
