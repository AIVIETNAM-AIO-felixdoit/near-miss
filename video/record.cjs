// Records the app demo as a high-quality screencast (JPEG frames with timestamps),
// then video/build/demo.mp4 is assembled with ffmpeg. Also writes demo-marks.json
// with the time of each step so the edit can line up with the voiceover.
//
// node video/record.cjs   (PW env var = path to the playwright package)
const { chromium } = require(process.env.PW || "playwright");
const fs = require("fs");
const path = require("path");
const { execFileSync } = require("child_process");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(__dirname, "build");
const FR = path.join(OUT, "frames");
const W = 1680, H = 1050;
const URL = "file:///" + ROOT.replace(/\\/g, "/").replace(/ /g, "%20") + "/index.html";

(async () => {
  fs.mkdirSync(FR, { recursive: true });
  for (const f of fs.readdirSync(FR)) fs.unlinkSync(path.join(FR, f));
  const browser = await chromium.launch({ channel: "msedge" });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1.25 });
  await page.goto(URL + "#s=place_MLBR&m=bt&d=sb");
  await page.waitForTimeout(1200);

  // A visible cursor, since screencasts do not include the system pointer.
  await page.addStyleTag({ content: `#fakecur{position:fixed;left:0;top:0;width:22px;height:22px;margin:-4px 0 0 -4px;z-index:99999;pointer-events:none;transition:transform .12s ease-out}
  #fakecur svg{filter:drop-shadow(0 2px 3px rgba(0,0,0,.35))} #fakecur.down svg{transform:scale(.85)}` });
  await page.evaluate(() => {
    const c = document.createElement("div");
    c.id = "fakecur";
    c.innerHTML = '<svg width="22" height="22" viewBox="0 0 22 22"><path d="M3 2l15 8-6.5 1.6L8.6 18z" fill="#16181d" stroke="#fff" stroke-width="1.6" stroke-linejoin="round"/></svg>';
    document.body.appendChild(c);
    let x = 900, y = 600;
    c.style.transform = `translate(${x}px,${y}px)`;
    document.addEventListener("mousemove", (e) => { c.style.transform = `translate(${e.clientX}px,${e.clientY}px)`; }, true);
    document.addEventListener("mousedown", () => c.classList.add("down"), true);
    document.addEventListener("mouseup", () => c.classList.remove("down"), true);
  });

  const client = await page.context().newCDPSession(page);
  const frames = [];
  client.on("Page.screencastFrame", async (f) => {
    const n = frames.length;
    const file = path.join(FR, `f${String(n).padStart(5, "0")}.jpg`);
    fs.writeFileSync(file, Buffer.from(f.data, "base64"));
    frames.push({ file, t: f.metadata.timestamp });
    client.send("Page.screencastFrameAck", { sessionId: f.sessionId }).catch(() => {});
  });
  await client.send("Page.startScreencast", { format: "jpeg", quality: 92, maxWidth: Math.round(W * 1.25), maxHeight: Math.round(H * 1.25), everyNthFrame: 1 });

  const t0 = Date.now() / 1000;
  const marks = {};
  const mark = (k) => (marks[k] = +(Date.now() / 1000 - t0).toFixed(2));
  const wait = (ms) => page.waitForTimeout(ms);
  let mx = 900, my = 600;
  const move = async (x, y, ms = 700) => {
    const steps = Math.max(8, Math.round(ms / 16));
    const sx = mx, sy = my;
    for (let i = 1; i <= steps; i++) {
      const t = i / steps, e = t < 0.5 ? 2 * t * t : 1 - Math.pow(-2 * t + 2, 2) / 2;
      await page.mouse.move(sx + (x - sx) * e, sy + (y - sy) * e);
      await wait(ms / steps);
    }
    mx = x; my = y;
  };
  const box = async (sel, i = 0) => (await page.$$(sel))[i].boundingBox();
  const center = async (sel, i = 0) => { const b = await box(sel, i); return [b.x + b.width / 2, b.y + b.height / 2]; };
  const click = async (sel, i = 0, ms = 700) => { const [x, y] = await center(sel, i); await move(x, y, ms); await wait(120); await page.mouse.down(); await wait(90); await page.mouse.up(); };
  const scrollTo = (y, ms = 1200) => page.evaluate(([y, ms]) => new Promise((res) => {
    const s = window.scrollY, t0 = performance.now();
    const f = (now) => { const t = Math.min(1, (now - t0) / ms); const e = t < 0.5 ? 4 * t * t * t : 1 - Math.pow(-2 * t + 2, 3) / 2; window.scrollTo(0, s + (y - s) * e); t < 1 ? requestAnimationFrame(f) : res(); };
    requestAnimationFrame(f);
  }), [y, ms]);
  const topOf = (sel) => page.evaluate((sel) => document.querySelector(sel).getBoundingClientRect().top + window.scrollY, sel);

  // 1. Overview, then pick Belmont on the map
  mark("start");
  await wait(1500);
  await scrollTo((await topOf(".grid")) - 12, 1400);
  await wait(400);
  mark("pickStation");
  const stations = await page.$$("#map .st");
  // Belmont is the 9th served station from the north
  const names = await page.$$eval("#map .st text:not(.pct)", (ts) => ts.map((t) => t.textContent));
  const bi = names.indexOf("Belmont");
  await click("#map .st", bi, 900);
  await wait(900);
  mark("pickRoute");
  const chipTexts = await page.$$eval(".chip", (cs) => cs.map((c) => c.textContent));
  const ci = chipTexts.findIndex((t) => t.startsWith("260to San Carlos"));
  await click(".chip", ci, 900);
  await wait(1600);

  // 2. Read the timeline
  mark("timeline");
  await move(700, 520, 900);
  await wait(2200);
  // switch to AM peak so the -1 tags are readable
  mark("ampeak");
  await click('#winSeg button[data-v="am"]', 0, 800);
  await wait(1800);
  mark("hover");
  const hits = await page.$$("#timeline .hit");
  for (const i of [1, 2]) {
    const b = await hits[i].boundingBox();
    await move(b.x + b.width / 2, b.y + b.height / 2, 900);
    await wait(2300);
  }
  await move(1250, 330, 700);
  await wait(400);

  // 3. What-if: drag the slider to -3, then reset, then "Find the best shift"
  mark("whatif");
  await scrollTo((await topOf(".timeline-card")) - 14, 1300);
  await wait(500);
  const sb = await box("#shift");
  const xAt = (v) => sb.x + 10 + ((v + 15) / 30) * (sb.width - 20);
  const sy = sb.y + sb.height / 2;
  await move(xAt(0), sy, 900);
  await page.mouse.down();
  for (let v = 0; v >= -3; v -= 0.25) { await page.mouse.move(xAt(v), sy); mx = xAt(v); await wait(180); }
  await page.mouse.up();
  mark("dragged");
  await wait(3200);
  await click("#resetBtn", 0, 700);
  await wait(1900);
  mark("best");
  await click("#bestBtn", 0, 700);
  await wait(4200);
  mark("tight");
  // point at the "2 min" pills: no sprint connections
  const pill = await box("#tripTable tbody tr td .pill", 0).catch(() => null);
  await scrollTo((await topOf(".whatif")) - 14, 1200);
  await wait(400);
  const p0 = await box("#tripTable tbody tr td .pill", 0);
  await move(p0.x + p0.width / 2, p0.y + p0.height / 2, 900);
  await wait(2600);

  // 4. Train -> Bus and walking time
  mark("trainbus");
  await scrollTo((await topOf(".grid")) - 12, 1200);
  await click('#modeSeg button[data-v="train-to-bus"]', 0, 900);
  await wait(1500);
  await click("#walkPlus", 0, 900);
  await wait(900);
  await click("#walkPlus", 0, 300);
  await wait(1700);

  // 5. Leaderboard
  mark("board");
  await scrollTo((await topOf(".board-section")) - 20, 1500);
  await wait(500);
  const li = await page.$$("#boardMiss li");
  for (const i of [0, 2]) { const b = await li[i].boundingBox(); await move(b.x + b.width * 0.4, b.y + b.height / 2, 800); await wait(900); }
  await click("#boardMiss li", 2, 500);
  await wait(2200);

  // 6. Copy summary
  mark("copy");
  await scrollTo((await topOf(".whatif")) - 260, 1200);
  await wait(300);
  await page.context().grantPermissions(["clipboard-read", "clipboard-write"]).catch(() => {});
  await click("#copyBtn", 0, 900);
  await wait(2600);
  mark("end");

  await client.send("Page.stopScreencast");
  await browser.close();

  // Assemble: hold each frame until the next one, then resample to 60 fps.
  const lines = [];
  for (let i = 0; i < frames.length; i++) {
    const d = i + 1 < frames.length ? frames[i + 1].t - frames[i].t : 0.5;
    lines.push(`file '${frames[i].file.replace(/\\/g, "/")}'`, `duration ${Math.max(0.001, d).toFixed(4)}`);
  }
  lines.push(`file '${frames[frames.length - 1].file.replace(/\\/g, "/")}'`);
  fs.writeFileSync(path.join(OUT, "frames.txt"), lines.join("\n"));
  // Screencast time starts at the first frame; marks were taken from t0 (just after starting).
  const offset = frames[0].t - t0;
  for (const k in marks) marks[k] = +(marks[k] - offset).toFixed(2);
  fs.writeFileSync(path.join(OUT, "demo-marks.json"), JSON.stringify(marks, null, 2));
  execFileSync("ffmpeg", ["-v", "error", "-y", "-f", "concat", "-safe", "0", "-i", path.join(OUT, "frames.txt"),
    "-vf", "fps=60,scale=2100:1312:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", "16", "-preset", "medium", path.join(OUT, "demo.mp4")], { stdio: "inherit" });
  console.log("frames", frames.length, "marks", JSON.stringify(marks));
})();
