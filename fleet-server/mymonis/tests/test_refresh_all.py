import unittest,tempfile,json,gzip,sqlite3
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from auto_updates import Updates
from refresh_all import refresh

class Response:
 headers={}
 def __enter__(self):return self
 def __exit__(self,*args):pass
 def read(self,limit):return b'fixture archive'

class EverythingRefreshTests(unittest.TestCase):
 def setup_tree(self,p):
  source=p/'source';data=source/'data';data.mkdir(parents=True)
  (source/'references').mkdir()
  for name in ('mks-current.sqlite','mks-current.gz'):(source/'references'/name).write_bytes(b'fixture')
  for name,value in [('schedules.json',{'trips':[]}),('original-departures.json',{'stops':[]})]:
   (data/name).write_text(json.dumps(value))
  (source/'wszystko-active.json').write_text('{"directory":"old"}')
  region=source/'regional';(region/'data').mkdir(parents=True)
  for name,value in [('sources.json',[]),('schedules.json',{'trips':[]}),('gtfs-shapes.json',{})]:
   (region/'data'/name).write_text(json.dumps(value))
  (source/'regional-active.json').write_text('{"directory":"regional"}')
  return Updates(source,p/'updates')
 def test_disabled_profile_does_not_download(self):
  with tempfile.TemporaryDirectory() as td,patch('refresh_all.urllib.request.urlopen') as http:
   self.assertFalse(refresh(Updates(td,Path(td)/'updates')));http.assert_not_called()
 def test_failed_build_keeps_pointer_and_retry_is_not_skipped(self):
  with tempfile.TemporaryDirectory() as td:
   u=self.setup_tree(Path(td));pointer=u.source/'wszystko-active.json';before=pointer.read_bytes()
   feed=lambda *a,**k:{'trips':[{'id':'one'}],'shapes':{}}
   with patch('refresh_all.urllib.request.urlopen',return_value=Response()),patch('import_region_gtfs.trains',side_effect=feed),patch('import_region_gtfs.flixbus',side_effect=feed),patch('import_region_gtfs.import_region',side_effect=feed),patch('city_feeds.import_city',side_effect=feed),patch('build_regional.build',side_effect=ValueError('build failed')) as build:
    for _ in range(2):
     with self.assertRaisesRegex(ValueError,'build failed'):refresh(u)
     self.assertEqual(pointer.read_bytes(),before)
    self.assertEqual(build.call_count,2);self.assertNotIn('signature',u.state['wszystko'])
 def test_unchanged_input_is_not_rebuilt(self):
  with tempfile.TemporaryDirectory() as td:
   u=self.setup_tree(Path(td))
   def build(root,output,**kwargs):
    (output/'data').mkdir(parents=True)
    for name in ('mybus-monis','mybus-combined'):
     db=output/'data'/(name+'.sqlite')
     with closing(sqlite3.connect(db)) as c:c.executescript('CREATE TABLE przystanki(id INTEGER); INSERT INTO przystanki VALUES(1);')
     (output/'data'/(name+'.gz')).write_bytes(gzip.compress(db.read_bytes()))
    (output/'data/mybus-combined-info.json').write_text('{}')
   feed=lambda *a,**k:{'trips':[{'id':'one'}],'shapes':{}}
   with patch('refresh_all.urllib.request.urlopen',return_value=Response()),patch('import_region_gtfs.trains',side_effect=feed),patch('import_region_gtfs.flixbus',side_effect=feed),patch('import_region_gtfs.import_region',side_effect=feed),patch('city_feeds.import_city',side_effect=feed),patch('build_regional.build',side_effect=build) as builder:
    self.assertTrue(refresh(u));self.assertFalse(refresh(u));self.assertEqual(builder.call_count,1)
    self.assertEqual(json.loads((u.source/'wszystko-active.json').read_text())['previous']['directory'],'old')
