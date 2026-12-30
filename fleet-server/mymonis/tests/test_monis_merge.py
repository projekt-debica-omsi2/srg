import sys, unittest, json
from pathlib import Path
from xml.etree import ElementTree as ET
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from server import merge_monis_departures

class MergeTest(unittest.TestCase):
 def test_details(self):
  raw='<Departures><D i="1" t="300" d="DĘBICA" r="MONIS" dd="A" vn="Kursówka: B"/><D i="2" t="300" d="Dębica Dworzec Autobusowy" r="MONIS" dd="B" n="007" vn="Sterownik online 007 · Kursówka: S-6"/></Departures>'
  d,=ET.fromstring(merge_monis_departures(raw)).findall('D')
  self.assertEqual(d.get('n'),'007')
  self.assertIn('S-6 / B',d.get('vn'))
  self.assertEqual({x['i'] for x in json.loads(d.get('srgVariants'))},{'1','2'})
 def test_distinct(self):
  for change in (dict(t='301'),dict(d='Rzeszów'),dict(r='MKS'),dict(iks='20270102'),dict(n='777')):
   a=dict(t='300',d='Dębica',r='MONIS',iks='20270101',n='007')
   root=ET.Element('Departures')
   ET.SubElement(root,'D',a)
   ET.SubElement(root,'D',dict(a,**change))
   raw=ET.tostring(root,encoding='utf-8')
   self.assertEqual(merge_monis_departures(raw),raw)
if __name__=='__main__':unittest.main()

