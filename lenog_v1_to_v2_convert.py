#!/usr/bin/env python3
"""
Convert the LENOG Project Hub v1 export into the v2 data shape.

Decisions applied (CPO, 25 Sep 2026):
  1 · order_tracking is the PO source; contract_financial_summary ignored (CFS re-imported later)
  2 · milestone progress mapped from status only — no activity roll-up (to be updated by hand)
  3 · milestone windows defaulted to the project window — to be corrected by hand
  4 · one CPO user with full control; the superadmin duplicate is dropped
  5 · C24-006 cost imported as it stands, including the zero amounts
  6 · C26-013 and C26-014 excluded — not started, to be registered by hand
"""
import json, re, datetime, sys, collections

SRC = sys.argv[1] if len(sys.argv) > 1 else 'old.json'
OUT = sys.argv[2] if len(sys.argv) > 2 else 'real_seed.json'
EXCLUDE = {'C26-013', 'C26-014'}
TODAY = '2026-09-24'

d = json.load(open(SRC))
notes = []                                     # everything a human should look at afterwards

# ---------- helpers ----------
EPOCH = datetime.date(1899, 12, 30)
def dt(v, fallback=''):
    """The old Hub stored dates as free text. Normalise to YYYY-MM-DD or ''."""
    if v is None: return fallback
    s = str(v).strip()
    if not s or s in ('-', 'None', 'null', 'N/A', 'n/a'): return fallback
    m = re.match(r'^(\d{4})-(\d{2})-(\d{2})', s)
    if m:
        y = int(m.group(1))
        if 2000 <= y <= 2100: return f'{m.group(1)}-{m.group(2)}-{m.group(3)}'
        notes.append(f'date out of range, left blank: {s}')
        return fallback
    if re.match(r'^\d{5}(\.\d+)?$', s):                       # Excel serial
        try: return (EPOCH + datetime.timedelta(days=int(float(s)))).isoformat()
        except Exception: return fallback
    m = re.match(r'^(\d{1,2})[/-](\d{1,2})[/-](\d{4})$', s)   # dd/mm/yyyy
    if m: return f'{m.group(3)}-{int(m.group(2)):02d}-{int(m.group(1)):02d}'
    m = re.match(r'^(\d{4})-(\d{1,2})-(\d{1,2})', s)
    if m: return f'{m.group(1)}-{int(m.group(2)):02d}-{int(m.group(3)):02d}'
    notes.append(f'date not understood, left blank: {s}')
    return fallback

def num(v, dflt=0):
    if v in (None, '', '-'): return dflt
    try: return float(v)
    except Exception: return dflt

def S(v, dflt=''):
    return dflt if v is None else str(v).strip()

OLD = {p['id']: p for p in d['projects']}
def ocode(pid): return S(OLD.get(pid, {}).get('project_code'))

# ---------- 1 · projects and contracts ----------
keep = [p for p in d['projects'] if S(p.get('project_code')) not in EXCLUDE]
keep.sort(key=lambda p: S(p.get('project_code')))
PID = {}                                        # old id -> new id
projects = []
DISC = {'EPCC': 'EPCC', 'Fabrication': 'Fabrication', 'Supply': 'Supply', 'Services': 'Services',
        'Inspection': 'Inspection', 'Engineering': 'Engineering', 'Rotating': 'Maintenance', 'Turnaround': 'Turnaround'}
