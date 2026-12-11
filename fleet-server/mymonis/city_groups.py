"""City tabs are presentation filters; journeys keep a shared transfer graph."""
CITIES={'WAW':'Warszawa','MPK':'Rzeszów','PKS':'Rzeszów','KRKT':'Kraków','KRKA':'Kraków','KRKM':'Kraków','TARNOW':'Tarnów','KMLB':'Małopolska','PKP':'Kolej','FLIX':'Dalekobieżne'}
def city(trip):return CITIES.get(trip.get('source'),'Dębica')
def build_table(db,network,lines):
 db.execute('CREATE TABLE IF NOT EXISTS SRG_CITY_ROUTES(city TEXT,line TEXT,variant TEXT,PRIMARY KEY(city,line,variant))')
 rows={(city(t),lines[t['_line']],t['_pattern']) for t in network.trips}
 db.executemany('INSERT OR IGNORE INTO SRG_CITY_ROUTES VALUES(?,?,?)',rows)
 # Keep only exported variants. Never derive city identity from a stop name.
 db.execute('CREATE INDEX _build_city_lookup ON kierunki(numer,war_trasy)')
 db.execute('DELETE FROM SRG_CITY_ROUTES WHERE NOT EXISTS (SELECT 1 FROM kierunki k WHERE k.numer=SRG_CITY_ROUTES.line AND k.war_trasy=SRG_CITY_ROUTES.variant)')
 db.execute('DROP INDEX _build_city_lookup')
