import importlib.util
import tempfile
import unittest
from pathlib import Path

spec = importlib.util.spec_from_file_location('release_assets', 'tools/prepare_release_assets.py')
module = importlib.util.module_from_spec(spec)
spec.loader.exec_module(module)


class ReleaseAssetsTest(unittest.TestCase):
    def test_all_editions_have_updater_compatible_names(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            gradle = root / 'build.gradle'
            gradle.write_text("versionName '1.5.0'")
            for edition in ('driver', 'public', 'testgps'):
                path = root / 'in' / f'SRGMobile-{edition}-1.5.0' / 'app-release.apk'
                path.parent.mkdir(parents=True)
                path.write_bytes(edition.encode())
            self.assertEqual(module.prepare(root / 'in', root / 'out', gradle), '1.5.0')
            self.assertEqual({p.name for p in (root / 'out').iterdir()},
                             {'SRGMobile-1.5.0.apk', 'SRGMobile-Public-1.5.0.apk', 'SRGMobile-TestGPS-1.5.0.apk'})

    def test_incomplete_build_is_not_published(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            gradle = root / 'build.gradle'
            gradle.write_text("versionName '1.5.0'")
            with self.assertRaises(SystemExit):
                module.prepare(root / 'in', root / 'out', gradle)
            self.assertFalse((root / 'out').exists())
