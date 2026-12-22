import runpy,sys,tempfile,sqlite3,json,pathlib
P=pathlib.Path
base=P(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'fleet-server'))
F=runpy.run_path(str(base/'fleet-server/server.py'))['Fleet']
status=runpy.run_path(str(base/'SRG-Admin/server.py'))['fleet_status']
with tempfile.TemporaryDirectory() as tmp:
 root=P(tmp)
 f=F(root/'dane')
 (root/'downloads').mkdir()
 pkg='pl.srgmobile.testgps'
 v=dict(versionCode=1159400,versionName='1.5.94-testgps',package=pkg)
 (root/'downloads/srg-controller-updates.js').write_text(json.dumps(dict(apps=[v])))
 with f.connect() as c:
  assert c.execute('pragma journal_mode').fetchone()[0]=='wal'
  c.execute("insert into vehicles(device,number,secret_hash) values('abc','998',?)",(f.digest('dummy'),))
  c.execute('create table controller_updates(id integer primary key,device text,expires real,received real)')
  c.execute("insert into controller_updates values(1,'abc',9999999999,null)")
 d=dict(device='abc',secret='dummy',payload={})
 assert f.controller_commands(d)['updateId']==1
 d['payload']={'ack':1}
 f.controller_commands(d)
 with f.connect() as c:
  a,b=status(c,root)
  assert not a and b['abc']['received']
 f.transfer_event(1,'APK')
 d['payload']={'ack':1,'updateLog':'Timeout'}
 for _ in range(3): f.controller_commands(d)
 d['payload']={'ack':2,'updateLog':'foreign'}
 f.controller_commands(d)
 with f.connect() as c:
  a,b=status(c,root)
  assert [e['message'] for e in b['abc']['events']]==['Sterownik · Timeout','APK']
  assert not c.execute('SELECT 1 FROM update_events WHERE cmd=2').fetchone()
 d['payload']=v
 f.controller_commands(d)
 with f.connect() as c:
  a,b=status(c,root)
  assert a['abc']['versionCode']==a['abc']['latest']['versionCode']==1159400
  with f.connect() as w:
   w.execute('update vehicles set sharing=1')
   assert c.execute('select sharing from vehicles').fetchone()[0]==0
 print('OK ACK, install, WAL')
