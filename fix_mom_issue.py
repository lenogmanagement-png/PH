import sys
PATH = "public/index.html"
with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

edits = [
 ("const INT_ISSUE = ['Project Manager', 'HOD', 'CPO'];",
  "const INT_ISSUE = ['Project Manager', 'HOD', 'CPO', 'Project Control', 'Project Engineer', 'Project Services Coordinator'];"),
 ("toast('Blocked: the PM, HOD or CPO issues the MOM')",
  "toast('Blocked: the PM, HOD, CPO, Project Control, Project Engineer or Project Services Coordinator issues the MOM')"),
 ("<li>The PM, HOD or CPO <b>issues</b> the MOM",
  "<li>The PM, HOD, CPO, Project Control, Project Engineer or Project Services Coordinator <b>issues</b> the MOM"),
 ("the PM / HOD / CPO issues the MOM and it is printed as a PDF.",
  "the PM / HOD / CPO / Project Control / Project Engineer / Project Services Coordinator issues the MOM and it is printed as a PDF."),
 ("Draft · the <b>PM, HOD or CPO</b> issues the MOM.",
  "Draft · the <b>PM, HOD, CPO, Project Control, Project Engineer or Project Services Coordinator</b> issues the MOM."),
]
missing = [o for o, n in edits if src.count(o) != 1]
if missing:
    print("ABORTED - could not find", len(missing), "anchor(s) exactly once (already applied?). No changes written.")
    for m in missing: print(" -", m[:90])
    sys.exit(1)
for o, n in edits:
    src = src.replace(o, n, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)
print("OK - Internal Weekly Meeting: Project Control, Project Engineer and Project Services Coordinator can now issue the MOM.")
