from contextlib import closing
import io
import json
from pathlib import Path
import sqlite3
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch

from auto_updates import Updates
from lazy_catalog import compact_trips
import node_snapshot as source
import node_sync


class NodeDataTest(unittest.TestCase):
    def setUp(self):
        self.temp = self.enterContext(tempfile.TemporaryDirectory())
        self.root = Path(self.temp)
        self.cache = self.root/'dane/passenger-cache'
        self.app = self.root/'mymonis'
        self.app.mkdir()
        self.node = self.root/'target'
        self.node.mkdir()

    def fixture(self):
        for profile in source.PROFILES:
            folder = self.app/profile
            (folder/'data').mkdir(parents=True)
            (folder/'references').mkdir()
            (self.app/(profile+'-active.json')).write_text(json.dumps({'directory':profile}))
            (folder/'data/schedules.json').write_text('{"trips":[{"route":[]}]}')
            (folder/'data/mybus-combined-info.json').write_text('{"version":123}')
            (folder/'data/private.txt').write_text('not a timetable')
            for name in ('data/mybus-combined.sqlite','data/mybus-monis.sqlite','references/mks-current.sqlite'):
                with closing(sqlite3.connect(folder/name)) as db:
                    db.executescript('CREATE TABLE SRG_STOP_LINKS(monis_id,mks_id); CREATE TABLE wezly(id,lst_id_przyst);'
                                     'INSERT INTO SRG_STOP_LINKS VALUES (1,42);')
        return source.publish(self.app,self.app/'base',self.cache)

    def test_roundtrip_reuse_and_corrupted_package(self):
        records = self.fixture()
        def copy(args,**kw):
            (self.node/(args[2]+'.zip')).write_bytes((self.cache/(args[2]+'.zip')).read_bytes())
        with patch.object(node_sync,'manifest',return_value=records), patch('node_sync.subprocess.run',side_effect=copy) as bat:
            node_sync.sync(self.node,'http://localhost',b'')
            node_sync.sync(self.node,'http://localhost',b'')
            self.assertEqual(bat.call_count,3)
            for profile in source.PROFILES:
                directory = node_sync.current(self.node,profile)
                self.assertEqual(list(compact_trips(directory/'data/schedules.json')), [{'route':[]}])
                self.assertFalse((directory/'data/private.txt').exists())
            active = node_sync.current(self.node,'regional')
            records['regional']['sha256'] = '0'*64
            with self.assertRaises(ValueError):
                node_sync.sync(self.node,'http://localhost',b'')
            self.assertEqual(node_sync.current(self.node,'regional'),active)

    def test_public_clients_cannot_read_private_mirror(self):
        app=SimpleNamespace(root=self.app)
        for ip,name in [('127.0.0.1','manifest.json'),('192.168.0.132','key.bin'),('192.168.0.132','../fleet.sqlite')]:
            errors=[]
            h=SimpleNamespace(client_address=(ip,1),path='/mymonis/node-data/'+name,send_error=errors.append)
            self.assertTrue(source.serve(app,h))
            self.assertEqual(errors,[404])

    def test_new_generation_is_not_rebuilt_on_startup_or_every_poll(self):
        self.fixture()
        updater=Updates(self.app,self.node)
        updater.rail=updater.mks=lambda:False
        with patch.object(updater,'regional') as regional,patch.object(updater,'wszystko') as national:
            updater.once()
            updater.once()
            regional.assert_not_called()
            national.assert_not_called()
            self.assertFalse(updater.state['wszystko']['changed'])
            self.assertIn('nextBuildAfter',updater.state['regional'])
