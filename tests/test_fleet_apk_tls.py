"""Verify the merged TestGPS APK, not just the main resource directory."""
import os
from pathlib import Path
import re
import subprocess
import sys
import zipfile

root = Path(__file__).resolve().parents[1]
apk = Path(sys.argv[1]) if len(sys.argv) > 1 else root / "app/build/outputs/apk/debug/app-debug.apk"
sdk = Path(os.environ.get("ANDROID_HOME", str(Path.home() / "AppData/Local/Android/Sdk")))
aapt = sdk / "build-tools/36.0.0" / ("aapt.exe" if os.name == "nt" else "aapt")

def dump(mode, *args):
    return subprocess.check_output([aapt, "dump", mode, apk, *args], encoding="utf-8", errors="replace")

config = dump("xmltree", "res/xml/network_security_config.xml")
resources = dump("resources")
assert 'C: "matixi.pl"' in config and "E: trust-anchors" in config
anchor = re.search(r"resource (0x[0-9a-f]+) [^\s]*:raw/srg_fleet_tls\b", resources)
assert anchor and "src=@" + anchor[1] in config
with zipfile.ZipFile(apk) as archive:
    assert archive.read("res/raw/srg_fleet_tls.pem") == (root / "app/src/main/res/raw/srg_fleet_tls.pem").read_bytes()
print("PASS TestGPS fleet certificate in APK")
