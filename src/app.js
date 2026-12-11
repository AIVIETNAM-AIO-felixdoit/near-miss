/* Near Miss UI. All the transfer math lives in core.js (window.NearMiss). */
(function () {
  "use strict";
  const N = window.NearMiss;
  const $ = (id) => document.getElementById(id);
  const SVGNS = "http://www.w3.org/2000/svg";

  const WINDOWS = { day: [300, 1500], am: [360, 600], mid: [600, 900], pm: [900, 1170] };
  const DIR_LABEL = { nb: "northbound train (to SF)", sb: "southbound train (to San Jose)" };
  const DEFAULT = { station: "belmont", pair: "260:0", mode: "bus-to-train", dir: "sb", win: "day", walk: null, shift: 0 };

  let data, stationById, pairsByStation;
  let state = { ...DEFAULT };
  let highlight = null; // index of the hovered/selected trip
  let anim = null;

  // ---------- helpers ----------
  function el(tag, attrs, parent) {
    const e = document.createElementNS(SVGNS, tag);
    for (const k in attrs) e.setAttribute(k, attrs[k]);
    if (parent) parent.appendChild(e);
    return e;
  }
  function h(tag, attrs = {}, children = []) {
    const e = document.createElement(tag);
    for (const k in attrs) {
      if (k === "class") e.className = attrs[k];
      else if (k === "text") e.textContent = attrs[k];
      else if (k.startsWith("on")) e.addEventListener(k.slice(2), attrs[k]);
      else e.setAttribute(k, attrs[k]);
    }
    for (const c of [].concat(children)) if (c != null) e.append(c);
    return e;
  }
  const fmt = (n) => n.toLocaleString("en-US");
  const mins = (n) => (n == null ? "--" : `${Math.round(n)} min`);
  const pct = (x) => `${Math.round(x * 100)}%`;
  const keyOf = (p) => `${p.route}:${p.dir}`;
  const hasLeg = (p, mode) => (mode === "bus-to-train" ? p.arrivals.length : p.departures.length) >= 3;
  const shortHead = (s) => s.replace(/ Transit Center$/, " TC").replace(/ Caltrain$/, " Caltrain");

  function toast(msg) {
    const t = $("toast");
    t.textContent = msg;
    t.hidden = false;
    clearTimeout(toast._t);
    toast._t = setTimeout(() => (t.hidden = true), 2200);
  }

  function nowPacific() {
    const parts = new Intl.DateTimeFormat("en-US", { timeZone: "America/Los_Angeles", hour: "numeric", minute: "numeric", hourCycle: "h23" }).formatToParts(new Date());
    const get = (t) => +parts.find((p) => p.type === t).value;
    const m = get("hour") * 60 + get("minute");
    return m < 180 ? m + 1440 : m; // keep after-midnight trips on the same service day
  }

  function currentPair() {
    const list = routesHere();
    return list.find((p) => keyOf(p) === state.pair) || list[0] || null;
  }
  // Routes at the current station that have at least one trip for this mode and direction.
  function routesHere() {
    return (pairsByStation[state.station] || []).filter((p) => hasLeg(p, state.mode) && runFor(p, 0, { walk: p.walk }).length > 0);
  }
  function walkFor(p) {
    return state.walk != null ? state.walk : p.walk;
  }
  function runFor(p, shift = state.shift, opts = {}) {
    return N.run(p, stationById[p.station], { mode: opts.mode || state.mode, trainDir: opts.dir || state.dir, walk: opts.walk ?? walkFor(p), shift });
  }

  // ---------- URL state ----------
  function readHash() {
    const q = new URLSearchParams(location.hash.slice(1));
    const s = { ...DEFAULT };
    if (q.get("s") && stationById[q.get("s")]) s.station = q.get("s");
    if (q.get("r")) s.pair = q.get("r");
    if (q.get("m") === "tb") s.mode = "train-to-bus";
    if (q.get("m") === "bt") s.mode = "bus-to-train";
    if (["nb", "sb"].includes(q.get("d"))) s.dir = q.get("d");
    if (WINDOWS[q.get("w")]) s.win = q.get("w");
    if (q.get("k") && +q.get("k") > 0) s.walk = Math.min(15, +q.get("k"));
    if (q.get("x")) s.shift = Math.max(-15, Math.min(15, Math.round(+q.get("x")) || 0));
    return s;
  }
  function writeHash() {
    const p = currentPair();
    const q = new URLSearchParams({ s: state.station, r: p ? keyOf(p) : "", m: state.mode === "bus-to-train" ? "bt" : "tb", d: state.dir, w: state.win });
    if (state.walk != null) q.set("k", state.walk);
    if (Math.round(state.shift)) q.set("x", Math.round(state.shift));
    history.replaceState(null, "", "#" + q.toString());
  }

  // ---------- hero ----------
  function renderHero() {
    const all = (dir) => data.pairs.filter((p) => p.arrivals.length).flatMap((p) => N.run(p, stationById[p.station], { trainDir: dir }));
    const nb = N.summarize(all("nb"));
    const sb = N.summarize(all("sb"));
    const arrivals = data.pairs.reduce((a, p) => a + p.arrivals.length, 0);
    const stat = (num, what, red) => h("div", { class: "stat" }, [h("div", { class: "num" + (red ? " red" : ""), text: num }), h("div", { class: "what", text: what })]);
    $("hero").replaceChildren(
      stat(fmt(arrivals), `SamTrans arrivals at ${data.stations.length} Caltrain stations on a weekday`),
      stat(fmt(nb.nearMisses), "of them pull in up to 5 minutes after a train to SF has left", true),
      stat(fmt(sb.nearMisses), "do the same to a train heading to San Jose", true),
      stat(`${Math.round(nb.medianWait)} min`, "median wait on the platform for the next train to SF")
    );
  }

  // ---------- map ----------
  function stationShare(st) {
    const rows = (pairsByStation[st.id] || []).filter((p) => hasLeg(p, state.mode)).flatMap((p) => runFor(p, 0, { walk: p.walk }));
    return rows.length ? N.summarize(rows).goodShare : null;
  }
  function shareColor(x) {
    if (x == null) return "#c9c4b8";
    // red -> amber -> green
    const stops = [[0, [210, 69, 47]], [0.5, [224, 161, 38]], [1, [31, 138, 91]]];
    let a = stops[0], b = stops[2];
    for (let i = 0; i < stops.length - 1; i++) if (x >= stops[i][0] && x <= stops[i + 1][0]) { a = stops[i]; b = stops[i + 1]; }
    const t = (x - a[0]) / (b[0] - a[0] || 1);
    const c = a[1].map((v, i) => Math.round(v + (b[1][i] - v) * t));
    return `rgb(${c.join(",")})`;
  }

  let mapGeom = null;
  function buildMapGeometry() {
    const used = data.stations;
    const lat0 = used.reduce((a, s) => a + s.lat, 0) / used.length;
    const k = Math.cos((lat0 * Math.PI) / 180);
    const P = (lat, lon) => [lon * k, -lat];
    const a = P(used[0].lat, used[0].lon);
    const b = P(used[used.length - 1].lat, used[used.length - 1].lon);
    // Rotate so the first and last served stations sit on a vertical line.
    const ang = Math.atan2(b[0] - a[0], b[1] - a[1]);
    const cos = Math.cos(ang), sin = Math.sin(ang);
    const R = (p) => [(p[0] - a[0]) * cos - (p[1] - a[1]) * sin, (p[0] - a[0]) * sin + (p[1] - a[1]) * cos];
    const latMax = used[0].lat + 0.012, latMin = used[used.length - 1].lat - 0.012;
    const line = data.line.filter(([la]) => la <= latMax && la >= latMin).sort((p, q) => q[0] - p[0]).map(([la, lo]) => R(P(la, lo)));
    const ghosts = data.allStations.filter((s) => s.lat <= latMax && s.lat >= latMin && !stationById[s.id]).map((s) => ({ ...s, p: R(P(s.lat, s.lon)) }));
    const pts = used.map((s) => ({ s, p: R(P(s.lat, s.lon)) }));
    const all = [...line, ...pts.map((x) => x.p)];
    const xs = all.map((p) => p[0]), ys = all.map((p) => p[1]);
    mapGeom = { line, ghosts, pts, minX: Math.min(...xs), maxX: Math.max(...xs), minY: Math.min(...ys), maxY: Math.max(...ys) };
  }

  function renderMap() {
    const svg = $("map");
    const W = 250, H = 560, pad = 22;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.replaceChildren();
    const g = mapGeom;
    const sy = (H - pad * 2) / (g.maxY - g.minY);
    const cx = 46;
    const X = (p) => cx + (p[0] - (g.minX + g.maxX) / 2) * sy;
    const Y = (p) => pad + (p[1] - g.minY) * sy;
    el("path", { class: "line", d: "M" + g.line.map((p) => `${X(p).toFixed(1)},${Y(p).toFixed(1)}`).join("L") }, svg);

    // Labels sit in a column to the right; push them apart so none overlap,
    // then draw a short leader line back to the dot.
    const items = [
      ...g.ghosts.map((gs) => ({ ghost: true, s: gs, p: gs.p, h: 15 })),
      ...g.pts.map(({ s, p }) => ({ ghost: false, s, p, h: 32 })),
    ].sort((a, b) => Y(a.p) - Y(b.p));
    let cursor = -Infinity;
    for (const it of items) {
      it.ly = Math.max(Y(it.p) - (it.ghost ? 4 : 10), cursor);
      cursor = it.ly + it.h;
    }
    const overflow = cursor - (H - 4);
    if (overflow > 0) {
      // squeeze from the bottom up
      let limit = H - 4;
      for (let i = items.length - 1; i >= 0; i--) {
        const it = items[i];
        it.ly = Math.min(it.ly, limit - it.h);
        limit = it.ly;
      }
    }
    const labelX = 108;

    for (const it of items.filter((i) => i.ghost)) {
      const gg = el("g", { class: "ghost" }, svg);
      el("circle", { cx: X(it.p), cy: Y(it.p), r: 3.5 }, gg);
      el("path", { d: `M${X(it.p) + 5},${Y(it.p)}L${labelX - 4},${it.ly + 4}`, stroke: "#c9c4b8", fill: "none" }, gg);
      const t = el("text", { x: labelX, y: it.ly + 8 }, gg);
      t.textContent = `${it.s.name}: no weekday trains`;
    }
    for (const it of items.filter((i) => !i.ghost)) {
      const { s, p } = it;
      const share = stationShare(s);
      const on = s.id === state.station;
      const gg = el("g", { class: "st" + (on ? " on" : ""), tabindex: 0, role: "button", "aria-label": `${s.name}, ${share == null ? "no data" : pct(share) + " good connections"}` }, svg);
      el("path", { d: `M${X(p) + 12},${Y(p)}L${labelX - 4},${it.ly + 10}`, stroke: "#c9c4b8", fill: "none" }, gg);
      el("circle", { class: "ring", cx: X(p), cy: Y(p), r: on ? 11 : 8 }, gg);
      el("circle", { class: "fill", cx: X(p), cy: Y(p), r: on ? 6.5 : 4.5, fill: shareColor(share) }, gg);
      el("rect", { x: labelX - 2, y: it.ly - 2, width: W - labelX, height: 30, fill: "transparent" }, gg);
      const t = el("text", { x: labelX, y: it.ly + 11 }, gg);
      t.textContent = s.name;
      const t2 = el("text", { class: "pct", x: labelX, y: it.ly + 24 }, gg);
      t2.textContent = share == null ? "no routes" : `${pct(share)} ≤ 10 min`;
      const pick = () => selectStation(s.id);
      gg.addEventListener("click", pick);
      gg.addEventListener("keydown", (e) => (e.key === "Enter" || e.key === " ") && (e.preventDefault(), pick()));
    }
  }

  function renderStationSelect() {
    const sel = $("stationSelect");
    sel.replaceChildren(...data.stations.map((s) => h("option", { value: s.id, text: s.name })));
    sel.value = state.station;
  }

  // ---------- route chips ----------
  function renderRoutes() {
    const list = routesHere();
    const cur = currentPair();
    $("routes").replaceChildren(
      ...list.map((p) => {
        const s = N.summarize(runFor(p, 0, { walk: p.walk }));
        const seg = (cls, n) => (s.trips ? h("i", { style: `width:${(n / s.trips) * 100}%;background:var(--${cls})` }) : null);
        return h("button", {
          class: "chip", role: "listitem", "aria-pressed": String(p === cur),
          onclick: () => { state.pair = keyOf(p); state.shift = 0; state.walk = null; highlight = null; renderAll(); },
        }, [
          h("span", { class: "rt", text: p.route }),
          h("span", {}, [h("span", { class: "to", text: "to " + shortHead(p.headsign) }), h("span", { class: "meta", text: `${s.trips} trips · ${s.nearMisses} near misses` })]),
          h("span", { class: "bar" }, [seg("good", s.count.good), seg("ok", s.count.ok), seg("bad", s.count.bad), seg("none", s.count.none)]),
        ]);
      })
    );
    // On narrow screens the chips scroll sideways: bring the selected one into view.
    const box = $("routes"), on = box.querySelector('[aria-pressed="true"]');
    if (on && box.scrollWidth > box.clientWidth) box.scrollLeft = on.offsetLeft - box.offsetLeft - 8;
    if (!list.length) $("routes").replaceChildren(h("p", { class: "sub", text: "No SamTrans route has enough trips here for this direction." }));
  }

  // ---------- timeline ----------
  function renderTimeline(rows, p) {
    const svg = $("timeline");
    const W = svg.clientWidth || 900;
    const H = 250;
    svg.setAttribute("viewBox", `0 0 ${W} ${H}`);
    svg.replaceChildren();
    const [t0, t1] = WINDOWS[state.win];
    const L = 96, Rr = 16;
    const x = (t) => L + ((t - t0) / (t1 - t0)) * (W - L - Rr);
    const topY = 58, botY = 172;
    const busTop = state.mode === "bus-to-train";
    const shiftTo = busTop ? 0 : state.shift;

    const defs = el("defs", {}, svg);
    const cp = el("clipPath", { id: "tlclip" }, defs);
    el("rect", { x: L - 8, y: 0, width: W - L - Rr + 16, height: H }, cp);

    // axis
    const ax = el("g", { class: "axis" }, svg);
    const step = state.win === "day" ? 60 : 30;
    for (let t = Math.ceil(t0 / step) * step; t <= t1; t += step) {
      el("line", { x1: x(t), x2: x(t), y1: 28, y2: H - 26 }, ax);
      const tx = el("text", { x: x(t), y: H - 8, "text-anchor": "middle" }, ax);
      tx.textContent = N.clock(t).replace(":00", "");
    }

    // lanes
    const lbl = (y, text) => { const t = el("text", { class: "lane-label", x: 0, y: y + 4 }, svg); t.textContent = text; };
    lbl(topY, busTop ? "BUS ARRIVES" : "TRAIN ARRIVES");
    lbl(botY, busTop ? "TRAIN LEAVES" : "BUS LEAVES");
    el("line", { class: "lane", x1: L - 8, x2: W - Rr, y1: topY, y2: topY }, svg);
    el("line", { class: "lane", x1: L - 8, x2: W - Rr, y1: botY, y2: botY }, svg);

    const g = el("g", { "clip-path": "url(#tlclip)" }, svg);
    const { to } = N.legs(p, stationById[p.station], state.mode, state.dir);
    const missedSet = new Set(rows.filter((r) => r.missed).map((r) => r.missed.dep));
    const showNums = state.win !== "day";

    // departures lane
    for (const d of to) {
      const t = d.t + shiftTo;
      if (t < t0 - 60 || t > t1 + 60) continue;
      if (d.kind === "train") {
        el("line", { class: "train-tick" + (missedSet.has(d) ? " missed" : ""), x1: x(t), x2: x(t), y1: botY - 10, y2: botY + 10 }, g);
        if (showNums) { const tn = el("text", { class: "train-num", x: x(t), y: botY + 24, "text-anchor": "middle" }, g); tn.textContent = d.num; }
      } else {
        el("circle", { class: "bus-dot", cx: x(t), cy: botY, r: 5 }, g);
      }
    }

    // connections
    rows.forEach((r, i) => {
      if (r.arrive < t0 - 60 || r.arrive > t1 + 10) return;
      const xa = x(r.arrive);
      if (r.missed) {
        const xm = x(r.missed.dep.t + shiftTo);
        el("path", { class: "miss", d: `M${xa},${topY}C${xa},${(topY + botY) / 2} ${xm},${(topY + botY) / 2} ${xm},${botY}` }, g);
      }
      if (r.caught) {
        const xc = x(r.caught.t + shiftTo);
        el("path", { class: "conn " + r.band, d: `M${xa},${topY}C${xa},${topY + 70} ${xc},${botY - 70} ${xc},${botY}` }, g);
      } else {
        el("path", { class: "none-x", d: `M${xa - 4},${topY + 14}l8,8m0,-8l-8,8` }, g);
      }
    });
    // near-miss tags drawn above the lines
    rows.forEach((r) => {
      if (!r.missed || r.arrive < t0 || r.arrive > t1) return;
      const xm = x(r.missed.dep.t + shiftTo);
      const tag = el("g", { class: "miss-tag" }, g);
      const label = `-${Math.round(r.missed.by)}`;
      el("rect", { x: xm - 13, y: botY - 34, width: 26, height: 15, rx: 4 }, tag);
      const t = el("text", { x: xm, y: botY - 23, "text-anchor": "middle" }, tag);
      t.textContent = label;
    });

    // arrivals lane
    rows.forEach((r, i) => {
      if (r.arrive < t0 - 10 || r.arrive > t1 + 10) return;
      const gg = el("g", { class: highlight === i ? "hl" : "" }, g);
      if (r.from.kind === "bus") el("circle", { class: "bus-dot", cx: x(r.arrive), cy: topY, r: highlight === i ? 7 : 5 }, gg);
      else el("line", { class: "train-tick", x1: x(r.arrive), x2: x(r.arrive), y1: topY - 10, y2: topY + 10 }, gg);
      if (showNums && r.from.kind === "train") { const tn = el("text", { class: "train-num", x: x(r.arrive), y: topY - 16, "text-anchor": "middle" }, gg); tn.textContent = r.from.num; }
      const hit = el("circle", { class: "hit", cx: x(r.arrive), cy: topY, r: 11 }, gg);
      hit.addEventListener("mouseenter", () => showTip(r, x(r.arrive), topY));
      hit.addEventListener("mouseleave", hideTip);
      hit.addEventListener("click", () => { highlight = i; renderTrips(rows); scrollRow(i); });
    });

    // now marker
    const now = nowPacific();
    if (now >= t0 && now <= t1) {
      const ng = el("g", { class: "now" }, svg);
      el("line", { x1: x(now), x2: x(now), y1: 22, y2: H - 26 }, ng);
      const nt = el("text", { x: x(now) + 4, y: 20 }, ng);
      nt.textContent = "now " + N.clock(now) + " PT";
    }
  }

  function describe(r) {
    const fromWord = r.from.kind === "bus" ? `Bus arrives <b>${N.clock(r.arrive)}</b>` : `Train ${r.from.num} arrives <b>${N.clock(r.arrive)}</b>`;
    const toName = (d) => (d.kind === "train" ? `train ${d.num} (${d.type})` : "the bus");
    const shiftTo = state.mode === "bus-to-train" ? 0 : state.shift;
    let s = `${fromWord}, you reach the ${r.from.kind === "bus" ? "platform" : "bus bay"} by <b>${N.clock(r.ready)}</b>.`;
    if (r.missed) s += `<br>You miss ${toName(r.missed.dep)} at ${N.clock(r.missed.dep.t + shiftTo)} by <b>${Math.round(r.missed.by)} min</b>.`;
    s += r.caught ? `<br>You catch ${toName(r.caught)} at ${N.clock(r.caught.t + shiftTo)}, after <b>${Math.round(r.wait)} min</b>.` : "<br>Nothing to catch within an hour.";
    return s;
  }
  function showTip(r, px, py) {
    const tip = $("tip");
    tip.innerHTML = describe(r);
    tip.hidden = false;
    const wrap = tip.parentElement.getBoundingClientRect();
    const svgW = $("timeline").getBoundingClientRect().width;
    const scale = svgW / ($("timeline").viewBox.baseVal.width || svgW);
    const scroll = tip.parentElement.scrollLeft || 0;
    let left = px * scale + 14;
    if (left + 270 - scroll > wrap.width) left = px * scale - 284;
    tip.style.left = left + "px";
    tip.style.top = py * scale + 10 + "px";
  }
  function hideTip() { $("tip").hidden = true; }

  // ---------- what-if stats ----------
  let lastShown = null;
  function renderStats(base, cur, p) {
    const sh = state.shift;
    const tile = (k, v, was, better) => h("div", { class: "wi-stat" }, [
      h("div", { class: "k", text: k }),
      h("div", { class: "v " + (better == null ? "" : better ? "up" : "down"), text: v }),
      h("div", { class: "was" }, Math.round(sh) ? ["was ", h("b", { text: was })] : ["today's schedule"]),
    ]);
    const cmp = (a, b, lowerIsBetter) => (Math.round(a) === Math.round(b) ? null : lowerIsBetter ? a < b : a > b);
    $("stats").replaceChildren(
      tile("Wait ≤ 10 min", `${cur.count.good}/${cur.trips}`, `${base.count.good}/${base.trips}`, cmp(cur.count.good, base.count.good, false)),
      tile("Average wait", mins(cur.avgWait), mins(base.avgWait), cur.avgWait == null || base.avgWait == null ? null : cmp(cur.avgWait, base.avgWait, true)),
      tile("Near misses", String(cur.nearMisses), String(base.nearMisses), cmp(cur.nearMisses, base.nearMisses, true))
    );
    const r = Math.round(sh);
    $("shiftText").innerHTML = r
      ? `Route <strong>${p.route}</strong> moved <strong>${Math.abs(r)} min ${r < 0 ? "earlier" : "later"}</strong> at ${p.stop}.`
      : `Drag to move every trip of route <strong>${p.route}</strong> at ${p.stop}.`;
    $("shift").value = r;
  }

  // ---------- trips table ----------
  function renderTrips(rows) {
    const busFirst = state.mode === "bus-to-train";
    const shiftTo = busFirst ? 0 : state.shift;
    const head = h("tr", {}, [busFirst ? "Bus arrives" : "Train arrives", "Ready", busFirst ? "Catches" : "Bus leaves", "Wait", "Note"].map((t) => h("th", { text: t })));
    const body = rows.map((r, i) => {
      const caught = r.caught ? (r.caught.kind === "train" ? `${N.clock(r.caught.t + shiftTo)} · #${r.caught.num} ${r.caught.type}` : N.clock(r.caught.t + shiftTo)) : "none";
      let note = [];
      if (r.missed) note.push(h("span", { class: "missnote", text: `Missed ${r.missed.dep.kind === "train" ? "#" + r.missed.dep.num : "the bus"} at ${N.clock(r.missed.dep.t + shiftTo)} by ${Math.round(r.missed.by)} min` }));
      if (r.wait != null && r.wait < N.SAFE_MIN) note.push(h("span", { class: "tight", text: `${Math.max(0, Math.round(r.wait))} min to spare` }));
      return h("tr", { class: highlight === i ? "hl" : "", "data-i": i }, [
        h("td", { class: "t", text: N.clock(r.arrive) + (r.from.kind === "train" ? ` · #${r.from.num}` : "") }),
        h("td", { class: "t", text: N.clock(r.ready) }),
        h("td", { class: "t", text: caught }),
        h("td", {}, h("span", { class: "pill " + r.band, text: r.wait == null ? "none" : `${Math.round(r.wait)} min` })),
        h("td", {}, note),
      ]);
    });
    $("tripTable").replaceChildren(h("thead", {}, head), h("tbody", {}, body));
  }
  function scrollRow(i) {
    const row = $("tripTable").querySelector(`tr[data-i="${i}"]`);
    if (row) row.scrollIntoView({ block: "nearest", behavior: "smooth" });
  }

  // ---------- leaderboard ----------
  let boardCache = null;
  function buildBoard() {
    const out = [];
    for (const p of data.pairs) {
      for (const mode of ["bus-to-train", "train-to-bus"]) {
        if (!hasLeg(p, mode)) continue;
        for (const dir of ["nb", "sb"]) {
          const rows = N.run(p, stationById[p.station], { mode, trainDir: dir, walk: p.walk });
          if (rows.length < 6) continue;
          const s = N.summarize(rows);
          if (s.count.none / s.trips > 0.3) continue;
          out.push({ p, mode, dir, s });
        }
      }
    }
    return out;
  }
  function renderBoard() {
    boardCache = boardCache || buildBoard();
    const item = (x, score, sub) => h("li", {
      onclick: () => { state = { ...state, station: x.p.station, pair: keyOf(x.p), mode: x.mode, dir: x.dir, shift: 0, walk: null }; highlight = null; renderAll(); document.querySelector(".station").scrollIntoView({ behavior: "smooth" }); },
    }, [
      h("span", { class: "rt", text: x.p.route }),
      h("span", { class: "where" }, [`${stationById[x.p.station].name}: ${x.mode === "bus-to-train" ? "bus to" : "from"} ${x.dir === "nb" ? "northbound" : "southbound"} train`, h("small", { text: `${x.mode === "bus-to-train" ? "bus toward" : "train to bus toward"} ${shortHead(x.p.headsign)} · ${x.s.trips} trips` })]),
      h("span", { class: "score" }, [score, h("small", { text: sub })]),
    ]);
    const byMiss = [...boardCache].sort((a, b) => b.s.nearMisses / b.s.trips - a.s.nearMisses / a.s.trips || b.s.nearMisses - a.s.nearMisses).slice(0, 6);
    const byWait = [...boardCache].sort((a, b) => b.s.avgWait - a.s.avgWait).slice(0, 6);
    $("boardMiss").replaceChildren(...byMiss.map((x) => item(x, `${x.s.nearMisses}/${x.s.trips}`, "near misses")));
    $("boardWait").replaceChildren(...byWait.map((x) => item(x, mins(x.s.avgWait), "average wait")));
    $("boardSub").textContent = `Ranked across ${boardCache.length} route, station and direction combinations with at least 6 trips on a weekday, using the default walking time. Click one to open it.`;
  }

  // ---------- summary text ----------
  function summaryText() {
    const p = currentPair();
    if (!p) return "";
    const st = stationById[p.station];
    const base = N.summarize(runFor(p, 0));
    const best = N.bestShift((s) => runFor(p, s));
    const w = walkFor(p);
    const legTxt = state.mode === "bus-to-train" ? `SamTrans route ${p.route} (toward ${p.headsign}) to a ${DIR_LABEL[state.dir]}` : `a ${DIR_LABEL[state.dir].replace("train", "train")} to SamTrans route ${p.route} (toward ${p.headsign})`;
    let txt = `At ${st.name} Caltrain, I looked at transfers from ${legTxt} on a weekday schedule. `;
    txt += `With ${w} minutes to walk between the stop (${p.stop}) and the platform, ${base.count.good} of ${base.trips} trips connect with a wait of 10 minutes or less, the average wait is ${mins(base.avgWait)}, and ${base.nearMisses} trips miss a connection by 5 minutes or less. `;
    if (best.shift) txt += `Moving the route ${Math.abs(best.shift)} min ${best.shift < 0 ? "earlier" : "later"} at this stop would give ${best.summary.count.good} of ${best.summary.trips} good connections and an average wait of ${mins(best.summary.avgWait)} (this ignores effects at other stops). `;
    txt += `Source: Near Miss, built on the published SamTrans and Caltrain GTFS timetables. ${location.href}`;
    return txt;
  }

  // ---------- render ----------
  function syncSegs() {
    for (const [id, v] of [["modeSeg", state.mode], ["dirSeg", state.dir], ["winSeg", state.win]])
      $(id).querySelectorAll("button").forEach((b) => b.setAttribute("aria-pressed", String(b.dataset.v === v)));
  }

  function renderPair() {
    const p = currentPair();
    if (!p) {
      $("routeTitle").textContent = "No route";
      $("routeSub").textContent = "";
      $("timeline").replaceChildren();
      $("stats").replaceChildren();
      $("tripTable").replaceChildren();
      return;
    }
    state.pair = keyOf(p);
    $("walkVal").textContent = walkFor(p);
    const busFirst = state.mode === "bus-to-train";
    $("routeTitle").textContent = busFirst
      ? `Route ${p.route} toward ${shortHead(p.headsign)} → ${state.dir === "nb" ? "northbound" : "southbound"} Caltrain`
      : `${state.dir === "nb" ? "Northbound" : "Southbound"} Caltrain → route ${p.route} toward ${shortHead(p.headsign)}`;
    $("routeSub").textContent = `${p.routeName}. Stop: ${p.stop}, ${p.dist} m from the station. Default walk ${p.walk} min.`;
    const rows = runFor(p);
    const base = N.summarize(runFor(p, 0));
    renderTimeline(rows, p);
    renderStats(base, N.summarize(rows), p);
    renderTrips(rows);
  }

  function renderAll() {
    syncSegs();
    $("stationName").textContent = stationById[state.station].name;
    $("stationSelect").value = state.station;
    renderMap();
    renderRoutes();
    renderPair();
    writeHash();
  }

  function selectStation(id) {
    if (anim) cancelAnimationFrame(anim);
    const prev = currentPair();
    state.station = id;
    state.shift = 0;
    state.walk = null;
    highlight = null;
    // keep the same route if it also stops here
    const same = prev && (pairsByStation[id] || []).find((p) => keyOf(p) === keyOf(prev) && hasLeg(p, state.mode));
    state.pair = same ? keyOf(same) : "";
    renderAll();
  }

  // Animate the slider to a target so the timeline visibly slides.
  function animateShift(target) {
    if (anim) cancelAnimationFrame(anim);
    const from = state.shift, dur = 1400, start = performance.now();
    const ease = (t) => (t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2);
    const tick = (now) => {
      const t = Math.min(1, (now - start) / dur);
      state.shift = from + (target - from) * ease(t);
      renderPair();
      if (t < 1) anim = requestAnimationFrame(tick);
      else { state.shift = target; anim = null; renderAll(); }
    };
    anim = requestAnimationFrame(tick);
  }

  function bind() {
    const seg = (id, key, after) => $(id).addEventListener("click", (e) => {
      const b = e.target.closest("button");
      if (!b) return;
      state[key] = b.dataset.v;
      if (after) after();
      highlight = null;
      renderAll();
    });
    seg("modeSeg", "mode", () => { state.shift = 0; boardCache = boardCache; });
    seg("dirSeg", "dir", () => (state.shift = 0));
    seg("winSeg", "win");
    $("stationSelect").addEventListener("change", (e) => selectStation(e.target.value));
    $("shift").addEventListener("input", (e) => { if (anim) cancelAnimationFrame(anim); state.shift = +e.target.value; renderPair(); writeHash(); });
    $("bestBtn").addEventListener("click", () => {
      const p = currentPair();
      if (!p) return;
      const best = N.bestShift((s) => runFor(p, s));
      if (!best.shift) toast("Today's schedule is already the best within 15 minutes.");
      animateShift(best.shift);
    });
    $("resetBtn").addEventListener("click", () => { state.walk = null; animateShift(0); });
    $("walkMinus").addEventListener("click", () => { const p = currentPair(); if (!p) return; state.walk = Math.max(1, walkFor(p) - 1); renderAll(); });
    $("walkPlus").addEventListener("click", () => { const p = currentPair(); if (!p) return; state.walk = Math.min(15, walkFor(p) + 1); renderAll(); });
    const copy = async (text, msg) => {
      try { await navigator.clipboard.writeText(text); toast(msg); }
      catch { prompt("Copy this:", text); }
    };
    $("copyBtn").addEventListener("click", () => copy(summaryText(), "Summary copied. Paste it into an email to SamTrans or your council member."));
    $("linkBtn").addEventListener("click", () => copy(location.href, "Link copied. It opens this exact view."));
    window.addEventListener("resize", () => { clearTimeout(bind._r); bind._r = setTimeout(renderPair, 120); });
    window.addEventListener("hashchange", () => { const s = readHash(); if (JSON.stringify(s) !== JSON.stringify(state)) { state = s; renderAll(); } });
  }

  async function init() {
    data = window.NEAR_MISS_DATA || (await (await fetch("data/transfers.json")).json());
    stationById = Object.fromEntries(data.stations.map((s) => [s.id, s]));
    pairsByStation = {};
    for (const p of data.pairs) (pairsByStation[p.station] = pairsByStation[p.station] || []).push(p);
    const f = data.feeds;
    const d = (s) => (s && s.length === 8 ? `${s.slice(0, 4)}-${s.slice(4, 6)}-${s.slice(6)}` : s);
    $("feed").innerHTML = `Weekday schedule (${data.serviceDate})<br>SamTrans feed ${d(f.samtrans.version)} · Caltrain feed ${d(f.caltrain.start)}`;
    $("nearM").textContent = data.nearMeters;
    state = readHash();
    buildMapGeometry();
    renderStationSelect();
    renderHero();
    bind();
    renderAll();
    renderBoard();
  }

  init().catch((err) => {
    console.error(err);
    $("feed").textContent = "Could not load the timetable data. Try reloading.";
  });
})();
