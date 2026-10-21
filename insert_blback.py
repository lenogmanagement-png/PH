import sys, base64, os

PATH = "public/index.html"
BLOCK = base64.b64decode(open("blback_block_b64.txt").read().strip()).decode("utf-8")
MARK = "build 2026-10-20e"
ANCHOR = """<script>
/* ================================================================
   SITE SUPERVISORY ROLES"""

with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

if MARK in src:
    print("ABORTED — this version of the Baseline back-link fix is already in this file. No changes written.")
    sys.exit(1)

removed = ""
# remove the earlier version (build 2026-10-20d) if it was installed
if os.path.exists("blback_old_b64.txt"):
    OLD = base64.b64decode(open("blback_old_b64.txt").read().strip()).decode("utf-8")
    if OLD in src:
        src = src.replace(OLD, "", 1); removed = " (earlier version removed)"
if "build 2026-10-20d" in src:
    print("ABORTED — found the earlier version but could not remove it cleanly. No changes written. Send me public/index.html.")
    sys.exit(1)

n = src.count(ANCHOR)
if n != 1:
    print(f"ABORTED — anchor found {n} time(s), expected exactly 1. No changes written.")
    sys.exit(1)
src = src.replace(ANCHOR, BLOCK + ANCHOR, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)
print("OK — every Baseline breadcrumb (projects and all contract pages) now goes back to the full list" + removed + ".")
