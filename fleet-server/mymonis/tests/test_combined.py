import unittest,sqlite3,xml.etree.ElementTree as ET
from contextlib import closing
from pathlib import Path
from server import PassengerApp
from combined_compat import Combined,monis_xml,OFFSET
from unittest.mock import patch
from datetime import datetime,date
from zoneinfo import ZoneInfo
ROOT=Path(__file__).resolve().parents[1]
class CombinedTests(unittest.TestCase):
 def test_original_mks_stops_are_not_changed(self):
  with closing(sqlite3.connect(ROOT/'references/mks-current.sqlite')) as a,closing(sqlite3.connect(ROOT/'data/mybus-combined.sqlite')) as b:
   old=a.execute('SELECT * FROM przystanki ORDER BY id').fetchall();new=b.execute('SELECT * FROM przystanki WHERE id<? ORDER BY id',(OFFSET,)).fetchall();self.assertEqual(len(new),len(old))
   columns=[r[1] for r in a.execute('PRAGMA table_info(przystanki)')]
   for original,updated in zip(old,new):
    for i,col in enumerate(columns):
     if col in ('linieA','linieT','linieR'):self.assertTrue(set((original[i] or '').split(','))<=set((updated[i] or '').split(',')))
     else:self.assertEqual(original[i],updated[i],col)
 def test_monis_ids_separate_and_names_preserved(self):
  with closing(sqlite3.connect(ROOT/'data/mybus-monis.sqlite')) as a,closing(sqlite3.connect(ROOT/'data/mybus-combined.sqlite')) as b:
   for sid,name in a.execute('SELECT id,nazwa FROM przystanki'):
    mapped=b.execute("SELECT combined_id FROM SRG_SOURCE_IDS WHERE source='MONIS' AND source_id=?",(sid,)).fetchone()[0];actual=b.execute('SELECT nazwa FROM przystanki WHERE id=?',(mapped,)).fetchone()[0];self.assertNotIn('(monis)',actual);self.assertNotIn('węzeł',actual)
    self.assertTrue(actual==name or b.execute('SELECT 1 FROM przystanki WHERE id<? AND nazwa=?',(OFFSET,actual)).fetchone())
   self.assertEqual(b.execute('SELECT count(*) FROM przystanki WHERE id<20000000').fetchone()[0],b.execute("SELECT count(*) FROM SRG_SOURCE_IDS WHERE source='MKS'").fetchone()[0]+a.execute('SELECT count(*) FROM przystanki').fetchone()[0]-b.execute('SELECT count(*) FROM SRG_STOP_LINKS').fetchone()[0])
   self.assertEqual(b.execute('SELECT count(*) FROM przystanki').fetchone()[0],b.execute('SELECT count(distinct id) FROM przystanki').fetchone()[0])
   self.assertEqual(b.execute('SELECT count(*) FROM wezly').fetchone()[0],0);self.assertEqual(b.execute('SELECT count(*) FROM przystanki WHERE id>=20000000').fetchone()[0],0)
   self.assertNotIn('1',b.execute('SELECT linieA FROM przystanki WHERE id=?',(465,)).fetchone()[0].split(','))
 def test_shared_platform_is_one_marker_with_both_lines(self):
  with closing(sqlite3.connect(ROOT/'data/mybus-combined.sqlite')) as db:
   for own,mks in db.execute('SELECT monis_id,mks_id FROM SRG_STOP_LINKS'):
    self.assertIsNone(db.execute('SELECT id FROM przystanki WHERE id=?',(OFFSET+own,)).fetchone())
    self.assertEqual(db.execute("SELECT combined_id FROM SRG_SOURCE_IDS WHERE source='MONIS' AND source_id=?",(own,)).fetchone()[0],mks)
    self.assertIn('MONIS',db.execute('SELECT linieA FROM przystanki WHERE id=?',(mks,)).fetchone()[0].split(','))
   lines=set(db.execute('SELECT linieA FROM przystanki WHERE id=465').fetchone()[0].split(','));self.assertIn('14',lines);self.assertFalse(lines & {'1','11'})
   for (path,) in db.execute("SELECT trasa FROM kierunki WHERE war_trasy LIKE 'MONIS:%'"):
    for sid in path.split(','):
     self.assertIsNotNone(db.execute('SELECT id FROM przystanki WHERE id=?',(int(sid),)).fetchone())
  api=Combined(PassengerApp());node=api.convert('<R><S id="154"/></R>')[0];self.assertEqual(node.get('id'),'465')
 def test_xml_ids_and_variant_are_namespaced(self):
  r=monis_xml('<Departures><D i="123" dd="abc" n="998"/></Departures>');self.assertEqual(r[0].get('i'),'-124');self.assertEqual(r[0].get('dd'),'MONIS:abc');self.assertEqual(r[0].get('n'),'998')
  r=monis_xml('<R><S i1="1" i2="111"/></R>');self.assertEqual(r[0].get('i1'),str(OFFSET+1));self.assertEqual(r[0].get('i2'),str(OFFSET+111))
 def test_old_mks_variant_is_not_hidden_by_new_phone_timetable(self):
  api=Combined(PassengerApp());api.app.vehicle_provider=lambda:[]
  with patch('combined_compat.MKS.get',return_value=b'<VL><V nb="58" nr="14" wt="OLD"/><V nb="68" nr="22" wt="OLD"/></VL>') as fetch,patch.object(api.monis,'vehicles',return_value='<VL/>') as own:
   reply=ET.fromstring(api.handle('GetVehicles',{'cRouteLst':'14,MONIS','cDirLst':'NEW,MONIS:own-pattern','cTrackLst':'new-track'})[1])
   args=fetch.call_args.args[1];self.assertEqual(args['cRouteLst'],'');self.assertEqual(args['cDirLst'],'');self.assertEqual(args['cTrackLst'],'')
   self.assertEqual(own.call_args.args[0]['cDirLst'],'own-pattern');self.assertEqual([v.get('wt') for v in reply],['OLD'])
 def test_live_mks_course_wins_over_new_phone_variant(self):
  api=Combined(PassengerApp())
  raw=b'<R r="14" t="old"><T i1="465" i2="693"/><T i1="693" i2="693"/></R>'
  with patch('combined_compat.MKS.get',return_value=raw) as fetch:
   result=api.handle('GetRouteVariantWithTransitPoints',{'nIdKursu':'74','cRoute':'14','cRouteVariant':'new','nIdPodm':'0'})
   args=fetch.call_args.args[1];self.assertEqual(args['nIdKursu'],'74');self.assertEqual(args['cRouteVariant'],'');self.assertEqual(args['cRoute'],'');self.assertEqual(args['nIdPodm'],'-1');self.assertEqual(result[1],raw)
 def test_unfiltered_map_includes_mks_positions_from_unknown_timetables(self):
  api=Combined(PassengerApp())
  with patch('combined_compat.MKS.get',return_value=b'<VL><V id="55" nb="55" nr="1" wt="old-rj"/><V id="59" nb="59" nr="" wt=""/></VL>') as fetch,patch.object(api.monis,'vehicles',return_value='<VL/>'):
   root=ET.fromstring(api.handle('GetVehicles',{})[1]);self.assertEqual([v.get('nb') for v in root],['55','59']);fetch.assert_called_once()
 def test_shared_city_line_is_requested_from_both_sources(self):
  api=Combined(PassengerApp());api.app._extraLineNames={'1','102'}
  with patch('combined_compat.MKS.get',return_value=b'<VL><V nb="55" nr="1" wt="old-rj"/></VL>') as fetch,patch.object(api.monis,'vehicles',return_value='<VL/>') as own:
   rows=ET.fromstring(api.handle('GetVehicles',{'cRouteLst':'1','cDirLst':'2','cTrackLst':'new-track'})[1])
   self.assertEqual([v.get('nr') for v in rows],['1'])
   self.assertEqual(fetch.call_args.args[1]['cRouteLst'],'');self.assertEqual(fetch.call_args.args[1]['cDirLst'],'');self.assertEqual(own.call_args.args[0]['cRouteLst'],'1');self.assertEqual(own.call_args.args[0]['cDirLst'],'')
 def test_own_only_route_does_not_fetch_all_mks(self):
  api=Combined(PassengerApp());api.app._extraLineNames={'102'}
  with patch('combined_compat.MKS.get') as fetch,patch.object(api.monis,'vehicles',return_value='<VL/>'):
   api.handle('GetVehicles',{'cRouteLst':'102','cDirLst':'MONIS:foreign-city'});fetch.assert_not_called()
 def test_mks_only_route_does_not_fetch_unfiltered_own_controllers(self):
  api=Combined(PassengerApp());api.app._extraLineNames=set()
  with patch('combined_compat.MKS.get',return_value=b'<VL><V nb="52" nr="2" wt="old-rj"/></VL>'),patch.object(api.monis,'vehicles') as own:
   root=ET.fromstring(api.handle('GetVehicles',{'cRouteLst':'2'})[1]);own.assert_not_called();self.assertEqual(root[0].get('nb'),'52')
 def test_schedule_and_version(self):
  api=Combined(PassengerApp());self.assertEqual(api.handle('CompareScheduleFile',{'nIdWersja':str(api.info['version']),'nGeneracja':'1'})[1],'<int>1</int>');self.assertEqual(api.handle('GetScheduleFile',{})[1][:2],b'\x1f\x8b')
 def test_mks_next_day_date_is_not_shifted_twice(self):
  raw=b'<CC><C gs="121260" ge="122460" js="121380" je="122460" jdr="1080" tdr="1080" wdr="120" wln="82" tln="7200" ss="100"><G i="0" g="119280" dg="2026-12-02" cw="120" w="1" t="0"/><G i="171" r="2" g="121380" dg="2026-12-02" cw="0" w="0" t="1"/><G i="27" r="2" g="122460" dg="2026-12-02" cw="0" w="0" t="0"/><G i="0" g="122460" dg="" cw="0" w="0" t="0"/></C></CC>'
  api=Combined(PassengerApp(now=lambda:datetime(2026,12,1,5,tzinfo=ZoneInfo('Europe/Warsaw'))))
  with patch('combined_compat.MKS.get',return_value=raw):c=api.connection('MKS',{'cDate':'2026-12-02'},date(2026,12,1))[0]
  self.assertEqual(c.get('gs'),'207660');self.assertEqual(c.get('ge'),'208860');self.assertEqual(c[1].get('g'),'207780');self.assertTrue(all(s.tag=='S' for s in c));self.assertEqual([int(s.get('g')) for s in c],sorted(int(s.get('g')) for s in c))
 def test_join_requires_transfer_buffer_and_limit(self):
  a=ET.fromstring('<C gs="115200" ge="117000" ss="0" jdr="1800"><S t="1" i="1" g="115200"/><S i="2" g="117000"/></C>');b=ET.fromstring('<C gs="117180" ge="118000" ss="0" jdr="820"><S i="2" g="117180"/><S t="1" i="3" g="117180"/><S i="4" g="118000"/></C>')
  self.assertIsNone(Combined.join(a,b,0));c=Combined.join(a,b,1);self.assertEqual(len(c.findall("S[@t='1']")),2);self.assertEqual(c.get('tdr'),'2800');b.set('gs','117179');self.assertIsNone(Combined.join(a,b,2))
if __name__=='__main__':unittest.main()
