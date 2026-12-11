"""Writes the HyperFrames project in video/hf from the voiceover clip lengths.

python video/make_hf.py
Reads video/vo/NN.wav and video/build/demo-marks.json, copies media into
video/hf/assets, and writes index.html plus one composition per scene.
"""
import json
import shutil
import subprocess
from pathlib import Path

V = Path(__file__).resolve().parent
HF = V / "hf"
A = HF / "assets"
C = HF / "compositions"
A.mkdir(parents=True, exist_ok=True)
C.mkdir(exist_ok=True)


def dur(p):
    return float(subprocess.check_output(["ffprobe", "-v", "error", "-show_entries", "format=duration", "-of", "csv=p=0", str(p)]).decode())


lines = [l.strip() for l in (V / "lines.txt").read_text(encoding="utf-8").splitlines() if l.strip()]
vo = []
for i in range(len(lines)):
    src = V / "vo" / f"{i + 1:02d}.wav"
    dst = A / f"vo{i + 1:02d}.wav"
    if not src.exists():
        # draft: silence as long as the line would take at about 2.6 words per second
        est = round(len(lines[i].split()) / 2.6 + 0.4, 2)
        subprocess.run(["ffmpeg", "-v", "error", "-y", "-f", "lavfi", "-i", "anullsrc=r=24000:cl=mono", "-t", str(est), str(dst)], check=True)
        print("draft line", i + 1, est)
        vo.append(est)
        continue
    shutil.copyfile(src, dst)
    vo.append(round(dur(src), 3))
shutil.copyfile(V / "build" / "demo.mp4", A / "demo.mp4")
marks = json.loads((V / "build" / "demo-marks.json").read_text())

SCENES = [  # id, line numbers (1-based), lead-in, tail
    ("intro", [1, 2, 3], 1.0, 4.4),
    ("problem", [4, 5, 6], 0.7, 1.0),
    ("numbers", [7, 8], 0.6, 1.0),
    ("demo", list(range(9, 19)), 0.6, 0.8),
    ("how", [19, 20, 21, 22], 0.7, 1.8),
    ("outro", [23], 0.6, 4.2),
]
GAP = 0.5
OVERLAP = 0.6

m = marks
# per line: media window [a, b] and camera target (scale, x%, y%) in the app frame, and an optional caption
SEG = [
    (m["pickStation"] - 0.4, m["pickRoute"] + 3.0, (1.0, 50, 50), "Pick a station, then a route"),
    (m["pickRoute"] + 3.0, m["ampeak"] + 0.5, (1.45, 62, 52), "Blue dot = bus · line = the train you catch"),
    (m["ampeak"] + 0.5, m["hover"] + 0.5, (1.5, 66, 50), "All 20 trips miss by 1 minute"),
    (m["hover"] + 0.3, m["hover"] + 6.8, (1.55, 58, 48), "Hover any trip"),
    (m["dragged"] - 4.2, m["dragged"] + 2.0, (1.35, 60, 52), "The what-if slider"),
    (m["best"] - 0.2, m["tight"] - 0.3, (1.5, 74, 46), "3 min earlier: 20 of 20 connect"),
    (m["tight"], m["tight"] + 6.5, (1.55, 66, 58), "Always 2 minutes to spare"),
    (m["trainbus"], m["trainbus"] + 9.0, (1.3, 62, 42), "Train to bus · your walking time"),
    (m["board"], m["board"] + 10.0, (1.25, 50, 60), "The Peninsula leaderboard"),
    (m["copy"], m["end"], (1.4, 46, 40), "Copy a summary for SamTrans"),
]

RATE_MAX = 1.5
timing = {}  # scene id -> dict(start, dur, cues=[(local_start, dur)])
vo_abs = []
t = 0.0
for sid, nums, lead, tail in SCENES:
    start = max(0.0, t - OVERLAP) if timing else 0.0
    local = lead + (OVERLAP if timing else 0)
    cues = []
    for n in nums:
        cues.append((round(local, 3), vo[n - 1]))
        vo_abs.append((n, round(start + local, 3), vo[n - 1]))
        step = vo[n - 1] + GAP
        if sid == "demo":
            a, b = SEG[n - 9][0], SEG[n - 9][1]
            step = max(step, (b - a) / RATE_MAX)
        local += step
    d = local - GAP + tail
    timing[sid] = {"start": round(start, 3), "dur": round(d, 3), "cues": cues}
    t = start + d
TOTAL = round(t, 3)

FONT = """@font-face{font-family:'Archivo';src:url('assets/fonts/archivo.woff2') format('woff2');font-weight:400 900;font-stretch:62% 125%;}"""
BASE_CSS = FONT + """
#root{position:absolute;inset:0;background:#f3efe6;color:#16181d;font-family:'Archivo',sans-serif;overflow:hidden}
.mono{font-family:'JetBrains Mono',monospace}
"""


def scene(sid, css, body, js):
    T = timing[sid]
    cues = json.dumps(T["cues"])
    html = f"""<template>
  <style>{BASE_CSS}{css}</style>
  <div id="root" data-composition-id="{sid}" data-width="1920" data-height="1080">
{body}
  </div>
  <script>
    const CUES = {cues};
    const D = {T['dur']};
    const tl = gsap.timeline({{ paused: true }});
    const S = (i) => CUES[i][0];
    const E = (i) => CUES[i][0] + CUES[i][1];
    // the whole scene fades in over the previous one
    if ("{sid}" !== "intro") tl.fromTo("#{sid}-wrap", {{ opacity: 0 }}, {{ opacity: 1, duration: 0.6, ease: "power2.out" }}, 0);
{js}
    window.__timelines["{sid}"] = tl;
  </script>
</template>
"""
    (C / f"{sid}.html").write_text(html, encoding="utf-8")


