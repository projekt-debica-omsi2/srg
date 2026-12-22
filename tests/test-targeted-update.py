import sys, tempfile, pathlib, runpy, time, json, hashlib
P=pathlib.Path
base=P(__file__).resolve().parents[1]
sys.path.insert(0,str(base/'fleet-server'))
Fleet=runpy.run_path(str(base/'fleet-server/server.py'))['Fleet']
admin=runpy.run_path(str(base/'SRG-Admin/server.py'))
with tempfile.TemporaryDirectory() as folder:
    root=P(folder)
    f=Fleet(root/'dane')
    private=root/'dane/test-apks'
    private.mkdir()
    content=b'test fixture'
    sha=hashlib.sha256(content).hexdigest()
    item=dict(versionCode=1159800,versionName='1.5.98-pilot-testgps',sha256=sha)
    (private/'current.json').write_text(json.dumps(item))
    (private/(sha+'.apk')).write_bytes(content)
    def device(n):
        return dict(device=n,secret='fixture'+n,payload=dict(testChannel=1,package='pl.srgmobile.testgps',versionCode=1159700,versionName='1.5.97-testgps'))
    a,b=device('998'),device('777')
    for d in (a,b):
        with f.connect() as c:
            c.execute('INSERT INTO vehicles(device,number,secret_hash) VALUES(?,?,?)',(d['device'],d['device'],f.digest(d['secret'])))
        f.controller_commands(d)
    with f.connect() as c:
        cmd=admin['queue_test'](c,root,'998',1159800)
    a['updateId']=b['updateId']=cmd['id']
    assert f.controller_commands(b)=={'ok':True}
    assert f.test_apk(b) is None
    assert f.controller_commands(dict(a,payload={}))=={'ok':True}
    assert f.controller_commands(a)['test']['sha256']==sha
    a['payload']['ack']=cmd['id']
    assert f.controller_commands(a)=={'ok':True}
    assert f.test_apk(a).read_bytes()==content
    with f.connect() as c:
        v,q=admin['fleet_status'](c,root)
        assert q['998']['received'] and q['998']['testCode']==1159800 and '777' not in q
        c.execute('UPDATE controller_updates SET expires=0')
    assert f.test_apk(a) is None
    assert not (root/'downloads').exists()
    print('PASS targeted test, isolation, legacy, delivery, ACK, expiry')
