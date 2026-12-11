// Transfer math for Near Miss. No DOM here, so it runs in the browser and in node tests.
(function (root, factory) {
  if (typeof module === "object" && module.exports) module.exports = factory();
  else root.NearMiss = factory();
})(typeof self !== "undefined" ? self : this, function () {
  "use strict";

  // Wait bands, in minutes of standing around after you reach the platform or bay.
  const GOOD_MAX = 10;
  const OK_MAX = 20;
  // A connection you miss by this many minutes or less counts as a near miss.
  const NEAR_MISS_MAX = 5;
  // Waiting longer than this is not a connection, it is a missed trip.
  const MAX_WAIT = 60;
  // Less than this many minutes to spare is a connection one red light can break.
  const SAFE_MIN = 2;
  const FRAGILE_PENALTY = 6;

  function band(wait) {
    if (wait == null) return "none";
    if (wait <= GOOD_MAX) return "good";
    if (wait <= OK_MAX) return "ok";
    return "bad";
  }

  // Index of the first value >= t in a sorted array (binary search).
  function lowerBound(arr, t, key) {
    let lo = 0, hi = arr.length;
    while (lo < hi) {
      const mid = (lo + hi) >> 1;
      if (key(arr[mid]) < t) lo = mid + 1;
      else hi = mid;
    }
    return lo;
  }

  /**
   * Evaluate every transfer of one kind at one station.
   *
   * from:  arriving vehicles, [{t, ...meta}] sorted by t (minutes after midnight)
   * to:    departing vehicles, [{t, ...meta}] sorted by t
   * walk:  minutes to get from one to the other
   * shiftFrom / shiftTo: what-if offsets added to every from / to time
   *
   * Returns one row per arrival: the departure you catch, how long you wait,
   * and the departure you just missed (if it left within NEAR_MISS_MAX minutes
   * before you were ready).
   */
  function evaluate(from, to, walk, shiftFrom = 0, shiftTo = 0) {
    const key = (d) => d.t + shiftTo;
    return from.map((a) => {
      const arrive = a.t + shiftFrom;
      const ready = arrive + walk;
      const i = lowerBound(to, ready, key);
      let caught = i < to.length ? to[i] : null;
      let wait = caught ? key(caught) - ready : null;
      if (wait != null && wait > MAX_WAIT) {
        caught = null;
        wait = null;
      }
      let missed = null;
      if (i > 0) {
        const prev = to[i - 1];
        const by = ready - key(prev);
        // You would have made it if you had been ready `by` minutes earlier.
        if (by > 0 && by <= NEAR_MISS_MAX) missed = { dep: prev, by };
      }
      return { from: a, arrive, ready, caught, wait, band: band(wait), missed };
    });
  }

  function median(xs) {
    if (!xs.length) return null;
    const s = [...xs].sort((a, b) => a - b);
    const m = s.length >> 1;
    return s.length % 2 ? s[m] : (s[m - 1] + s[m]) / 2;
  }

  function summarize(rows) {
    const waits = rows.filter((r) => r.wait != null).map((r) => r.wait);
    const count = { good: 0, ok: 0, bad: 0, none: 0 };
    rows.forEach((r) => count[r.band]++);
    const total = waits.reduce((a, b) => a + b, 0);
    return {
      trips: rows.length,
      count,
      goodShare: rows.length ? count.good / rows.length : 0,
      avgWait: waits.length ? total / waits.length : null,
      medianWait: median(waits),
      maxWait: waits.length ? Math.max(...waits) : null,
      totalWait: total,
      nearMisses: rows.filter((r) => r.missed).length,
      tight: rows.filter((r) => r.wait != null && r.wait < SAFE_MIN).length,
    };
  }

  // Lower is better. Each trip costs its wait; a trip with no connection costs
  // MAX_WAIT; a connection with under SAFE_MIN minutes to spare gets a penalty,
  // so the optimiser does not "fix" a schedule by making every transfer a sprint.
  function rowCost(r) {
    if (r.wait == null) return MAX_WAIT;
    return r.wait < SAFE_MIN ? r.wait + FRAGILE_PENALTY : r.wait;
  }
  function cost(rows) {
    if (!rows.length) return 0;
    return rows.reduce((a, r) => a + rowCost(r), 0) / rows.length;
  }

  /**
   * Try every offset in [-range, range] and return the one with the lowest
   * average wait. Ties go to the smallest move, so "no change" wins if nothing helps.
   */
  function bestShift(evalAt, range = 15) {
    const base = evalAt(0);
    let best = { shift: 0, summary: summarize(base), cost: cost(base) };
    for (let s = -range; s <= range; s++) {
      if (s === 0) continue;
      const rows = evalAt(s);
      const c = cost(rows);
      if (c < best.cost - 1e-9 || (Math.abs(c - best.cost) < 1e-9 && Math.abs(s) < Math.abs(best.shift))) {
        best = { shift: s, summary: summarize(rows), cost: c };
      }
    }
    return best;
  }

  /** Build the from/to lists for a route at a station. */
  function legs(pair, station, mode, trainDir) {
    const dirs = trainDir === "either" ? ["nb", "sb"] : [trainDir];
    if (mode === "bus-to-train") {
      const from = pair.arrivals.map((t) => ({ t, kind: "bus" }));
      const to = dirs
        .flatMap((d) => station.trains[d].filter((x) => x.dep != null).map((x) => ({ t: x.dep, kind: "train", dir: d, num: x.num, type: x.kind })))
        .sort((a, b) => a.t - b.t);
      return { from, to };
    }
    const from = dirs
      .flatMap((d) => station.trains[d].filter((x) => x.arr != null).map((x) => ({ t: x.arr, kind: "train", dir: d, num: x.num, type: x.kind })))
      .sort((a, b) => a.t - b.t);
    const to = pair.departures.map((t) => ({ t, kind: "bus" }));
    return { from, to };
  }

  /**
   * Evaluate a route at a station. `shift` always moves the BUS, so the slider
   * means the same thing in both modes.
   */
  function run(pair, station, opts) {
    const { mode = "bus-to-train", trainDir = "either", walk = pair.walk, shift = 0 } = opts || {};
    const { from: all, to } = legs(pair, station, mode, trainDir);
    // Only count arrivals while the connecting service is actually running,
    // so a 6am train is not blamed on a bus route that starts at 2pm.
    let from = all;
    if (to.length) {
      const busShift = mode === "bus-to-train" ? 0 : shift;
      const first = to[0].t + busShift - MAX_WAIT - walk;
      const last = to[to.length - 1].t + busShift - walk;
      from = mode === "bus-to-train" ? all : all.filter((a) => a.t >= first && a.t <= last);
    }
    return mode === "bus-to-train" ? evaluate(from, to, walk, shift, 0) : evaluate(from, to, walk, 0, shift);
  }

  function clock(min) {
    if (min == null) return "--";
    const m = ((Math.round(min) % 1440) + 1440) % 1440;
    let h = Math.floor(m / 60);
    const mm = String(m % 60).padStart(2, "0");
    const ap = h >= 12 ? "pm" : "am";
    h = h % 12 || 12;
    return `${h}:${mm}${ap}`;
  }

  return { GOOD_MAX, OK_MAX, NEAR_MISS_MAX, MAX_WAIT, SAFE_MIN, cost, band, evaluate, summarize, bestShift, legs, run, clock, median };
});
