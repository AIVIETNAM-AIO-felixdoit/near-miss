// Run with: node --test tests/
const test = require("node:test");
const assert = require("node:assert/strict");
const N = require("../src/core.js");

const trains = (...ts) => ts.map((t, i) => ({ t, kind: "train", num: String(100 + i) }));
const buses = (...ts) => ts.map((t) => ({ t, kind: "bus" }));

test("catches the first departure you can still reach after walking", () => {
  const [r] = N.evaluate(buses(480), trains(470, 486, 500), 3);
  assert.equal(r.ready, 483);
  assert.equal(r.caught.t, 486);
  assert.equal(r.wait, 3);
  assert.equal(r.band, "good");
});

test("a departure exactly when you are ready counts as caught", () => {
  const [r] = N.evaluate(buses(480), trains(483), 3);
  assert.equal(r.wait, 0);
  assert.equal(r.missed, null);
});

test("flags a near miss when the previous train left up to 5 minutes before you were ready", () => {
  // Belmont route 260 pattern: bus :57, 5 min walk, train :01, next train :31.
  const [r] = N.evaluate(buses(417), trains(421, 451), 5);
  assert.equal(r.missed.dep.t, 421);
  assert.equal(r.missed.by, 1);
  assert.equal(r.wait, 29);
  assert.equal(r.band, "bad");
});

test("does not call it a near miss when the train left more than 5 minutes earlier", () => {
  const [r] = N.evaluate(buses(480), trains(476, 500), 3); // ready 483, left 7 min before
  assert.equal(r.missed, null);
});

test("waits over 60 minutes count as no connection", () => {
  const [r] = N.evaluate(buses(480), trains(600), 3);
  assert.equal(r.caught, null);
  assert.equal(r.wait, null);
  assert.equal(r.band, "none");
});

test("bands follow the 10 / 20 minute thresholds", () => {
  assert.equal(N.band(10), "good");
  assert.equal(N.band(11), "ok");
  assert.equal(N.band(20), "ok");
  assert.equal(N.band(21), "bad");
  assert.equal(N.band(null), "none");
});

test("summarize counts bands, near misses and tight connections", () => {
  // ready at 422, 452, 485: each misses a train by 1 minute.
  const rows = N.evaluate(buses(417, 447, 480, 500), trains(421, 451, 484, 506), 5);
  const s = N.summarize(rows);
  assert.equal(s.trips, 4);
  assert.equal(s.nearMisses, 3);
  assert.equal(s.count.bad, 3); // waits of 29, 32 and 21 minutes
  assert.equal(s.count.good, 1);
  assert.equal(s.tight, 1); // the 500 bus is ready at 505 and the train leaves at 506
  assert.equal(s.maxWait, 32);
});

test("shifting the bus earlier turns near misses into connections", () => {
  const from = buses(417, 447, 477);
  const to = trains(421, 451, 481, 511);
  const before = N.summarize(N.evaluate(from, to, 5, 0));
  const after = N.summarize(N.evaluate(from, to, 5, -3));
  assert.equal(before.nearMisses, 3);
  assert.equal(after.nearMisses, 0);
  assert.equal(after.count.good, 3);
  assert.equal(after.avgWait, 2);
});

test("bestShift avoids sprint connections with less than 2 minutes to spare", () => {
  const from = buses(417, 447, 477);
  const to = trains(421, 451, 481, 511);
  const best = N.bestShift((s) => N.evaluate(from, to, 5, s));
  assert.equal(best.shift, -3); // -1 would give 0 min to spare
  assert.equal(best.summary.tight, 0);
});

test("bestShift keeps the current schedule when nothing beats it", () => {
  const from = buses(480);
  const to = trains(485);
  const best = N.bestShift((s) => N.evaluate(from, to, 3, s));
  assert.equal(best.shift, 0);
});

test("run: in train-to-bus mode the shift moves the bus departures", () => {
  const pair = { arrivals: [], departures: [500, 530], walk: 3 };
  const station = { trains: { nb: [{ num: "101", kind: "Local", arr: 495, dep: 495 }], sb: [] } };
  const base = N.run(pair, station, { mode: "train-to-bus", trainDir: "nb" });
  assert.equal(base[0].wait, 2); // ready 498, bus 500
  const later = N.run(pair, station, { mode: "train-to-bus", trainDir: "nb", shift: -3 });
  assert.equal(later[0].missed.by, 1); // bus now 497, ready 498
});

test("run: train-to-bus ignores trains before the bus route starts", () => {
  const pair = { arrivals: [], departures: [900, 930], walk: 3 };
  const station = { trains: { nb: [300, 600, 880, 920].map((t, i) => ({ num: String(i), kind: "Local", arr: t, dep: t })), sb: [] } };
  const rows = N.run(pair, station, { mode: "train-to-bus", trainDir: "nb" });
  assert.deepEqual(rows.map((r) => r.arrive), [880, 920]);
});

test("clock formats minutes after midnight, including after-midnight trips", () => {
  assert.equal(N.clock(417), "6:57am");
  assert.equal(N.clock(720), "12:00pm");
  assert.equal(N.clock(1445), "12:05am");
});
