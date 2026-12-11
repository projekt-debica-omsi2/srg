"""Apply own city-tab hooks to a locally decoded myBus 2.8.x copy.
Compile CityTabs.java with the Android SDK, convert with d8 and disassemble
that DEX with apktool. Supply its smali directory as --helpers.
The original application/SDK binaries are not distributed in this repository.
"""
from pathlib import Path
import argparse,re,shutil

def patch(root,helpers):
 root=Path(root);helpers=Path(helpers)
 destination=root/'smali/pl/matixi/mymonis';destination.mkdir(parents=True,exist_ok=True)
 files=list(helpers.rglob('CityTabs*.smali'))
 if not files:raise ValueError('Compile CityTabs.java first')
 for p in files:shutil.copy2(p,destination/p.name)
 p=root/'smali/com/taran/mybus/RouteListActivity.smali';s=p.read_text(encoding='utf-8')
 if 'CityTabs;->filter' not in s:
  anchor='    invoke-virtual/range {v0 .. v7}, Lf4/c;->E(Landroid/content/Context;ILjava/util/List;Ljava/util/List;Ljava/util/List;ZZ)V'
  if anchor not in s:raise ValueError('Unknown native route list loader')
  s=s.replace(anchor,anchor+'\n    invoke-static {p0}, Lpl/matixi/mymonis/CityTabs;->filter(Landroid/app/Activity;)V')
 if 'CityTabs;->mount' not in s:
  a=s.index('.method public onCreate');b=s.index('.end method',a);part=s[a:b];i=part.rfind('    return-void')
  part=part[:i]+'    invoke-static {p0}, Lpl/matixi/mymonis/CityTabs;->mount(Landroid/app/Activity;)V\n'+part[i:];s=s[:a]+part+s[b:]
 p.write_text(s,encoding='utf-8')
 p=root/'smali/g4/c.smali';s=p.read_text(encoding='utf-8').replace('const/16 v0, 0x1388','const v0, 0xea60');p.write_text(s,encoding='utf-8')
 p=root/'smali/f4/c.smali';s=p.read_text(encoding='utf-8')
 if 'CityTabs;->where' not in s:
  a=s.index('.method public x(');b=s.index('.end method',a);part=s[a:b]
  part,count=re.subn(r'(invoke-static \{v14\}, Ld4/c;->srgServiceFilter\(Ljava/lang/String;\)Ljava/lang/String;\s+move-result-object v14)',r'\1\n    invoke-static {v14}, Lpl/matixi/mymonis/CityTabs;->where(Ljava/lang/String;)Ljava/lang/String;\n    move-result-object v14',part)
  if count!=1:raise ValueError('Unknown native variant query')
  s=s[:a]+part+s[b:];p.write_text(s,encoding='utf-8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('decoded');p.add_argument('--helpers',required=True);a=p.parse_args();patch(a.decoded,a.helpers)