for i, p in enumerate(keep, start=1):
    c = S(p.get('project_code'))
    PID[p['id']] = i
    kind = 'Contract' if c.upper().startswith('C') else 'Project'
    start, end = dt(p.get('start_date')), dt(p.get('end_date'))
    if not end:
        notes.append(f'{c}: no end date in the source — left blank, needs one before the schedule works')
    st = S(p.get('status'), 'active')
    typ = S(p.get('type'))
    projects.append({
        'id': i, 'kind': kind, 'code': c, 'name': S(p.get('name')),
        'client': S(p.get('client_name')), 'site': S(p.get('location')) or S(p.get('site')),
        'region': 'Labuan', 'type': typ,
        # the Hub treats disc as a list of disciplines throughout (filters, badges, readiness)
        'disc': [next((v for k, v in DISC.items() if k.lower() in typ.lower()), typ)] if typ else [],
        'poLoa': S(p.get('client_po_number')), 'ref': S(p.get('client_po_number')),
        'awarded': dt(p.get('award_date')) or start,
        'start': start, 'end': end,
        'register': 'CPO Approved' if S(p.get('register_status')).lower() == 'approved' else 'Submitted',
        'baseValue': num(p.get('budget')) or num(p.get('approved_budget')),
        'ceiling': num(p.get('approved_budget')) or num(p.get('budget')) if kind == 'Contract' else None,
        # exact spelling matters — BL_LABEL / BL_BADGE are keyed on it
        'budget': {'status': 'Not Submitted'},              # no baselines existed in v1
        'pm': S(p.get('owner')) or S(p.get('lenog_pic')),
        'phase': 'Execution' if st == 'active' else ('Closed' if st == 'completed' else 'Planning'),
        'status': {'active': 'active', 'completed': 'completed', 'on_hold': 'hold'}.get(st, 'active'),
        'plan': {}, 'vo': [], 'reqDocs': [],
        'migrated': True, 'v1Progress': p.get('progress_percent'),   # kept for the reconciliation only
    })
NEW = {p['id']: p for p in projects}
def npid(old): return PID.get(old)

# ---------- 2 · milestones, with weights derived from claim_value ----------
PROG = {'completed': 100, 'in_progress': 50, 'pending': 0, 'overdue': 0}
ms_by = collections.defaultdict(list)
for m in d['milestones']:
    if npid(m['project_id']): ms_by[npid(m['project_id'])].append(m)
