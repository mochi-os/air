#!/usr/bin/env python3
# Copyright © 2026 Mochisoft OÜ
# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.

"""The navigation database the Garmin flight decks read, from the FAA's NASR subscription.

    python3 -I -B build.py FOLDER OUT.json [--near LATITUDE LONGITUDE MILES] [--fixes NAME ...]

FOLDER holds the subscription's CSV archives (APT, NAV, FIX and FRQ, whatever they are called), as published at
https://www.faa.gov/air_traffic/flight_info/aeronav/aero_data/NASR_Subscription/. They name people, so they stay out of
git and none of those columns is read. --near keeps only what lies within so many nautical miles of a place, and --fixes
adds fixes further out that its procedures begin at. Angles are written in degrees and lengths in metres.

procedures.json holds approaches read off the charts by hand: the FAA's own coded procedures need an agreement accepted.
"""

import argparse, csv, glob, io, json, math, os, re, sys, zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
FOOT, MILE = 0.3048, 1852.0
EQUATOR, FLATTENING = 6378137.0, 1 / 298.257223563


def geodesic(a, b):
    """Distance in metres and bearing in degrees between two (latitude, longitude) pairs on the ellipsoid (Vincenty)."""
    pole = EQUATOR * (1 - FLATTENING)
    one, two = (math.atan((1 - FLATTENING) * math.tan(math.radians(p[0]))) for p in (a, b))
    across = turn = math.radians(b[1] - a[1])
    for _ in range(200):
        x = math.cos(two) * math.sin(turn)
        y = math.cos(one) * math.sin(two) - math.sin(one) * math.cos(two) * math.cos(turn)
        sine = math.hypot(x, y)
        if sine == 0:
            return 0.0, 0.0
        cosine = math.sin(one) * math.sin(two) + math.cos(one) * math.cos(two) * math.cos(turn)
        angle = math.atan2(sine, cosine)
        lean = math.cos(one) * math.cos(two) * math.sin(turn) / sine
        level = 1 - lean * lean
        middle = cosine - 2 * math.sin(one) * math.sin(two) / level if level else 0.0
        c = FLATTENING / 16 * level * (4 + FLATTENING * (4 - 3 * level))
        before, turn = turn, across + (1 - c) * FLATTENING * lean * (angle + c * sine * (middle + c * cosine * (2 * middle ** 2 - 1)))
        if abs(turn - before) < 1e-12:
            break
    u = level * (EQUATOR ** 2 - pole ** 2) / pole ** 2
    big = 1 + u / 16384 * (4096 + u * (-768 + u * (320 - 175 * u)))
    small = u / 1024 * (256 + u * (-128 + u * (74 - 47 * u)))
    change = small * sine * (middle + small / 4 * (cosine * (2 * middle ** 2 - 1) - small / 6 * middle * (4 * sine ** 2 - 3) * (4 * middle ** 2 - 3)))
    return pole * big * (angle - change), math.degrees(math.atan2(x, y)) % 360


def rows(folder, name):
    """The rows of one of the subscription's CSV files, out of whichever archive holds it."""
    for path in sorted(glob.glob(os.path.join(folder, "**", "*.zip"), recursive=True)):
        with zipfile.ZipFile(path) as archive:
            for entry in archive.namelist():
                if os.path.basename(entry) == name:
                    with archive.open(entry) as raw:
                        yield from csv.DictReader(io.TextIOWrapper(raw, "latin1", newline=""))
                    return
    sys.exit(f"{name}: in none of the archives under {folder}")


number = lambda text: float(text) if text not in (None, "") else None
metres = lambda feet: None if feet is None else round(feet * FOOT, 2)
place = lambda row, latitude="LAT_DECIMAL", longitude="LONG_DECIMAL": (round(float(row[latitude]), 8), round(float(row[longitude]), 8))


def variation(row, value="MAG_VARN", side="MAG_HEMIS"):
    degrees = number(row.get(value)) or 0.0
    return -degrees if row.get(side) == "W" else degrees


