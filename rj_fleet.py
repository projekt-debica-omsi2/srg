"""Publikuj tylko dodatki do rozkładu. Klucz pozostaje na komputerze wydawcy."""
import base64,csv,json,os,re,sqlite3,sys
from pathlib import Path
from cryptography.hazmat.primitives import hashes,serialization
from cryptography.hazmat.primitives.asymmetric import padding,rsa
home=Path.home()
panel=home/'Desktop/SRG_PANEL_GPS'
root=Path(__file__).resolve().parent
keyfile=home/'.srg-rj/sign.pem'
feed=panel/'downloads/srg-rj.js'
def dump(x):return json.dumps(x,ensure_ascii=False,separators=(',',':')).encode()
def enc(b):return base64.b64encode(b).decode()
def require(ok,msg):
 if not ok:raise ValueError(msg)
def publish(events,key):
 data=dump(events)
 require(len(data)<3000000,'Limit 3 MB')
 out=dump(dict(payload=enc(data),signature=enc(key.sign(data,padding.PKCS1v15(),hashes.SHA256()))))
 tmp=feed.with_suffix('.tmp')
 with tmp.open('xb') as f:f.write(out)
 if feed.exists():
  with (keyfile.parent/f'backup-{len(events)}.json').open('xb') as f:f.write(feed.read_bytes())
 tmp.replace(feed)
def load(key):
 d=json.loads(feed.read_bytes())
 b=base64.b64decode(d['payload'])
 key.public_key().verify(base64.b64decode(d['signature']),b,padding.PKCS1v15(),hashes.SHA256())
 return json.loads(b)
def create(rows,events,targets):
 require(len(rows)>=2,'Minimum dwa przystanki')
 stops=[];times=[]
 for name,lat,lon,t in rows:
  require(re.fullmatch(r"[\w .,/()'’–\-]{1,100}",name) and name.strip(),'Nazwa: '+name)
  require(re.fullmatch(r'([01]\d|2[0-3]):[0-5]\d',t),'Godzina HH:MM')
  require(48<float(lat)<56 and 13<float(lon)<25,'GPS')
  stops.append(dict(id=80000000+len(events)*1000+len(stops),name=name,lat=float(lat),lon=float(lon),gpsRadius=50))
  times.append(t)
 require(len(rows)<1000 and times==sorted(times) and times[0]<times[-1],'Sprawdź kolejność godzin w jednej dobie')
 duty=input('Kod kursówki (istniejący dopisze kurs): ').strip().upper()
 line=input('Numer linii lub Enter: ').strip().upper()
 require(re.fullmatch('[A-Z0-9!-]{1,24}',duty) and re.fullmatch('[A-Z0-9-]{0,8}',line),'Kod lub linia')
 i=len(events)+1
 trip=dict(tripNo=10000+i,variantIndex=1000000+i,routeLine=line,noLine=not line,startTime=times[0],endTime=times[-1],routeStops=stops,localStopTimes=times,exactTimesOnly=True,preserveUnknownTimes=True,serviceCode='CODZIENNIE')
 trip.update({'from':stops[0]['name'],'to':stops[-1]['name']})
 if input('Przewoźnik [MONIS, Enter] lub INNY bez publikacji w MyBusie: ').strip().upper() in ('','MONIS'):
  trip['operator']='MONIS'
  service=input('Dni kursowania [D = robocze, Enter], Dn, S, Sx lub CODZIENNIE: ').strip() or 'D'
  require(service in ('D','Dn','S','Sx','CODZIENNIE'),'Kod kalendarza')
  trip['serviceCode']=service
 return dict(id=duty,vehicles=targets,trip=trip)
