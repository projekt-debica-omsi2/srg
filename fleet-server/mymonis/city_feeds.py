"""Public city feeds; preserve separate source stop identities."""
try:from .import_region_gtfs import import_region
except ImportError:from import_region_gtfs import import_region
CITY_FEEDS={
 'KRKT':dict(url='https://gtfs.ztp.krakow.pl/GTFS_KRK_T.zip',base=200000,span=100000,name='Tramwaje Kraków',license='CC BY 4.0; ZTP Kraków'),
 'TARNOW':dict(url='https://api.zbiorkom.live/api6-open/tarnow/gtfs/default',base=6000000,name='MPK Tarnów',prefix='Tarnów',license='MIT; zbiorkom.live'),
 'KRKA':dict(url='https://gtfs.ztp.krakow.pl/GTFS_KRK_A.zip',base=7000000,name='MPK Kraków',prefix='Kraków',license='CC BY 4.0; ZTP Kraków'),
 'KRKM':dict(url='https://gtfs.ztp.krakow.pl/GTFS_KRK_M.zip',base=8000000,name='Mobilis Kraków',prefix='Kraków',license='CC BY 4.0; ZTP Kraków'),
 'WAW':dict(url='https://mkuran.pl/gtfs/warsaw.zip',base=1000000,name='Warszawski Transport Publiczny',prefix='Warszawa',license='ZTM Warszawa, Mikołaj Kuranowski; ODbL OpenStreetMap; attributions.txt'),
}
def import_city(path,source,today=None):
 cfg=CITY_FEEDS[source]
 def operator(t,r,a):return a.get('agency_name') or cfg['name']
 def line(t,r,a):return r.get('route_short_name') or r['route_id']
 result=import_region(path,source,cfg['base'],operator,line,today,bbox=None,route_types=None if source in ('WAW','KRKT') else {'3',*map(str,range(700,717))},days=60,coalesce=True,id_span=cfg.get('span',900000))
 result.update(sourceUrl=cfg['url'],license=cfg['license'])
 return result
