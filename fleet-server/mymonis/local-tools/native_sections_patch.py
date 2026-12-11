"""Add recycled, native-styled city/mode sections without city tabs."""
from pathlib import Path
import argparse,re,shutil

def patch(root,helpers):
 root=Path(root);helpers=Path(helpers)
 dest=root/'smali/pl/matixi/mymonis';dest.mkdir(parents=True,exist_ok=True)
 files=list(helpers.rglob('NativeSections*.smali'))
 if not files:raise ValueError('Compile NativeSections.java first')
 for f in files:shutil.copy2(f,dest/f.name)
 p=root/'smali/com/taran/mybus/RouteListActivity.smali';s=p.read_text(encoding='utf-8')
 if 'NativeSections;->refresh' not in s:
  a=s.index('.method f()V');b=s.index('.end method',a);part=s[a:b];i=part.rfind('    return-void')
  s=s[:a]+part[:i]+'    invoke-static {p0}, Lpl/matixi/mymonis/NativeSections;->refresh(Landroid/app/Activity;)V\n'+part[i:]+s[b:]
 p.write_text(s,encoding='utf-8')
 p=root/'smali/com/taran/mybus/RouteListActivity$d.smali';s=p.read_text(encoding='utf-8')
 if 'NativeSections;->refresh' not in s:
  a=s.index('.method public onTextChanged');b=s.index('.end method',a);part=s[a:b];i=part.rfind('    return-void')
  hook='    iget-object p1, p0, Lcom/taran/mybus/RouteListActivity$d;->n:Lcom/taran/mybus/RouteListActivity;\n    invoke-static {p1}, Lpl/matixi/mymonis/NativeSections;->refresh(Landroid/app/Activity;)V\n'
  s=s[:a]+part[:i]+hook+part[i:]+s[b:]
 p.write_text(s,encoding='utf-8')
 p=root/'smali/f4/c.smali';s=p.read_text(encoding='utf-8')
 if 'NativeSections;->where' not in s:
  a=s.index('.method public x(');b=s.index('.end method',a);part=s[a:b]
  # Old MKS rows have padded line numbers; imported city rows use bare numbers.
  part=part.replace('numer=?','rtrim(numer)=rtrim(?)')
  part,count=re.subn(r'(invoke-static \{v14\}, Ld4/c;->srgServiceFilter\(Ljava/lang/String;\)Ljava/lang/String;\s+move-result-object v14)',r'\1\n    invoke-static {v14}, Lpl/matixi/mymonis/NativeSections;->where(Ljava/lang/String;)Ljava/lang/String;\n    move-result-object v14',part)
  if count!=1:raise ValueError('Unknown direction query')
  s=s[:a]+part+s[b:]
 p.write_text(s,encoding='utf-8')
 p=root/'smali/com/taran/mybus/TracksListActivity.smali';s=p.read_text(encoding='utf-8')
 s=s.replace('invoke-virtual {p1, v1, v0}, Lf4/c;->x(Ljava/lang/String;Z)Ljava/util/List;','invoke-static {p0, p1, v1, v0}, Lpl/matixi/mymonis/NativeSections;->directions(Landroid/app/Activity;Ljava/lang/Object;Ljava/lang/String;Z)Ljava/util/List;')
 p.write_text(s,encoding='utf-8')
 p=root/'smali/g4/e.smali';s=p.read_text(encoding='utf-8')
 if 'NativeSections;->filterVehicles' not in s:
  a=s.index('.method public B(');b=s.index('.end method',a);part=s[a:b]
  # v1 is the transport instance, v0 is dead at this successful return.
  anchor='    return-object v2';assert part.count(anchor)==1
  part=part.replace(anchor,'    iget-object v0, v1, Lg4/c;->o:Landroid/content/Context;\n    invoke-static {v2, v0}, Lpl/matixi/mymonis/NativeSections;->filterVehicles(Ljava/util/List;Landroid/content/Context;)Ljava/util/List;\n    move-result-object v2\n'+anchor)
  s=s[:a]+part+s[b:]
 p.write_text(s,encoding='utf-8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('decoded');p.add_argument('--helpers',required=True);a=p.parse_args();patch(a.decoded,a.helpers)
