import sys, base64

PATH = "public/index.html"
BLOCK = base64.b64decode(open("person_block_b64.txt").read().strip()).decode("utf-8")
MARK = "ACTION PARTY = A PERSON, NOT A POSITION                      build 2026-10-20c"
ANCHOR = """<script>
/* ================================================================
   SITE SUPERVISORY ROLES"""

with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

if MARK in src:
    print("ABORTED — the person-tagging module is already in this file. No changes written.")
    sys.exit(1)
n = src.count(ANCHOR)
if n != 1:
    print(f"ABORTED — anchor found {n} time(s), expected exactly 1. No changes written.")
    sys.exit(1)

src = src.replace(ANCHOR, BLOCK + ANCHOR, 1)
with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)
print("OK — Action parties are now tagged by person (registered user, or typed name if not registered).")
