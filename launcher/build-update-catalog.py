"""Regenerate the unlisted APK update catalog after publishing a new APK. No AI or credentials."""
import datetime
import hashlib
import json
import os
import re
import subprocess
from pathlib import Path

ROOT=Path(os.environ.get('SRG_DOWNLOADS',str(Path.home()/'Desktop'/'SRG_PANEL_GPS'/'downloads')))
AAPT=os.environ.get('SRG_AAPT',str(Path(os.environ.get('ANDROID_HOME',str(Path.home()/'AppData'/'Local'/'Android'/'Sdk')))/'build-tools'/'36.0.0'/('aapt.exe' if os.name=='nt' else 'aapt')))
ALLOWED={'pl.matixi.srgpulpit','pl.srgmobile.classic.lcd23','pl.srgmobile.testgps','pl.srgmobile.test','pl.srgmobile.publicapp'}


def build():
    apps={}
    for path in sorted(ROOT.glob('SRG*.apk')):
        if any(s in path.name.lower() for s in ('previous','rollback','unsigned','aligned')):continue
        data=subprocess.check_output([AAPT,'dump','badging',str(path)],text=True,encoding='utf8')
        identity=re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",data)
        if not identity or identity[1] not in ALLOWED:continue
        pkg,code,version=identity.groups();code=int(code)
        if pkg in apps and apps[pkg]['versionCode']>=code:continue
        minimum=re.search(r"sdkVersion:'(\d+)'",data)
        apps[pkg]={'package':pkg,'versionCode':code,'versionName':version,'minSdk':int(minimum[1]) if minimum else 26,
                   'file':path.name,'size':path.stat().st_size,'sha256':hashlib.sha256(path.read_bytes()).hexdigest()}
    document={'schema':1,'generatedAt':datetime.datetime.now(datetime.timezone.utc).isoformat(),'apps':list(apps.values())}
    temporary=ROOT/'srg-apps-updates.json.tmp'
    temporary.write_text(json.dumps(document,ensure_ascii=False,indent=2),encoding='utf8')
    temporary.replace(ROOT/'srg-apps-updates.js')
    for pkg,entry in apps.items():print(pkg,entry['versionName'],entry['file'])


if __name__=='__main__':build()
