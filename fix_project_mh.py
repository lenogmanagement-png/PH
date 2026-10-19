import sys

path = "public/index.html"
with open(path, "r", encoding="utf-8") as f:
    src = f.read()

edits = [
    # 1. form field — add Period start before Period ending
    (
        '<div class="form"><label class="s2">Period ending <input type="date" max="${CFG.TODAY}" value="${n.date || \'\'}" onchange="S.mhN.date=this.value"></label>',
        '<div class="form"><label class="s2">Period start <input type="date" max="${CFG.TODAY}" value="${n.start || \'\'}" onchange="S.mhN.start=this.value"></label><label class="s2">Period ending <input type="date" max="${CFG.TODAY}" value="${n.date || \'\'}" onchange="S.mhN.date=this.value"></label>'
    ),
    # 2. mhSave — validate + store start, include it in the history line
    (
        "if (!n.date || n.date > CFG.TODAY) return toast('Blocked: enter the period end date (not in the future)'); if (!((+n.lenog || 0) + (+n.sub || 0) > 0)) return toast('Blocked: enter manhours');\n"
        "  if (DB.mhr.some(r => r.pid === pid && r.date === n.date)) return toast('Blocked: an entry for ' + fmtD(n.date) + ' exists — edit that row');\n"
        "  DB.mhr.push({ pid, date: n.date, lenog: +n.lenog || 0, sub: +n.sub || 0, hc: +n.hc || 0, rm: n.rm || '', by: actor(), on: CFG.TODAY }); syncMh(pid); hist(pid, `Manhours recorded for period ending ${fmtD(n.date)}: ${(+n.lenog || 0) + (+n.sub || 0)} MH`); S.mhN = {}; persist(); planRender();",

        "if (!n.date || n.date > CFG.TODAY) return toast('Blocked: enter the period end date (not in the future)'); if (!((+n.lenog || 0) + (+n.sub || 0) > 0)) return toast('Blocked: enter manhours');\n"
        "  if (n.start && n.start > n.date) return toast('Blocked: period start is after period ending');\n"
        "  if (DB.mhr.some(r => r.pid === pid && r.date === n.date)) return toast('Blocked: an entry for ' + fmtD(n.date) + ' exists — edit that row');\n"
        "  DB.mhr.push({ pid, date: n.date, start: n.start || '', lenog: +n.lenog || 0, sub: +n.sub || 0, hc: +n.hc || 0, rm: n.rm || '', by: actor(), on: CFG.TODAY }); syncMh(pid); hist(pid, `Manhours recorded for period ${n.start ? fmtD(n.start) + ' – ' : ''}ending ${fmtD(n.date)}: ${(+n.lenog || 0) + (+n.sub || 0)} MH`); S.mhN = {}; persist(); planRender();"
    ),
    # 3. Register table — header + row
    (
        '<thead><tr><th>Period ending</th><th class="n">LENOG</th><th class="n">Subcon</th><th class="n">Total</th><th class="n">Headcount</th><th>Remarks</th><th>By</th></tr></thead><tbody>${R.slice(0, S.mhAll ? 999 : 16).map(r => `<tr><td>${fmtD(r.date)}</td>',
        '<thead><tr><th>Period start</th><th>Period ending</th><th class="n">LENOG</th><th class="n">Subcon</th><th class="n">Total</th><th class="n">Headcount</th><th>Remarks</th><th>By</th></tr></thead><tbody>${R.slice(0, S.mhAll ? 999 : 16).map(r => `<tr><td>${r.start ? fmtD(r.start) : \'—\'}</td><td>${fmtD(r.date)}</td>'
    ),
    # 4. colspan for the empty-state row
    (
        '<tr><td colspan="7" class="empty">No entries</td></tr>',
        '<tr><td colspan="8" class="empty">No entries</td></tr>'
    ),
]

missing = []
for i, (old, new) in enumerate(edits, 1):
    if old not in src:
        missing.append(i)
    else:
        src = src.replace(old, new, 1)

if missing:
    print(f"FAILED — edit(s) {missing} not found verbatim. No changes written.")
    sys.exit(1)

with open(path, "w", encoding="utf-8") as f:
    f.write(src)
print("All 4 edits applied successfully.")