def visibility(fleet,key,events):
 import tkinter as tk
 from tkinter import ttk,messagebox
 html=(root/'app/src/main/assets/index.html').read_text(encoding='utf8')
 duties=json.JSONDecoder().raw_decode(html.split('const MANUAL_DUTIES=')[1])[0]
 builtin={d['id'] for d in duties}
 ids=sorted(builtin|{e['id'] for e in events if 'trip' in e})
 w=tk.Tk()
 w.title('SRGMobile • Kursówki')
 ttk.Label(w,text='Numer taborowy').pack()
 bus=ttk.Combobox(w,values=sorted(fleet,key=int),state='readonly')
 bus.pack()
 if fleet:bus.current(0)
 box=tk.Listbox(w,width=58,height=22,exportselection=False,font=('Segoe UI',12))
 box.pack(padx=12,pady=8)
 def refresh(*args):
  box.delete(0,'end')
  for code in ids:
   show=code in builtin
   hidden=False
   for e in events:
    if e['id']==code and (bus.get() in e['vehicles'] or '*' in e['vehicles']):
     if 'hidden' in e:hidden=e['hidden']
     else:show=True
   box.insert('end',code+'    '+('ukryta' if hidden and show else 'widoczna' if show else 'nieprzydzielona'))
 def change(hide):
  if not box.curselection() or not bus.get():return
  i=box.curselection()[0]
  code=ids[i]
  if not messagebox.askyesno('Potwierdź',('Ukryć ' if hide else 'Pokazać ')+code+' • '+bus.get()+'?'):return
  try:
   require(load(key)==events,'Zamknij i otwórz panel ponownie')
   entry=dict(id=code,vehicles=[bus.get()])
   new=events[:]
   if not hide and code not in builtin and 'nieprzydzielona' in box.get(i):new.append(entry)
   new.append(dict(entry,hidden=hide))
   publish(new,key)
   events[:]=load(key)
   refresh()
   box.selection_set(i)
  except Exception as ex:messagebox.showerror('Błąd',str(ex))
 bus.bind('<<ComboboxSelected>>',refresh)
 ttk.Button(w,text='Ukryj',command=lambda:change(True)).pack(side='left',padx=12,pady=10)
 ttk.Button(w,text='Pokaż / przydziel',command=lambda:change(False)).pack(side='right',padx=12,pady=10)
 refresh()
 w.mainloop()
def main():
 if sys.argv[1:]==['init']:
  require(not feed.exists() and not keyfile.exists(),'Już przygotowano')
  keyfile.parent.mkdir(exist_ok=True)
  key=rsa.generate_private_key(public_exponent=65537,key_size=2048)
  with keyfile.open('xb') as f:f.write(key.private_bytes(serialization.Encoding.PEM,serialization.PrivateFormat.PKCS8,serialization.NoEncryption()))
  publish([],key)
  return
 key=serialization.load_pem_private_key(keyfile.read_bytes(),None)
 events=load(key)
 db=sqlite3.connect('file:'+(panel/'dane/fleet.sqlite').as_posix()+'?mode=ro',uri=True)
 fleet={str(int(n)) for n, in db.execute('select number from vehicles') if str(n).isdigit()}
 if 'panel' in sys.argv:return visibility(fleet,key,events)
 print('Zarejestrowane:',', '.join(sorted(fleet)))
 for i,e in enumerate(events):
  if 'trip' in e:print(i+1,e['id'],e['trip']['startTime'],e['vehicles'])
  else:print('Przydział',e)
 raw=input('Numery oddzielone przecinkiem lub * dla wszystkich: ').strip()
 targets=['*'] if raw=='*' else sorted({str(int(n)) for n in raw.split(',')})
 require(raw=='*' or set(targets)<=fleet,'Nieznany pojazd')
 code=input('Enter = nowy kurs z CSV, albo kod zdalnej kursówki do przydzielenia: ').strip().upper()
 if code:
  require(any(e['id']==code and 'trip' in e for e in events),'Brak zdalnej kursówki')
  event=dict(id=code,vehicles=targets)
 else:
  from tkinter import filedialog
  path=filedialog.askopenfilename(title='CSV UTF-8 bez nagłówka: nazwa;lat;lon;HH:MM',filetypes=[('CSV','*.csv')])
  if not path:return
  event=create(list(csv.reader(Path(path).read_text(encoding='utf-8-sig').splitlines(),delimiter=';')),events,targets)
 print(event)
 if input('Dopisanie jest trwałe. Wpisz DODAJ: ')=='DODAJ':
  require(events==load(key),'Zmiana równoległa')
  publish(events+[event],key)
  print('Opublikowano',len(load(key)))
if __name__=='__main__':main()
