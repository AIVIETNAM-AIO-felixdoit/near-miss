"""Run with: python -m unittest discover tests"""
import json
import sys
import tempfile
import unittest
from datetime import date
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "scripts"))
import build_data as bd  # noqa: E402


def write(folder: Path, name: str, rows: list[str]):
    (folder / name).write_text("\n".join(rows) + "\n", encoding="utf-8")


def make_feeds(root: Path):
    ct = root / "ct"
    st = root / "st"
    ct.mkdir()
    st.mkdir()
    # Caltrain: one station with two platforms, one northbound train calling there.
    write(ct, "routes.txt", ["route_id,route_short_name", "L,Local Weekday"])
    write(ct, "calendar.txt", ["service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date",
                               "WK,1,1,1,1,1,0,0,20260101,20271231"])
    write(ct, "calendar_dates.txt", ["service_id,date,exception_type", "WK,20261225,2"])
    write(ct, "stops.txt", ["stop_id,stop_name,stop_lat,stop_lon,location_type,parent_station",
                            "belmont,Belmont Station,37.52133,-122.2763,1,",
                            "b_nb,Belmont NB,37.52133,-122.2763,0,belmont",
                            "far,Far Station,37.70,-122.40,1,",
                            "far_nb,Far NB,37.70,-122.40,0,far"])
    write(ct, "trips.txt", ["route_id,service_id,trip_id,trip_short_name,direction_id,shape_id",
                            "L,WK,t1,106,0,s1"])
    write(ct, "stop_times.txt", ["trip_id,arrival_time,departure_time,stop_id,stop_sequence",
                                 "t1,07:01:00,07:01:00,b_nb,1",
                                 "t1,07:30:00,07:30:00,far_nb,2"])
    write(ct, "shapes.txt", ["shape_id,shape_pt_lat,shape_pt_lon,shape_pt_sequence",
                             "s1,37.52,-122.27,1", "s1,37.60,-122.33,2", "s1,37.70,-122.40,3"])
    # SamTrans: one stop 100 m from Belmont, one stop far away. Three weekday trips.
    write(st, "routes.txt", ["route_id,route_short_name,route_long_name", "260,260,San Carlos Caltrain - Carlmont Village"])
    write(st, "calendar.txt", ["service_id,monday,tuesday,wednesday,thursday,friday,saturday,sunday,start_date,end_date",
                               "B,1,1,1,1,1,0,0,20260101,20271231"])
    write(st, "stops.txt", ["stop_id,stop_name,stop_lat,stop_lon,location_type",
                            "near,Ralston Ave & Old County Rd,37.5222,-122.2763,0",
                            "away,Somewhere Else,37.54,-122.30,0"])
    rows = ["trip_id,arrival_time,departure_time,stop_id,stop_sequence"]
    trips = ["route_id,service_id,trip_id,trip_headsign,direction_id"]
    for i, hhmm in enumerate(["06:57", "07:27", "07:57"]):
        trips.append(f"260,B,b{i},San Carlos Caltrain,0")
        rows.append(f"b{i},06:00:00,06:00:00,away,1")
        rows.append(f"b{i},{hhmm}:00,{hhmm}:00,near,2")
        rows.append(f"b{i},08:30:00,08:30:00,away,3")
    write(st, "trips.txt", trips)
    write(st, "stop_times.txt", rows)
    return st, ct


class BuildDataTest(unittest.TestCase):
    def test_end_to_end(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            st, ct = make_feeds(root)
            out = root / "out.json"
            bd.main(["--date", "20261209", "--samtrans", str(st), "--caltrain", str(ct), "--out", str(out)])
            data = json.loads(out.read_text())
            self.assertEqual([s["id"] for s in data["stations"]], ["belmont"])
            self.assertTrue((root / "out.js").read_text().startswith("window.NEAR_MISS_DATA="))
            belmont = data["stations"][0]
            self.assertEqual(belmont["trains"]["nb"][0]["dep"], 7 * 60 + 1)
            self.assertIsNone(belmont["trains"]["nb"][0]["arr"])  # first stop: no arrival
            [pair] = data["pairs"]
            self.assertEqual(pair["route"], "260")
            self.assertEqual(pair["arrivals"], [417, 447, 477])
            self.assertEqual(pair["departures"], [417, 447, 477])
            self.assertLess(pair["dist"], 150)
            self.assertGreaterEqual(pair["walk"], 3)

    def test_holiday_removes_service(self):
        with tempfile.TemporaryDirectory() as tmp:
            _, ct = make_feeds(Path(tmp))
            self.assertIn("WK", bd.active_services(ct, date(2026, 12, 9)))
            self.assertNotIn("WK", bd.active_services(ct, date(2026, 12, 25)))
            self.assertNotIn("WK", bd.active_services(ct, date(2026, 12, 12)))  # Saturday

    def test_time_parsing_handles_after_midnight(self):
        self.assertEqual(bd.to_min("25:10:00"), 25 * 60 + 10)
        self.assertEqual(bd.to_min("07:01:40"), 7 * 60 + 2)
        self.assertIsNone(bd.to_min(""))

    def test_haversine(self):
        # One degree of latitude is about 111 km.
        self.assertAlmostEqual(bd.haversine(37, -122, 38, -122) / 1000, 111.2, delta=0.5)


if __name__ == "__main__":
    unittest.main()
