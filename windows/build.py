"""Build a Windows x86 portable package using an official, hash-checked Electron runtime."""
from pathlib import Path
import argparse,urllib.request,hashlib,zipfile,shutil,json
ROOT=Path(__file__).resolve().parent; REPO=ROOT.parent
VERSION='22.3.27';ARCHIVE=f'electron-v{VERSION}-win32-ia32.zip'
EXPECTED='1119ac7112590cb9c10a8c9b0bb5be65c0e11648a4f1311e6b7a5a00e497c2ce'
def build(output,cache):
 output=Path(output).resolve();cache=Path(cache).resolve();cache.mkdir(parents=True,exist_ok=True)
 base=f'https://github.com/electron/electron/releases/download/v{VERSION}/'
 runtime=cache/ARCHIVE
 if not runtime.exists():urllib.request.urlretrieve(base+ARCHIVE,runtime)
 digest=hashlib.sha256(runtime.read_bytes()).hexdigest()
 if digest!=EXPECTED:raise RuntimeError('Błędny SHA256 środowiska Electron')
 checks=urllib.request.urlopen(base+'SHASUMS256.txt',timeout=30).read().decode()
 if not any(line.split()[0]==EXPECTED and line.split()[-1].lstrip('*')==ARCHIVE for line in checks.splitlines()):raise RuntimeError('Brak potwierdzenia sumy w oficjalnym wydaniu')
 output.mkdir(parents=True,exist_ok=True)
 with zipfile.ZipFile(runtime) as z:z.extractall(output)
 target=output/'resources/app';target.mkdir(parents=True,exist_ok=True)
 for name in ('main.cjs','preload.cjs','core.cjs','lcd-server.cjs','device.js','camera-self-test.cjs','camera-self-test.html','renderer.js','gps.ps1','package.json'):shutil.copy2(ROOT/name,target/name)
 shutil.copytree(REPO/'app/src/main/assets',target/'assets',dirs_exist_ok=True)
 # Only portable installation assets: no credentials, local settings or development logs.
 (output/'electron.exe').replace(output/'SRGMobile.exe')
 shutil.copy2(ROOT/'README.md',output/'CZYTAJ.md')
 archive=Path(shutil.make_archive(str(output),'zip',output))
 (archive.with_suffix('.zip.sha256')).write_text(hashlib.sha256(archive.read_bytes()).hexdigest()+'  '+archive.name+'\n')
 print(json.dumps({'folder':str(output),'archive':str(archive),'bytes':archive.stat().st_size}))
if __name__=='__main__':
 p=argparse.ArgumentParser();p.add_argument('--output',required=True);p.add_argument('--cache',required=True);a=p.parse_args();build(a.output,a.cache)