# ---------------------------------------------------------------- intro
scene("intro", """
#intro-wrap{position:absolute;inset:0}
#intro-cam{position:absolute;inset:0;transform-origin:50% 50%}
.lane-l{position:absolute;left:150px;font:600 22px 'JetBrains Mono';letter-spacing:.14em;color:#8a8c92}
#intro-svg{position:absolute;left:0;top:0;width:1920px;height:1080px}
#intro-title{position:absolute;left:0;right:0;top:330px;text-align:center}
#intro-board{display:inline-flex;align-items:center;gap:30px;padding:34px 56px 30px;background:#0c0d10;border-radius:22px;color:#f2b134;font:700 120px/1 'JetBrains Mono';letter-spacing:.16em;box-shadow:0 30px 80px rgba(0,0,0,.25)}
#intro-dot{width:38px;height:38px;border-radius:50%;background:#d2452f}
#intro-sub{margin-top:34px;font-size:40px;font-weight:600;font-stretch:90%;color:#16181d}
#intro-veil{position:absolute;inset:0;background:#f3efe6;opacity:0}
#intro-title{opacity:1}
#intro-cap{position:absolute;left:150px;top:120px;font-weight:800;font-stretch:80%;font-size:64px}
#intro-cap small{display:block;font:500 30px 'JetBrains Mono';color:#4a4d55;margin-top:10px;letter-spacing:.04em}
""", """
    <div id="intro-wrap">
      <div id="intro-cam">
        <svg id="intro-svg" viewBox="0 0 1920 1080"></svg>
      </div>
      <div id="intro-cap">Belmont Caltrain<small>Route 260 bus  ·  southbound train</small></div>
      <div id="intro-veil"></div>
      <div id="intro-title">
        <div id="intro-board"><span id="intro-dot"></span><span>NEAR MISS</span></div>
        <div id="intro-sub">Every SamTrans to Caltrain transfer, minute by minute.</div>
      </div>
    </div>
""", """
    // Draw a timeline: 6:30am to 11:30am. Bus at :27/:57, train at :01/:31.
    const svg = document.getElementById("intro-svg");
    const NS = "http://www.w3.org/2000/svg";
    const mk = (tag, a) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); svg.appendChild(e); return e; };
    const T0 = 390, T1 = 690, X0 = 340, X1 = 1800;
    const x = (m) => X0 + (m - T0) / (T1 - T0) * (X1 - X0);
    const TOP = 430, BOT = 720;
    for (let m = 420; m <= 690; m += 30) {
      mk("line", { x1: x(m), x2: x(m), y1: 360, y2: 800, stroke: "#d9d2c3", "stroke-width": 2 });
      const tx = mk("text", { x: x(m), y: 850, "text-anchor": "middle", "font-family": "JetBrains Mono", "font-size": 28, fill: "#5e6066" });
      const h = Math.floor(m / 60), mm = m % 60; tx.textContent = (h > 12 ? h - 12 : h) + (mm ? ":30" : "") + "am";
    }
    mk("line", { x1: X0 - 20, x2: X1 + 40, y1: TOP, y2: TOP, stroke: "#16181d", "stroke-width": 2 });
    mk("line", { x1: X0 - 20, x2: X1 + 40, y1: BOT, y2: BOT, stroke: "#16181d", "stroke-width": 2 });
    const lab = (y, s) => { const e = mk("text", { x: X0 - 44, y: y + 8, "text-anchor": "end", "font-family": "JetBrains Mono", "font-size": 28, "letter-spacing": 3, fill: "#5e6066" }); e.textContent = s; };
    lab(TOP, "BUS ARRIVES"); lab(BOT, "TRAIN LEAVES");
    const buses = [417, 447, 477, 507, 537, 567, 597, 627, 657, 687];
    const trains = [421, 451, 481, 511, 541, 571, 601, 631, 661, 691];
    trains.forEach((m, i) => mk("line", { id: "intro-tr" + i, x1: x(m), x2: x(m), y1: BOT - 22, y2: BOT + 22, stroke: "#16181d", "stroke-width": 5 }));
    const parts = buses.map((m, i) => {
      const miss = mk("path", { d: `M${x(m)},${TOP} C${x(m)},${TOP + 140} ${x(m + 4)},${BOT - 140} ${x(m + 4)},${BOT}`, fill: "none", stroke: "#d2452f", "stroke-width": 4, "stroke-dasharray": "8 8", opacity: 0 });
      const caught = mk("path", { d: `M${x(m)},${TOP} C${x(m)},${TOP + 150} ${x(m + 34)},${BOT - 150} ${x(m + 34)},${BOT}`, fill: "none", stroke: "#d2452f", "stroke-width": 5, opacity: 0 });
      const g = mk("g", { opacity: 0 });
      const r = document.createElementNS(NS, "rect"); Object.entries({ x: x(m + 4) - 38, y: BOT - 84, width: 76, height: 44, rx: 8, fill: "#d2452f" }).forEach(([k, v]) => r.setAttribute(k, v)); g.appendChild(r);
      const tt = document.createElementNS(NS, "text"); Object.entries({ x: x(m + 4), y: BOT - 52, "text-anchor": "middle", "font-family": "JetBrains Mono", "font-weight": 700, "font-size": 30, fill: "#fff" }).forEach(([k, v]) => tt.setAttribute(k, v)); tt.textContent = "-1"; g.appendChild(tt);
      const dot = mk("circle", { cx: x(m), cy: TOP, r: 15, fill: "#2b59d6", stroke: "#f3efe6", "stroke-width": 4, opacity: 0 });
      return { miss, caught, g, dot, len: caught.getTotalLength(), mlen: miss.getTotalLength() };
    });
    const play = mk("line", { x1: x(400), x2: x(400), y1: 340, y2: 810, stroke: "#f2b134", "stroke-width": 5 });

    // camera starts tight on the first bus and train
    tl.fromTo("#intro-cam", { scale: 1.75, x: 820, y: -40 }, { scale: 1.68, x: 790, y: -40, duration: S(1) - 0.2, ease: "sine.inOut" }, 0);
    tl.fromTo("#intro-cap", { y: 0 }, { y: -6, duration: 3, ease: "sine.inOut" }, 0);
    tl.to("#intro-cap", { opacity: 0, y: -20, duration: 0.5, ease: "power2.in" }, S(2) - 0.4);
    // line 1: bus arrives at 6:57
    const p0 = parts[0];
    tl.fromTo(p0.dot, { opacity: 0, attr: { cx: x(395) } }, { opacity: 1, attr: { cx: x(417) }, duration: 1.4, ease: "power3.out" }, S(0) + 0.3);
    tl.fromTo(play, { attr: { x1: x(400), x2: x(400) } }, { attr: { x1: x(417), x2: x(417) }, duration: 1.4, ease: "sine.inOut" }, S(0) + 0.3);
    // line 2: train leaves at 7:01, you are ready at 7:02
    tl.to(play, { attr: { x1: x(422), x2: x(422) }, duration: 1.2, ease: "sine.inOut" }, S(1));
    tl.fromTo("#intro-tr0", { attr: { stroke: "#16181d" } }, { attr: { stroke: "#d2452f" }, duration: 0.4, ease: "power2.out" }, S(1) + 0.6);
    tl.fromTo(p0.miss, { opacity: 0, strokeDashoffset: 0 }, { opacity: 1, duration: 0.5, ease: "power2.out" }, S(1) + 0.9);
    tl.fromTo(p0.g, { opacity: 0, scale: 0.6, transformOrigin: "50% 50%" }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(2)" }, S(1) + 1.3);
    tl.fromTo(p0.caught, { opacity: 1, strokeDasharray: p0.len, strokeDashoffset: p0.len }, { strokeDashoffset: 0, duration: 1.6, ease: "none" }, S(1) + 2.0);
    // line 3: pull out, every half hour
    tl.to("#intro-cam", { scale: 1, x: 0, y: 40, duration: 2.0, ease: "power2.inOut" }, S(2) - 0.3);
    tl.to(play, { attr: { x1: x(690), x2: x(690) }, duration: E(2) - S(2) + 1.2, ease: "sine.inOut" }, S(2) - 0.3);
    parts.slice(1).forEach((p, i) => {
      const at = S(2) + 0.2 + i * ((E(2) - S(2) + 0.6) / 9);
      tl.fromTo(p.dot, { opacity: 0, scale: 0.4, transformOrigin: "50% 50%" }, { opacity: 1, scale: 1, duration: 0.5, ease: "power3.out" }, at);
      tl.fromTo(p.miss, { opacity: 0 }, { opacity: 1, duration: 0.5, ease: "power2.out" }, at + 0.15);
      tl.fromTo(p.g, { opacity: 0, scale: 0.6, transformOrigin: "50% 50%" }, { opacity: 1, scale: 1, duration: 0.45, ease: "back.out(2)" }, at + 0.3);
      tl.fromTo(p.caught, { opacity: 1, strokeDasharray: p.len, strokeDashoffset: p.len }, { strokeDashoffset: 0, duration: 0.9, ease: "none" }, at + 0.35);
      tl.fromTo("#intro-tr" + (i + 1), { attr: { stroke: "#16181d" } }, { attr: { stroke: "#d2452f" }, duration: 0.4 }, at + 0.1);
    });
    // title
    const tt0 = E(2) + 0.5;
    tl.fromTo("#intro-veil", { opacity: 0 }, { opacity: 0.94, duration: 0.8, ease: "power2.inOut" }, tt0);
    tl.fromTo("#intro-board", { opacity: 0, y: 40, scale: 0.94 }, { opacity: 1, y: 0, scale: 1, duration: 0.8, ease: "expo.out" }, tt0 + 0.3);
    tl.fromTo("#intro-dot", { opacity: 1 }, { opacity: 0.3, duration: 0.6, ease: "sine.inOut", yoyo: true, repeat: 3 }, tt0 + 0.9);
    tl.fromTo("#intro-sub", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, tt0 + 0.7);
    tl.fromTo("#intro-title", { scale: 1 }, { scale: 1.03, duration: D - tt0, ease: "sine.inOut" }, tt0);
""")

