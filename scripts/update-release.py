#!/usr/bin/env python3
"""Pin both Homebrew packages to verified assets from a published GitHub release."""

import argparse
import hashlib
import json
from pathlib import Path
import re
import subprocess
import tempfile

REPOSITORY = "LunarisApp/lunaris"
ROOT = Path(__file__).resolve().parents[1]
FORMULA = "Formula/lunaris.rb"
CASK = "Casks/lunaris.rb"
CLI_ASSET = "lunaris-cli-{version}-universal-apple-darwin"
DESKTOP_ASSET = "Lunaris-desktop-{version}-{arch}"
MAC_ARCHES = {"arm": "aarch64-apple-darwin", "intel": "x86_64-apple-darwin"}


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def version_tuple(version):
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError(f"Expected a stable version, got {version!r}")
    return tuple(map(int, version.split(".")))


def check_version(current, version, formula=False):
    old_version = re.search(r'^  version "([^"]+)"$', current, re.MULTILINE)
    if old_version is None and formula:
        old_version = re.search(r"releases/download/v(\d+\.\d+\.\d+)/", current)
    if old_version is None:
        raise ValueError("Missing package version")
    if version_tuple(version) < version_tuple(old_version[1]):
        raise ValueError(f"Refusing downgrade from {old_version[1]} to {version}")
    return old_version[1]


def replace_once(pattern, replacement, current):
    result, count = re.subn(pattern, lambda _: replacement, current, flags=re.MULTILINE)
    if count != 1:
        raise ValueError(f"Expected one package definition matching {pattern!r}, got {count}")
    return result


def render_formula(current, version, asset, checksum):
    old_version = check_version(current, version, formula=True)
    current = replace_once(r'^  sha256 "[a-f0-9]{64}"$', f'  sha256 "{checksum}"', current)
    current = replace_once(r'(?<=/releases/download/v)\d+\.\d+\.\d+(?=/")', version, current)
    current = replace_once(rf'lunaris-cli-{re.escape(old_version)}-universal-apple-darwin(?:-adhoc)?\.zip(?=")',
                           asset, current)
    if re.search(r'^  version "', current, re.MULTILINE):
        current = replace_once(r'^  version "[^"]+"$', f'  version "{version}"', current)
    return render_caveats(current, "-adhoc." in asset, formula=True)


def render_cask(current, version, assets, checksums):
    check_version(current, version)
    if "universal" in assets:
        asset = assets["universal"]
        header = f'  version "{version}"\n  sha256 "{checksums[asset]}"'
        filename = asset.replace(version, "#{version}", 1)
    else:
        arch = {key: assets[key].removeprefix(f"Lunaris-desktop-{version}-").removesuffix(".dmg")
                for key in MAC_ARCHES}
        header = (f'  arch arm: "{arch["arm"]}", intel: "{arch["intel"]}"\n\n'
                  f'  version "{version}"\n'
                  f'  sha256 arm: "{checksums[assets["arm"]]}",\n'
                  f'         intel: "{checksums[assets["intel"]]}"')
        filename = "Lunaris-desktop-#{version}-#{arch}.dmg"
    source = (header + '\n\n'
              '  url "https://github.com/LunarisApp/lunaris/releases/download/v#{version}/" \\\n'
              f'      "{filename}"')
    cask_source = (
        r'^(?:  arch [^\n]+\n\n)?  version "[^"]+"\n'
        r'  sha256 (?:"[a-f0-9]{64}"|arm: "[a-f0-9]{64}",\n         intel: "[a-f0-9]{64}")\n\n'
        r'  url "[^"\n]+" \\\n      "Lunaris-desktop-[^"\n]+\.dmg"$'
    )
    current = replace_once(cask_source, source, current)
    return render_caveats(current, any("-adhoc." in name for name in assets.values()), formula=False)


def render_caveats(result, adhoc, formula):
    # Signing can change between releases; keep caveats consistent with the selected asset.
    result = re.sub(r"\n  def caveats\n.*?\n  end\n", "", result, flags=re.DOTALL)
    result = re.sub(r"\n  caveats <<~EOS\n.*?\n  EOS\n", "", result, flags=re.DOTALL)
    if adhoc:
        if formula:
            caveat = '''  def caveats
    <<~EOS
      This preview build uses ad-hoc code signing. macOS may require explicit
      approval in System Settings > Privacy & Security before first use.
    EOS
  end

'''
            result = result.replace("  test do\n", caveat + "  test do\n")
        else:
            caveat = '''
  caveats <<~EOS
    Some downloads use ad-hoc code signing. macOS may require explicit
    approval in System Settings > Privacy & Security before first launch.
  EOS
'''
            result = result.removesuffix("end\n") + caveat + "end\n"
    return result


def select_asset(assets, stem, extension):
    signed = f"{stem}.{extension}"
    adhoc = f"{stem}-adhoc.{extension}"
    if signed in assets:
        return signed
    if adhoc in assets:
        return adhoc
    raise ValueError(f"Missing release asset: {signed} or {adhoc}")


def update(tag=None, root=ROOT):
    release = json.loads(gh("release", "view", *([tag] if tag else []), "--repo", REPOSITORY,
                            "--json", "tagName,isDraft,isPrerelease,assets"))
    if release["isDraft"] or release["isPrerelease"]:
        raise ValueError("Only published stable releases can update the tap")
    tag = release["tagName"]
    if not tag.startswith("v"):
        raise ValueError(f"Unexpected release tag: {tag}")
    version = tag[1:]
    version_tuple(version)
    assets = {asset["name"] for asset in release["assets"]}
    cli = select_asset(assets, CLI_ASSET.format(version=version), "zip")
    stems = {key: DESKTOP_ASSET.format(version=version, arch=arch) for key, arch in MAC_ARCHES.items()}
    if any(f"{stem}{suffix}.dmg" in assets for stem in stems.values() for suffix in ("", "-adhoc")):
        # A split release must provide both architectures; never mask an incomplete release.
        desktop = {key: select_asset(assets, stem, "dmg") for key, stem in stems.items()}
    else:
        desktop = {"universal": select_asset(assets, DESKTOP_ASSET.format(version=version, arch="universal"), "dmg")}
    selected = [cli, *desktop.values()]
    with tempfile.TemporaryDirectory() as directory:
        gh("release", "download", tag, "--repo", REPOSITORY, "--dir", directory,
           "--pattern", "SHA256SUMS", *[arg for name in selected for arg in ("--pattern", name)])
        checksums = {}
        for line in (Path(directory) / "SHA256SUMS").read_text().splitlines():
            checksum, name = line.split(maxsplit=1)
            name = name.lstrip("*")
            if not re.fullmatch(r"[a-f0-9]{64}", checksum) or name in checksums:
                raise ValueError("Invalid or duplicate checksum entry")
            checksums[name] = checksum
        for name in selected:
            with (Path(directory) / name).open("rb") as artifact:
                checksum = hashlib.file_digest(artifact, "sha256").hexdigest()
            if checksums.get(name) != checksum:
                raise ValueError(f"Checksum mismatch: {name}")
    pending = {
        FORMULA: render_formula((root / FORMULA).read_text(), version, cli, checksums[cli]),
        CASK: render_cask((root / CASK).read_text(), version, desktop, checksums),
    }
    # Prepare and validate both definitions before changing either file.
    for path, content in pending.items():
        (root / path).write_text(content)
    print(f"Updated CLI and desktop to {tag}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tag", nargs="?", help="Published vX.Y.Z tag (default: latest stable release)")
    update(parser.parse_args().tag)
