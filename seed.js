/* ================================================================
   Load the migrated v1 data into the database.

      npm run seed            load, but refuse if data is already there
      npm run reset           load over whatever is there (asks first)

   Source: lenog_v2_seed.json — produced by lenog_v1_to_v2_convert.py
   from the v1 export. Re-running the converter and re-seeding is the
   supported way to reload; nothing here edits the v1 database.
   ================================================================ */
const fs = require('fs');
const path = require('path');
const db = require('./db');

const FILE = path.join(__dirname, 'lenog_v2_seed.json');
const force = process.argv.includes('--force');

(async () => {
  if (!fs.existsSync(FILE)) {
    console.error(`\n  ${path.basename(FILE)} is not here. Put it next to seed.js and run again.\n`);
    process.exit(1);
  }
  const seed = JSON.parse(fs.readFileSync(FILE, 'utf8'));
  await db.init();

  if (!(await db.isEmpty()) && !force) {
    console.error('\n  There is already data in the database.');
    console.error('  To replace it:  npm run reset');
    console.error('  Anything people have entered since the last load will be lost.\n');
    process.exit(1);
  }

  const payload = {};
  db.STORES.forEach(k => { if (seed[k] !== undefined) payload[k] = seed[k]; });
  /* stores the app expects to exist even when the migration had nothing for them */
  db.STORES.forEach(k => { if (payload[k] === undefined) payload[k] = (k === 'cb' || k === 'seq' || k === 'cfgSet') ? {} : []; });

  await db.replaceAll(payload, 'migration', `v1 migration · ${seed.meta?.cutoff || ''}`);

  const n = k => Array.isArray(payload[k]) ? payload[k].length : '—';
  console.log('\n  Loaded.\n');
  console.log(`    records      ${n('projects')}  (${(payload.projects || []).filter(p => p.kind === 'Project').length} projects, ${(payload.projects || []).filter(p => p.kind === 'Contract').length} contracts)`);
  ['ms', 'cost', 'ord', 'act', 'load', 'crew', 'metc', 'mdrl', 'risk2', 'issues', 'drepo', 'lap', 'users']
    .forEach(k => console.log(`    ${k.padEnd(12)} ${n(k)}`));
  if (seed.notes?.length) {
    console.log('\n  Needs a human afterwards:');
    seed.notes.forEach(x => console.log('    · ' + x));
  }
  console.log('\n  Now run:  npm start\n');
  await db.pool.end();
})().catch(e => { console.error('seed failed:', e.message); process.exit(1); });
