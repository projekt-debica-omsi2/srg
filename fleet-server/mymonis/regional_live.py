"""Live joins for the native myBus map and stop boards, independent of APK versions."""
from datetime import datetime, timedelta
from zoneinfo import ZoneInfo
import re
try:
    from . import rzeszow_rt as rt
    from .calendar_rules import runs_on
except ImportError:
    import rzeszow_rt as rt
    from calendar_rules import runs_on

WARSAW = ZoneInfo('Europe/Warsaw')
LOCAL = {'MPK', 'PKS'}


def debica_train(trip):
    return any(s['name'].strip().casefold() == 'dębica' and
               (str(s.get('pickup', '0')) != '1' or str(s.get('dropOff', '0')) != '1')
               for s in trip['route'])


def rail_index(network):
    if not hasattr(network, '_rail_map'):
        all_trains = [(k, t) for k, t in enumerate(network.trips)
                      if t.get('source') == 'PKP' and 'KML' not in t.get('sourceTripId', '')]
        network._has_kml = any(t.get('source') == 'PKP' and 'KML' in t.get('sourceTripId','') for t in network.trips)
        network._rail_map = all_trains, [(k, t) for k, t in all_trains if debica_train(t)]
    return network._rail_map


def trip_keys(trip):
    source = trip.get('source')
    for raw in [trip.get('sourceTripId'), *(trip.get('sourceTripIds') or ())]:
        if raw:
            value = str(raw)
            yield source, value
            if source == 'MPK' and re.match(r'^\d{4}-\d\d-\d\d_', value):
                yield source, value[11:]


def bus_index(network):
    if not hasattr(network, '_map_buses'):
        index, routes, sources = {}, {}, set()
        for t in network.trips:
            source = t.get('source')
            if source not in rt.ID_BASE or source == 'KMLR':
                continue
            sources.add(source)
            for key in set(trip_keys(t)):
                index.setdefault(key, []).append(t)
            if source in LOCAL:
                # The night service sometimes reports the previous service
                # calendar's ID together with today's actual start_date.
                index.setdefault((source, None, t.get('lineNumber'), t.get('departure')), []).append(t)
                line = t.get('lineNumber', '')
                for key in (t.get('lineId', '').partition(':')[2], line.removeprefix(source+' ')):
                    if key and line:
                        routes.setdefault((source, key), set()).add(line)
        network._map_buses = index, routes, sources
    return network._map_buses


def service_day(trip, row, today):
    start = row.get('startDate')
    if not start:
        return today
    return datetime.fromisoformat(start).date() + timedelta(days=int(trip.get('dayShift') or 0))


def match_vehicle(index, row, today):
    options = index.get((row['source'], row['tripId']), ())
    valid = [t for t in options if runs_on(t, service_day(t, row, today))]
    if len(valid) == 1:
        return valid[0]
    if not valid and row['source'] in LOCAL and row.get('routeId') and row.get('startDate'):
        start = row.get('startTime','')
        if not re.fullmatch(r'[0-9]{2}:[0-5][0-9]:00',start):
            return None
        line = row['source']+' '+row['routeId']
        clock = start[:5]
        def pattern(t):
            return tuple(s['id'] for s in t['route'])
        templates = {pattern(t) for t in options if t.get('lineNumber') == line and t.get('departure') == clock}
        if len(templates) != 1:
            return None
        same = [t for t in index.get((row['source'],None,line,clock),())
                if runs_on(t,service_day(t,row,today)) and pattern(t) in templates]
        return same[0] if len(same)==1 else None
    exact = [t for t in valid if t.get('sourceTripId') == row['tripId']]
    return exact[0] if len(exact) == 1 else None


def fallback_line(routes, row):
    # A local vehicle can be on a new duty before the next offline timetable.
    # Only use a known public line or the short ZTM route label. Never invent
    # a variant, destination or timetable for an unmatched vehicle.
    source, route = row['source'], row.get('routeId', '')
    labels = routes.get((source, route), ())
    if len(labels) == 1:
        return next(iter(labels))
    if source == 'MPK' and re.fullmatch('[A-Za-z]?[0-9]{1,3}[A-Za-z]?', route):
        return source+' '+route
    return ''


def departure_snapshot(network):
    sources = getattr(network, '_departure_sources', None)
    if sources is None:
        sources = network._departure_sources = {t.get('source') for t in network.trips} & set(rt.FEEDS)
    snapshot = {}
    if sources:
        fixes = rt.vehicles(sources=sources)
        index = bus_index(network)[0] if sources & LOCAL else {}
        for row in [*fixes, *rt.predictions(sources)]:
            if row['source'] in LOCAL and row.get('startDate'):
                match = match_vehicle(index, row, None)
                if match is None:
                    continue
                snapshot.setdefault((row['source'], match['sourceTripId']), []).append(row)
            else:
                snapshot.setdefault((row['source'], row['tripId']), []).append(row)
    return snapshot


def prediction_for(snapshot, trip, day):
    for key in trip_keys(trip):
        for row in snapshot.get(key, ()):
            if service_day(trip, row, day) == day:
                return row


def stop_delay(row, stop, day, at):
    seq = stop.get('seq')
    sid = stop.get('sourceStopId')
    for field, key in (('predictions', seq), ('predictionsByStop', sid),
                       ('delaysBySeq', seq), ('delaysByStop', sid)):
        value = row.get(field, {}).get(key)
        if value is not None:
            if field.startswith('predictions'):
                midnight = datetime.combine(day, datetime.min.time(), WARSAW).timestamp()
                value = round(value - midnight - at)
            return value
    # Never carry a delay from an unrelated FlixBus stop to another city.
    if row.get('source') == 'FLIX' and (row.get('delaysBySeq') or row.get('delaysByStop')):
        return None
    return row.get('delay')
