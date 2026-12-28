import os, subprocess, sys
from pathlib import Path
here = Path(__file__).resolve().parent
os.environ["MONIS_PY"] = str(Path(sys.executable).with_name("python.exe"))
sys.exit(subprocess.call([os.environ["COMSPEC"], "/d", "/c", "UPDATE.bat"], cwd=here,
    creationflags=subprocess.CREATE_NO_WINDOW, stdin=subprocess.DEVNULL,
    stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL))
