import sys

PATH = "public/index.html"

with open(PATH, "r", encoding="utf-8") as f:
    src = f.read()

edits = [
(
    "function weekStart(d) { const t = D(d), day = (t.getUTCDay() + 6) % 7; t.setUTCDate(t.getUTCDate() - day); return t.toISOString().slice(0, 10); }",
    "function weekStart(d) { const t = D(d), day = (t.getUTCDay() + 6) % 7; t.setUTCDate(t.getUTCDate() - day); return t.toISOString().slice(0, 10); }\nfunction weeks(a, b) { const out = []; let d = weekStart(a); const end = weekStart(b); while (d <= end) { out.push(d); d = addDays(d, 7); } return out; }"
),
(
    "const ks = months(p.start, CFG.TODAY).slice(-8), U = DB.ucua.filter(u => u.pid === p.id);\n  return exHead(p, '', 'Manhours Register',",
    "const ks = months(p.start, CFG.TODAY).slice(-8), U = DB.ucua.filter(u => u.pid === p.id);\n  const scGran = S.mhGran || 'month', scBucket = scGran === 'week' ? (r => weekStart(r.date)) : (r => ym(r.date)), scLbl = scGran === 'week' ? (k => fmtD(k).replace(/ \\d{4}$/, '')) : ymLabel;\n  const scKs = scGran === 'week' ? weeks(addDays(CFG.TODAY, -77), CFG.TODAY) : months(p.start, CFG.TODAY).slice(-8);\n  let mhCum = 0; const mhCumV = scKs.map(k => mhCum += sum(R.filter(r => scBucket(r) === k), r => (+r.lenog || 0) + (+r.sub || 0)));\n  return exHead(p, '', 'Manhours Register',"
),
(
    "<button class=\"btn pri\" onclick=\"mhSave(${p.id})\">Save</button></div>` : '<div class=\"small muted\">Only the HSE Officer records manhours.</div>', { note: 'weekly \u00b7 daily during site execution' })}</div>\n    <div class=\"mt\">${card('Register',",
    "<button class=\"btn pri\" onclick=\"mhSave(${p.id})\">Save</button></div>` : '<div class=\"small muted\">Only the HSE Officer records manhours.</div>', { note: 'weekly \u00b7 daily during site execution' })}</div>\n    <div class=\"grid g-32 mt\">${card(`Manhours S-Curve \u2014 ${scGran === 'week' ? 'weekly' : 'monthly'}, cumulative`, `<div class=\"btnrow\" style=\"margin-bottom:10px\"><span class=\"small muted\" style=\"margin-right:8px\">Chart period</span><button class=\"btn sm ${scGran === 'month' ? 'pri' : ''}\" onclick=\"S.mhGran='month';planRender()\">Monthly</button><button class=\"btn sm ${scGran === 'week' ? 'pri' : ''}\" onclick=\"S.mhGran='week';planRender()\">Weekly</button></div>` + legend([{ n: 'Manhours', c: 'var(--brand-2)' }, { n: 'Cumulative', c: 'var(--c2)', line: 1 }]) + combo({ labels: scKs.map(scLbl), bars: [{ n: 'Manhours', c: 'var(--brand-2)', v: scKs.map(k => sum(R.filter(r => scBucket(r) === k), r => (+r.lenog || 0) + (+r.sub || 0))) }], lines: [{ n: 'Cumulative', c: 'var(--c2)', v: mhCumV }], rightLines: true, fmtL: v => (v / 1e3).toFixed(1) + 'k', fmtR: v => (v / 1e3).toFixed(1) + 'k', h: 220 }), { src: 'manhours register \u2014 running total of LENOG + subcontractor manhours' })}</div>\n    <div class=\"mt\">${card('Register',"
),
]

missing = [old for old, new in edits if old not in src]
if missing:
    print("ABORTED — could not find", len(missing), "anchor string(s). No changes written.")
    for m in missing:
        print("----- missing anchor -----")
        print(m[:200])
    sys.exit(1)

for old, new in edits:
    src = src.replace(old, new, 1)

with open(PATH, "w", encoding="utf-8") as f:
    f.write(src)

print("OK — Manhours S-Curve card (with Monthly/Weekly toggle) added to Project HSE Manhours Register.")
