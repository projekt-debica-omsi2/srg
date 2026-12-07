"""Pobiera aktualny rozkład z tablic przystankowych pks-debica.pl (MONIS) dla
przystanków trasy Dębica – Ropczyce – Rzeszów i składa z nich kursy.

Strona podaje tylko odjazdy z wybranych przystanków (bez ZURIT, Nadleśnictwa,
Witkowic itd.) i nie podaje przyjazdu do Rzeszowa/Dębicy. Brakujące godziny
zostają puste — nic nie jest zgadywane.
Wynik: data/kursowki/PKS-DEBICA-<data>.json
"""
import json, re, sys, html, datetime, urllib.request, urllib.parse
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
STOPS = [  # kolejność Dębica -> Rzeszów; (id na pks-debica.pl, nazwa)
    (289, 'Dębica D.A.'), (588, 'Dębica Rzeszowska Mechanik'), (622, 'Nagawczyna'), (192, 'Zawada E4'),
    (376, 'Lubzina E4'), (589, 'Brzezówka'), (467, 'Ropczyce D.A.'), (386, 'Ropczyce Mickiewicza'),
    (324, 'Sędziszów Os. Młodych'), (574, 'Olchowa E4'), (572, 'Klęczany'), (573, 'Dąbrowa'),
    (323, 'Trzciana'), (306, 'Świlcza'), (575, 'Rzeszów Dworzec Lokalny'), (322, 'Rzeszów D.A.'),
]
ROPCZYCE = 6  # indeks Ropczyce D.A.


def fetch(stop_id):
    data = urllib.parse.urlencode({'przystanek_lista': stop_id}).encode()
    req = urllib.request.Request('http://www.pks-debica.pl/Rozklad-jazdy', data=data,
                                 headers={'User-Agent': 'Mozilla/5.0 (rozklad)'})
    t = urllib.request.urlopen(req, timeout=30).read().decode('utf-8', 'replace')
    groups = {}
    for blk in re.split(r'<div class="przystanek[^"]*">', t)[1:]:
        name = re.search(r'<div class="nazwa">(.*?)</div>', blk, re.S)
        name = re.sub(r'\s+', ' ', re.sub(r'<[^>]+>', ' ', html.unescape(name.group(1)))).strip() if name else '?'
        deps = []
        for g in re.split(r'<div class="godzina">', blk)[1:]:
            tm = re.search(r'<div class="czas">\s*(\d\d:\d\d)\s*</div>', g)
            lg = re.search(r'<div class="tresc-legendy">(.*?)</div>', g, re.S)
            if tm:
                deps.append((tm.group(1), lg.group(1).strip() if lg else ''))
        groups[name] = deps
    return groups


def mins(t):
    h, m = t.split(':'); return int(h) * 60 + int(m)


def kind(group):
    """Kierunek grupy odjazdów: R (do Rzeszowa), D (do Dębicy), P (do Ropczyc) albo None."""
    g = group.lower()
    if 'ropczyce-ropczyce' in g or 'niedźwiad' in g:
        return None
    dest = g.split(' przez:')[0].strip()
    if dest.startswith('rzesz'): return 'R'
    if dest.startswith('dębica') or dest.startswith('dęb'): return 'D'
    if dest.startswith('ropczyce'): return 'P'
    return None


def chain(order, table):
    """order: lista indeksów przystanków; table[i] = lista (czas, kod) wolnych odjazdów."""
    used = {i: [False] * len(table.get(i, [])) for i in order}
    courses = []
    for pos, si in enumerate(order):
        for k, (t0, c0) in enumerate(table.get(si, [])):
            if used[si][k]:
                continue
            used[si][k] = True
            times = {si: (t0, c0)}
            prev = mins(t0)
            for sj in order[pos + 1:]:
                best = None
                for kk, (t, c) in enumerate(table.get(sj, [])):
                    if used[sj][kk]:
                        continue
                    d = mins(t) - prev
                    if 0 < d <= 20:
                        score = (0 if c == c0 else 1, d)
                        if best is None or score < best[0]:
                            best = (score, kk)
                if best is None:
                    continue  # przystanek bez godziny dla tego kursu
                kk = best[1]; used[sj][kk] = True
                times[sj] = table[sj][kk]; prev = mins(table[sj][kk][0])
            courses.append({'code': c0, 'times': {STOPS[i][1]: times[i][0] for i in order if i in times}})
    return courses


def main():
    raw = {name: fetch(sid) for sid, name in STOPS}
    idx = {name: i for i, (_, name) in enumerate(STOPS)}
    tabs = {'R': {}, 'D': {}, 'P1': {}, 'P2': {}}
    for name, groups in raw.items():
        i = idx[name]
        for g, deps in groups.items():
            k = kind(g)
            if k == 'P':
                k = 'P1' if i < ROPCZYCE else 'P2'
            if k:
                tabs[k].setdefault(i, []).extend(deps)
    for t in tabs.values():
        for i in t:
            t[i].sort(key=lambda x: mins(x[0]))
    n = len(STOPS)
    out = {
        'source': 'http://www.pks-debica.pl/Rozklad-jazdy (tablice przystankowe MONIS)',
        'fetched': datetime.date.today().isoformat(),
        'stops': [s[1] for s in STOPS],
        'raw': raw,
        'courses': {
            'Dębica-Rzeszów': chain(list(range(n)), tabs['R']),
            'Rzeszów-Dębica': chain(list(range(n - 1, -1, -1)), tabs['D']),
            'Dębica-Ropczyce': chain(list(range(ROPCZYCE)), tabs['P1']),
            'Rzeszów-Ropczyce': chain(list(range(n - 1, ROPCZYCE, -1)), tabs['P2']),
        },
    }
    p = ROOT / 'data' / 'kursowki' / ('PKS-DEBICA-%s.json' % out['fetched'])
    p.write_text(json.dumps(out, ensure_ascii=False, indent=1) + '\n', encoding='utf-8')
    for k, cs in out['courses'].items():
        print(k, len(cs))
        for c in cs:
            print('  ', c['code'], ' '.join('%s=%s' % (s[:10], t) for s, t in c['times'].items()))
    print(p)


if __name__ == '__main__':
    main()
