"""Read large SRGFleetSchedules snapshots incrementally and share constant fields."""
from collections.abc import Mapping
from functools import lru_cache
import json
import mmap
import re


class _Point(Mapping):
    """Immutable route point. Millions of calls share the same platform details."""
    __slots__ = ('platform', 'time', 'departureMinutes', 'arrivalMinutes')
    fields = ('time', 'departureMinutes', 'arrivalMinutes')

    def __init__(self, base, times):
        self.platform = base
        self.time, self.departureMinutes, self.arrivalMinutes = times

    def __len__(self):
        return len(self.platform) + len(self.fields)

    def __iter__(self):
        yield from self.platform
        yield from self.fields

    def __getitem__(self, k):
        if k in self.fields:
            return getattr(self, k)
        return self.platform[k]


def _trips(stream):
    # The producer writes a single top-level trips array. Never split on
    # punctuation inside a quoted field or read a full national JSON string.
    data = stream.read(1024 * 1024)
    header = re.search(r'"trips"\s*:\s*\[', data)
    if not header:
        raise ValueError('Missing trips array')
    pos = header.end()
    decoder = json.JSONDecoder()
    while True:
        if len(data) - pos < 65536:
            data = data[pos:] + stream.read(1024 * 1024)
            pos = 0
        pos = re.compile(r'\s*').match(data, pos).end()
        if data[pos:pos+1] == ']':
            return
        while True:
            try:
                trip, pos = decoder.raw_decode(data, pos)
                break
            except json.JSONDecodeError:
                more = stream.read(1024 * 1024)
                if not more or len(data) - pos > 32 * 1024 * 1024:
                    raise
                data = data[pos:] + more
                pos = 0
        yield trip
        if len(data) - pos < 8:
            data = data[pos:] + stream.read(1024 * 1024)
            pos = 0
        pos = re.compile(r'\s*').match(data, pos).end()
        if data[pos:pos+1] == ']':
            return
        if data[pos:pos+1] != ',':
            raise ValueError('Invalid trips separator')
        pos += 1


def compact_trips(path):
    platforms, clocks, calendars = {}, {}, {}
    import gzip
    source = path.open(encoding='utf-8-sig') if path.is_file() else gzip.open(
        path.with_suffix('.json.gz'), 'rt', encoding='utf-8-sig')
    with source as stream:
        for trip in _trips(stream):
            if 'serviceDates' in trip:
                dates = tuple(trip['serviceDates'])
                trip['serviceDates'] = calendars.setdefault(dates, trip['serviceDates'])
            for i, stop in enumerate(trip['route']):
                if not all(k in stop for k in _Point.fields):
                    continue
                times = tuple(stop.pop(k) for k in _Point.fields)
                # Compare all remaining attributes, including platform, sequence,
                # source and pickup/drop-off flags. Never merge by stop ID alone.
                group = (stop['id'], stop.get('seq'), stop.get('pickup'), stop.get('dropOff'))
                base = platforms.get(group)
                if base != stop:
                    platforms[group] = base = stop
                trip['route'][i] = _Point(base, clocks.setdefault(times, times))
            yield trip


@lru_cache(maxsize=32)
def shape(path, stamp, key):
    # Indexed by immutable generation path. Read just the requested polyline.
    with path.open('rb') as src, mmap.mmap(src.fileno(), 0, access=mmap.ACCESS_READ) as data:
        for ascii_only in (False, True):
            literal = json.dumps(key, ensure_ascii=ascii_only).encode()
            pos = data.find(literal)
            if pos == -1:
                continue
            begin = data.find(b'[', pos + len(literal))
            if begin == -1:
                break
            end = re.compile(rb'\]\s*\]').search(data, begin)
            if end is None or re.match(rb'\[\s*\]', data[begin:begin+32]):
                return []
            return json.loads(data[begin:end.end()])
    return []
