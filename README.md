# LENOG Project Hub v2

EPCC project and contract portfolio management. This is the system built and audited in the prototype, now running on a server with the live data migrated from Project Hub v1.

---

## Setting it up in Replit — ten minutes

### 1 · Create the Repl

On replit.com: **Create Repl → Node.js**, name it `Lenog-Project-Hub-v2`.

Leave the old Project Hub alone. It stays as your backup and its database is untouched.

### 2 · Put these files in

Upload or drag in the whole pack:

```
package.json
.replit
server.js
db.js
seed.js
lenog_v2_seed.json
public/index.html
```

### 3 · Create the database

**Tools → Database → Create a database.** Replit sets `DATABASE_URL` by itself; nothing to configure.

### 4 · Load the live data

In the Shell:

```
npm install
npm run seed
```

You should see 14 records, 38 milestones, 519 cost lines, 375 schedule activities, and a short list of things that need a human afterwards.

### 5 · Run it

```
npm start
```

Press **Run**, or open the web preview. The Hub opens as **CPO** with your live data.

### 6 · Publish when you are ready

**Publishing → Republish.** The `.replit` file already sets the deployment to autoscale on port 3000.

---

## What is in the pack

| File | What it does |
|---|---|
| `public/index.html` | The whole Hub — 47 modules, every rule, gate and calculation, exactly as audited |
| `server.js` | Serves the Hub and puts the current data into the page before it loads |
| `db.js` | The data layer. One row of JSON per register, each with a version |
| `seed.js` | Loads the migrated v1 data. `npm run seed` refuses to overwrite; `npm run reset` replaces |
| `lenog_v2_seed.json` | The migrated data — 2026 records, cut-off 24 Sep 2026 |
| `lenog_v1_to_v2_convert.py` | The converter that produced it, kept so the migration can be re-run against a fresh v1 export |

---

## How the data is held

The Hub keeps everything in one object and touches storage in exactly two places: `restore()` when it opens and `persist()` after a change. Only those two were swapped. Everything above them — every gate, every calculation, every screen — is the code that was audited.

**Reading.** The server puts the current data into the page before the app's scripts run, so the Hub opens with real data and never flashes empty.

**Writing.** After a change, only the registers that actually changed are sent. Each carries the version it was read at. If someone else saved that register first, the save is refused and the person is told to reload — rather than quietly overwriting a colleague. A small bar at the bottom of the screen says *Saving…*, *Saved*, or what went wrong.

**If the network drops** the change stays on screen and the save retries. Nothing is lost by closing the tab either — the pending change is sent on the way out.

### Why one row per register, and not thirty tables

This puts the live data on the server tonight without re-implementing forty-seven modules, and it keeps the audited logic intact. Every write is versioned and audited, so it is safe for a team of this size.

When the busy registers earn it — cost and order tracking first — they can be split into real columns one at a time. The API in front does not change when that happens, so it can be done without a rebuild.

---

## Useful endpoints

| | |
|---|---|
| `GET /api/health` | Is the database reachable |
| `GET /api/stats` | Row count, version and last editor for every register |
| `GET /api/state` | Everything, as JSON |

---

## The migrated data

**14 records — 10 projects, 4 contracts.** C26-013 and C26-014 were left out by CPO decision; they have not started and will be registered by hand.

| | |
|---|---|
| Milestones | 38 · weights derived from claim value, every project totals 100% |
| Cost ledger | 519 lines · RM 2,696,988 (RM 2,264,135 approved) |
| PO lines | 59 · RM 3,105,773 · 45 marked paid |
| Schedule · Crew · METC · MDRL | 375 · 120 · 64 · 33 |
| Risks · Issues · Documents | 20 · 12 · 17 |
| Users | 7 · the CPO first, with full control |

**Cleaned on the way in:** 122 dates stored as Excel serial numbers converted, `Cancel` and `Cancelled` made consistent, "Document Controller" mapped to Project Services rather than Project Control, and the two spellings of one person's name merged.

**Four things v1 held in a shape the Hub could not read**, found by comparing every field of the migrated data against the shape the app was written against. All four are fixed in the converter; the note is here because they changed what the numbers say:

1. **Order payment status was being ignored.** v1 called the column `payment_status`; the order register reads `payStatus`. Every row therefore looked unpaid and no cancellation was recognised. 45 of 59 PO lines now read as paid.
2. **Schedule activities could not be edited.** Their ids arrived as text (`P-PC-003`), which the activity table writes straight into its own edit handlers — so every row's controls were dead, and 126 of the 375 shared an id with another row. They are now numbered uniquely; the v1 reference is kept beside each one.
3. **Every risk pointed at the same record.** v1's `risk_ref` held a discipline name, so 20 risks shared 5 ids and any edit hit the first match. They are renumbered `R-01`…`R-20` with the discipline kept in its own field.
4. **Two PO lines with no PO number collided** and one was silently dropped. That is the 58 → 59 difference from the first load.

**Schedule activities are now attached to milestones.** v1's P6 import carried no link, and the schedule only shows an activity under its milestone — so all 375 were loaded but invisible. Each is now attached to the milestone whose dates it overlaps most, and the weights under each milestone are spread by duration to total 100%. **270 of 375 are placed**; the remaining 105 sit on projects that have no milestones yet and will appear once those are created. Treat the attachment as a starting point to correct, not as the planner's intent.

**Left behind deliberately:** stored progress, planned progress, SPI, spend totals, LTIFR and the S-curve points. The Hub computes all of these. Progress therefore reads differently from v1 on some projects — that is the rebuild working, not a fault.

### Needs a person, not a script

- **P26-017** has no end date in the source
- **P26-021** and **P26-022** have no milestones, so progress cannot compute until they are created
- **37 of 38 milestones** had no start or end date in v1; they have been spread evenly across the project window and should be corrected
- **Milestone progress** comes from the v1 status only (complete / in progress / pending)
- **Milestone element budgets** (manpower / material / subcon / equipment / MISC) are built by the baseline, not migrated. v1's single budget figure per milestone is kept beside each one as `v1Bud` for reference
- **Schedule activity → milestone links** were derived from dates, as above — worth a pass by Project Control
- **105 activities and the L4 weights** on the milestone-less projects follow once their milestones exist
- **The SOR for each contract** — client rate, base cost and cost ceiling — is commercial judgement and is keyed in by the CPO
- **No baselines existed in v1.** Each project needs one built and locked before CPI, EV and EAC appear

---

## Still to do on the server

Three items were identified in the audit and carried here deliberately:

1. **Sign-in** moves to the LENOG master account that already carries the other department systems. Until then the Hub keeps its own registration, and a Hub password should not be a reused company password.
2. **Commercial access** is already decided where the figures are produced — a role without it never receives them. On the server that rule should also live in the query, so the fields never travel.
3. **Record keys** are in place; when a register is split into real columns, its ids become database primary keys.

---

## Reloading the data

If the v1 export is re-run and converted again:

```
npm run reset
```

This replaces everything. **Anything entered in v2 since the last load is lost.** Take a copy first:

```
curl -s http://localhost:3000/api/state > backup-$(date +%F).json
```
