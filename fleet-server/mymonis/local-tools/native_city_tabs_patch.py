"""Restore the original shared line list; retain all city variants and map selections."""
from pathlib import Path
import argparse,re

def patch(root,helpers=None):
 root=Path(root)
 for relative in ['smali/com/taran/mybus/RouteListActivity.smali','smali/f4/c.smali']:
  p=root/relative;s=p.read_text(encoding='utf-8')
  s=re.sub(r'^    invoke-static \{p0\}, Lpl/matixi/mymonis/CityTabs;->(?:filter|mount)\(Landroid/app/Activity;\)V\s*$', '', s, flags=re.M)
  s=re.sub(r'    invoke-static \{v14\}, Lpl/matixi/mymonis/CityTabs;->where\(Ljava/lang/String;\)Ljava/lang/String;\s+move-result-object v14', '', s)
  p.write_text(s,encoding='utf-8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('decoded');p.add_argument('--helpers');a=p.parse_args();patch(a.decoded,a.helpers)