def airports(folder, wanted):
    lit = lambda code: code not in ("", "NONE", None)
    out, keys = [], {}
    for row in rows(folder, "APT_BASE.csv"):
        if row["SITE_TYPE_CODE"] not in "AHC" or row["ARPT_STATUS"] != "O" or not wanted(place(row)):
            continue
        latitude, longitude = place(row)
        record = {
            "kind": "heliport" if row["SITE_TYPE_CODE"] == "H" else "airport",
            "identifier": row["ICAO_ID"] or row["ARPT_ID"],
            "region": (row["ICAO_ID"] or "K")[:2] if (row["ICAO_ID"] or "K")[0] != "K" else "K",
            "name": row["ARPT_NAME"],
            "city": row["CITY"],
            "latitude": latitude,
            "longitude": longitude,
            "elevation": metres(number(row["ELEV"]) or 0.0),
            "variation": variation(row),
            "private": row["FACILITY_USE_CODE"] == "PR",
            "runways": [],
            "pads": [],
            "frequencies": [],
            "procedures": [],
        }
        out.append(record)
        keys[row["SITE_NO"], row["SITE_TYPE_CODE"]] = record
        keys.setdefault(("name", row["ARPT_ID"]), record)
    strips = {}
    for row in rows(folder, "APT_RWY.csv"):
        record = keys.get((row["SITE_NO"], row["SITE_TYPE_CODE"]))
        if record is not None:
            strips[row["SITE_NO"], row["SITE_TYPE_CODE"], row["RWY_ID"]] = (record, row, [])
    for row in rows(folder, "APT_RWY_END.csv"):
        strip = strips.get((row["SITE_NO"], row["SITE_TYPE_CODE"], row["RWY_ID"]))
        if strip and row["LAT_DECIMAL"]:
            strip[2].append(row)
    for record, row, ends in strips.values():
        size = {"length": metres(number(row["RWY_LEN"]) or 0.0), "width": metres(number(row["RWY_WIDTH"]) or 0.0), "surface": row["SURFACE_TYPE_CODE"]}
        if len(ends) == 1 or row["RWY_ID"].startswith("H"):
            for end in ends[:1]:
                latitude, longitude = place(end)
                record["pads"].append({"name": row["RWY_ID"], "latitude": latitude, "longitude": longitude, "elevation": metres(number(end["RWY_END_ELEV"])), **size, "approaches": []})
        elif len(ends) == 2:
            made = []
            for end, other in (ends, ends[::-1]):
                moved = number(end.get("DISPLACED_THR_LEN")) or 0.0
                spot = place(end, "LAT_DISPLACED_THR_DECIMAL", "LONG_DISPLACED_THR_DECIMAL") if moved and end.get("LAT_DISPLACED_THR_DECIMAL") else place(end)
                made.append({
                    "name": end["RWY_END_ID"],
                    "latitude": spot[0],
                    "longitude": spot[1],
                    "elevation": metres(number(end.get("DISPLACED_THR_ELEV")) if moved and number(end.get("DISPLACED_THR_ELEV")) is not None else number(end["RWY_END_ELEV"])),
                    "bearing": round(geodesic(place(end), place(other))[1], 4),
                    "displaced": metres(moved),
                    "crossing": metres(number(end["THR_CROSSING_HGT"])),
                    "slope": number(end["VISUAL_GLIDE_PATH_ANGLE"]),
                })
            record["runways"].append({**size, "lit": lit(row["RWY_LGT_CODE"]), "ends": made})
    for row in rows(folder, "FRQ.csv"):
        record = keys.get(("name", row["SERVICED_FACILITY"]))
        value = re.match(r"\d+(\.\d+)?", row["FREQ"])  # some carry a letter or a second channel after the figure
        value = value and float(value.group())
        if record is None or row["FACILITY_TYPE"] == "NAVAID" or value is None or not 108 <= value <= 137:
            continue
        use = row["FACILITY_TYPE"] if row["FACILITY_TYPE"].startswith(("AWOS", "ASOS")) else row["FREQ_USE"]
        use = "AWOS" if row["FACILITY_TYPE"] == "ASOS_AWOS" or use.startswith(("AWOS", "ASOS")) or "AWOS" in row["FREQ_USE"] or "ASOS" in row["FREQ_USE"] else use
        entry = {"use": use, "value": value, "name": row["TOWER_OR_COMM_CALL"] or row["FAC_NAME"]}
        if entry not in record["frequencies"]:
            record["frequencies"].append(entry)
    return out


def beacons(folder, wanted):
    kinds = {"VOR": "vor", "VORTAC": "vor", "VOR/DME": "vor", "NDB": "ndb", "NDB/DME": "ndb", "DME": "dme", "TACAN": "dme"}
    for row in rows(folder, "NAV_BASE.csv"):
        if row["NAV_TYPE"] not in kinds or "SHUTDOWN" in row["NAV_STATUS"] or not wanted(place(row)):
            continue
        latitude, longitude = place(row)
        yield {
            "kind": kinds[row["NAV_TYPE"]],
            "identifier": row["NAV_ID"],
            "region": row["REGION_CODE"],
            "name": row["NAME"],
            "latitude": latitude,
            "longitude": longitude,
            "elevation": metres(number(row["ELEV"]) or 0.0),
            "frequency": number(row["FREQ"]) or 0.0,
            "variation": variation(row, side="MAG_VARN_HEMIS"),
            "ranging": "DME" in row["NAV_TYPE"] or row["NAV_TYPE"] in ("VORTAC", "TACAN"),
        }


def fixes(folder, wanted, names):
    for row in rows(folder, "FIX_BASE.csv"):
        if wanted(place(row)) or row["FIX_ID"] in names:
            latitude, longitude = place(row)
            yield {"identifier": row["FIX_ID"], "region": row["ICAO_REGION_CODE"], "latitude": latitude, "longitude": longitude}


