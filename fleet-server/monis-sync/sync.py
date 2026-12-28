"""Refresh only the public MONIS stop boards. Run via UPDATE.bat."""
from pathlib import Path
from datetime import datetime
import html, json, os, re, shutil, sys, time, logging, tempfile
from logging.handlers import RotatingFileHandler
from concurrent.futures import ThreadPoolExecutor
import requests
from bs4 import BeautifulSoup
URL='http://www.pks-debica.pl/Rozklad-jazdy'
root=Path(__file__).resolve().parent
page=Path(os.environ.get('MONIS_PAGE',Path.home()/'Desktop/SRG_PANEL_GPS/monis/index.html'))
state=Path(os.environ.get('MONIS_STATE',root/'state'))
state.mkdir(exist_ok=True,parents=True)
logging.basicConfig(level=logging.INFO,format='%(asctime)s %(message)s',handlers=[logging.StreamHandler(),RotatingFileHandler(state/'sync.log',maxBytes=500000,backupCount=3,encoding='utf8')])
def check(cond,msg):
    if not cond: raise ValueError(msg)
def text(node):
    return ' '.join(node.get_text(' ',strip=True).split())
def get(sid):
    for attempt in range(3):
        try:
            if sid: time.sleep(.45)
            res=requests.post(URL,data={'przystanek_lista':sid or '289'},timeout=(5,12),allow_redirects=False,headers={'Cache-Control':'no-cache','User-Agent':'MONIS timetable sync / matixi.pl'})
            check(res.status_code==200 and len(res.content)<3000000,'HTTP '+str(res.status_code))
            soup=BeautifulSoup(res.content.decode('utf8'),'html.parser')
            stops={o['value']:text(o) for o in soup.select('#przystanek-lista option[value]') if re.fullmatch('[0-9]{1,8}',o['value'])}
            check(stops.get('289')=='Dębica D.A.' and all(stops.values()),'invalid catalog')
            if not sid:return stops
            check(stops==catalog and text(soup.select_one('.rozklad-jazdy .tytul'))==catalog[sid],'stop mismatch '+sid)
            routes=[]
            for row in soup.select('.rozklad-jazdy .przystanek'):
                name=row.select_one('.nazwa')
                via=name.select_one('.przez')
                if via:via.extract()
                times=[]
                for cell in row.select('.godzina'):
                    t=text(cell.select_one('.czas'))
                    check(re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t),'bad time '+t)
                    code=cell.select_one('.tresc-legendy')
                    times.append([t,text(code) if code else ''])
                check(text(name) and times,'empty route '+sid)
                routes.append([text(name),text(via).replace('przez:','przez') if via else '',times])
            check(soup.select_one('.legenda-ogolna') and sum(len(r[2]) for r in routes)==len(soup.select('.rozklad-jazdy .godzina')),'incomplete stop '+sid)
            legend=soup.select_one('.legenda-ogolna div:not(.etykieta)')
            return [catalog[sid],routes,[' '.join(s.split()) for s in legend.stripped_strings] if legend else []]
        except Exception as e:
            if attempt==2:
                logging.error('%s: %s',sid,e)
                raise
            time.sleep(2+attempt*3)

def render(boards):
    esc=html.escape
    opts=['<option value="">Wybierz przystanek…</option>']
    sections=[]
    for sid,(name,routes,legend) in boards.items():
        check(sid.isascii() and sid.isdigit(),'bad id')
        opts.append(f'<option value="{sid}">{esc(name)}</option>')
        sections.append(f'<section class="stop-timetable" id="stop-{sid}" hidden><h3>{esc(name)}</h3>')
        for dest,via,times in routes:
            sections.append(f'<article class="original-route"><h4>{esc(dest)}</h4>')
            if via:sections.append('<p>'+esc(via)+'</p>')
            sections.append('<div class="departure-times">')
            for t,code in times:
                sections.append(f'<span class="departure">{esc(t)}<sup>{esc(code)}</sup></span>')
            sections.append('</div></article>')
        if not routes:sections.append('<p>Brak odjazdów w rozkładzie przewoźnika.</p>')
        sections.append('<details class="legend"><summary>Objaśnienia oznaczeń</summary><ul>')
        sections.extend('<li>'+esc(v)+'</li>' for v in legend)
        sections.append('</ul></details></section>')
    return ''.join(opts)+'</select><div id="originalDepartures">'+''.join(sections)
def publish(boards):
    before=page.read_bytes()
    source=before.decode('utf8')
    start=source.index('<select id="stopSelect">')+len('<select id="stopSelect">')
    end=source.index('</div></section><section id="podroz"',start)
    current=source[start:end]
    old=BeautifulSoup(current,'html.parser')
    count=sum(len(r[2]) for _,rs,_ in boards.values() for r in rs)
    check(len(boards)>=.9*len(old.select('.stop-timetable')) and count>=.9*len(old.select('.departure')),'unexpected drop')
    check(boards['289'][2] and len(boards['289'][1])>3,'missing legend or routes')
    for section in old.select('.stop-timetable'):
        sid=section['id'][5:]
        if sid in boards and section.select_one('.departure'):
            check(boards[sid][1],'unexpected empty stop '+sid)
    body=render(boards)
    logging.info('%d stops / %d departures',len(boards),count)
    if body==current:
        logging.info('Unchanged')
        return
    now=datetime.now()
    header,n=re.subn(r'Godziny z oryginalnej strony MONIS · [^<]+','Godziny z oryginalnej strony MONIS · aktualizacja '+now.strftime('%d.%m.%Y %H:%M')+'.',source[:start])
    check(n==1,'unknown header')
    data=(header+body+source[end:]).encode('utf8')
    if '--dry-run' in sys.argv:return
    backup=state/('index-'+now.strftime('%Y%m%d-%H%M%S')+'.html')
    backup.write_bytes(before)
    with tempfile.NamedTemporaryFile(dir=page.parent,delete=False) as tmp:
        tmp.write(data)
    path=Path(tmp.name)
    try:
        check(page.read_bytes()==before,'concurrent change')
        os.replace(path,page)
    finally:path.unlink(missing_ok=True)
    logging.info('Published. Previous version: %s',backup)
if __name__=='__main__':
    try:
        catalog=get(None)
        logging.info('Checking %d stops',len(catalog))
        with ThreadPoolExecutor(2) as pool:
            boards=dict(zip(catalog,pool.map(get,catalog)))
        (state/'candidate.json').write_text(json.dumps(boards,ensure_ascii=False,indent=1),'utf8')
        publish(boards)
    except Exception:
        logging.exception('Update failed')
        sys.exit(1)
