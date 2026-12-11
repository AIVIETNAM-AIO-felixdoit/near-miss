// Checks the numbers quoted in the README and the video against the shipped data.
const test = require("node:test");
const assert = require("node:assert/strict");
const N = require("../src/core.js");
const data = require("../data/transfers.json");

const station = Object.fromEntries(data.stations.map((s) => [s.id, s]));
const pair = (sid, route, dir) => data.pairs.find((p) => p.station === sid && p.route === route && p.dir === dir);

test("Belmont, route 260 toward San Carlos: every trip misses the southbound train by 1 minute", () => {
  const p = pair("belmont", "260", "0");
  const rows = N.run(p, station.belmont, { trainDir: "sb" });
  const s = N.summarize(rows);
  assert.equal(s.trips, 20);
  assert.equal(s.nearMisses, 20);
  assert.ok(rows.every((r) => r.missed.by === 1));
  assert.equal(s.avgWait, 29);
});

test("Belmont, route 260: moving it 3 minutes earlier connects all 20 trips with 2 minutes to spare", () => {
  const p = pair("belmont", "260", "0");
  const best = N.bestShift((x) => N.run(p, station.belmont, { trainDir: "sb", shift: x }));
  assert.equal(best.shift, -3);
  assert.equal(best.summary.count.good, 20);
  assert.equal(best.summary.avgWait, 2);
});

test("Peninsula totals used in the headline", () => {
  const all = (dir) => data.pairs.filter((p) => p.arrivals.length).flatMap((p) => N.run(p, station[p.station], { trainDir: dir }));
  const arrivals = data.pairs.reduce((a, p) => a + p.arrivals.length, 0);
  assert.equal(data.stations.length, 12);
  assert.equal(arrivals, 2309);
  assert.equal(N.summarize(all("nb")).nearMisses, 524);
  assert.equal(N.summarize(all("sb")).nearMisses, 449);
});

test("every station in the data has weekday trains", () => {
  for (const s of data.stations) assert.ok(s.trains.nb.length + s.trains.sb.length > 0, s.id);
});