def procedures(book, record, spots):
    """An airport's charted procedures, turned true and metric. A track that is not as printed stops the build."""
    turn, out = book["variation"], []
    for ends in (r["ends"] for r in record["runways"]):
        for end in ends:
            spots["RW" + end["name"]] = (end["latitude"], end["longitude"], end["elevation"])

    def part(p, before, where):
        made = {"path": p["path"], "name": p.get("fix", "")}
        spot = spots.get(p["fix"]) if "fix" in p else None
        if "fix" in p:
            if spot is None:
                sys.exit(f"{where}: no fix {p['fix']}")
            made.update(latitude=spot[0], longitude=spot[1], elevation=spot[2])
        if "printed" in p:
            distance, bearing = geodesic(before, spot)
            course, miles = p["printed"]
            off = (bearing - turn - course + 180) % 360 - 180
            # a course is printed to a degree and a distance to a tenth, and each beginning's variation is its own
            if abs(distance / MILE - miles) > 0.06 or abs(off) > (1.0 if miles < 50 else 2.0):
                sys.exit(f"{where} to {p['fix']}: {bearing - turn:.1f} degrees, {distance / MILE:.2f} NM, printed {course} and {miles}")
            print(f"{where:32} to {p['fix']:6} {(bearing - turn) % 360:6.1f} {distance / MILE:7.2f} NM, printed {course} {miles}")
        if "course" in p:
            made["course"] = (p["course"] + turn) % 360
        for key, scale in (("distance", MILE), ("time", 1)):
            if key in p:
                made[key] = p[key] * scale
        for key in ("turn", "role", "overfly"):
            if key in p:
                made[key] = p[key]
        if "above" in p:
            made["limit"] = {"rule": "above", "altitude": metres(p["above"])}
        return made, spot or before

    def run(parts, where):
        before, list_ = None, []
        for p in parts:
            made, before = part(p, before, where)
            list_.append(made)
        return list_

    for p in book["procedures"]:
        out.append({
            "kind": "approach", "name": p["name"], "runway": p["runway"], "guidance": p["guidance"], "slope": p["slope"],
            "crossing": metres(p["crossing"]), "vertical": p.get("vertical", False), "minimum": metres(p["minimum"]),
            "transitions": [{"name": t["name"], "parts": run(t["parts"], f"{p['name']} {t['name']}")} for t in p["transitions"]],
            "parts": run(p["parts"], p["name"]), "missed": run(p["missed"], p["name"] + " missed"),
        })
    return out


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("folder")
    parser.add_argument("out")
    parser.add_argument("--near", nargs=3, type=float, metavar=("LATITUDE", "LONGITUDE", "MILES"))
    parser.add_argument("--fixes", nargs="*", default=[])
    options = parser.parse_args()
    wanted = (lambda p: True) if not options.near else (lambda p: geodesic(options.near[:2], p)[0] <= options.near[2] * MILE)
    effective = next(rows(options.folder, "APT_BASE.csv"))["EFF_DATE"].replace("/", "-")
    result = {
        "origin": "Federal Aviation Administration, NASR subscription and terminal procedures",
        "effective": effective,
        "airports": sorted(airports(options.folder, wanted), key=lambda r: (r["identifier"], r["latitude"], r["longitude"])),
        "beacons": sorted(beacons(options.folder, wanted), key=lambda r: (r["identifier"], r["kind"], r["latitude"], r["longitude"])),
        "fixes": sorted(fixes(options.folder, wanted, options.fixes), key=lambda r: (r["identifier"], r["latitude"], r["longitude"])),
    }
    book = json.load(open(os.path.join(HERE, "procedures.json")))["airports"]
    for record in result["airports"]:
        if record["identifier"] in book:
            centre = (record["latitude"], record["longitude"])
            spots = {}
            # the nearest of each name: five letters are unique only within a region
            for r in sorted(result["fixes"] + result["beacons"], key=lambda r: -geodesic(centre, (r["latitude"], r["longitude"]))[0]):
                spots[r["identifier"]] = (r["latitude"], r["longitude"], r.get("elevation", 0.0))
            record["procedures"] = procedures(book[record["identifier"]], record, spots)
            record["frequencies"] += book[record["identifier"]].get("frequencies", [])
    for name in options.fixes:
        if not any(r["identifier"] == name for r in result["fixes"]):
            sys.exit(f"no fix {name}")
    text = json.dumps(result, ensure_ascii=False, indent=1 if options.near else None) + "\n"
    with open(options.out, "w", encoding="utf-8") as file:
        file.write(text)
    print(f"{len(result['airports'])} airports, {len(result['beacons'])} beacons, {len(result['fixes'])} fixes, {len(text):,} bytes, effective {effective}")


if __name__ == "__main__":
    main()
