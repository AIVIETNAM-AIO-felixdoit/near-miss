// Takes the numbered 3:2 gallery screenshots into docs/gallery/.
const { chromium } = require(process.env.PW || "playwright");
const path = require("path");
const fs = require("fs");

const ROOT = path.resolve(__dirname, "..");
const OUT = path.join(ROOT, "docs", "gallery");
const BASE = "file:///" + ROOT.replace(/\\/g, "/").replace(/ /g, "%20") + "/index.html";
const W = 1500, H = 1000;

(async () => {
  fs.mkdirSync(OUT, { recursive: true });
  const browser = await chromium.launch({ channel: "msedge" });
  const page = await browser.newPage({ viewport: { width: W, height: H }, deviceScaleFactor: 1.2 });
  const go = async (hash) => { await page.goto(BASE + "#" + hash); await page.waitForTimeout(900); };
  const top = (sel) => page.evaluate((s) => document.querySelector(s).getBoundingClientRect().top + window.scrollY, sel);
  const scroll = async (y) => { await page.evaluate((y) => window.scrollTo(0, y), y); await page.waitForTimeout(250); };
  const shot = (name) => page.screenshot({ path: path.join(OUT, name), type: "png" });

  // 01: landing view, Peninsula totals and the Belmont timeline
  await go("s=belmont&r=260:0&m=bt&d=sb&w=day");
  await scroll(0);
  await shot("01-overview.png");

  // 02: AM peak with a near miss explained in the tooltip
  await go("s=belmont&r=260:0&m=bt&d=sb&w=am");
  await scroll((await top(".station")) - 10);
  const hits = await page.$$("#timeline .hit");
  const b = await hits[1].boundingBox();
  await page.mouse.move(b.x + b.width / 2, b.y + b.height / 2);
  await page.waitForTimeout(300);
  await shot("02-near-miss.png");

  // 03: best shift found
  await go("s=belmont&r=260:0&m=bt&d=sb&w=am");
  await scroll((await top(".timeline-card")) - 10);
  await page.click("#bestBtn");
  await page.waitForTimeout(2200);
  await page.mouse.move(10, 10);
  await shot("03-best-shift.png");

  // 04: trip-by-trip table at Hillsdale, route 251
  await go("s=hillsdale&r=251:0&m=bt&d=nb&w=am");
  await scroll((await top(".whatif")) - 10);
  await shot("04-trip-table.png");

  // 05: train to bus, longer walk
  await go("s=san_carlos&r=295:0&m=tb&d=nb&w=pm&k=5");
  await scroll((await top(".station")) - 10);
  await shot("05-train-to-bus.png");

  // 06: leaderboard
  await go("s=belmont&r=260:0&m=bt&d=sb");
  await scroll((await top(".board-section")) - 30);
  await shot("06-leaderboard.png");

  await browser.close();
  console.log("done", fs.readdirSync(OUT).join(", "));
})();
