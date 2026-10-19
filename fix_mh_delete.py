import sys

path = "public/index.html"
with open(path, "r", encoding="utf-8") as f:
    src = f.read()

edits = [
    # 1. Add mhDelReq / mhDelVerify right after mhEdit
    (
        "function mhEdit(pid, id, k, v) { if (!HSE_UPD.includes(role())) return toast('Blocked: HSE Officer, PE or PC edits manhours'); const r = DB.mhr.find(x => x.id === id); if (!r) return; hist(pid, `Manhours ${fmtD(date)}: ${k} ${r[k]} → ${v}`); r[k] = k === 'rm' ? v : +v || 0; syncMh(pid); persist(); planRender(); }",
        "function mhEdit(pid, id, k, v) { if (!HSE_UPD.includes(role())) return toast('Blocked: HSE Officer, PE or PC edits manhours'); const r = DB.mhr.find(x => x.id === id); if (!r) return; hist(pid, `Manhours ${fmtD(date)}: ${k} ${r[k]} → ${v}`); r[k] = k === 'rm' ? v : +v || 0; syncMh(pid); persist(); planRender(); }\n"
        "function mhDelReq(pid, id) {\n"
        "  if (!HSE_UPD.includes(role())) return toast('Blocked: HSE Officer, PE or PC requests a deletion');\n"
        "  const r = DB.mhr.find(x => x.id === id); if (!r) return;\n"
        "  if (r.delReq) return toast('Already flagged for deletion — awaiting Project Control');\n"
        "  r.delReq = { by: actor(), on: CFG.TODAY };\n"
        "  hist(pid, `Manhours entry for period ending ${fmtD(r.date)} flagged for deletion by ${actor()} — awaiting Project Control verification`);\n"
        "  persist(); planRender(); toast('Flagged for deletion — Project Control must verify');\n"
        "}\n"
        "function mhDelVerify(pid, id, ok) {\n"
        "  if (!canEdit(PC_EDIT)) return toast('Blocked: only Project Control verifies a deletion request');\n"
        "  const r = DB.mhr.find(x => x.id === id); if (!r || !r.delReq) return;\n"
        "  if (ok) {\n"
        "    DB.mhr = DB.mhr.filter(x => x.id !== id); syncMh(pid);\n"
        "    hist(pid, `Manhours entry for period ending ${fmtD(r.date)} deleted — verified by Project Control (requested by ${r.delReq.by})`);\n"
        "    toast('Entry deleted');\n"
        "  } else {\n"
        "    hist(pid, `Manhours deletion request for period ending ${fmtD(r.date)} rejected by Project Control (requested by ${r.delReq.by})`);\n"
        "    delete r.delReq;\n"
        "    toast('Deletion request rejected — entry kept');\n"
        "  }\n"
        "  persist(); planRender();\n"
        "}"
    ),
    # 2. Add a Status column to the Register table: request / pending / verify / reject
    (
        "<thead><tr><th>Period start</th><th>Period ending</th><th class=\"n\">LENOG</th><th class=\"n\">Subcon</th><th class=\"n\">Total</th><th class=\"n\">Headcount</th><th>Remarks</th><th>By</th></tr></thead><tbody>${R.slice(0, S.mhAll ? 999 : 16).map(r => `<tr><td>${r.start ? fmtD(r.start) : '—'}</td><td>${fmtD(r.date)}</td>${hs ? `<td class=\"ed\"><input class=\"ti num\" type=\"number\" value=\"${r.lenog}\" onchange=\"mhEdit(${p.id},'${r.id}','lenog',this.value)\"></td><td class=\"ed\"><input class=\"ti num\" type=\"number\" value=\"${r.sub}\" onchange=\"mhEdit(${p.id},'${r.id}','sub',this.value)\"></td>` : `<td class=\"n\">${r.lenog.toLocaleString()}</td><td class=\"n\">${r.sub.toLocaleString()}</td>`}<td class=\"n\"><b>${(r.lenog + r.sub).toLocaleString()}</b></td><td class=\"n\">${r.hc || '—'}</td><td class=\"small\">${esc(r.rm || '')}</td><td class=\"small\">${esc(r.by || '')}</td></tr>`).join('') || '<tr><td colspan=\"8\" class=\"empty\">No entries</td></tr>'}",
        "<thead><tr><th>Period start</th><th>Period ending</th><th class=\"n\">LENOG</th><th class=\"n\">Subcon</th><th class=\"n\">Total</th><th class=\"n\">Headcount</th><th>Remarks</th><th>By</th><th>Status</th></tr></thead><tbody>${R.slice(0, S.mhAll ? 999 : 16).map(r => `<tr><td>${r.start ? fmtD(r.start) : '—'}</td><td>${fmtD(r.date)}</td>${hs ? `<td class=\"ed\"><input class=\"ti num\" type=\"number\" value=\"${r.lenog}\" onchange=\"mhEdit(${p.id},'${r.id}','lenog',this.value)\"></td><td class=\"ed\"><input class=\"ti num\" type=\"number\" value=\"${r.sub}\" onchange=\"mhEdit(${p.id},'${r.id}','sub',this.value)\"></td>` : `<td class=\"n\">${r.lenog.toLocaleString()}</td><td class=\"n\">${r.sub.toLocaleString()}</td>`}<td class=\"n\"><b>${(r.lenog + r.sub).toLocaleString()}</b></td><td class=\"n\">${r.hc || '—'}</td><td class=\"small\">${esc(r.rm || '')}</td><td class=\"small\">${esc(r.by || '')}</td><td class=\"small\">${r.delReq ? (canEdit(PC_EDIT) ? `<span class=\"b warn\">Pending delete</span> <button class=\"btn sm\" onclick=\"mhDelVerify(${p.id},'${r.id}',true)\">✓ Verify</button> <button class=\"btn sm\" onclick=\"mhDelVerify(${p.id},'${r.id}',false)\">✕ Reject</button>` : `<span class=\"b warn\">Pending PC verification</span>`) : (hs ? `<button class=\"btn sm danger\" onclick=\"mhDelReq(${p.id},'${r.id}')\">Request delete</button>` : '')}</td></tr>`).join('') || '<tr><td colspan=\"9\" class=\"empty\">No entries</td></tr>'}"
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
print("All 2 edits applied successfully.")
