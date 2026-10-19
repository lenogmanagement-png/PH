import sys

PATH = "public/index.html"

with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

old = "${role() === 'Project Control' ? `<button class=\"btn pri\" onclick=\"blAct('submit')\">Review &amp; submit to HOD</button>` : `<div class=\"note-box\">Only <b>Project Control</b> reviews and submits the baseline. You can keep drafting; ask Project Control to submit.</div>`}"
new = "${isRoleOf(role(), 'Project Control') ? `<button class=\"btn pri\" onclick=\"blAct('submit')\">Review &amp; submit to HOD</button>` : `<div class=\"note-box\">Only <b>Project Control</b> reviews and submits the baseline. You can keep drafting; ask Project Control to submit.</div>`}"

if old not in src:
    print("ABORTED — anchor string not found. No changes written.")
    print("----- searched for -----")
    print(old[:200])
    sys.exit(1)

src = src.replace(old, new, 1)

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print("OK — Submit button on Baseline Review & submit tab now uses isRoleOf(), recognizes Project Control + Engineer.")
