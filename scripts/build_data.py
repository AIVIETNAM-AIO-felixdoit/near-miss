"""Build data/transfers.json from the SamTrans and Caltrain GTFS feeds.

Usage:
    python scripts/build_data.py [--date YYYYMMDD] [--samtrans DIR] [--caltrain DIR]

DIR is an unzipped GTFS folder. If a folder is not given, the feed is
downloaded into .cache/ first.
"""
from __future__ import annotations

import argparse
import csv
import io
import json
import math
import statistics
import sys
import urllib.request
import zipfile
from collections import Counter, defaultdict
from datetime import date, datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
CACHE = ROOT / ".cache"
OUT = ROOT / "data" / "transfers.json"

FEEDS = {
    "samtrans": "https://files.mobilitydatabase.org/mdb-2708/latest.zip",
    "caltrain": "https://data.trilliumtransit.com/gtfs/caltrain-ca-us/caltrain-ca-us.zip",
}

# A SamTrans stop counts as "at" a Caltrain station when it is this close.
NEAR_METERS = 320
# Walking pace used for the default transfer time, plus a fixed allowance
# for crossing to the platform / finding the bus bay.
WALK_M_PER_MIN = 70
PLATFORM_MIN = 2
# Ignore route/station pairs with fewer trips than this in a day.
MIN_TRIPS = 3


def read_csv(folder: Path, name: str):
    with open(folder / name, newline="", encoding="utf-8-sig") as f:
        yield from csv.DictReader(f)


def fetch(name: str) -> Path:
    target = CACHE / name
    if (target / "stop_times.txt").exists():
        return target
    target.mkdir(parents=True, exist_ok=True)
    print(f"downloading {name} feed...", file=sys.stderr)
    with urllib.request.urlopen(FEEDS[name], timeout=120) as r:
        data = r.read()
    zipfile.ZipFile(io.BytesIO(data)).extractall(target)
    return target


def to_min(hms: str) -> int | None:
    if not hms:
        return None
    h, m, s = (int(x) for x in hms.strip().split(":"))
    return h * 60 + m + (1 if s >= 30 else 0)


def haversine(lat1, lon1, lat2, lon2) -> float:
    r = 6371000.0
    p1, p2 = math.radians(lat1), math.radians(lat2)
    dp = p2 - p1
    dl = math.radians(lon2 - lon1)
    a = math.sin(dp / 2) ** 2 + math.cos(p1) * math.cos(p2) * math.sin(dl / 2) ** 2
    return 2 * r * math.asin(math.sqrt(a))


def active_services(folder: Path, day: date) -> set[str]:
    ymd = day.strftime("%Y%m%d")
    weekday = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"][day.weekday()]
    active = set()
    if (folder / "calendar.txt").exists():
        for row in read_csv(folder, "calendar.txt"):
            if row["start_date"] <= ymd <= row["end_date"] and row[weekday] == "1":
                active.add(row["service_id"])
    if (folder / "calendar_dates.txt").exists():
        for row in read_csv(folder, "calendar_dates.txt"):
            if row["date"] != ymd:
                continue
            if row["exception_type"] == "1":
                active.add(row["service_id"])
            elif row["exception_type"] == "2":
                active.discard(row["service_id"])
    return active


def feed_info(folder: Path) -> dict:
    try:
        row = next(read_csv(folder, "feed_info.txt"))
    except (FileNotFoundError, StopIteration):
        return {}
    return {
        "publisher": row.get("feed_publisher_name", ""),
        "version": row.get("feed_version", ""),
        "start": row.get("feed_start_date", ""),
        "end": row.get("feed_end_date", ""),
    }


def simplify(points, tolerance):
    """Ramer-Douglas-Peucker on (lat, lon) pairs."""
    if len(points) < 3:
        return points

    def dist(p, a, b):
        (y, x), (y1, x1), (y2, x2) = p, a, b
        dx, dy = x2 - x1, y2 - y1
        if dx == 0 and dy == 0:
            return math.hypot(x - x1, y - y1)
        t = max(0, min(1, ((x - x1) * dx + (y - y1) * dy) / (dx * dx + dy * dy)))
        return math.hypot(x - (x1 + t * dx), y - (y1 + t * dy))

    keep = [False] * len(points)
    keep[0] = keep[-1] = True
    stack = [(0, len(points) - 1)]
    while stack:
        i, j = stack.pop()
        best, idx = 0.0, -1
        for k in range(i + 1, j):
            d = dist(points[k], points[i], points[j])
            if d > best:
                best, idx = d, k
        if best > tolerance and idx > 0:
            keep[idx] = True
            stack += [(i, idx), (idx, j)]
    return [p for p, k in zip(points, keep) if k]