# ---------------------------------------------------------------- problem
scene("problem", """
#problem-wrap{position:absolute;inset:0}
.strip{position:absolute;left:0;width:3840px;height:90px}
.strip-l{position:absolute;left:120px;font:700 30px 'JetBrains Mono';letter-spacing:.14em;z-index:2;background:#f3efe6;padding:8px 14px 8px 0}
#pr-a{top:190px} #pr-b{top:330px}
#pr-la{top:150px;color:#2b59d6} #pr-lb{top:290px;color:#16181d}
#pr-card{position:absolute;left:150px;top:520px;width:860px;background:#fffdf8;border:2px solid #16181d;border-radius:18px;padding:36px 44px}
#pr-card .k{font:600 28px 'JetBrains Mono';color:#5e6066;letter-spacing:.06em}
#pr-card h3{margin:12px 0 0;font-size:46px;font-weight:800;font-stretch:85%}
#pr-big{position:absolute;left:1110px;top:470px;font-weight:900;font-stretch:72%;font-size:300px;line-height:1;color:#d2452f;font-variant-numeric:tabular-nums}
#pr-bigl{position:absolute;left:1120px;top:790px;width:680px;font-size:34px;font-weight:600;line-height:1.25;color:#16181d}
#pr-bar{position:absolute;left:1120px;top:940px;width:640px;height:18px;border-radius:9px;background:#ebe5d8;overflow:hidden}
#pr-fill{width:100%;height:100%;background:#1f8a5b;transform-origin:0 50%}
#pr-end{position:absolute;inset:0;background:#16181d;display:flex;align-items:center;justify-content:center;flex-direction:column;gap:30px}
#pr-q{color:#f3efe6;font-size:64px;font-weight:800;font-stretch:85%}
#pr-board{display:inline-flex;align-items:center;gap:26px;padding:26px 46px 22px;background:#0c0d10;border:2px solid #2b2e35;border-radius:18px;color:#f2b134;font:700 92px/1 'JetBrains Mono';letter-spacing:.16em}
#pr-dot{width:30px;height:30px;border-radius:50%;background:#d2452f}
""", """
    <div id="problem-wrap">
      <div class="strip-l" id="pr-la">SAMTRANS</div>
      <div class="strip-l" id="pr-lb">CALTRAIN</div>
      <svg class="strip" id="pr-a" viewBox="0 0 3840 90"></svg>
      <svg class="strip" id="pr-b" viewBox="0 0 3840 90"></svg>
      <div id="pr-card"><div class="k">SAN MATEO COUNTY CIVIL GRAND JURY · 2018–19</div><h3>"Just Missed It!"</h3><div class="k" style="margin-top:18px;letter-spacing:.02em">Report on SamTrans "Caltrain Connection" buses</div></div>
      <div id="pr-big">0%</div>
      <div id="pr-bigl">of "Caltrain Connection" buses arrived 5 to 15 minutes before a train</div>
      <div id="pr-bar"><div id="pr-fill"></div></div>
      <div id="pr-end" data-layout-allow-occlusion data-layout-allow-overlap><div id="pr-q">Where are the gaps today?</div><div id="pr-board"><span id="pr-dot"></span>NEAR MISS</div></div>
    </div>
""", """
    const NS = "http://www.w3.org/2000/svg";
    const fill = (id, step, off, fn) => { const s = document.getElementById(id); for (let x = off; x < 3840; x += step) fn(s, x); };
    fill("pr-a", 97, 40, (s, x) => { const c = document.createElementNS(NS, "circle"); c.setAttribute("cx", x); c.setAttribute("cy", 45); c.setAttribute("r", 16); c.setAttribute("fill", "#2b59d6"); s.appendChild(c); });
    fill("pr-b", 131, 10, (s, x) => { const l = document.createElementNS(NS, "rect"); l.setAttribute("x", x); l.setAttribute("y", 15); l.setAttribute("width", 8); l.setAttribute("height", 60); l.setAttribute("fill", "#16181d"); s.appendChild(l); });
    // two schedules drifting at different speeds
    tl.fromTo("#pr-a", { x: 0 }, { x: -1300, duration: D, ease: "none" }, 0);
    tl.fromTo("#pr-b", { x: -200 }, { x: -900, duration: D, ease: "none" }, 0);
    tl.fromTo(["#pr-la", "#pr-lb"], { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out", stagger: 0.1 }, 0.3);
    // line 5: report and 35%
    tl.fromTo("#pr-card", { opacity: 0, y: 50 }, { opacity: 1, y: 0, duration: 0.8, ease: "expo.out" }, S(1));
    tl.fromTo("#pr-big", { opacity: 0, y: 40 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, S(1) + 1.2);
    const n = { v: 0 };
    tl.fromTo(n, { v: 0 }, { v: 35, duration: 2.2, ease: "power2.out", onUpdate: () => (document.getElementById("pr-big").textContent = Math.round(n.v) + "%") }, S(1) + 1.3);
    tl.fromTo("#pr-bigl", { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, S(1) + 2.0);
    tl.fromTo("#pr-bar", { opacity: 0 }, { opacity: 1, duration: 0.5 }, S(1) + 1.3);
    tl.fromTo("#pr-fill", { scaleX: 0 }, { scaleX: 0.35, duration: 2.2, ease: "power2.out" }, S(1) + 1.3);
    tl.fromTo("#pr-card", { scale: 1 }, { scale: 1.02, duration: E(1) - S(1), ease: "sine.inOut" }, S(1) + 0.8);
    // line 6: question, then the name
    tl.fromTo("#pr-end", { opacity: 0 }, { opacity: 1, duration: 0.7, ease: "power2.inOut" }, S(2) - 0.2);
    tl.fromTo("#pr-q", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, S(2) + 0.2);
    tl.fromTo("#pr-board", { opacity: 0, scale: 0.9, y: 30 }, { opacity: 1, scale: 1, y: 0, duration: 0.8, ease: "expo.out" }, E(2) - 2.4);
    tl.fromTo("#pr-dot", { opacity: 1 }, { opacity: 0.3, duration: 0.5, ease: "sine.inOut", yoyo: true, repeat: 5 }, E(2) - 1.6);
""")

