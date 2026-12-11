<p align="center"><img src="docs/banner.jpg" alt="Near Miss: a linocut of a commuter running from a bus toward a train that is pulling away" width="100%"></p>

# Near Miss

**See which SamTrans buses just miss their Caltrain on the Peninsula, by how many minutes, and what a small schedule shift would fix.**

[![Live demo](https://img.shields.io/badge/live_demo-open-16181d?style=flat-square)](https://aivietnam-aio-felixdoit.github.io/near-miss/)
[![Video](https://img.shields.io/badge/video-YouTube-d2452f?style=flat-square)](https://youtu.be/VLvakhzlWkw)
[![Data](https://img.shields.io/badge/data-GTFS_(SamTrans_%2B_Caltrain)-2b59d6?style=flat-square)](#data-and-credits)
[![Tests](https://img.shields.io/badge/tests-21_passing-1f8a5b?style=flat-square)](#tests-and-results)
[![License](https://img.shields.io/badge/license-MIT-f2b134?style=flat-square)](LICENSE)

- **[Live demo](https://aivietnam-aio-felixdoit.github.io/near-miss/)**: runs in the browser, no install, no sign-in
- **[Demo video](https://youtu.be/VLvakhzlWkw)**: about 3 minutes
- **[Devpost submission](https://devpost.com/software/h-lwv5y7)**: write-up, gallery and team notes
- Built during the **Peninsula Innovation Hackathon** (Devpost, December 2026); all code here was written during the event

## The problem

On the Peninsula, SamTrans buses and Caltrain trains run on separate timetables. If your bus pulls in two minutes after the train left, the timetable says you "connected", but you stand on the platform for half an hour.

The San Mateo County Civil Grand Jury looked into this in 2019. Of the buses SamTrans labels "Caltrain Connection", only 35 percent arrived 5 to 15 minutes before a train ([report: "Just Missed It!"](https://sanmateo.courts.ca.gov/system/files/samtrans_caltrain.pdf)). That is one number for the whole county. It doesn't tell a rider which trips at their own stop miss, or by how much.

Near Miss shows that for every SamTrans route at every Caltrain station, using the published weekday timetables.

On a regular weekday (Wednesday, 9 December 2026 schedules), SamTrans buses arrive at 12 Caltrain stations 2,309 times. 524 of those arrivals pull in up to 5 minutes after a train to SF has left, and 449 just miss a train to San Jose. The median wait for the next train to SF is 12 minutes.

The clearest case is route 260 at Belmont. It reaches Ralston Ave & Old County Rd, 136 m from the platform, at :57 and :27. The southbound train leaves at :01 and :31. With a 5 minute walk, all 20 weekday trips miss it by one minute and wait 29 minutes for the next one. Run the bus 3 minutes earlier and all 20 connect, with 2 minutes to spare.

![Belmont, route 260: every trip misses the southbound train by one minute](docs/gallery/02-near-miss.png)

## Features

Start on the station map. Each Caltrain station that SamTrans serves is coloured by the share of connections with a wait of 10 minutes or less. Pick a station and a route and you get a timeline of the whole day, or of one peak: blue dots are buses, ticks are trains, a line goes to the train you actually catch, and a dashed red line goes to the one you just missed, with how many minutes you missed it by.

From there you can:

- switch between bus to train (morning) and train to bus (the ride home), northbound or southbound
- change your walking time with + and −; it starts at 2 minutes plus the walk from the stop
- slide the route up to 15 minutes earlier or later at that stop and watch the waits change
- press "Find the best shift" to get the offset with the lowest average wait, leaving out connections with less than 2 minutes to spare
- check every trip in a table: the train it catches, the wait, and the train it missed
- copy a link to the exact view, or a plain summary with the numbers to send to SamTrans or a city council member

The leaderboard lists the route, station and direction combinations with the most near misses and the longest waits on the Peninsula. It all works on a phone, and also when `index.html` is opened straight from disk.

| Best shift for route 260 | Train to bus at San Carlos |
|---|---|
| ![After the best shift: 20 of 20 trips connect, average wait 2 min](docs/gallery/03-best-shift.png) | ![Northbound train to route 295 in the evening peak](docs/gallery/05-train-to-bus.png) |

## How it works

```mermaid
flowchart LR
  A[SamTrans GTFS<br>511 SF Bay] --> C[scripts/build_data.py]
  B[Caltrain GTFS<br>Trillium] --> C
  C -->|stops within 320 m of a station,<br>one weekday of trips| D[data/transfers.json<br>data/transfers.js]
  D --> E[src/core.js<br>transfer engine]
  E --> F[src/app.js<br>map, timeline, what-if, leaderboard]
```

1. [`scripts/build_data.py`](scripts/build_data.py) downloads both feeds, picks the services running on the chosen weekday (calendar plus holiday exceptions), and collects every Caltrain arrival and departure by station and direction.
2. A SamTrans stop belongs to a station if it is within 320 m. For each trip it keeps the stop closest to the station, and groups trips by route, direction and station. It drops Broadway, which has no weekday trains.
3. [`src/core.js`](src/core.js) has no DOM code. For each arrival it adds the walking time, binary-searches the first departure you can still reach, and looks at the one just before it: if that left up to 5 minutes before you were ready, it is a near miss. Waits over 60 minutes count as no connection.
4. [`src/app.js`](src/app.js) draws everything as SVG and keeps the view in the URL hash.

The site is plain HTML, CSS and JavaScript with no build step and no backend.

## What is real and what is a model

| Part | Status |
|---|---|
| Bus and train times | Real, from the published GTFS timetables for 9 December 2026 |
| Stop-to-station distance | Real, straight-line distance from the GTFS coordinates |
| Walking time | Estimate: 2 min plus the distance x 1.3 at 70 m per minute. Adjustable |
| Delays | Not modelled. These are scheduled times, so real days are usually worse |
| Schedule shift | A what-if for one stop. Moving a route also moves it at its other stops |
| Ridership | Not used. Every trip counts once, however many people ride it |

## Run it

Requirements: Python 3.10 or newer and Node 18 or newer (Node is only for the tests).

```bash
git clone https://github.com/AIVIETNAM-AIO-felixdoit/near-miss.git
cd near-miss
# open index.html in a browser, or serve the folder:
python -m http.server 8000
```

Rebuild the data from the latest feeds (downloads about 4 MB into `.cache/`):

```bash
python scripts/build_data.py                 # default service day: 2026-12-09
python scripts/build_data.py --date 20270106 # any weekday inside the feeds' date range
```

| Option | Default | Meaning |
|---|---|---|
| `--date` | `20261209` | Service day to model |
| `--samtrans` | download | Folder with an unzipped SamTrans GTFS feed |
| `--caltrain` | download | Folder with an unzipped Caltrain GTFS feed |
| `--out` | `data/transfers.json` | Output; a `.js` copy is written next to it |

There are no API keys or environment variables.

## Tests and results

```bash
npm test
```

| Suite | Tests | What it checks |
|---|---|---|
| [`tests/core.test.js`](tests/core.test.js) | 13 | Catching, near misses, the 60 minute cap, bands, best shift with the 2 minute buffer, train to bus mode, after-midnight times |
| [`tests/data.test.js`](tests/data.test.js) | 4 | The numbers in this README and the video against the shipped data |
| [`tests/test_build_data.py`](tests/test_build_data.py) | 4 | The data build on a tiny hand-made GTFS feed, holiday exceptions, time parsing |

All 21 pass.

Why the 2 minute buffer matters, on route 260 at Belmont:

| Shift | Trips that connect | Average wait | Minutes to spare |
|---|---|---|---|
| Today's schedule | 0 of 20 within 10 min | 29 min | missed by 1 |
| 1 min earlier (lowest raw wait) | 20 of 20 | 0 min | 0, a sprint |
| 3 min earlier (what Near Miss picks) | 20 of 20 | 2 min | 2 |

## Problems I hit

The first version said one night route had an average wait of 12 hours. Morning trains were being matched to the owl bus that runs after midnight. Now a wait over 60 minutes counts as no connection, and train to bus mode only counts trains that arrive while the route is running.

The optimiser had the opposite problem. It only looked at the average wait, so it suggested connections with 0 minutes to spare. Connections with under 2 minutes now get a penalty, which is why it picks 3 minutes earlier for route 260 and not 1 (see the table above).

Two smaller ones: Broadway showed buses but no trains, because it only has weekend service, so stations without weekday trains are now dropped. And the page was blank when opened from disk, because browsers block `fetch` on `file://`, so the build also writes the data as a script file.

Each of these has a test in [`tests/`](tests/).

## Limits

- One weekday of scheduled service. No weekends, no live delays.
- The walking time is a straight-line estimate. Some stops are across a busy street from the platform and take longer.
- SamTrans only. VTA, BART at Millbrae and the shuttles are not included yet.
- A shift is checked at one stop. A real change would need to be checked at every stop of the route.

## Data and credits

- SamTrans schedule: 511 SF Bay open data, GTFS feed version 2026-11-02, downloaded from the [Mobility Database](https://mobilitydatabase.org/feeds/gtfs/mdb-2708) mirror.
- Caltrain schedule: GTFS feed published by [Trillium Transit](https://data.trilliumtransit.com/gtfs/caltrain-ca-us/caltrain-ca-us.zip), version of 13 November 2026.
- Fonts: Archivo and JetBrains Mono from Google Fonts (SIL Open Font License).
- Background research: San Mateo County Civil Grand Jury, 2018-2019, ["Just Missed It!"](https://sanmateo.courts.ca.gov/system/files/samtrans_caltrain.pdf).
- No third-party JavaScript libraries.
- AI tools: the code was written with help from Claude Code (Anthropic). The video voiceover is my own voice, cloned with Chatterbox (Resemble AI). The banner and thumbnail art were generated with ChatGPT image generation (OpenAI).

Code is under the [MIT license](LICENSE).