ms, msid = [], 0
for pid, L in ms_by.items():
    tot = sum(num(x.get('claim_value')) for x in L)
    p = NEW[pid]
    for j, x in enumerate(sorted(L, key=lambda z: S(z.get('due_date')) or 'z'), start=1):
        msid += 1
        v = num(x.get('claim_value'))
        w = round(v / tot * 100, 1) if tot else round(100 / len(L), 1)
        s_, e_ = dt(x.get('start_date')), dt(x.get('end_date')) or dt(x.get('due_date'))
        if not s_ or not e_:
            # the source has no windows; span the project evenly so planned progress can compute
            span_s, span_e = p['start'], p['end'] or p['start']
            try:
                a, b = datetime.date.fromisoformat(span_s), datetime.date.fromisoformat(span_e)
                step = max(1, (b - a).days // max(1, len(L)))
                s_ = s_ or (a + datetime.timedelta(days=step * (j - 1))).isoformat()
                e_ = e_ or (a + datetime.timedelta(days=step * j)).isoformat()
            except Exception:
                s_, e_ = s_ or span_s, e_ or span_e
        ms.append({'id': msid, 'pid': pid, 'wbs': f'{j}.0', 'name': S(x.get('title')),
                   'w': w, 's': s_, 'e': e_,
                   'prog': PROG.get(S(x.get('status')).lower(), 0),
                   # bud is the per-element breakdown {mp,mat,sub,eqp,misc} that the
                   # baseline build produces; a bare total here would make
                   # monthlyPlan take the milestone path and sum to nothing.
                   'value': v, 'v1Bud': num(x.get('budgeted_expenditure')) or v,
                   'claim': 'Paid' if x.get('claimed') else ('Submitted' if S(x.get('claim_status')) == 'claimed' else 'Draft'),
                   # trk is the dossier tracker: { items, log }. Never an array.
                   'phase': S(x.get('phase')), 'trk': {'items': [], 'log': []},
                   'windowDerived': not (dt(x.get('start_date')) and dt(x.get('end_date')))})
    # weights must total 100 — push any rounding remainder onto the largest line
    mine = [z for z in ms if z['pid'] == pid]
    diff = round(100 - sum(z['w'] for z in mine), 1)
    if mine and diff: max(mine, key=lambda z: z['w'])['w'] = round(max(mine, key=lambda z: z['w'])['w'] + diff, 1)
for p in projects:
    if p['kind'] == 'Project' and not any(m['pid'] == p['id'] for m in ms):
        notes.append(f"{p['code']}: no milestones in the source — progress cannot compute until they are created")

# ---------- 3 · one cost ledger from four old tables ----------
ST = {'approved': 'Approved', 'pending': 'Pending', 'cancel': 'Cancelled', 'cancelled': 'Cancelled'}
cost, cid = [], 0
for x in d['cost_entries']:
    pid = npid(x['project_id'])
    if not pid: continue
    cid += 1
    cost.append({'id': f'C{cid:05d}', 'pid': pid, 'src': 'ERP', 'supplier': S(x.get('supplier')),
                 'prNo': S(x.get('pr_no')), 'poNo': S(x.get('po_no')),
                 'date': dt(x.get('delivery_date')) or dt(x.get('created_at')),
                 'term': S(x.get('delivery_term')), 'cat': S(x.get('category'), 'Others'),
                 'amt': num(x.get('amount')), 'status': ST.get(S(x.get('status')).lower(), 'Pending'),
                 'msId': None, 'ref': '', 'log': []})
for x in d['manpower_cost']:
    pid = npid(x['project_id'])
    if not pid: continue
    cid += 1
    cost.append({'id': f'C{cid:05d}', 'pid': pid, 'src': 'Manpower', 'name': S(x.get('name')),
                 'pos': S(x.get('position')), 'date': dt(x.get('payment_date')) or dt(x.get('created_at')),
                 'month': (dt(x.get('payment_date')) or dt(x.get('created_at')))[:7],
                 'cat': 'Manpower', 'amt': num(x.get('grand_total')), 'status': 'Approved',
                 'msId': None, 'ref': S(x.get('srf_project_code_ref_no')), 'log': []})
for x in d['misc_cost_entries']:
    pid = npid(x['project_id'])
    if not pid: continue
    cid += 1
    cost.append({'id': f'C{cid:05d}', 'pid': pid, 'src': 'MISC', 'desc': S(x.get('description')),
                 'supplier': S(x.get('vendor_payee')), 'date': dt(x.get('date')) or dt(x.get('created_at')),
                 'cat': S(x.get('category'), 'Others'), 'amt': num(x.get('amount')),
                 'status': 'Approved' if S(x.get('status')).lower() in ('approved', 'paid') else 'Submitted',
                 'msId': None, 'ref': S(x.get('receipt_no')), 'log': []})

# ---------- 4 · contract PO lines, from order_tracking ----------
ordv, seen = [], set()
for x in sorted(d['order_tracking'], key=lambda z: (S(z.get('po_no')), num(z.get('no')))):
    cidp = npid(x['project_id'])
    if not cidp: continue
    po, seq = S(x.get('po_no')), S(x.get('no'), '1')
    # one v1 row carries no PO number; keep its key readable rather than "|1"
    key = f'{po or "NO-PO-" + str(x["id"])}|{seq}'
    if key in seen: continue
    seen.add(key)
    ordv.append({'id': key, 'cid': cidp, 'po': po, 'seq': seq,
                 'poInit': num(x.get('initial_po_value')), 'poFinal': num(x.get('final_po_value')),
                 'poDate': dt(x.get('po_date')), 'ctr': S(x.get('ctr_number')),
                 'jobType': S(x.get('job_type')), 'desc': S(x.get('description')),
                 'dStart': dt(x.get('date_start')), 'dEnd': dt(x.get('date_end')),
                 'jobDone': S(x.get('job_completed')), 'ts': dt(x.get('ts_from_worker')),
                 'mcs': S(x.get('mcs_doc_status')), 'jctApp': S(x.get('jct_approval')),
                 'jctSub': S(x.get('jct_submission')), 'doNo': S(x.get('delivery_order')),
                 'doDate': dt(x.get('delivery_order_date')),
                 # these four names are what the order register reads — oVal, oPaid
                 # and oCancel are keyed on payStatus, so "pay" would be dead data
                 'invNo': S(x.get('our_invoice_no')), 'invDate': dt(x.get('invoice_date')),
                 'invAmt': num(x.get('invoice_amount')), 'scDate': dt(x.get('sc_submission_date')),
                 'erpDate': dt(x.get('erp_date')), 'payStatus': S(x.get('payment_status')),
                 'expPay': dt(x.get('expected_payment')), 'remark': S(x.get('remark')),
                 'quo': S(x.get('quotation')), 'quoVal': num(x.get('quotation_value')),
                 'srfRef': S(x.get('srf_reference')),
                 # the contract cost columns the order register totals and checks
                 'cost': num(x.get('cost')), 'miscCost': num(x.get('misc_cost')),
                 'totalCost': num(x.get('total_cost')), 'variance': num(x.get('variance')),
                 'lines': [], 'prog': [], 'log': [], 'src': 'v1 order tracking'})

# ---------- 5 · the rest ----------
def by(tbl, fn):
    out = []
    for x in d.get(tbl, []):
        pid = npid(x.get('project_id'))
        if pid: out.append(fn(x, pid))
    return out

# Activity ids must be unique AND numeric: the schedule table writes them
# straight into onchange="actSet(<id>,…)", so a string id like "P-PC-003"
# becomes a JavaScript syntax error and the row's edit controls go dead.
# v1's activity_id repeats across projects, so it is kept as a label only.
_aseq = [0]


def _act(x, pid):
    _aseq[0] += 1
    return {
        'id': _aseq[0], 'pid': pid, 'ms': None, 'lvl': 4, 'parent': None,
        'code': S(x.get('wbs_code')) or S(x.get('activity_id')),
        'name': S(x.get('activity_name')),
        's': dt(x.get('start_date')), 'e': dt(x.get('finish_date')),
        'role': S(x.get('resource_name')), 'mh': 0, 'w': 1,
        'pred': '',                                  # a text field ("A1010 FS"), not a list
        'prog': num(x.get('percent_complete')),
        'v1Ref': S(x.get('activity_id'))}


act = by('p6_activities', _act)

# The schedule table only shows an L4 activity under the milestone it belongs to
# (a.ms === m.id), so an activity with no milestone is loaded but invisible.
# v1's P6 import carried no milestone link, so each activity is attached to the
# milestone whose date window it overlaps most, and the L4 weights under each
# milestone are then spread by duration so they total 100.
def _overlap(a_s, a_e, m_s, m_e):
    try:
        s1, e1 = datetime.date.fromisoformat(a_s), datetime.date.fromisoformat(a_e)
        s2, e2 = datetime.date.fromisoformat(m_s), datetime.date.fromisoformat(m_e)
    except Exception:
        return -1
    return (min(e1, e2) - max(s1, s2)).days


_attached, _orphans = 0, 0
for pid in {a['pid'] for a in act}:
    mine = [m for m in ms if m['pid'] == pid]
    if not mine:
        _orphans += len([a for a in act if a['pid'] == pid])
        continue
    for a in [z for z in act if z['pid'] == pid]:
        best, bo = None, None
        for m in mine:
            o = _overlap(a['s'], a['e'], m['s'], m['e'])
            if o is not None and (bo is None or o > bo):
                best, bo = m, o
        if best is None or bo is None or bo < 0:
            # no usable dates — fall back to the first milestone so the row is at least reachable
            best = mine[0]
        a['ms'] = best['id']
        _attached += 1
    # weights within each milestone, by duration
    for m in mine:
        kids = [a for a in act if a['ms'] == m['id']]
        if not kids:
            continue
        def _dur(a):
            try:
                return max(1, (datetime.date.fromisoformat(a['e']) - datetime.date.fromisoformat(a['s'])).days + 1)
            except Exception:
                return 1
        tot = sum(_dur(a) for a in kids)
        for a in kids:
            a['w'] = round(100 * _dur(a) / tot, 1)
        diff = round(100 - sum(a['w'] for a in kids), 1)
        if diff:
            max(kids, key=lambda a: a['w'])['w'] = round(max(kids, key=lambda a: a['w'])['w'] + diff, 1)

if _orphans:
    notes.append(f'{_orphans} P6 activities sit on projects with no milestones — they appear once milestones exist')

crew = by('manpower', lambda x, pid: {
    'id': x['id'], 'pid': pid, 'name': S(x.get('name')), 'co': 'LENOG', 'role': S(x.get('position')),
    'ic': S(x.get('ic_no')), 'mob': dt(x.get('start_date')), 'demob': dt(x.get('end_date')),
    'conf': 'Confirmed' if S(x.get('confirmation_status')).lower() in ('confirmed', 'yes') else 'Pending',
    'docs': {k: S(x.get(k)) for k in ('ogsp', 't_bosiet', 'medex', 'cidb', 'sit', 'pims', 'certificate', 'work_permit') if S(x.get(k))},
    'offer': S(x.get('offer_letter'))})

metc = by('metc', lambda x, pid: {
    'id': x['id'], 'pid': pid, 'item': S(x.get('item')), 'cat': S(x.get('category'), 'Material'),
    'uom': S(x.get('oum'), 'pcs'), 'qty': num(x.get('quantity_required')),
    'inv': '', 'alloc': num(x.get('in_stock_quantity')),
    'src': 'In-house (store)' if num(x.get('purchase_quantity')) == 0 else 'Purchase',
    'act': None, 'st': 'Not started' if S(x.get('procurement_status')).lower().startswith('not') else S(x.get('procurement_status'), 'Not started'),
    'eta': '', 'insp': 'Not required' if not S(x.get('external_inspection')) else 'Pending'})

mdrl = by('mdrl_documents', lambda x, pid: {
    'id': x['id'], 'pid': pid, 'no': S(x.get('pedms_doc_no')), 'title': S(x.get('description')),
    'cat': 'Engineering', 'ms': None, 'ifr': dt(x.get('issue_1_sch')), 'afc': dt(x.get('finish_date')),
    'resp': 'Project Engineer', 'ord': num(x.get('sort_order')), 'ftype': S(x.get('file_type')),
    'cls': S(x.get('classification_code')), 'rev': S(x.get('latest_revision')),
    'ack': S(x.get('acknowledgement_status'), 'Not Start Yet'), 'st': S(x.get('status')),
    'remarks': S(x.get('remarks')), 'sn': S(x.get('serial_no')),
    'iss': [{'sch': dt(x.get(f'issue_{i}_sch')), 'act': dt(x.get(f'issue_{i}_actual')),
             'ret': dt(x.get(f'issue_{i}_returned')), 'code': S(x.get(f'issue_{i}_code'))} for i in range(1, 6)],
    'finish': dt(x.get('finish_date'))})

# v1's risk_ref held a discipline name, not a reference — 20 risks shared 5
# values, so every lookup by id hit the first match. Numbered afresh here, with
# the discipline kept where it belongs.
_rseq = [0]


def _risk(x, pid):
    _rseq[0] += 1
    disc = S(x.get('risk_ref'))
    return {
    'id': _rseq[0], 'pid': pid, 'no': f'R-{_rseq[0]:02d}', 'disc': disc,
    'sec': 'Project Control', 't': S(x.get('description')), 'cause': '', 'cons': S(x.get('consequences')),
    'ms': None, 'L': num(x.get('likelihood'), 3), 'I': num(x.get('impact'), 3),
    'rL': num(x.get('likelihood'), 3), 'rI': num(x.get('impact'), 3),
    'owner': S(x.get('owner')), 'actions': [{'t': S(x.get('mitigation'))}] if S(x.get('mitigation')) else [],
    'st': 'Closed' if S(x.get('status')).lower() == 'closed' else 'Open', 'by': S(x.get('owner'))}


risk2 = by('risk_register', _risk)

issues = by('issues', lambda x, pid: {
    'id': f"ISS-{x['id']}", 'pid': pid, 't': S(x.get('title')), 'desc': S(x.get('description')),
    'sev': S(x.get('severity'), 'Medium').title(), 'owner': S(x.get('assigned_to')),
    'raised': dt(x.get('raised_date')) or dt(x.get('created_at')),
    'st': 'Closed' if S(x.get('status')).lower() in ('closed', 'resolved') else 'Open',
    'sec': 'Project Control', 'due': dt(x.get('target_close_date')),
    'raisedBy': S(x.get('raised_by')), 'log': []})

# v1 kept a free-text category; the Hub keys its repository on DOC_KIND
DREPO_KIND = {'cost data': 'erp', 'mdrl': 'mdrl', 'manpower loading': 'mp',
              'order tracking': 'cfs', 'p6 schedule': 'other', 'equipment loading': 'other'}
_dseq = [0]


def _drepo(x, pid):
    _dseq[0] += 1
    cat = S(x.get('document_category'))
    kb = num(x.get('file_size_bytes'))
    bits = [b for b in [cat, S(x.get('file_type')), S(x.get('description'))] if b]
    return {
        'id': f'D-{_dseq[0]}', 'pid': pid,
        'kind': DREPO_KIND.get(cat.lower(), 'other'),
        'file': S(x.get('file_name')), 'date': dt(x.get('uploaded_at')),
        'by': S(x.get('uploaded_by')), 'ver': 1, 'st': 'Current',
        'meta': ' · '.join(bits),          # the repository renders meta as a line of text
        'size': kb or None, 'v1Cat': cat, 'manual': True}


drepo = by('document_repository', _drepo)

def _isoweek(v):
    """The LAP register labels a week by its ISO number; from/to carry the dates."""
    s = dt(v)
    try:
        return datetime.date.fromisoformat(s).isocalendar()[1]
    except Exception:
        return None


lap = by('lap_activities', lambda x, pid: {
    'id': f"LAP-{x['id']}", 'pid': pid, 'wk': _isoweek(x.get('week_start')), 'from': dt(x.get('week_start')),
    'to': dt(x.get('planned_completion')) or dt(x.get('week_start')), 'week': (lambda w: f'Wk {w}' if w else '')(_isoweek(x.get('week_start'))),
    'st': 'Approved' if S(x.get('status')).lower() in ('completed', 'approved') else 'Draft',
    'by': S(x.get('responsible')), 'on': dt(x.get('created_at')), 'apOn': '', 'apBy': '',
    'items': [{'act': S(x.get('activity')), 'ms': None, 's': dt(x.get('week_start')),
               'e': dt(x.get('planned_completion')), 'resp': S(x.get('responsible')), 'cons': S(x.get('notes'))}],
    'log': []})

# loading, plan only — the old Hub kept plan and actual per period
loadrows, lid = [], 0
roles = {r['id']: r for r in d.get('loading_manpower_roles', [])}
equip = {e['id']: e for e in d.get('loading_equipment_types', [])}
agg = collections.defaultdict(lambda: collections.defaultdict(float))
for r in d.get('loading_manpower_data', []):
    pid = npid(r.get('project_id'));  nm = S(roles.get(r.get('role_id'), {}).get('role_name'))
    if pid and nm: agg[(pid, 'mp', nm)][S(r.get('period'))[:7]] += num(r.get('plan_qty'))
for r in d.get('loading_equipment_data', []):
    pid = npid(r.get('project_id'));  nm = S(equip.get(r.get('equipment_id'), {}).get('equipment_name'))
    if pid and nm: agg[(pid, 'eq', nm)][S(r.get('period'))[:7]] += num(r.get('plan_qty'))
for (pid, kind, nm), plan in agg.items():
    lid += 1
    loadrows.append({'id': f'LOA-{lid:05d}', 'pid': pid, 'kind': kind, 'name': nm,
                     'plan': {k: round(v) for k, v in plan.items() if v}})

# ---------- 6 · users: one record per person, CPO holds full control ----------
ROLEMAP = [('chie', 'CPO'), ('cpo', 'CPO'), ('hod', 'HOD'), ('head', 'HOD'),
           ('document', 'Project Services Coordinator'), ('services', 'Project Services Coordinator'),
           ('qaqc', 'QAQC Engineer'), ('qa/qc', 'QAQC Engineer'), ('qa qc', 'QAQC Engineer'),
           ('hse', 'HSE Officer'), ('safety', 'HSE Officer'), ('procure', 'Procurement'),
           ('project control', 'Project Control'), ('control', 'Project Control'),
           ('manager', 'Project Manager'),
           ('project engineer', 'Project Engineer'), ('engineer', 'Project Engineer')]
def maprole(pos, role):
    p = (pos or '').lower()
    for k, v in ROLEMAP:
        if k in p: return v
    return 'CPO' if (role or '').lower() == 'superadmin' else 'Project Engineer'
users, seenu = [], {}
for u in d.get('users', []) + [{'full_name': t.get('name'), 'email': t.get('email'), 'position': t.get('role'),
                                'role': 'user', 'status': 'active'} for t in d.get('team_members', [])]:
    nm = S(u.get('full_name'))
    if not nm: continue
    parts = re.sub(r'[^a-z ]', '', nm.lower()).split()
    key = (parts[-1] + (parts[1][:4] if len(parts) > 2 else '')) if parts else nm.lower()
    r = maprole(S(u.get('position')), S(u.get('role')))
    if key in seenu:
        # keep the CPO record where the same person appears twice
        if r == 'CPO': seenu[key]['role'] = 'CPO'; seenu[key]['title'] = S(u.get('position'))
        continue
    rec = {'id': f'U{len(users)+1}', 'name': nm, 'email': S(u.get('email')) or re.sub(r'\s+', '.', nm.lower()) + '@lenog.com',
           'role': r, 'title': S(u.get('position')) or r,
           'st': 'Active' if S(u.get('status'), 'active').lower() == 'active' else 'Pending',
           'pw': '', 'on': TODAY, 'pwOn': TODAY}
    seenu[key] = rec; users.append(rec)
# the CPO comes first, so the Hub opens as the CPO on a device that has never signed in
ORDER = ['CPO', 'HOD', 'Project Manager', 'Project Control', 'Project Engineer',
         'Project Services Coordinator', 'HSE Officer', 'QAQC Engineer', 'Procurement']
users.sort(key=lambda u: (ORDER.index(u['role']) if u['role'] in ORDER else 99, u['name']))
for n, u in enumerate(users, start=1): u['id'] = f'U{n}'
if not any(u['role'] == 'CPO' for u in users):
    notes.append('no CPO user found — one must be created before anything can be approved')

# ---------- 7 · out ----------
seed = {
    'meta': {'source': 'LENOG Project Hub v1', 'built': datetime.datetime.now().isoformat(timespec='seconds'),
             'cutoff': TODAY, 'excluded': sorted(EXCLUDE),
             'decisions': ['order_tracking is the PO source; CFS re-imported later',
                           'milestone progress from status only — to be updated by hand',
                           'milestone windows derived from the project window — to be corrected by hand',
                           'one CPO user with full control; superadmin retired',
                           'C24-006 cost imported as it stands',
                           'C26-013 and C26-014 excluded, to be registered by hand']},
    'projects': projects, 'ms': ms, 'cost': cost, 'ord': ordv, 'act': act, 'load': loadrows,
    'crew': crew, 'metc': metc, 'mdrl': mdrl, 'risk2': risk2, 'issues': issues,
    'drepo': drepo, 'lap': lap, 'users': users,
    # registers that were empty in v1 — they start clean
    'vo': [], 'ncr': [], 'inc': [], 'ucua': [], 'mhr': [], 'actions': [], 'tbm': [],
    'claims': [], 'punch': [], 'lessons': [], 'rec': [], 'alloc': [], 'meet': [],
    'ccost': [], 'sor': [], 'prog': [], 'hist': [], 'pos': [],
    'notes': sorted(set(notes)),
}
json.dump(seed, open(OUT, 'w'), indent=1)

# ---------- report ----------
print(f'built {OUT}')
print(f"  records      {len(projects):5}  ({sum(1 for p in projects if p['kind']=='Project')} projects, "
      f"{sum(1 for p in projects if p['kind']=='Contract')} contracts) — excluded {', '.join(sorted(EXCLUDE))}")
for k in ['ms', 'cost', 'ord', 'act', 'load', 'crew', 'metc', 'mdrl', 'risk2', 'issues', 'drepo', 'lap', 'users']:
    print(f'  {k:12} {len(seed[k]):5}')
print(f"  cost value   RM {sum(c['amt'] for c in cost):,.0f}")
print(f"  PO value     RM {sum(o['poFinal'] or o['poInit'] for o in ordv):,.0f}")
wsum = collections.defaultdict(float)
for m in ms: wsum[m['pid']] += m['w']
bad = {NEW[p]['code']: round(w, 2) for p, w in wsum.items() if abs(w - 100) > 0.05}
print('  weights != 100:', bad or 'none — every project totals 100%')
print(f"  windows derived: {sum(1 for m in ms if m['windowDerived'])} of {len(ms)} milestones")
print(f'  notes        {len(seed["notes"])}')
for n in seed['notes'][:12]: print('    ·', n)
