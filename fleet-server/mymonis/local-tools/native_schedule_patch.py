"""Replace whole-file RAM buffering in both native timetable update paths."""
from pathlib import Path
import shutil,re,argparse

def patch(root,helpers):
 root=Path(root);destination=root/'smali/pl/matixi/mymonis';destination.mkdir(parents=True,exist_ok=True)
 files=list(Path(helpers).rglob('NativeSchedule*.smali'))
 if not files:raise ValueError('Compile NativeSchedule.java first')
 for f in files:shutil.copy2(f,destination/f.name)
 for name,loader in [('MainLoaderActivity$c.smali',True),('MainActivity$b.smali',False)]:
  p=root/'smali/com/taran/mybus'/name;s=p.read_text(encoding='utf-8')
  if 'NativeSchedule;->install' in s:continue
  start=s.index('    const/16 v2, 0x400' if loader else '    const/16 v0, 0x400')
  needle='    invoke-virtual {v3}, Ljava/io/InputStream;->close()V' if loader else '    invoke-virtual {v2}, Ljava/io/InputStream;->close()V'
  end=s.index(needle,start)+len(needle)
  if 'ByteArrayOutputStream' not in s[start:end]:raise ValueError('Unknown native downloader')
  owner='MainLoaderActivity' if loader else 'MainActivity';reg='v2' if loader else 'v0'
  replacement=f'    iget-object {reg}, p0, Lcom/taran/mybus/{owner}$'+('c' if loader else 'b')+f';->a:Lcom/taran/mybus/{owner};\n'
  replacement+=f'    invoke-virtual {{{reg}}}, Landroid/content/Context;->getApplicationContext()Landroid/content/Context;\n    move-result-object {reg}\n'
  if loader:
   replacement+='    invoke-static {v2, p0, v1}, Lpl/matixi/mymonis/NativeSchedule;->install(Landroid/content/Context;Ljava/lang/Object;Z)V\n'
   replacement+='    :try_end_1\n    .catch Ld4/b0; {:try_start_1 .. :try_end_1} :catch_2\n    .catch Ljava/lang/Exception; {:try_start_1 .. :try_end_1} :catch_0\n    :try_start_2\n'
  else:replacement+='    const/4 v2, 0x0\n    invoke-static {v0, p0, v2}, Lpl/matixi/mymonis/NativeSchedule;->install(Landroid/content/Context;Ljava/lang/Object;Z)V\n'
  s=s[:start]+replacement+s[end:];p.write_text(s,encoding='utf-8')
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('decoded');p.add_argument('--helpers',required=True);a=p.parse_args();patch(a.decoded,a.helpers)
