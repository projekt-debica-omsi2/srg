"""Build the Android starter from a published, immutable Wszystko database."""
from contextlib import closing
import argparse
import gzip
import json
from pathlib import Path
import sqlite3


def build(root, output):
    folder = json.loads((root / "wszystko-active.json").read_text(encoding="utf-8"))["directory"]
    source = (root / folder / "data/mybus-combined.sqlite").resolve(strict=True)
    if source.parents[2] != root.resolve():
        raise ValueError("Invalid catalog pointer")
    output.parent.mkdir(exist_ok=True, parents=True)
    with closing(sqlite3.connect(":memory:", uri=True)) as db:
        db.execute("PRAGMA temp_store=MEMORY")
        db.execute("ATTACH DATABASE ? AS src", (source.as_uri() + "?mode=ro&immutable=1",))
        for (ddl,) in db.execute("SELECT sql FROM src.sqlite_master WHERE type='table' AND name NOT LIKE 'sqlite_%'").fetchall():
            db.execute(ddl)
        for t in ("wersje","cfg","dni","kalendarz","android_metadata","ulice","uwagi","punkty"):
            db.execute(f"INSERT INTO main.{t} SELECT * FROM src.{t}")
        # Preserve local & coach routes in full, plus trains serving either hub.
        stops = dict(db.execute("SELECT id,nazwa FROM src.przystanki"))
        hubs = {i for i, name in stops.items() if (name or "").casefold().startswith(("dębica","rzeszów"))}
        routes = set(db.execute("SELECT line,variant FROM src.srg_city_routes WHERE city IN ('Dębica','Rzeszów','Dalekobieżne')"))
        selected = set()
        for row in db.execute("SELECT * FROM src.kierunki"):
            ids = {int(p) for p in (row[6] or "").split(",") if p.strip().isdigit()}
            if (row[0], row[1]) not in routes and not ids.intersection(hubs):
                continue
            db.execute("INSERT INTO main.kierunki VALUES(" + ",".join("?"*len(row)) + ")", row)
            selected.update(ids)
        if not selected or not hubs:
            raise ValueError("No matching stops")
        db.execute("CREATE TEMP TABLE ids(id INTEGER PRIMARY KEY)")
        db.executemany("INSERT INTO ids VALUES(?)", ((x,) for x in selected))
        db.execute("INSERT INTO main.przystanki SELECT s.* FROM src.przystanki s JOIN ids ON ids.id=s.id")
        db.execute("INSERT INTO main.srg_source_ids SELECT s.* FROM src.srg_source_ids s JOIN ids ON ids.id=s.combined_id")
        db.execute("INSERT INTO main.srg_stop_links SELECT s.* FROM src.srg_stop_links s JOIN ids ON ids.id=s.mks_id")
        db.execute("CREATE INDEX route_idx ON kierunki(numer,war_trasy)")
        db.execute("INSERT INTO main.srg_city_routes SELECT s.* FROM src.srg_city_routes s WHERE EXISTS (SELECT 1 FROM main.kierunki k WHERE k.numer=s.line AND k.war_trasy=s.variant)")
        # Drop foreign departures, even at shared stops. One sequential scan.
        db.execute("""INSERT INTO main.odjazdy SELECT o.* FROM src.odjazdy o
                      WHERE o.bus_stop_id IN ids AND EXISTS
                      (SELECT 1 FROM main.kierunki k WHERE k.numer=o.numer_lini AND k.war_trasy=o.war_trasy)""")
        db.execute("CREATE INDEX stop_idx ON odjazdy(bus_stop_id,typ_dnia)")
        db.execute("CREATE INDEX variant_idx ON kierunki(war_trasy)")
        db.execute("CREATE INDEX city_idx ON srg_city_routes(line,variant)")
        db.execute("CREATE TABLE srg_mobile_seed AS SELECT id_wersja AS original FROM wersje")
        db.execute("UPDATE wersje SET id_wersja=0")
        db.commit()
        for t in ["przystanki","kierunki","odjazdy"]:
            print(t, db.execute(f"SELECT count(*) FROM main.{t}").fetchone()[0], flush=True)
        for city,n in db.execute("SELECT city,count(*) FROM main.srg_city_routes GROUP BY city"):
            print(city,n)
        for pattern in ("MPK %","PKS %","MONIS%","FlixBus%","1"):
            assert db.execute("SELECT 1 FROM main.odjazdy WHERE rtrim(numer_lini) LIKE ? LIMIT 1",(pattern,)).fetchone(), pattern
        assert db.execute("PRAGMA main.quick_check").fetchone()[0] == "ok"
        payload = db.serialize(name="main")
        tmp = output.with_suffix(".tmp")
        tmp.write_bytes(gzip.compress(payload,compresslevel=5,mtime=0))
        print("bytes",len(payload),"gz",tmp.stat().st_size)
        tmp.replace(output)


if __name__ == "__main__":
    cli = argparse.ArgumentParser()
    cli.add_argument("root",type=Path)
    cli.add_argument("output",type=Path)
    args = cli.parse_args()
    build(args.root,args.output)
