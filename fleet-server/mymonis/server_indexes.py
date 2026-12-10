"""Server-only query indexes. Never send these extra indexes to old myBus clients."""
import shutil,sqlite3
from pathlib import Path
def build(root):
 root=Path(root);source=root/'data/mybus-monis.sqlite'
 if source.stat().st_size<10000000:return
 target=root/'data/mybus-monis-server.sqlite';shutil.copy2(source,target)
 with sqlite3.connect(target) as db:
  db.executescript('CREATE INDEX IF NOT EXISTS api_departures ON odjazdy(bus_stop_id,typ_dnia); CREATE INDEX IF NOT EXISTS build_calendar_groups ON odjazdy(typ_dnia); CREATE INDEX IF NOT EXISTS api_variants ON kierunki(numer,war_trasy); CREATE INDEX IF NOT EXISTS api_calendar ON kalendarz(dt_kal);')