# ---------------------------------------------------------------- numbers
scene("numbers", """
#numbers-wrap{position:absolute;inset:0}
#nu-grid{position:absolute;left:110px;top:150px;width:1000px;height:780px}
#nu-n{position:absolute;left:1190px;top:230px;font-weight:900;font-stretch:72%;font-size:210px;line-height:1;font-variant-numeric:tabular-nums}
#nu-nl{position:absolute;left:1200px;top:450px;width:620px;font-size:34px;font-weight:600;line-height:1.25;color:#4a4d55}
#nu-r{position:absolute;left:1190px;top:590px;font-weight:900;font-stretch:72%;font-size:210px;line-height:1;color:#d2452f;font-variant-numeric:tabular-nums}
#nu-rl{position:absolute;left:1200px;top:810px;width:640px;font-size:34px;font-weight:600;line-height:1.25;color:#16181d}
""", """
    <div id="numbers-wrap">
      <svg id="nu-grid" viewBox="0 0 1000 780"></svg>
      <div id="nu-n">0</div>
      <div id="nu-nl">SamTrans arrivals at 12 Caltrain stations on one weekday</div>
      <div id="nu-r">0</div>
      <div id="nu-rl">pull in up to 5 minutes after the train to SF has left</div>
    </div>
""", """
    const NS = "http://www.w3.org/2000/svg";
    const g = document.getElementById("nu-grid");
    const COLS = 62, N = 2309, R = 524, step = 1000 / COLS;
    // seeded shuffle so the red dots look scattered but render identically
    let seed = 7; const rnd = () => ((seed = (seed * 16807) % 2147483647) / 2147483647);
    const order = Array.from({ length: N }, (_, i) => i).sort(() => rnd() - 0.5);
    const red = new Set(order.slice(0, R));
    const dots = [], reds = [];
    for (let i = 0; i < N; i++) {
      const c = document.createElementNS(NS, "circle");
      c.setAttribute("cx", (i % COLS) * step + step / 2); c.setAttribute("cy", Math.floor(i / COLS) * step + step / 2);
      c.setAttribute("r", step * 0.34); c.setAttribute("fill", "#2b59d6"); c.setAttribute("opacity", 0);
      g.appendChild(c); dots.push(c); if (red.has(i)) reds.push(c);
    }
    tl.fromTo(dots, { opacity: 0 }, { opacity: 0.85, duration: 0.5, ease: "power2.out", stagger: { each: (E(0) - 1.4) / N } }, 0.35);
    const a = { v: 0 }, b = { v: 0 };
    tl.fromTo("#nu-n", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, 0.35);
    tl.fromTo(a, { v: 0 }, { v: 2309, duration: E(0) - S(0) - 0.6, ease: "power2.out", onUpdate: () => (document.getElementById("nu-n").textContent = Math.round(a.v).toLocaleString("en-US")) }, S(0));
    tl.fromTo("#nu-nl", { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, S(0) + 0.6);
    tl.to(reds, { attr: { fill: "#d2452f" }, opacity: 1, duration: 0.4, ease: "power2.out", stagger: { each: 2.2 / R } }, S(1) + 0.2);
    tl.fromTo("#nu-r", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, S(1));
    tl.fromTo(b, { v: 0 }, { v: 524, duration: 2.4, ease: "power2.out", onUpdate: () => (document.getElementById("nu-r").textContent = Math.round(b.v)) }, S(1) + 0.2);
    tl.fromTo("#nu-rl", { opacity: 0, y: 26 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, S(1) + 0.7);
    tl.fromTo("#nu-grid", { scale: 1 }, { scale: 1.07, duration: D, ease: "sine.inOut" }, 0);
    { const t0 = S(1) + 2.8, span = Math.max(1.5, D - t0 - 1.2); tl.to(reds, { opacity: 0.35, duration: 0.45, ease: "sine.inOut", yoyo: true, repeat: 1, immediateRender: false, stagger: { each: span / R } }, t0); }
""")

