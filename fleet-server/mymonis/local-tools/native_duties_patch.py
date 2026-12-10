"""Patch a user-supplied decoded myBus 2.8.x copy; no third-party APK bundled.

Usage: python native_duties_patch.py DECODED --version NAME --code NUMBER
Build the resulting copy with apktool and sign using its existing compatible key.
"""
import argparse,re
from pathlib import Path
def patch(root,version,code):
 root=Path(root)
 p=root/'AndroidManifest.xml';s=p.read_text(encoding='utf-8');s=re.sub(r'android:versionCode="\d+"',f'android:versionCode="{code}"',s);s=re.sub(r'android:versionName="[^"]+"',f'android:versionName="{version}"',s);p.write_text(s,encoding='utf-8')
 p=root/'apktool.yml';s=p.read_text(encoding='utf-8');s=re.sub(r'versionCode: \d+',f'versionCode: {code}',s);s=re.sub(r'versionName: [^\n]+',f'versionName: {version}',s);p.write_text(s,encoding='utf-8')
 p=root/'smali/f4/c.smali';s=p.read_text(encoding='utf-8');s,n=re.subn(r'\.method public j\(\)Z.*?\.end method','.method public j()Z\n    .locals 1\n    const/4 v0, 0x1\n    return v0\n.end method',s,count=1,flags=re.S)
 if n!=1:raise ValueError('Unknown native capability method')
 p.write_text(s,encoding='utf-8')
 p=root/'smali/d4/c.smali';s=p.read_text(encoding='utf-8');a=s.index('.method public C()Z');b=s.index('.end method',a);s=s[:a]+s[a:b].replace('const/4 v2, 0x0','const/4 v2, 0x1')+s[b:];p.write_text(s,encoding='utf-8')
 p=root/'smali/com/taran/mybus/j$n.smali';s=p.read_text(encoding='utf-8');s=s.replace('const/4 v1, 0x0\n    iput-boolean v1, v0, Lcom/taran/mybus/j$n;->q:Z','const/4 v1, 0x1\n    iput-boolean v1, v0, Lcom/taran/mybus/j$n;->q:Z');p.write_text(s,encoding='utf-8')
 p=root/'smali/pl/matixi/mymonis/MonisDutyLabel.smali'
 if p.exists():
  s=p.read_text(encoding='utf-8')
  if ':srg_idle_decoration' not in s:
   pattern=r'(\.method public static decorate\([^\n]+\n\s*\.(?:locals|registers) \d+\n)'
   insert='\n    invoke-static/range {p0 .. p0}, Lpl/matixi/mymonis/MonisDutyLabel;->idle(Ljava/lang/Object;)Z\n    move-result v0\n    if-nez v0, :srg_idle_decoration\n    return-object p1\n    :srg_idle_decoration\n'
   s,n=re.subn(pattern,lambda m:m[1]+insert,s,count=1)
   if n!=1:raise ValueError('Unknown legacy decorator')
   p.write_text(s,encoding='utf-8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('decoded');p.add_argument('--version',required=True);p.add_argument('--code',required=True,type=int);a=p.parse_args();patch(a.decoded,a.version,a.code)
