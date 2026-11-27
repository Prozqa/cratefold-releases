"""Mirror a versioned public Cratefold preview. See MIRRORING.md."""
import argparse
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

REPOSITORY = "Prozqa/cratefold-releases"
API = f"repos/{REPOSITORY}"
SUFFIXES = ("Setup-x64.exe", "mac-universal.zip", "android.apk", "FFmpeg-Source.tar.gz")


def download(url, target, max_bytes):
    # curl ignores local config (-q) and does not follow redirects.
    status = subprocess.check_output([
        "curl", "-q", "--proto", "=https", "--fail", "--silent", "--show-error",
        "--connect-timeout", "15", "--max-time", "1800", "--retry", "2",
        "--max-filesize", str(max_bytes), "--output", str(target), "--write-out", "%{http_code}", url,
    ], text=True)
    if status != "200" or target.stat().st_size > max_bytes:
        raise ValueError(f"Unexpected origin response for {target.name}")


def fetch_assets(version, directory):
    if not re.fullmatch(r"(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)\.(?:0|[1-9][0-9]*)", version):
        raise ValueError("Enter an explicit version such as 0.17.1")
    base = f"https://cratefold.gio.lt/releases/{version}/"
    manifest_path = directory / "manifest.json"
    download(base + "manifest.json", manifest_path, 65536)
    manifest_bytes = manifest_path.read_bytes()
    manifest = json.loads(manifest_bytes)
    if manifest["version"] != version or manifest["channel"] != "preview":
        raise ValueError("Expected a public preview manifest for the requested version")
    names = {f"Cratefold-{version}-{suffix}" for suffix in SUFFIXES}
    artifacts = manifest["artifacts"]
    if len(artifacts) != len(names) or {row["filename"] for row in artifacts} != names:
        raise ValueError("Unexpected or duplicate filenames in preview manifest")

    verified = {"manifest.json": (len(manifest_bytes), hashlib.sha256(manifest_bytes).hexdigest())}
    for row in artifacts:
        name, size, digest = row["filename"], row["bytes"], row["sha256"]
        if type(size) is not int or not 0 < size < 2**31 or not re.fullmatch("[0-9a-f]{64}", digest):
            raise ValueError(f"Invalid size or SHA-256 for {name}")
        target = directory / name
        download(base + name, target, size)
        hashed = hashlib.sha256()
        with target.open("rb") as src:
            for chunk in iter(lambda: src.read(1024 * 1024), b""):
                hashed.update(chunk)
        if (target.stat().st_size, hashed.hexdigest()) != (size, digest):
            raise ValueError(f"Size or SHA-256 mismatch: {name}")
        verified[name] = (size, digest)
        print(f"Verified {name}", flush=True)
    return verified


def gh(*args):
    return subprocess.check_output(["gh", *args], text=True)


def api(*args):
    return json.loads(gh("api", "--hostname", "github.com", *args))


def check_immutability():
    if api(f"{API}/immutable-releases").get("enabled") is not True:
        raise ValueError("Enable immutable releases for the public mirror first")


def find_release(tag):
    pages = api("--paginate", "--slurp", f"{API}/releases?per_page=100")
    matches = [release for page in pages for release in page if release["tag_name"] == tag]
    if len(matches) > 1:
        raise ValueError(f"Multiple releases use {tag}. Review them before continuing")
    return matches[0] if matches else None


def missing_assets(release, expected):
    if not release["prerelease"]:
        raise ValueError("Existing release is not a prerelease")
    missing = set(expected)
    for asset in release["assets"]:
        name = asset["name"]
        if name not in missing or asset["state"] != "uploaded":
            raise ValueError(f"Unexpected, duplicate, or incomplete release asset: {name}")
        size, digest = expected[name]
        if asset["size"] != size or asset.get("digest") != "sha256:" + digest:
            raise ValueError(f"GitHub size or SHA-256 mismatch: {name}")
        missing.remove(name)
    if not release["draft"] and (missing or not release["immutable"]):
        raise ValueError("Published release is incomplete or mutable")
    return missing


def mirror(version, directory, expected, publish):
    tag = f"v{version}"
    if api(API)["visibility"] != "public":
        raise ValueError("The downloads repository must be public")
    check_immutability()
    release = find_release(tag)
    if release is None:
        notes = (f"Public preview {version} for Windows, macOS and Android. "
                 f"[Original downloads and checksums](https://cratefold.gio.lt/releases/{version}/manifest.json).")
        release = api("-X", "POST", f"{API}/releases", "-f", f"tag_name={tag}",
                      "-f", f"name=Cratefold {version} public preview", "-f", f"body={notes}",
                      "-F", "draft=true", "-F", "prerelease=true", "-f", "make_latest=false")
    missing = missing_assets(release, expected)
    if missing:
        files = [str(directory / name) for name in sorted(missing)]
        gh("release", "upload", tag, *files, "--repo", "github.com/" + REPOSITORY)
    endpoint = f"{API}/releases/{release['id']}"
    release = api(endpoint)
    if missing_assets(release, expected):
        raise ValueError("GitHub did not confirm every upload. Rerun to resume the draft")
    if publish and release["draft"]:
        check_immutability()
        release = api("-X", "PATCH", endpoint, "-F", "draft=false", "-F", "prerelease=true",
                      "-f", "make_latest=false")
        if release["draft"] or missing_assets(release, expected):
            raise ValueError("GitHub did not confirm publication")
    print(("Verified draft" if release["draft"] else "Verified immutable prerelease"), release["html_url"])


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("version")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--stage", action="store_true", help="Upload and verify an immutable-enabled release draft")
    mode.add_argument("--publish", action="store_true", help="Stage, verify and publish as a prerelease")
    args = parser.parse_args()
    with TemporaryDirectory(prefix="cratefold-preview-") as temp:
        directory = Path(temp)
        expected = fetch_assets(args.version, directory)
        if args.stage or args.publish:
            mirror(args.version, directory, expected, args.publish)
        else:
            print(f"Verified all {len(expected)} files from the public origin")


if __name__ == "__main__":
    try:
        main()
    except (ValueError, KeyError, TypeError, OSError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