# ---------------------------------------------------------------- demo
cues = timing["demo"]["cues"]
vids, caps, cam_js = [], [], []
for i, ((a, b), cue) in enumerate(zip([(s[0], s[1]) for s in SEG], cues)):
    st = cue[0] - (timing["demo"]["cues"][0][0] if i == 0 else 0.0)
    st = 0.0 if i == 0 else cue[0] - GAP / 2
    en = (cues[i + 1][0] - GAP / 2) if i + 1 < len(cues) else timing["demo"]["dur"]
    slot = en - st
    rate = (b - a) / slot
    if rate < 0.9:  # too little action for the slot: show more of what follows instead of slow motion
        rate = 0.9
    rate = min(rate, RATE_MAX)
    print("demo seg", i, "slot", round(slot, 2), "media", round(b - a, 2), "rate", round(rate, 2))
    vids.append(f'        <video id="dm-v{i}" class="clip dmv" src="assets/demo.mp4" muted playsinline data-start="{st:.3f}" data-duration="{slot:.3f}" data-media-start="{a:.3f}" data-playback-rate="{rate:.3f}" data-track-index="{1 + i % 2}"></video>')
    caps.append(f'      <div id="dm-c{i}" class="clip dmc" data-start="{st + 0.3:.3f}" data-duration="{max(1.0, slot - 0.5):.3f}" data-track-index="3"><span>{SEG[i][3]}</span></div>')
    sc, px, py = SEG[i][2]
    cam_js.append(f'    tl.to("#dm-cam", {{ scale: {sc}, xPercent: {max(-(sc - 1) * 50, min((sc - 1) * 50, (50 - px) * sc)):.2f}, yPercent: {max(-(sc - 1) * 50, min((sc - 1) * 50, (50 - py) * sc)):.2f}, duration: 1.6, ease: "power2.inOut" }}, {st + 0.2:.3f});')
    cam_js.append(f'    tl.fromTo("#dm-c{i} span", {{ opacity: 0, y: 24 }}, {{ opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }}, {st + 0.3:.3f});')
    cam_js.append(f'    tl.to("#dm-c{i} span", {{ opacity: 0, y: -10, duration: 0.45, ease: "power2.in" }}, {st + max(1.0, slot - 0.5) - 0.2:.3f});')
    # slow drift while holding
    cam_js.append(f'    tl.to("#dm-drift", {{ scale: {1.035 if i % 2 == 0 else 1.0:.3f}, xPercent: {0.8 if i % 2 == 0 else -0.8:.2f}, duration: {max(0.5, slot - 1.0):.3f}, ease: "sine.inOut" }}, {st + 1.0:.3f});')

