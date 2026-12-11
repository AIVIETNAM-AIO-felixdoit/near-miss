// Rebuilds video/build/demo.mp4 at a true 60 fps from the screencast frames:
// for each output frame, send the latest captured frame at that time to ffmpeg.
const fs = require("fs");
const path = require("path");
const { spawn } = require("child_process");

const B = path.join(__dirname, "build");
const lines = fs.readFileSync(path.join(B, "frames.txt"), "utf8").split("\n");
const items = [];
for (let i = 0; i < lines.length; i++) {
  const m = lines[i].match(/^file '(.+)'$/);
  if (!m) continue;
  const d = (lines[i + 1] || "").match(/^duration (.+)$/);
  items.push({ file: m[1], d: d ? +d[1] : 0.5 });
}
// Use the wall-clock time each frame was written: the screencast's own
// timestamps ran about 1.39x fast on this machine, which slowed the video down.
const m0 = fs.statSync(items[0].file).mtimeMs / 1000;
for (const it of items) it.t = fs.statSync(it.file).mtimeMs / 1000 - m0;
const total = items[items.length - 1].t + 0.5;
const FPS = 60;
const ff = spawn("ffmpeg", ["-v", "error", "-y", "-f", "image2pipe", "-framerate", String(FPS), "-i", "-",
  "-vf", "scale=2100:1312:flags=lanczos,format=yuv420p", "-c:v", "libx264", "-crf", "18", "-preset", "veryfast", path.join(B, "demo.mp4")], { stdio: ["pipe", "inherit", "inherit"] });
(async () => {
  let j = 0;
  const n = Math.ceil(total * FPS);
  let cache = { idx: -1, buf: null };
  for (let k = 0; k < n; k++) {
    const time = k / FPS;
    while (j + 1 < items.length && items[j + 1].t <= time) j++;
    if (cache.idx !== j) cache = { idx: j, buf: fs.readFileSync(items[j].file) };
    if (!ff.stdin.write(cache.buf)) await new Promise((r) => ff.stdin.once("drain", r));
  }
  ff.stdin.end();
  ff.on("close", (c) => console.log("done", c, "seconds", total.toFixed(2)));
})();
