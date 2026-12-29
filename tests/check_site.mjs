// Checks the browser maths against the Python model and sanity-checks site/data.json.
//   node tests/check_site.mjs
import fs from 'node:fs';
const html = fs.readFileSync(new URL('../site/index.html', import.meta.url), 'utf8');
const D = JSON.parse(fs.readFileSync(new URL('../site/data.json', import.meta.url), 'utf8'));
const js = html.split('<script>')[1].split('</script>')[0];
const pick = name => js.slice(js.indexOf(`function ${name}(`), js.indexOf('\n}', js.indexOf(`function ${name}(`)) + 2);
const f = new Function('D', [pick('pois'), pick('grid'), pick('chances')].join('\n') + '\nreturn {chances};');
const {chances} = f(D);
let fails = 0, worst = 0;
const ok = (c, msg) => { if (!c) { fails++; console.log('FAIL', msg); } };
for (const g of D.game) {
  const [date, h, a, neu, , , , , , ph, pd, pa, eh, ea] = g;
  const c = chances(eh - ea + (neu ? 0 : D.model.home_adv));
  const err = Math.max(Math.abs(c.w - ph), Math.abs(c.d - pd), Math.abs(c.l - pa));
  worst = Math.max(worst, err);
  ok(err < 0.003, `${date} ${h}-${a}: js ${[c.w, c.d, c.l].map(v => v.toFixed(4))} vs py ${[ph, pd, pa]}`);
  ok(Math.abs(ph + pd + pa - 1) < 1e-3, `${date} probabilities sum to 1`);
}
const e = chances(0);
ok(Math.abs(e.w - e.l) < 1e-12, 'equal teams on neutral ground are symmetric');
ok(chances(400).w > chances(100).w, 'bigger rating gap means a bigger win chance');
ok(D.teams.every((t, i) => t.rank === i + 1 && (i === 0 || D.teams[i - 1].rating >= t.rating)), 'ranks follow ratings');
ok(D.eval.metrics.model.brier < D.eval.metrics.base_rates.brier, 'model beats base rates (Brier)');
ok(D.eval.metrics.model.log_loss < D.eval.metrics.uniform.log_loss, 'model beats 1/3 each (log loss)');
for (const bad of ['http://', 'bet365', 'bookmaker'])
  ok(!html.replace(/http:\/\/www\.w3\.org\/2000\/svg/g, '').includes(bad), `page contains "${bad}"`);
ok(D.h2h && Object.keys(D.h2h).length > 1000, 'H2H archive populated');
ok(D.hall_of_fame && D.hall_of_fame.peak_elo.length === 8, 'Hall of Fame populated');
console.log(`${D.game.length} game matches checked, worst JS vs Python gap ${worst.toFixed(5)}, ${fails} failures`);
process.exit(fails ? 1 : 0);
