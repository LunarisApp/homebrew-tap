"""Exercise the tap updater with signed, ad-hoc, and older release fixtures."""

from contextlib import redirect_stdout
import hashlib
import importlib.util
import io
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

SPEC = importlib.util.spec_from_file_location("update_release", Path(__file__).with_name("update-release.py"))
UPDATER = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(UPDATER)


class UpdateReleaseTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.before = {
            UPDATER.FORMULA: '''class Lunaris < Formula
  url "https://github.com/LunarisApp/lunaris/releases/download/v0.0.9/" \\
      "lunaris-cli-0.0.9-universal-apple-darwin.zip"
  sha256 "''' + "a" * 64 + '''"
  test do
  end
end
''',
            UPDATER.CASK: '''cask "lunaris" do
  version "0.0.9"
  sha256 "''' + "b" * 64 + '''"

  url "https://github.com/LunarisApp/lunaris/releases/download/v#{version}/" \\
      "Lunaris-desktop-#{version}-universal.dmg"
  name "Lunaris"
  app "Lunaris.app"
end
''',
        }
        for name, body in self.before.items():
            path = self.root / name
            path.parent.mkdir(exist_ok=True)
            path.write_text(body)

    def read(self, name):
        return (self.root / name).read_text()

    def release(self, version="0.0.10", *, arm=True, intel=True, universal=False, corrupt=None, adhoc=False):
        cli = f"lunaris-cli-{version}-universal-apple-darwin.zip"
        apple = f"Lunaris-desktop-{version}-aarch64-apple-darwin.dmg"
        mac_intel = f"Lunaris-desktop-{version}-x86_64-apple-darwin{'-adhoc' if adhoc else ''}.dmg"
        old = f"Lunaris-desktop-{version}-universal.dmg"
        names = [cli] + [name for present, name in ((arm, apple), (intel, mac_intel), (universal, old)) if present]
        digests = {name: hashlib.sha256(name.encode()).hexdigest() for name in names}

        def github(operation, action, *args):
            self.assertEqual(operation, "release")
            if action == "view":
                return json.dumps(dict(tagName=f"v{version}", isDraft=False, isPrerelease=False,
                                       assets=[{"name": name} for name in names]))
            self.assertEqual(action, "download")
            out = Path(args[args.index("--dir") + 1])
            requested = {args[i + 1] for i, arg in enumerate(args) if arg == "--pattern"} - {"SHA256SUMS"}
            for name in requested:
                (out / name).write_bytes(b"corrupt" if name == corrupt else name.encode())
            (out / "SHA256SUMS").write_text("\n".join(f"{digest}  {name}" for name, digest in digests.items()))
            return ""

        with patch.object(UPDATER, "gh", github), redirect_stdout(io.StringIO()):
            UPDATER.update(f"v{version}", self.root)
        return digests

    def test_split_upgrade_and_repeat(self):
        hashes = self.release(universal=True)
        cli = self.read(UPDATER.FORMULA)
        cask = self.read(UPDATER.CASK)
        self.assertIn("lunaris-cli-0.0.10-universal-apple-darwin.zip", cli)
        self.assertIn(hashes["lunaris-cli-0.0.10-universal-apple-darwin.zip"], cli)
        self.assertIn('arch arm: "aarch64-apple-darwin", intel: "x86_64-apple-darwin"', cask)
        self.assertIn('Lunaris-desktop-#{version}-#{arch}.dmg', cask)
        self.assertIn(f'sha256 arm: "{hashes["Lunaris-desktop-0.0.10-aarch64-apple-darwin.dmg"]}"', cask)
        self.assertIn(f'intel: "{hashes["Lunaris-desktop-0.0.10-x86_64-apple-darwin.dmg"]}"', cask)
        self.release()
        self.assertEqual(cli, self.read(UPDATER.FORMULA))
        self.assertEqual(cask, self.read(UPDATER.CASK))

    def test_mixed_signing_and_legacy_universal(self):
        self.release(adhoc=True)
        cask = self.read(UPDATER.CASK)
        self.assertIn('intel: "x86_64-apple-darwin-adhoc"', cask)
        self.assertIn("Some downloads use ad-hoc code signing.", cask)
        self.release("0.0.11", arm=False, intel=False, universal=True)
        cask = self.read(UPDATER.CASK)
        self.assertIn("Lunaris-desktop-#{version}-universal.dmg", cask)
        self.assertNotIn("caveats", cask)
        self.assertNotIn("arch arm", cask)

    def test_missing_native_asset_never_writes(self):
        with self.assertRaisesRegex(ValueError, "Missing release asset"):
            self.release(intel=False, universal=True)
        self.assert_unchanged()

    def test_bad_checksum_never_writes(self):
        with self.assertRaisesRegex(ValueError, "Checksum mismatch"):
            self.release(corrupt="Lunaris-desktop-0.0.10-x86_64-apple-darwin.dmg")
        self.assert_unchanged()

    def test_refuses_downgrade(self):
        with self.assertRaisesRegex(ValueError, "Refusing downgrade"):
            self.release("0.0.8")
        self.assert_unchanged()

    def test_reject_unpublished_or_invalid_releases(self):
        for change in ({"isDraft": True}, {"isPrerelease": True}, {"tagName": "v0.0.10-rc.1"}):
            release = {"tagName": "v0.0.10", "isDraft": False, "isPrerelease": False, "assets": [], **change}
            with self.subTest(change=change), patch.object(UPDATER, "gh", return_value=json.dumps(release)):
                with self.assertRaises(ValueError):
                    UPDATER.update(root=self.root)
            self.assert_unchanged()

    def assert_unchanged(self):
        self.assertEqual(self.before, {name: self.read(name) for name in self.before})


if __name__ == "__main__":
    unittest.main()
