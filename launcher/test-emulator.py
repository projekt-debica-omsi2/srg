"""Native UI tests. Only emulator-5554; never changes the default HOME application."""
import os
from pathlib import Path
import re
import subprocess
import time
import xml.etree.ElementTree as ET

ADB=os.environ.get('ADB',str(Path(os.environ.get('ANDROID_HOME',str(Path.home()/'AppData'/'Local'/'Android'/'Sdk')))/'platform-tools'/('adb.exe' if os.name=='nt' else 'adb')))
PKG='pl.matixi.srgpulpit'


def adb(*args):
    return subprocess.check_output([ADB,'-s','emulator-5554',*args],text=True,encoding='utf8',timeout=20).strip()


def nodes():
    for _ in range(3):
        adb('shell','rm','-f','/sdcard/srg-shell-test.xml')
        adb('shell','uiautomator','dump','--compressed','/sdcard/srg-shell-test.xml')
        try:
            result=list(ET.fromstring(adb('shell','cat','/sdcard/srg-shell-test.xml')).iter('node'))
            if result:return result
        except (subprocess.CalledProcessError,ET.ParseError):pass
        time.sleep(.5)
    raise AssertionError('No fresh UI hierarchy')


def tap(text,contains=False):
    for node in nodes():
        value=node.get('text','')
        if (text in value) if contains else (text==value):
            x1,y1,x2,y2=map(int,re.findall(r'\d+',node.get('bounds')))
            adb('shell','input','tap',str((x1+x2)//2),str((y1+y2)//2))
            time.sleep(.5)
            return
    raise AssertionError('Missing UI: '+text)


def zen(expected):
    for _ in range(25):
        if adb('shell','settings','get','global','zen_mode')==str(expected):return
        time.sleep(.2)
    raise AssertionError('DND did not reach '+str(expected))


assert adb('shell','settings','get','global','zen_mode')=='0'
adb('shell','cmd','notification','allow_dnd',PKG)
tap('Ustawienia')
for node in nodes():
    if node.get('text')=='Wyciszaj powiadomienia w trybie Sterownik' and node.get('checked')!='true':
        tap('Wyciszaj powiadomienia w trybie Sterownik');break
adb('shell','input','keyevent','4')
tap('Sterownik');zen(1)
print('PASS driver profile activates own DND')
tap('Ustawienia')
assert 'ShellSettingsActivity' in adb('shell','dumpsys','activity','activities')
adb('shell','input','keyevent','4');zen(1)
print('PASS separate settings activity and Back preserves driver profile')
tap('SRGMobile')
if any('pl.srgmobile.classic.lcd23' in n.get('text','') for n in nodes()):
    tap('pl.srgmobile.classic.lcd23',contains=True)
assert 'pl.srgmobile.classic.lcd23' in adb('shell','dumpsys','activity','activities')
zen(1)
print('PASS SRG selection and persistent DND while SRG is running')
adb('shell','am','start','-n',PKG+'/.HomeActivity')
tap('Multimedia');zen(0)
print('PASS multimedia profile releases driver DND')
tap('Aplikacje')
assert any(n.get('class')=='android.widget.EditText' for n in nodes())
print('PASS native application picker')
adb('shell','input','keyevent','4')
tap('Android');zen(0)
homes=adb('shell','cmd','package','query-activities','--brief','-a','android.intent.action.MAIN','-c','android.intent.category.HOME')
assert PKG in homes
print('PASS registered HOME activity; default launcher not changed')
adb('shell','cmd','notification','disallow_dnd',PKG)
