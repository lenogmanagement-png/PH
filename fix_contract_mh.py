import sys

path = "public/index.html"
with open(path, "r", encoding="utf-8") as f:
    src = f.read()

edits = [
    # 1. form field — add Period start before Period ending
    (
        '      <label><span>Period ending</span><input type="date" max="${CFG.TODAY}" value="${n.date || \'\'}" onchange="S.ctMh=Object.assign(S.ctMh||{},{date:this.value})"></label>',
        '      <label><span>Period start</span><input type="date" max="${CFG.TODAY}" value="${n.start || \'\'}" onchange="S.ctMh=Object.assign(S.ctMh||{},{start:this.value})"></label>\n'
        '      <label><span>Period ending</span><input type="date" max="${CFG.TODAY}" value="${n.date || \'\'}" onchange="S.ctMh=Object.assign(S.ctMh||{},{date:this.value})"></label>'
    ),
    # 2. ctMhSave — validate + store start, reset it after save
    (
        "  if (ctMhOf(cid).some(r => r.date === n.date && r.po === n.po)) return toast('Blocked: an entry for PO ' + n.po + ' on ' + fmtD(n.date) + ' exists — edit that row');\n"
        "  DB.mhr.push({ pid: cid, po: n.po, date: n.date, lenog: +n.lenog || 0, sub: +n.sub || 0, hc: +n.hc || 0, rm: n.rm || '', by: actor(), on: CFG.TODAY });\n"
        "  syncMh(cid); hist(cid, `Manhours recorded for PO ${n.po}, period ending ${fmtD(n.date)}: ${(+n.lenog || 0) + (+n.sub || 0)} MH`);\n"
        "  S.ctMh = { po: n.po, date: '' }; persist(); toast('Manhours recorded'); planRender();",

        "  if (n.start && n.start > n.date) return toast('Blocked: period start is after period ending');\n"
        "  if (ctMhOf(cid).some(r => r.date === n.date && r.po === n.po)) return toast('Blocked: an entry for PO ' + n.po + ' on ' + fmtD(n.date) + ' exists — edit that row');\n"
        "  DB.mhr.push({ pid: cid, po: n.po, date: n.date, start: n.start || '', lenog: +n.lenog || 0, sub: +n.sub || 0, hc: +n.hc || 0, rm: n.rm || '', by: actor(), on: CFG.TODAY });\n"
        "  syncMh(cid); hist(cid, `Manhours recorded for PO ${n.po}, period ${n.start ? fmtD(n.start) + ' – ' : ''}ending ${fmtD(n.date)}: ${(+n.lenog || 0) + (+n.sub || 0)} MH`);\n"
        "  S.ctMh = { po: n.po, date: '', start: '' }; persist(); toast('Manhours recorded'); planRender();"
    ),
    # 3. Register table — header + row + colspan
    (
        '${card(\'Register\', `<div class="tw"><table class="t mhT"><thead><tr><th>Period ending</th><th>PO</th><th class="n">LENOG</th><th class="n">Subcon</th><th class="n">Total</th><th class="n">HC</th><th>Remarks</th>${hs ? \'<th></th>\' : \'\'}</tr></thead><tbody>\n'
        '        ${R.map(r => `<tr><td class="small">${fmtD(r.date)}<div class="muted">${esc(r.by || \'\')}</div></td><td><span class="poPill">${esc(r.po || \'no PO\')}</span></td>',

        '${card(\'Register\', `<div class="tw"><table class="t mhT"><thead><tr><th>Period start</th><th>Period ending</th><th>PO</th><th class="n">LENOG</th><th class="n">Subcon</th><th class="n">Total</th><th class="n">HC</th><th>Remarks</th>${hs ? \'<th></th>\' : \'\'}</tr></thead><tbody>\n'
        '        ${R.map(r => `<tr><td class="small">${r.start ? fmtD(r.start) : \'—\'}</td><td class="small">${fmtD(r.date)}<div class="muted">${esc(r.by || \'\')}</div></td><td><span class="poPill">${esc(r.po || \'no PO\')}</span></td>'
    ),
    (
        '<tr><td colspan="${hs ? 8 : 7}" class="empty">Nothing recorded yet.</td></tr>',
        '<tr><td colspan="${hs ? 9 : 8}" class="empty">Nothing recorded yet.</td></tr>'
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
