"""Standard and extended GTFS mode codes; native myBus uses T for tracks."""
RAIL_TYPES={'2',*map(str,range(100,118))}
TRACK_TYPES=RAIL_TYPES|{'0','1',*map(str,range(400,406)),*map(str,range(900,907))}
def on_tracks(trip):return trip.get('source')=='PKP' or str(trip.get('routeType','')) in TRACK_TYPES
def rail_station(trip):return trip.get('source')=='PKP' or str(trip.get('routeType','')) in RAIL_TYPES
