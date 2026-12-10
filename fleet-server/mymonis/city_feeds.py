"""Public city feeds; preserve separate source stop identities."""
try:from .import_region_gtfs import import_region
except ImportError:from import_region_gtfs import import_region
CITY_FEEDS={
 'TARNOW':dict(url='https://api.zbiorkom.live/api6-open/tarnow/gtfs/default',base=6000000,name='MPK Tarnów',prefix='Tarnów',license='MIT; zbiorkom.live'),
 'KRKA':dict(url='https://gtfs.ztp.krakow.pl/GTFS_KRK_A.zip',base=7000000,name='MPK Kraków',prefix='Kraków',license='CC BY 4.0; ZTP Kraków'),
 'KRKM':dict(url='https://gtfs.ztp.krakow.pl/GTFS_KRK_M.zip',base=8000000,name='Mobilis Kraków',prefix='Kraków',license='CC BY 4.0; ZTP Kraków'),
 'WAW':dict(url='https://mkuran.pl/gtfs/warsaw.zip',base=1000000,name='Warszawski Transport Publiczny',prefix='Warszawa',license='ZTM Warszawa, Mikołaj Kuranowski; ODbL OpenStreetMap; attributions.txt'),
}
def import_city(path,source,today=None):
 cfg=CITY_FEEDS[source]
 def operator(t,r,a):return a.get('agency_name') or cfg['name']
 def line(t,r,a):return cfg['prefix']+' '+(r.get('route_short_name') or r['route_id'])
 result=import_region(path,source,cfg['base'],operator,line,today,bbox=None,route_types={'3','700','701','702','703','704','705','706','707','708','709','710','711','712','713','714','715','716'},days=60,coalesce=True)
 result.update(sourceUrl=cfg['url'],license=cfg['license'])
 return result
