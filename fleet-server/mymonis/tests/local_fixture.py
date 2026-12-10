import json,sys
from pathlib import Path
from datetime import date,timedelta
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import PassengerApp
from engine import service
a=PassengerApp();n=a.network;days=[date(2026,11,30)+timedelta(days=i) for i in range(190)]
codes=['D','Dn','S','Sx','Dnj','6','H','']
calendar=[{'date':d.isoformat(),'code':c,'expected':service({'serviceCode':c},d)} for d in days for c in codes]
plans=[]
for t in n.trips[:15]:
 origin=t['route'][0]['id'];destination=t['route'][-1]['id']
 for arrive in (False,True):
  start=1200 if arrive else 360
  for walk in (False,True):
   result=(n.plan_arrive if arrive else n.plan)(origin,destination,date(2026,11,30),start,2,walk)
   plans.append({'origin':origin,'destination':destination,'arrive':arrive,'start':start,'walk':walk,'expected':[{k:j[k] for k in ('departure','arrival','transfers')} for j in result]})
print(json.dumps({'dataset':json.loads(a.dataset),'calendar':calendar,'plans':plans},ensure_ascii=False))
