import unittest,tempfile,json,sqlite3,gzip,threading
from pathlib import Path
from contextlib import closing
from unittest.mock import patch
from auto_updates import Updates,validate

class UpdatesTest(unittest.TestCase):
 def make(self,p):
  (p/'data').mkdir(parents=True)
  for name in ('mybus-monis','mybus-combined'):
   db=p/'data'/(name+'.sqlite')
   with closing(sqlite3.connect(db)) as c:c.executescript('CREATE TABLE przystanki(id INTEGER);INSERT INTO przystanki VALUES(1);')
   (p/'data'/(name+'.gz')).write_bytes(gzip.compress(db.read_bytes()))
  (p/'data/mybus-combined-info.json').write_text('{}')
 def test_validated_generation_and_corruption(self):
  with tempfile.TemporaryDirectory() as td:
   p=Path(td);source=p/'source';self.make(source);u=Updates(source,p/'updates');validate(source)
   generation=p/'updates/generations/one';self.make(generation)
   (p/'updates/active.json').write_text(json.dumps({'generation':'one'}));self.assertEqual(u.current(),generation)
   (generation/'data/mybus-monis.gz').write_bytes(b'bad')
   # Corrupt persisted generation must never replace working source.
   with self.assertRaises(Exception):validate(generation)
   self.assertEqual(u.current(),source)
 def test_errors_are_isolated_and_lock_prevents_overlap(self):
  with tempfile.TemporaryDirectory() as td:
   u=Updates(td,Path(td)/'updates');calls=[]
   def rail():raise ValueError('bad download')
   u.regional=lambda:False
   u.rail=rail;u.mks=lambda:calls.append('mks') or False
   u.once();self.assertEqual(calls,['mks']);self.assertIn('bad download',u.state['rail']['error']);self.assertIsNone(u.state['mks']['error'])
   u.lock.acquire();u.once();u.lock.release();self.assertEqual(calls,['mks'])
if __name__=='__main__':unittest.main()
