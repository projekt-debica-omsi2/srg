import io,json,sys,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import technical_live as live

class Batch(unittest.TestCase):
 def test_retry(self):
  with tempfile.TemporaryDirectory() as tmp:
   folder=Path(tmp)
   def feed(*args,**kw):
    v=['']*27
    v[1],v[2],v[3],v[5],v[16],v[18],v[19],v[20]=72,'_','x',431,'14:25','14:55','_','8'
    b=io.BytesIO(('<VL><p>'+json.dumps(v)+'</p></VL>').encode())
    b.headers={'Date':'Thu, 31 Dec 2026 13:25:00 GMT'}
    return b
   def respond(method,args):
    if method=='GetVehicles':return b'<VL><V nb="72" nnr="_" nwt="8" nk="866"/></VL>'
    if args['nIdKursu']=='431':raise TimeoutError()
    return b'<R r="_" t="8"><T i1="182" i2="172"/></R>'
   with patch('urllib.request.urlopen',feed),patch('combined_compat.MKS.get',respond),patch('time.sleep'):
    live.collect(folder)
    live.collect(folder)
    read=lambda name:json.loads((folder/name).read_bytes())
    self.assertEqual([x['trip'] for x in read(live.FILE.name)],['866'])
    self.assertEqual([x['trip'] for x in read('mks-technical-pending.json')],['431'])
    with patch('time.time',return_value=9999999999),patch('combined_compat.MKS.get',return_value=b'<R r="_" t="x"><T i1="492" i2="186"/></R>'):
     live.collect(folder)
    self.assertEqual(len(read(live.FILE.name)),2)
    self.assertEqual(read('mks-technical-pending.json'),[])

 def test_technical_labels(self):
  for title in ('DOJAZD NA PĘTLĘ','Dojazd na petle','Zjazd do zajezdni','PRZEJAZD TECHNICZNY'):
   self.assertTrue(live.technical_run('',title))
  self.assertFalse(live.technical_run('8','ZAJEZDNIA MKS PRZEZ SZKOLNĄ'))
  self.assertFalse(live.technical_run('1','JODŁOWA ZJAZD ZA GILOWĄ'))
