# Run with python -X utf8 in the local mybus20 packaging directory (build22.py, build22/region.gz and publish23.py).
from pathlib import Path
p=Path('build22.py').read_text().replace('build22','build24').replace('monis.22','monis.24').replace('test22','test24').replace('178','180')
p=p.replace("patch(src+'MainActivity.smali',resume)",'''def classic(s):
    s=resume(s)
    a=s.index('    new-instance v1, Landroid/content/Intent;',s.index('->m0(Ljava/lang/String;Z)V',s.rindex('.method',0,s.index('Lcom/taran/mybus/WhatsNewActivity;'))))
    b=s.index('    :cond_0',a)
    assert 'WhatsNewActivity' in s[a:b]
    return s[:a]+s[b:]
patch(src+'MainActivity.smali',classic)
def center(s):
    a=s.index('    const-string p1, "centerMode"')
    b=s.index('    invoke-virtual {v0, v1}, Landroid/os/Bundle;->getInt',a)
    return s[:b]+'    const-string v1, "centerMode"\\n'+s[b:]
patch(src+'MapBusStopActivity.smali',center)
shutil.copyfile(r/'build22/region.gz',build/'region.gz')''')
Path('build24.py').write_text(p)
p=Path('publish23.py').read_text().replace('23','24').replace('22','23').replace('179','180').replace('Nowa mapa Region 24, wyszukiwarka i odjazdy.','Klasyczne menu i mapa myBus. Rozkład startowy w aplikacji.')
Path('publish24.py').write_text(p)