scene("demo", """
#demo-wrap{position:absolute;inset:0;background:#ebe5d8}
#dm-frame{position:absolute;left:150px;top:62px;width:1620px;height:1012px;border-radius:22px;overflow:hidden;box-shadow:0 30px 80px rgba(22,24,29,.25),0 0 0 2px #16181d;background:#f3efe6}
#dm-cam,#dm-drift{position:absolute;inset:0;transform-origin:50% 50%}
.dmv{position:absolute;left:0;top:0;width:1620px;height:1012px;object-fit:cover}
.dmc{position:absolute;left:0;right:0;bottom:44px;text-align:center;z-index:5}
.dmc span{display:inline-block;background:#16181d;color:#f3efe6;padding:14px 28px;border-radius:12px;font-size:34px;font-weight:700;font-stretch:90%;box-shadow:0 10px 30px rgba(0,0,0,.25)}
#dm-tag{position:absolute;left:150px;top:18px;font:700 28px 'JetBrains Mono';letter-spacing:.1em;color:#4a4d55}
""", f"""
    <div id="demo-wrap">
      <div id="dm-tag">LIVE APP · REAL WEEKDAY TIMETABLES</div>
      <div id="dm-frame"><div id="dm-drift"><div id="dm-cam">
{chr(10).join(vids)}
      </div></div></div>
{chr(10).join(caps)}
    </div>
""", "\n".join(cam_js) + """
    tl.fromTo("#dm-frame", { y: 40, scale: 0.97 }, { y: 0, scale: 1, duration: 0.9, ease: "expo.out" }, 0);
""")