def build_caltrain(folder: Path, day: date):
    services = active_services(folder, day)
    route_name = {r["route_id"]: r["route_short_name"] for r in read_csv(folder, "routes.txt")}
    stations, parent_of = {}, {}
    for s in read_csv(folder, "stops.txt"):
        if s.get("location_type") == "1":
            stations[s["stop_id"]] = {
                "id": s["stop_id"],
                "name": s["stop_name"].replace(" Caltrain Station", "").replace(" Station", "").strip(),
                "lat": float(s["stop_lat"]),
                "lon": float(s["stop_lon"]),
            }
        elif s.get("parent_station"):
            parent_of[s["stop_id"]] = s["parent_station"]

    trips = {}
    for t in read_csv(folder, "trips.txt"):
        if t["service_id"] in services:
            kind = route_name.get(t["route_id"], "")
            kind = "Local" if kind.startswith("Local") else kind
            trips[t["trip_id"]] = {
                "num": t.get("trip_short_name") or t["trip_id"],
                "dir": "nb" if t["direction_id"] == "0" else "sb",
                "kind": kind,
                "shape": t.get("shape_id", ""),
            }

    by_trip = defaultdict(list)
    for st in read_csv(folder, "stop_times.txt"):
        if st["trip_id"] in trips:
            by_trip[st["trip_id"]].append(st)

    trains = defaultdict(lambda: {"nb": [], "sb": []})
    for trip_id, rows in by_trip.items():
        rows.sort(key=lambda r: int(r["stop_sequence"]))
        info = trips[trip_id]
        for i, r in enumerate(rows):
            sid = parent_of.get(r["stop_id"], r["stop_id"])
            if sid not in stations:
                continue
            arr = to_min(r["arrival_time"]) if i > 0 and r.get("drop_off_type", "0") != "1" else None
            dep = to_min(r["departure_time"]) if i < len(rows) - 1 and r.get("pickup_type", "0") != "1" else None
            if arr is None and dep is None:
                continue
            trains[sid][info["dir"]].append({"num": info["num"], "kind": info["kind"], "arr": arr, "dep": dep})

    for sid in trains:
        for d in ("nb", "sb"):
            trains[sid][d].sort(key=lambda x: (x["dep"] if x["dep"] is not None else x["arr"]))

    # The longest shape gives the SF to San Jose line for the map.
    shapes = defaultdict(list)
    for row in read_csv(folder, "shapes.txt"):
        shapes[row["shape_id"]].append((int(row["shape_pt_sequence"]), float(row["shape_pt_lat"]), float(row["shape_pt_lon"])))
    line = []
    if shapes:
        def span(pts):
            lats = [p[1] for p in pts]
            return max(lats) - min(lats)
        longest = max(shapes.values(), key=span)
        longest.sort()
        line = simplify([(p[1], p[2]) for p in longest], 0.0004)
        line = [[round(a, 5), round(b, 5)] for a, b in line]

    return stations, trains, line


