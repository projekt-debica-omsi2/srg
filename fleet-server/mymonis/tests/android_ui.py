"""Small ADB smoke-test helper for the local emulator (no physical device selected)."""
import subprocess,sys,re,xml.etree.ElementTree as ET
ADB=r'C:\Users\mateusz\AppData\Local\Android\Sdk\platform-tools\adb.exe'
def adb(*args):return subprocess.check_output([ADB,'-s','emulator-5554',*args],stderr=subprocess.STDOUT)
def nodes():
 adb('shell','uiautomator','dump','/sdcard/monis-ui.xml')
 return list(ET.fromstring(adb('shell','cat','/sdcard/monis-ui.xml')).iter('node'))
for action in sys.argv[1:]:
 if action.startswith('tap='):
  text=action[4:];match=next((n for n in nodes() if n.get('text')==text and n.get('bounds')!='[0,0][0,0]'),None)
  if match is None:raise RuntimeError('Not found: '+text)
  x,y,a,b=map(int,re.findall(r'\d+',match.get('bounds')));adb('shell','input','tap',str((x+a)//2),str((y+b)//2))
 elif action.startswith('text='):adb('shell','input','text',action[5:])
 elif action=='back':adb('shell','input','keyevent','4')
 elif action=='dump':print([(n.get('text'),n.get('bounds')) for n in nodes() if n.get('text') and n.get('bounds')!='[0,0][0,0]'])
