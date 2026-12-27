"""Reproduce the SRG offline bus graph from the same OSM PBF as build_map.py.

Run with Python and pyosmium, optionally passing --pbf, --map and --output.
Coordinates serve only to validate the existing asset. Connectivity uses the
original OSM node references, so bridges and rounded coordinates stay distinct.
"""
import argparse
from array import array
from collections import Counter
import json
from pathlib import Path
import sys
from tempfile import NamedTemporaryFile

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "app/src/main/assets"
LOCAL = ROOT.parent / "diagnostyka-omsi"
sys.path.insert(0, str(LOCAL / "video-tools"))
import osmium


# Keep this set identical to fleet-server/build_map.py. Filter for routing
# *after* verifying each road and advancing the original road index.
ROADS = set("""motorway motorway_link trunk trunk_link primary primary_link
 secondary secondary_link tertiary tertiary_link residential unclassified
 living_street service""".split())
ALLOWED = {"yes", "designated", "public", "permissive", "official", "bus", "psv"}
MODES = ("bus", "psv", "motor_vehicle", "vehicle", "access")


class BusWays(osmium.SimpleHandler):
    """Keep station connectors actually used by public transport."""

    def __init__(self):
        super().__init__()
        self.ids = set()

    def relation(self, rel):
        if rel.tags.get("route") in ("bus", "trolleybus", "coach"):
            self.ids.update(m.ref for m in rel.members if m.type == "w")


def direction(tags):
    """Return a bus direction flag, or None for a restricted/indeterminate way."""
    if tags.get("access") == "private" or tags.get("area") == "yes":
        return None
    access = next((tags[k] for k in MODES if k in tags), "yes")
    if access not in ALLOWED:
        return None

    default = "yes" if (tags.get("junction") == "roundabout"
                        or tags["highway"] == "motorway") else "no"
    value = tags.get("oneway:bus", tags.get("oneway:psv", tags.get("oneway", default)))
    forward = value in ("yes", "true", "1", "no", "false", "0")
    backward = value in ("-1", "reverse", "no", "false", "0")
    for mode in MODES:
        if mode + ":forward" in tags:
            forward = forward and tags[mode + ":forward"] in ALLOWED
            break
    for mode in MODES:
        if mode + ":backward" in tags:
            backward = backward and tags[mode + ":backward"] in ALLOWED
            break
    return int(forward) - int(backward) if forward or backward else None


def station_link(way_id, tags, bus_ways):
    service = tags.get("service")
    if service in ("parking_aisle", "driveway", "drive-through", "emergency_access"):
        return False
    if way_id in bus_ways or service in ("bus", "busway", "bus_stop", "psv"):
        return True
    if any(tags.get(k) in ALLOWED for k in ("bus", "psv")):
        return True
    name = tags.get("name", "").casefold()
    return any(s in name for s in ("dworzec autobus", "dworzec pks", "pętla autobus"))


class Network(osmium.SimpleHandler):
    def __init__(self, path, bus_ways):
        super().__init__()
        # Decode one road at a time instead of holding millions of Python
        # coordinate objects in addition to the PBF location index.
        self.data = path.read_text(encoding="utf-8")
        self.pos = self.data.index('"roads":[') + len('"roads":[')
        self.decoder = json.JSONDecoder()
        self.count = self.points = 0
        self.bus_ways = bus_ways
        self.refs = array("Q")
        self.rows = []
        self.seen = set()
        self.shared = set()
        self.stats = Counter()

    def way(self, way):
        kind = way.tags.get("highway")
        if kind not in ROADS or len(way.nodes) < 2:
            return
        try:
            points = [[round(n.lat, 6), round(n.lon, 6)] for n in way.nodes]
        except osmium.InvalidLocationError:
            return
        idx = self.count
        if idx:
            if self.data[self.pos] != ",":
                raise ValueError(f"Missing map road {idx}, OSM way {way.id}")
            self.pos += 1
        row, self.pos = self.decoder.raw_decode(self.data, self.pos)
        if row != [kind, way.tags.get("name", ""), points]:
            raise ValueError(f"Map/PBF mismatch at road {idx}, OSM way {way.id}")
        self.count += 1
        self.points += len(points)

        tags = dict(way.tags)
        flag = direction(tags)
        if flag is None:
            return
        if kind == "service" and not station_link(way.id, tags, self.bus_ways):
            return
        refs = [node.ref for node in way.nodes]
        # Repeated points on the same road (notably closed roundabouts)
        # do not constitute a junction with a different road.
        unique = set(refs)
        self.shared.update(unique.intersection(self.seen))
        self.seen.update(unique)
        self.rows.append((idx, flag, len(self.refs), len(refs)))
        self.refs.extend(refs)
        self.stats[flag] += 1
        self.stats[kind] += 1
        if tags.get("junction") == "roundabout":
            self.stats["roundabouts"] += 1

    def write(self, output):
        if not self.count or not self.rows or self.data[self.pos] != "]":
            raise ValueError("Incomplete map/PBF match, output not changed")
        self.data = None
        self.seen.clear()
        ids = {}
        for _, _, start, size in self.rows:
            for ref in (self.refs[start], self.refs[start + size - 1]):
                ids.setdefault(ref, len(ids))
        for ref in self.refs:
            if ref in self.shared:
                ids.setdefault(ref, len(ids))
        pairs = 0
        tmp = None
        try:
            with NamedTemporaryFile("w", dir=output.parent, delete=False, encoding="ascii") as f:
                tmp = Path(f.name)
                f.write(f'window.SRGRoadLinks={{"count":{self.count},"nodes":{len(ids)},"edges":[')
                for number, (idx, flag, start, size) in enumerate(self.rows):
                    end = start + size - 1
                    edge = [idx, flag, ids[self.refs[start]], ids[self.refs[end]]]
                    for j in range(start + 1, end):
                        ref = self.refs[j]
                        if ref in self.shared:
                            edge.extend((j - start, ids[ref]))
                            pairs += 1
                    if number:
                        f.write(",")
                    f.write("[" + ",".join(map(str, edge)) + "]")
                f.write("]};\n")
            tmp.replace(output)
        finally:
            if tmp is not None:
                tmp.unlink(missing_ok=True)
        print("Matched roads", self.count, "points", self.points, "routed", len(self.rows),
              "nodes", len(ids), "internal junction pairs", pairs, "bytes", output.stat().st_size)
        print(dict(self.stats))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--pbf", type=Path, default=LOCAL / "map-offline/podkarpackie.osm.pbf")
    parser.add_argument("--map", type=Path, default=ASSETS / "offline-roads.js")
    parser.add_argument("--output", type=Path, default=ASSETS / "road-links.js")
    args = parser.parse_args()
    if args.output.resolve() in (args.map.resolve(), args.pbf.resolve()):
        parser.error("Output must be separate from both inputs")
    bus = BusWays()
    bus.apply_file(str(args.pbf))
    network = Network(args.map, bus.ids)
    network.apply_file(str(args.pbf), locations=True, idx="flex_mem")
    network.write(args.output)


if __name__ == "__main__":
    main()