def build_samtrans(folder: Path, day: date, stations: dict):
    services = active_services(folder, day)
    routes = {r["route_id"]: r for r in read_csv(folder, "routes.txt")}

    near = {}  # bus stop id -> (station id, meters, stop name)
    for s in read_csv(folder, "stops.txt"):
        if s.get("location_type", "0") not in ("", "0"):
            continue
        lat, lon = float(s["stop_lat"]), float(s["stop_lon"])
        best = None
        for st in stations.values():
            d = haversine(lat, lon, st["lat"], st["lon"])
            if d <= NEAR_METERS and (best is None or d < best[1]):
                best = (st["id"], d, s["stop_name"])
        if best:
            near[s["stop_id"]] = best

    trips = {}
    for t in read_csv(folder, "trips.txt"):
        if t["service_id"] in services:
            trips[t["trip_id"]] = t

    hits = defaultdict(list)
    max_seq = Counter()
    min_seq = defaultdict(lambda: 10**9)
    for st in read_csv(folder, "stop_times.txt"):
        tid = st["trip_id"]
        if tid not in trips:
            continue
        seq = int(st["stop_sequence"])
        max_seq[tid] = max(max_seq[tid], seq)
        min_seq[tid] = min(min_seq[tid], seq)
        if st["stop_id"] in near:
            hits[tid].append((seq, st))

    pairs = defaultdict(lambda: {"arrivals": [], "departures": [], "dists": [], "stops": Counter(), "headsigns": Counter()})
    for tid, rows in hits.items():
        trip = trips[tid]
        # One stop per station per trip: the closest one.
        per_station = {}
        for seq, st in rows:
            sid, d, name = near[st["stop_id"]]
            if sid not in per_station or d < per_station[sid][1]:
                per_station[sid] = (seq, d, name, st)
        for sid, (seq, d, name, st) in per_station.items():
            key = (trip["route_id"], trip.get("direction_id", "0"), sid)
            p = pairs[key]
            is_first = seq <= min_seq[tid]
            is_last = seq >= max_seq[tid]
            if not is_first and st.get("drop_off_type", "0") != "1":
                p["arrivals"].append(to_min(st["arrival_time"]))
            if not is_last and st.get("pickup_type", "0") != "1":
                p["departures"].append(to_min(st["departure_time"]))
            p["dists"].append(d)
            p["stops"][name] += 1
            p["headsigns"][trip.get("trip_headsign", "")] += 1

    out = []
    for (route_id, dir_id, sid), p in pairs.items():
        if max(len(p["arrivals"]), len(p["departures"])) < MIN_TRIPS:
            continue
        r = routes.get(route_id, {})
        dist = statistics.median(p["dists"])
        out.append({
            "station": sid,
            "route": r.get("route_short_name") or route_id,
            "routeName": r.get("route_long_name", ""),
            "dir": dir_id,
            "headsign": p["headsigns"].most_common(1)[0][0].strip(),
            "stop": p["stops"].most_common(1)[0][0],
            "dist": round(dist),
            "walk": PLATFORM_MIN + math.ceil(dist * 1.3 / WALK_M_PER_MIN),
            "arrivals": sorted(x for x in p["arrivals"] if x is not None),
            "departures": sorted(x for x in p["departures"] if x is not None),
        })
    out.sort(key=lambda x: (x["station"], natural(x["route"]), x["dir"]))
    return out


def natural(s: str):
    return (0, int(s), "") if s.isdigit() else (1, 0, s)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--date", default="20261209", help="service day to model (a regular weekday)")
    ap.add_argument("--samtrans", type=Path)
    ap.add_argument("--caltrain", type=Path)
    ap.add_argument("--out", type=Path, default=OUT)
    args = ap.parse_args(argv)

    day = datetime.strptime(args.date, "%Y%m%d").date()
    st_dir = args.samtrans or fetch("samtrans")
    ct_dir = args.caltrain or fetch("caltrain")

    stations, trains, line = build_caltrain(ct_dir, day)
    # Only stations that have weekday trains (Broadway is weekend-only).
    served = {k: v for k, v in stations.items() if trains[k]["nb"] or trains[k]["sb"]}
    pairs = build_samtrans(st_dir, day, served)

    used = sorted({p["station"] for p in pairs}, key=lambda s: -stations[s]["lat"])
    out = {
        "serviceDate": day.isoformat(),
        "feeds": {"samtrans": feed_info(st_dir), "caltrain": feed_info(ct_dir)},
        "nearMeters": NEAR_METERS,
        "stations": [dict(stations[s], trains=trains[s]) for s in used],
        "allStations": [
            {"id": s["id"], "name": s["name"], "lat": s["lat"], "lon": s["lon"]}
            for s in sorted(stations.values(), key=lambda s: -s["lat"])
        ],
        "line": line,
        "pairs": pairs,
    }
    args.out.parent.mkdir(parents=True, exist_ok=True)
    blob = json.dumps(out, separators=(",", ":"))
    args.out.write_text(blob, encoding="utf-8")
    # Same data as a script, so index.html also works when opened from disk.
    args.out.with_suffix(".js").write_text(f"window.NEAR_MISS_DATA={blob};\n", encoding="utf-8")
    n_arr = sum(len(p["arrivals"]) for p in pairs)
    print(f"{len(used)} stations, {len(pairs)} route/station pairs, {n_arr} bus arrivals -> {args.out}", file=sys.stderr)


if __name__ == "__main__":
    main()
