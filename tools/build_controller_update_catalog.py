"""Index APK updates by package AND signer. Keeps legacy signing lines separate."""
import hashlib,json,os,re,subprocess
from pathlib import Path
root=Path(os.environ.get('SRG_DOWNLOADS',str(Path.home()/'Desktop/SRG_PANEL_GPS/downloads')))
sdk=Path(os.environ.get('ANDROID_HOME',str(Path.home()/'AppData/Local/Android/Sdk')))/'build-tools/36.0.0'
apps=[]
for path in sorted(root.glob('SRGMobile*.apk')):
 if any(word in path.name.lower() for word in ('previous','rollback','unsigned','aligned')):continue
 badging=subprocess.check_output([str(sdk/('aapt.exe' if os.name=='nt' else 'aapt')),'dump','badging',str(path)],text=True,encoding='utf-8')
 match=re.search(r"package: name='([^']+)' versionCode='(\d+)' versionName='([^']+)'",badging)
 if not match or not match[1].startswith('pl.srgmobile.'):continue
 signatures=subprocess.check_output([str(sdk/('apksigner.bat' if os.name=='nt' else 'apksigner')),'verify','--print-certs',str(path)],text=True)
 certs=re.findall(r'Signer #\d+ certificate SHA-256 digest: ([a-fA-F0-9]+)',signatures)
 if len(certs)!=1:continue
 minimum=re.search(r"sdkVersion:'(\d+)'",badging)
 apps.append({'package':match[1],'versionCode':int(match[2]),'versionName':match[3],'signerSha256':certs[0].lower(),'file':path.name,'sha256':hashlib.sha256(path.read_bytes()).hexdigest(),'minSdk':int(minimum[1]) if minimum else 26})
temporary=root/'srg-controller-updates.tmp';temporary.write_text(json.dumps({'schema':1,'apps':apps},indent=2),encoding='utf-8');temporary.replace(root/'srg-controller-updates.js')
print('Indexed updates:',len(apps))
