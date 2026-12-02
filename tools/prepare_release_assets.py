"""Name the verified CI artifacts exactly as the installed updater expects."""
import re
import shutil
import sys
from pathlib import Path


def prepare(source, target, gradle=Path('app/build.gradle')):
    version = re.search(r"versionName\s+'([^']+)'", gradle.read_text()).group(1)
    editions = {'driver': '', 'public': '-Public', 'testgps': '-TestGPS'}
    files = [(source / f'SRGMobile-{edition}-{version}' / 'app-release.apk',
              target / f'SRGMobile{suffix}-{version}.apk')
             for edition, suffix in editions.items()]
    for src, _ in files:
        if not src.is_file():
            raise SystemExit(f'Missing verified APK: {src}')
    target.mkdir(parents=True, exist_ok=True)
    for src, dst in files:
        shutil.copyfile(src, dst)
    return version


if __name__ == '__main__':
    print('name=' + prepare(Path(sys.argv[1]), Path(sys.argv[2])))
