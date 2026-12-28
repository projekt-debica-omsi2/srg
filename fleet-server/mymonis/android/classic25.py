from pathlib import Path
p=Path('build24.py').read_text().replace('build24','build25').replace('monis.24','monis.25').replace('test24','test25').replace('180','181')
p=p.replace('def run(args):','''import re
def original(s):
    return re.sub(r'    invoke-static [{].*?[}], Lpl/matixi/mymonis/NativeSections;->refresh.*?\\n','',s)
for name in ['RouteListActivity','RouteListActivity$d']:
    patch(src+name+'.smali',original)
patch('smali/g4/e.smali',lambda s:replace(s,'    invoke-static {v2, v0}, Lpl/matixi/mymonis/NativeSections;->filterVehicles(Ljava/util/List;Landroid/content/Context;)Ljava/util/List;\\n    move-result-object v2\\n',''))
for path,tram,train,vehicle,new in [('values-pl','Linie tramwajowe','Pociągi','Tramwaj','Pociąg'),('values','Tram routes','Trains','Tram','Train')]:
    patch('res/'+path+'/strings.xml',lambda s:s.replace('>'+tram+'<','>'+train+'<').replace('>'+vehicle+'<','>'+new+'<'))
for file in ['route_item_t','route_item_t_fav']:
    patch('res/layout/'+file+'.xml',lambda s:s.replace('android:layout_width="50.0sp"','android:layout_width="124.0sp"'))
patch('res/layout/route_list.xml',lambda s:'\\n'.join(line.replace('80.0sp','160.0sp') if 'gvRoutesT' in line else line for line in s.split('\\n')))
def run(args):''')
Path('build25.py').write_text(p,encoding='utf8')
p=Path('publish24.py').read_text().replace('24','25').replace('23','24').replace('180','181').replace('Klasyczne menu i mapa myBus.', 'Oryginalna lista linii bez podziału na przewoźników. Pociągi pod własną nazwą.')
Path('publish25.py').write_text(p,encoding='utf8')