# ---------------------------------------------------------------- how
scene("how", """
#how-wrap{position:absolute;inset:0}
.box{position:absolute;background:#fffdf8;border:2px solid #16181d;border-radius:18px;padding:22px 26px}
.box .k{font:600 28px 'JetBrains Mono';letter-spacing:.04em;color:#5e6066}
.box h4{margin:8px 0 0;font-size:36px;font-weight:800;font-stretch:85%}
.box p{margin:8px 0 0;font:500 28px 'JetBrains Mono';color:#4a4d55}
#hw-a{left:110px;top:150px;width:400px} #hw-b{left:110px;top:400px;width:400px}
#hw-c{left:660px;top:250px;width:440px;background:#16181d;color:#f3efe6} #hw-c .k{color:#f2b134} #hw-c p{color:#c9c4b8}
#hw-d{left:1250px;top:150px;width:300px} #hw-e{left:1250px;top:400px;width:560px}
#hw-svg{position:absolute;inset:0;width:1920px;height:1080px}
#hw-iter{position:absolute;left:110px;top:660px;width:1000px}
.row{display:flex;align-items:center;gap:22px;font-size:34px;font-weight:700;font-stretch:90%;margin:16px 0}
.row .v{font:700 28px 'JetBrains Mono';padding:6px 12px;border-radius:8px;color:#fff}
#hw-r1 .v{background:#d2452f} #hw-r2 .v{background:#1f8a5b}
#hw-strike{position:absolute;left:96px;top:30px;height:4px;width:640px;background:#d2452f;transform-origin:0 50%}
#hw-tests{position:absolute;left:1250px;top:660px;width:560px}
#hw-tn{font-weight:900;font-stretch:72%;font-size:180px;line-height:1;color:#1f8a5b;font-variant-numeric:tabular-nums}
#hw-tl{font-size:32px;font-weight:700;margin-top:6px}
#hw-chip{display:inline-block;margin-top:22px;padding:10px 18px;border-radius:999px;background:#16181d;color:#f2b134;font:700 28px 'JetBrains Mono'}
""", """
    <div id="how-wrap">
      <svg id="hw-svg" viewBox="0 0 1920 1080"><path id="hw-l1" d="M510,215 C590,215 590,330 660,330" fill="none" stroke="#16181d" stroke-width="4"/><path id="hw-l2" d="M510,465 C590,465 590,360 660,360" fill="none" stroke="#16181d" stroke-width="4"/><path id="hw-l3" d="M1100,320 C1170,320 1170,215 1250,215" fill="none" stroke="#16181d" stroke-width="4"/><path id="hw-l4" d="M1400,290 L1400,400" fill="none" stroke="#16181d" stroke-width="4"/><path id="hw-f1" d="M510,215 C590,215 590,330 660,330" fill="none" stroke="#f2b134" stroke-width="6" stroke-linecap="round" stroke-dasharray="4 26" opacity="0"/><path id="hw-f2" d="M510,465 C590,465 590,360 660,360" fill="none" stroke="#f2b134" stroke-width="6" stroke-linecap="round" stroke-dasharray="4 26" opacity="0"/><path id="hw-f3" d="M1100,320 C1170,320 1170,215 1250,215" fill="none" stroke="#f2b134" stroke-width="6" stroke-linecap="round" stroke-dasharray="4 26" opacity="0"/><path id="hw-f4" d="M1400,290 L1400,400" fill="none" stroke="#f2b134" stroke-width="6" stroke-linecap="round" stroke-dasharray="4 26" opacity="0"/></svg>
      <div class="box" id="hw-a"><div class="k">SAMTRANS GTFS · 511</div><h4>321,197 stop times</h4></div>
      <div class="box" id="hw-b"><div class="k">CALTRAIN GTFS</div><h4>258 trains, 1 weekday</h4></div>
      <div class="box" id="hw-c"><div class="k">scripts/build_data.py</div><h4>Bus stops within 320 m of a station</h4><p>88 route + station pairs</p></div>
      <div class="box" id="hw-d"><div class="k">transfers.json</div><h4>99 KB</h4></div>
      <div class="box" id="hw-e"><div class="k">src/core.js · in the browser</div><h4>For every trip: the train you catch, the one you miss, the wait</h4></div>
      <div id="hw-iter">
        <div class="row" id="hw-r1" style="position:relative"><span class="v">v1</span><span>Night bus 397: average wait 12 hours</span><div id="hw-strike"></div></div>
        <div class="row" id="hw-r2"><span class="v">v2</span><span>Waits over an hour count as no connection</span></div>
      </div>
      <div id="hw-tests"><div id="hw-tn">0</div><div id="hw-tl">tests passing</div><div id="hw-chip">static site · works offline</div></div>
    </div>
""", """
    const draw = (id, at, d = 0.8) => { const p = document.getElementById(id); const L = p.getTotalLength(); tl.fromTo(p, { strokeDasharray: L, strokeDashoffset: L }, { strokeDashoffset: 0, duration: d, ease: "none" }, at); };
    const pop = (sel, at) => tl.fromTo(sel, { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, at);
    pop("#hw-a", S(0) + 0.2); pop("#hw-b", S(0) + 0.6);
    draw("hw-l1", S(0) + 1.6); draw("hw-l2", S(0) + 1.8);
    pop("#hw-c", S(0) + 2.4);
    draw("hw-l3", S(1) - 0.2); pop("#hw-d", S(1) + 0.4); draw("hw-l4", S(1) + 1.0, 0.6); pop("#hw-e", S(1) + 1.4);
    pop("#hw-r1", S(2) + 0.2);
    tl.fromTo("#hw-strike", { scaleX: 0 }, { scaleX: 1, duration: 0.7, ease: "power2.inOut" }, S(2) + 2.6);
    pop("#hw-r2", S(2) + 3.6);
    pop("#hw-tests", S(3));
    const n = { v: 0 };
    tl.fromTo(n, { v: 0 }, { v: 21, duration: 1.6, ease: "power2.out", onUpdate: () => (document.getElementById("hw-tn").textContent = Math.round(n.v)) }, S(3) + 0.1);
    tl.fromTo("#hw-chip", { opacity: 0, scale: 0.8 }, { opacity: 1, scale: 1, duration: 0.5, ease: "back.out(2)" }, S(3) + 2.6);
    const flow = (id, at) => { tl.fromTo("#" + id, { opacity: 0 }, { opacity: 1, duration: 0.5, ease: "power2.out" }, at); tl.fromTo("#" + id, { strokeDashoffset: 0 }, { strokeDashoffset: -(D - at) * 70, duration: D - at, ease: "none", immediateRender: false }, at); };
    flow("hw-f1", S(0) + 2.4); flow("hw-f2", S(0) + 2.6); flow("hw-f3", S(1) + 0.6); flow("hw-f4", S(1) + 1.6);
    tl.fromTo("#hw-c", { boxShadow: "0 0 0 0 rgba(242,177,52,0)" }, { boxShadow: "0 0 0 10px rgba(242,177,52,0.35)", duration: 1.2, ease: "sine.inOut", yoyo: true, repeat: Math.max(1, Math.floor((D - S(0) - 3) / 1.2) - 1) }, S(0) + 3.0);
    tl.fromTo("#how-wrap", { scale: 1 }, { scale: 1.025, duration: D, ease: "sine.inOut" }, 0);
""")

