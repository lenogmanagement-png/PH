# LENOG Project Hub v2 — Replit setup, step by step

Follow this in order. Nothing here touches the old Project Hub; it stays as your backup with its own database.

You need one file: **`LENOG_Project_Hub_v2_Replit.zip`**, downloaded to the machine you are working on.

---

## Two rules before you start

**1. Do not let the Replit Agent touch this app.** If Replit offers to "set up", "improve", "fix" or "finish" the project, decline every time. This code has been audited end to end — 1,880 render checks, every button clicked, the whole data migration verified. The Agent would rewrite it and none of that would hold.

**2. Do not ask the Agent to add the database.** Replit's Agent adds its own schema and rewrites your app to match it. Ours already has its schema, in `db.js`. You create the database from the Tools pane yourself — Step 3 below.

---

## Step 1 · Create the new Repl from the zip

1. Go to **replit.com/import**
2. Select **ZIP**
3. Upload `LENOG_Project_Hub_v2_Replit.zip`
4. Name it **`Lenog-Project-Hub-v2`**
5. Leave the secrets / environment variables box empty — you add the database next
6. Select **Import**

Replit unpacks the zip, reads `package.json` and installs the two dependencies (`express`, `pg`).

**What the file list should look like when it finishes:**

```
.replit
db.js
lenog_v1_to_v2_convert.py
lenog_v2_seed.json
package.json
package-lock.json
public/index.html
README.md
seed.js
server.js
```

`.replit` starts with a dot, so Replit hides it by default. To see it: three-dot menu at the top of the **Files** panel → **Show hidden files**.

### If the ZIP import does not work

Create a blank Repl instead — **Create Repl → Node.js**, name it `Lenog-Project-Hub-v2` — then:

1. Files panel → three-dot menu → **Upload file** → the zip
2. Open the **Shell** tab and run:

```
unzip -o LENOG_Project_Hub_v2_Replit.zip && rm LENOG_Project_Hub_v2_Replit.zip && ls -a
```

`ls -a` prints the list above, including `.replit`.

---

## Step 2 · Check the `.replit` file

Open it. It must read exactly this:

```
run = "npm start"
entrypoint = "server.js"
modules = ["nodejs-20"]

[deployment]
run = ["npm", "start"]
deploymentTarget = "autoscale"

[[ports]]
localPort = 3000
externalPort = 80
```

If the import wrote something else (it sometimes puts its own run command in), select all and replace the contents with the above. This is what makes **Run** start the server and what tells the deployment to serve port 3000 on port 80.

---

## Step 3 · Create the database

1. Open the **Tools** pane on the left
2. Under **Replit Cloud**, select **Database**
3. Select **Create a database**

Replit provisions Postgres and sets the connection string as an environment variable. Nothing to configure.

**Confirm it, rather than assume it.** Open the **Shell** tab and run:

```
echo $DATABASE_URL
```

You should see a line starting `postgres://` or `postgresql://`.

**If it prints nothing:**

1. Database panel → copy the connection string
2. **Tools → Secrets**
3. New secret, key exactly **`DATABASE_URL`**, value the connection string
4. Close the Shell tab and open a new one — secrets only reach a fresh shell

---

## Step 4 · Install the dependencies

In the Shell:

```
npm install
```

Expect roughly `added 82 packages`. If the import already installed them you may see `up to date` — that is fine.

---

## Step 5 · Load the live data

```
npm run seed
```

You should see:

```
  Loaded.

    records      14  (10 projects, 4 contracts)
    ms           38
    cost        519
    ord          59
    act         375
    load        105
    crew        120
    metc         64
    mdrl         33
    risk2        20
    issues       12
    drepo        17
    lap          16
    users         7

  Needs a human afterwards:
    · 105 P6 activities sit on projects with no milestones …
    · P26-017: no end date in the source …
    · P26-021: no milestones in the source …
    · P26-022: no milestones in the source …
    · date out of range, left blank: 0026-01-30

  Now run:  npm start
```

Read that "needs a human" list — those are the five things the migration could not decide for you.

**If it says "There is already data in the database"** it is protecting you, and it will refuse rather than overwrite. That only happens if you have seeded before. Leave it alone unless you deliberately want to start over (see the last section).

---

## Step 6 · Run it

Press the **Run** button at the top, or type `npm start` in the Shell.

The console should print:

```
LENOG Project Hub v2 listening on 3000
```

The webview opens the Hub. It signs you in as **CPO** with full control.

---

## Step 7 · Check it is really your data — two minutes

| Check | Where to look | What you should see |
|---|---|---|
| **Signed in correctly** | Account button, bottom of the sidebar | Dwayne Marshall Labangka · CPO |
| **Real records, not demo** | Overview → Register | 14 rows: C24-006, C25-009, C25-011, P25-005 … P26-022. **No** "P26-020 META Pipe Support" — that was demo data |
| **PO payments read correctly** | Contract → Order Tracking → C24-006 | 48 PO lines, most marked Paid |
| **Saving works** | Change any field, then reload the page | Your change is still there, and a *Saved* bar appears briefly at the bottom |
| **Database is behind it** | Open `/api/stats` on the app URL in a new tab | A row count and version for every register |

If the Register still shows demo projects, the seed did not run — go back to Step 5.

---

## Step 8 · Publish it

**Publishing → Republish.**

The deployment settings are already in `.replit` (autoscale, port 3000 → 80), so there is nothing to fill in. Once published, the team reaches it on the Replit app URL.

---

## Step 9 · The first thing to do inside the app

**Build and lock a baseline for each project** — Initiate → Project / Contract Baseline → Projects tab.

This matters more than it sounds. v1 had no baselines at all, so until a project's baseline is locked:

- the whole **Plan** section stays shut — Schedule, METC, MDRL, Manpower and Risk all read *"Plan opens after its Project Baseline is locked (Gate 2)"*
- **CPI, earned value and EAC** stay blank, because there is nothing to measure against

The data is loaded and waiting behind that gate. Lock one baseline and 49 METC lines and 134 schedule activities appear on that project immediately.

Then work down the list the seed printed: P26-017's end date, milestones for P26-021 and P26-022, the milestone dates, and the SOR for each contract.

---

## Things not to do

| Don't | Why |
|---|---|
| `npm run reset` | Wipes the database and reloads the migration. **Anything entered since the last load is gone.** |
| Let the Agent edit the code | It would replace audited logic with its own |
| Delete the old Repl | Keep it as the backup until you are satisfied with v2 |

**Before any reset, take a copy first:**

```
curl -s http://localhost:3000/api/state > backup-$(date +%F).json
```

---

## If something goes wrong

| Symptom | Cause | Fix |
|---|---|---|
| "The database is not reachable" in the browser | `DATABASE_URL` not set, or set in an old shell | Step 3, then restart |
| "DATABASE_URL is not set" in the console | Same | Step 3 |
| `Cannot find module 'pg'` | Dependencies not installed | `npm install` |
| The app loads but is empty | Database created, never seeded | `npm run seed` |
| Demo projects showing | Seed did not run, or ran against a different database | Check `echo $DATABASE_URL`, then `npm run seed` |
| "Someone else saved … reload" | Two people edited the same register at once — working as designed | Reload to pick up their change, then redo yours |

---

## Re-running the migration later

The converter travels with the pack as `lenog_v1_to_v2_convert.py`, so a fresh v1 export can be converted and reloaded. Take the backup above first, then `npm run reset`.
