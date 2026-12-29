import unittest
from xml.etree import ElementTree as ET
from server import classic_vehicle_xml, map_query

class ClassicMap(unittest.TestCase):
    def test_empty_favorites(self):
        path = '/mymonis/wszystko/SchedulesService.svc/GetVehicles'
        query = path + '?cTrackLst=&cIdLst=&cNbLst=&cDirLst=%25none%25&cKrsLst=&cRouteLst=%25none%25'
        self.assertEqual(map_query(query), path)
        for filtered in (query + '&cNbLst=7', path + '?cRouteLst=1'):
            self.assertEqual(map_query(filtered), filtered)

    def test_missing_fields_do_not_break_remaining_vehicles(self):
        data = classic_vehicle_xml(b'<VL><V nb="7"/><V nb="54" c="KN" nap="1"/></VL>')
        first, second = ET.fromstring(data)
        self.assertEqual(first.get('c'), '')
        self.assertEqual(first.get('nap'), '0')
        self.assertEqual(second.get('c'), 'KN')
        self.assertEqual(second.get('nap'), '1')
        self.assertEqual(classic_vehicle_xml(data), data)