# ---------------------------------------------------------------- outro
scene("outro", """
#outro-wrap{position:absolute;inset:0;background:#16181d}
#ou-svg{position:absolute;left:0;top:700px;width:1920px;height:300px}
#ou-c{position:absolute;left:0;right:0;top:250px;text-align:center}
#ou-board{display:inline-flex;align-items:center;gap:30px;padding:34px 56px 30px;background:#0c0d10;border:2px solid #2b2e35;border-radius:22px;color:#f2b134;font:700 120px/1 'JetBrains Mono';letter-spacing:.16em}
#ou-dot{width:38px;height:38px;border-radius:50%;background:#d2452f}
#ou-t{margin-top:40px;color:#f3efe6;font-size:56px;font-weight:800;font-stretch:85%}
#ou-u{margin-top:26px;color:#c9c4b8;font:600 32px 'JetBrains Mono'}
#ou-h{margin-top:14px;color:#a5a29a;font:500 28px 'JetBrains Mono';letter-spacing:.06em}
""", """
    <div id="outro-wrap">
      <svg id="ou-svg" viewBox="0 0 1920 300"></svg>
      <div id="ou-c">
        <div id="ou-board"><span id="ou-dot"></span>NEAR MISS</div>
        <div id="ou-t">A few minutes can save half an hour.</div>
        <div id="ou-u">aivietnam-aio-felixdoit.github.io/near-miss</div>
        <div id="ou-h">PENINSULA INNOVATION HACKATHON · 2026</div>
      </div>
    </div>
""", """
    const NS = "http://www.w3.org/2000/svg";
    const s = document.getElementById("ou-svg");
    const mk = (tag, a) => { const e = document.createElementNS(NS, tag); for (const k in a) e.setAttribute(k, a[k]); s.appendChild(e); return e; };
    mk("line", { x1: 0, x2: 1920, y1: 60, y2: 60, stroke: "#4a4d55", "stroke-width": 2 });
    mk("line", { x1: 0, x2: 1920, y1: 240, y2: 240, stroke: "#4a4d55", "stroke-width": 2 });
    const paths = [];
    for (let i = 0; i < 9; i++) {
      const x = 120 + i * 210;
      mk("line", { x1: x + 60, x2: x + 60, y1: 222, y2: 258, stroke: "#c9c4b8", "stroke-width": 4 });
      const p = mk("path", { d: `M${x},60 C${x},140 ${x + 60},160 ${x + 60},240`, fill: "none", stroke: "#1f8a5b", "stroke-width": 5 });
      mk("circle", { cx: x, cy: 60, r: 12, fill: "#2b59d6" });
      paths.push(p);
    }
    paths.forEach((p, i) => { const L = p.getTotalLength(); tl.fromTo(p, { strokeDasharray: L, strokeDashoffset: L }, { strokeDashoffset: 0, duration: 0.8, ease: "none" }, 0.4 + i * 0.12); });
    tl.fromTo("#ou-board", { opacity: 0, y: 40, scale: 0.94 }, { opacity: 1, y: 0, scale: 1, duration: 0.8, ease: "expo.out" }, 0.3);
    tl.fromTo("#ou-t", { opacity: 0, y: 30 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, S(0) + 0.2);
    tl.fromTo("#ou-u", { opacity: 0, y: 24 }, { opacity: 1, y: 0, duration: 0.7, ease: "power3.out" }, S(0) + 1.0);
    tl.fromTo("#ou-h", { opacity: 0, y: 20 }, { opacity: 1, y: 0, duration: 0.6, ease: "power3.out" }, S(0) + 1.4);
    tl.fromTo("#ou-dot", { opacity: 1 }, { opacity: 0.3, duration: 0.6, ease: "sine.inOut", yoyo: true, repeat: 5 }, 1.0);
    tl.fromTo("#ou-c", { scale: 1 }, { scale: 1.03, duration: D, ease: "sine.inOut" }, 0);
""")

# ---------------------------------------------------------------- root
hosts = []
for k, (sid, *_r) in enumerate(SCENES):
    T = timing[sid]
    hosts.append(f'      <div id="{sid}" data-composition-id="{sid}" data-composition-src="compositions/{sid}.html" data-start="{T["start"]}" data-duration="{T["dur"]}" data-track-index="{k % 2}" data-track-kind="graphics" data-width="1920" data-height="1080" style="z-index:{k + 1}"></div>')
audios = [f'      <audio id="vo{n:02d}" class="clip" src="assets/vo{n:02d}.wav" data-start="{s}" data-duration="{d}" data-track-index="4" data-volume="1"></audio>' for n, s, d in vo_abs]
index = f"""<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=1920, height=1080" />
    <script src="https://cdn.jsdelivr.net/npm/gsap@3.15.0/dist/gsap.min.js"></script>
    <style>
      * {{ margin: 0; padding: 0; box-sizing: border-box; }}
      html, body {{ margin: 0; width: 1920px; height: 1080px; overflow: hidden; background: #f3efe6; }}
      #root {{ width: 100%; height: 100%; position: relative; }}
    </style>
  </head>
  <body>
    <div id="root" data-composition-id="main" data-start="0" data-duration="{TOTAL}" data-width="1920" data-height="1080">
{chr(10).join(hosts)}
{chr(10).join(audios)}
    </div>
    <script>
      window.__timelines["main"] = gsap.timeline({{ paused: true }});
    </script>
  </body>
</html>
"""
(HF / "index.html").write_text(index, encoding="utf-8")
(V / "build" / "timing.json").write_text(json.dumps({"total": TOTAL, "scenes": timing, "vo": vo_abs}, indent=1))
print("total", TOTAL)
for sid in timing:
    print(sid, timing[sid]["start"], timing[sid]["dur"])
