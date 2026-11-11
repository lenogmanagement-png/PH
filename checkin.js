/* ================================================================
   LENOG Project Hub v2 — public toolbox check-in
   ----------------------------------------------------------------
   The QR / link on a toolbox meeting opens   /checkin/<meeting id>
   for workers, clients and vendors WITHOUT a Hub account.

   What is public, and nothing more:
     GET  /checkin/:id       a small stand-alone page: meeting title, date, time, location,
                             chair, project code + name, and the check-in form.
                             It does NOT load the Hub or any other data.
     GET  /checkin-ping      "ok" — lets the Hub know this module is installed.
     POST /api/checkin/:id   { name, ic, pos } → appends one line to that meeting's attendance.

   Safeguards:
     · only an OPEN meeting (not "Done") accepts check-in, and only from the day before to the
       day after its date (Malaysia time) — an old link cannot be used to add names later;
     · only the last 4 characters of the IC / passport are stored (same as the Hub);
     · same name + same last-4 is refused as "already checked in";
     · position must come from the Hub's list (Setup → Master Data → Toolbox attendance positions);
     · max 20 check-ins per minute from one device / network address;
     · the write is versioned like every Hub save, so open Hub pages merge it in by themselves.
   ================================================================ */
const TZ = 'Asia/Kuala_Lumpur';
const POS_DEFAULT = ['PCML - Client', 'CPO', 'HOD', 'Project Manager', 'Project Engineer', 'Project Control', 'Project Services', 'Site Supervisor', 'Site Safety Supervisor', 'Safety Officer', 'QAQC Inspector', 'Welding Inspector', 'Document Controller', 'Work Leader', 'Welder', 'Pipe Fitter', 'Mechanical Fitter', 'Fabricator', 'Electrician', 'Scaffolder', 'Rigger', 'Lorry Driver', 'Fire Watcher', 'Hole Watcher', 'Semi-skilled Worker', 'Driver'];
const ID_RX = /^[A-Za-z0-9._-]{3,80}$/;
const esc = s => String(s == null ? '' : s).replace(/[&<>"']/g, c => ({ '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]));
const todayKL = () => new Intl.DateTimeFormat('en-CA', { timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit' }).format(new Date());
const timeKL = () => new Intl.DateTimeFormat('en-GB', { timeZone: TZ, hour: '2-digit', minute: '2-digit', hour12: false }).format(new Date());
const dayDiff = (a, b) => Math.round((Date.parse(a + 'T00:00:00Z') - Date.parse(b + 'T00:00:00Z')) / 864e5);
const fmtD = d => { const x = new Date(d + 'T00:00:00Z'); return isNaN(x) ? d : x.toLocaleDateString('en-GB', { day: 'numeric', month: 'short', year: 'numeric', timeZone: 'UTC' }); };

function mount(app, db) {
  const pool = db.pool, hits = new Map();
  const limited = ip => { const now = Date.now(), a = (hits.get(ip) || []).filter(t => now - t < 60000); a.push(now); hits.set(ip, a); if (hits.size > 5000) hits.clear(); return a.length > 20; };
  const read = async name => { const r = await pool.query('SELECT data FROM hub_store WHERE name = $1', [name]); return r.rowCount ? r.rows[0].data : null; };
  const positions = async () => { const L = await read('lists'); return L && Array.isArray(L.tbPos) && L.tbPos.length ? L.tbPos : POS_DEFAULT; };
  const window_ = m => { const d = dayDiff(todayKL(), m.date || todayKL()); return d >= -1 && d <= 1; };
  const why = m => !m ? 'This meeting was not found. Check the QR code with the person running the toolbox talk.'
    : m.st === 'Done' ? 'This meeting is closed — check-in is no longer accepted.'
    : !window_(m) ? `Check-in for this meeting is open only around its date (${fmtD(m.date)}).` : '';

  app.get('/checkin-ping', (_req, res) => { res.set('Cache-Control', 'no-store'); res.type('text').send('ok'); });

  app.get('/checkin/:id', async (req, res) => {
    res.set('Cache-Control', 'no-store'); res.set('X-Robots-Tag', 'noindex');
    const id = String(req.params.id || '');
    try {
      const tbm = ID_RX.test(id) ? await read('tbm') : null, m = Array.isArray(tbm) ? tbm.find(x => x.id === id) : null;
      const projects = m ? await read('projects') : null, p = Array.isArray(projects) ? projects.find(x => x.id === m.pid) : null;
      res.type('html').send(page(m, p, why(m), m ? await positions() : []));
    } catch (e) { console.error('checkin page:', e.message); res.status(500).type('html').send(page(null, null, 'The system is busy — please try again in a moment.', [])); }
  });

  app.post('/api/checkin/:id', require('express').json({ limit: '8kb' }), async (req, res) => {
    res.set('Cache-Control', 'no-store');
    const id = String(req.params.id || ''), b = req.body || {};
    const name = String(b.name || '').replace(/\s+/g, ' ').trim(), ic = String(b.ic || '').replace(/[\s-]/g, ''), pos = String(b.pos || '').trim();
    if (limited(req.ip || 'x')) return res.status(429).json({ error: 'Too many check-ins from this device — wait a minute and try again.' });
    if (!ID_RX.test(id)) return res.status(404).json({ error: 'Meeting not found.' });
    if (name.length < 2 || name.length > 80) return res.status(400).json({ error: 'Enter your full name.' });
    if (!/^[A-Za-z0-9]{4,20}$/.test(ic)) return res.status(400).json({ error: 'Enter your IC or passport number.' });
    if (!(await positions()).includes(pos)) return res.status(400).json({ error: 'Choose your position from the list.' });
    const client = await pool.connect();
    try {
      await client.query('BEGIN');
      const cur = await client.query("SELECT data, version FROM hub_store WHERE name = 'tbm' FOR UPDATE");
      const list = cur.rowCount && Array.isArray(cur.rows[0].data) ? cur.rows[0].data : [], m = list.find(x => x.id === id), w = why(m);
      if (w) { await client.query('ROLLBACK'); return res.status(m ? 409 : 404).json({ error: w }); }
      m.att = Array.isArray(m.att) ? m.att : [];
      const ic4 = ic.slice(-4).toUpperCase();
      if (m.att.some(a => String(a.name || '').toLowerCase() === name.toLowerCase() && String(a.ic4 || '').toUpperCase() === ic4)) { await client.query('ROLLBACK'); return res.json({ ok: true, again: true, n: m.att.length }); }
      const t = timeKL(); m.att.push({ name, ic4, pos, t, via: 'QR' });
      const next = cur.rows[0].version + 1;
      await client.query("UPDATE hub_store SET data = $1, version = $2, updated_at = now(), updated_by = $3 WHERE name = 'tbm'", [JSON.stringify(list), next, 'QR check-in']);
      await client.query('INSERT INTO hub_audit (actor, store, rows_before, rows_after, note) VALUES ($1,$2,$3,$4,$5)', ['QR check-in', 'tbm', list.length, list.length, `${id}: ${name} (${pos})`]);
      await client.query('COMMIT');
      res.json({ ok: true, t, n: m.att.length });
    } catch (e) { try { await client.query('ROLLBACK'); } catch (x) { } console.error('checkin save:', e.message); res.status(500).json({ error: 'Could not save — please try again.' }); }
    finally { client.release(); }
  });
}

function page(m, p, closed, pos) {
  const head = m ? `<div class="pj">${esc(p ? p.code + ' · ' + (p.name || '') : '')}</div><h1>${esc(m.title || 'Toolbox meeting')}</h1>
    <div class="meta">${esc(fmtD(m.date))}${m.time ? ' · ' + esc(m.time) : ''}${m.loc ? ' · ' + esc(m.loc) : ''}${m.chair ? ' · Chair ' + esc(m.chair) : ''}</div>${m.agenda ? `<div class="ag">${esc(m.agenda)}</div>` : ''}` : '<h1>Toolbox meeting</h1>';
  const form = closed ? `<div class="msg bad">${esc(closed)}</div>` : `<form id="f" novalidate>
      <label>Full name<input name="name" autocomplete="name" required maxlength="80"></label>
      <label>IC / passport no.<input name="ic" required maxlength="24" autocapitalize="characters"><span class="hint">Only the last 4 characters are kept.</span></label>
      <label>Position<select name="pos" required><option value="">— select —</option>${pos.map(x => `<option>${esc(x)}</option>`).join('')}</select></label>
      <button type="submit" id="go">Check in</button><div id="out" class="msg" hidden></div></form>`;
  return `<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="robots" content="noindex">
<title>Toolbox check-in · LENOG</title><style>
:root{--bg:#f4f7f6;--card:#fff;--ink:#14231f;--mut:#5b6b66;--line:#d9e2df;--brand:#0f7a5f;--good:#0f7a5f;--goodbg:#e3f4ee;--bad:#a12a2a;--badbg:#fbe9e9}
@media (prefers-color-scheme:dark){:root{--bg:#0f1715;--card:#16211e;--ink:#e7efec;--mut:#9fb0aa;--line:#2a3833;--brand:#2bb38c;--good:#5fd3ad;--goodbg:#173a30;--bad:#ff9a9a;--badbg:#3a1d1d}}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:16px/1.45 system-ui,-apple-system,"Segoe UI",Roboto,sans-serif}
.w{max-width:520px;margin:0 auto;padding:20px 16px 40px}.brand{font-weight:800;letter-spacing:.8px;color:var(--brand);font-size:13px;margin-bottom:12px}
.c{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px}.pj{font-size:13px;color:var(--mut)}h1{font-size:21px;margin:4px 0 6px}
.meta{font-size:14px;color:var(--mut)}.ag{margin-top:10px;padding:10px;border-radius:8px;background:var(--bg);font-size:14px;white-space:pre-wrap}
form{display:grid;gap:12px;margin-top:16px}label{display:grid;gap:5px;font-weight:600;font-size:14px}
input,select{font:inherit;padding:12px;border:1px solid var(--line);border-radius:10px;background:var(--card);color:var(--ink);width:100%}
.hint{font-weight:400;font-size:12px;color:var(--mut)}button{font:inherit;font-weight:700;padding:14px;border:0;border-radius:10px;background:var(--brand);color:#fff;cursor:pointer}
button[disabled]{opacity:.6}.msg{padding:12px;border-radius:10px;font-size:15px;margin-top:4px}.msg.ok{background:var(--goodbg);color:var(--good)}.msg.bad{background:var(--badbg);color:var(--bad)}
.ft{margin-top:14px;font-size:12px;color:var(--mut);text-align:center}</style></head><body><div class="w"><div class="brand">LENOG · TOOLBOX CHECK-IN</div><div class="c">${head}${form}</div>
<div class="ft">Your name, last 4 of your IC / passport and position are recorded for this meeting only.</div></div>
${closed ? '' : `<script>
const f=document.getElementById('f'),o=document.getElementById('out'),g=document.getElementById('go');
const say=(t,ok)=>{o.hidden=false;o.className='msg '+(ok?'ok':'bad');o.textContent=t;};
f.addEventListener('submit',async e=>{e.preventDefault();const d=Object.fromEntries(new FormData(f));
 if(!d.name.trim()||!d.ic.trim()||!d.pos)return say('Enter your name, IC / passport number and position.');
 g.disabled=true;g.textContent='Checking in…';
 try{const r=await fetch('/api/checkin/'+encodeURIComponent(${JSON.stringify(m ? m.id : '')}),{method:'POST',headers:{'Content-Type':'application/json',Accept:'application/json'},body:JSON.stringify(d)});
  const x=await r.json().catch(()=>({}));
  if(r.ok){f.querySelectorAll('input,select').forEach(i=>i.disabled=true);g.hidden=true;say(x.again?'You are already checked in for this meeting.':'Checked in at '+x.t+' — thank you. You can close this page.',true);}
  else{say(x.error||'Could not check in — please try again.');g.disabled=false;g.textContent='Check in';}
 }catch(err){say('No connection — please try again.');g.disabled=false;g.textContent='Check in';}});
</script>`}</body></html>`;
}

module.exports = { mount };
