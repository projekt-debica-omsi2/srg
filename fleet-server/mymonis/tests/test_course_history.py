import unittest,tempfile,json
from pathlib import Path
from course_history import track_live,track_catalog,atomic
class CourseTrackingTests(unittest.TestCase):
 def course(self,time='2026-12-02T16:00:00+01:00'):
  return {'sourceTrainId':'123','receivedAt':time,'displayLine':'IC 7 TEST','name':'TEST','number':'7','category':'IC','origin':'A','destination':'B','stops':[{'sequence':1,'name':'A','stationLat':50.,'stationLon':22.,'plannedArrival':'16:00','plannedDeparture':'16:01','reportedArrival':'16:00','reportedDeparture':'16:01','arrivalDelayMinutes':0,'departureDelayMinutes':0,'platform':'1','track':'2'}]}
 def test_no_change_keeps_version_and_updates_check(self):
  with tempfile.TemporaryDirectory() as td:
   folder=Path(td);a=track_live(folder,self.course());b=track_live(folder,self.course('2026-12-02T16:01:00+01:00'));state=json.loads(b.read_text(encoding='utf-8'))['tracking'];self.assertEqual(state['version'],1);self.assertEqual(state['checks'],2);self.assertEqual(len(list((folder/'historia-kursow/2026-12-02/123').glob('*.json'))),1)
 def test_timetable_and_delay_changes_are_separate_and_archived(self):
  with tempfile.TemporaryDirectory() as td:
   folder=Path(td);track_live(folder,self.course());c=self.course('2026-12-02T16:02:00+01:00');c['stops'][0].update(departureDelayMinutes=21,reportedDeparture='16:22');p=track_live(folder,c);state=json.loads(p.read_text(encoding='utf-8'))['tracking'];self.assertEqual(state['version'],2);self.assertEqual(state['timetableVersion'],1);self.assertEqual(state['lastChangeKinds'],['delay'])
   c=self.course('2026-12-02T16:03:00+01:00');c['stops'][0]['plannedDeparture']='16:02';p=track_live(folder,c);state=json.loads(p.read_text(encoding='utf-8'))['tracking'];self.assertEqual(state['timetableVersion'],2);self.assertEqual(len(list((folder/'historia-kursow/2026-12-02/123').glob('*.json'))),3)
 def test_catalog_tracks_added_removed_and_changed_without_name_matching(self):
  with tempfile.TemporaryDirectory() as td:
   folder=Path(td);first=folder/'first';second=folder/'second';index=[{'id':i,'displayLine':'same name','file':i+'.json'} for i in ['1','2']]
   for item in index:atomic(first/item['file'],{'id':item['id'],'departure':'16:00'})
   a=track_catalog(folder,first,index,{'sourceSha256':'first'});self.assertEqual(a['added'],['1','2'])
   index=[{'id':i,'displayLine':'same name','file':i+'.json'} for i in ['1','3']]
   for item in index:atomic(second/item['file'],{'id':item['id'],'departure':'16:05'})
   a=track_catalog(folder,second,index,{'sourceSha256':'second'});self.assertEqual(a['added'],['3']);self.assertEqual(a['removed'],['2']);self.assertEqual(a['changed'],['1']);self.assertTrue((first/'2.json').exists())
if __name__=='__main__':unittest.main()
