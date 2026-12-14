"""Audit release pins and online map dependencies using the public OSV API."""
import base64
import hashlib
import json
from pathlib import Path
import re
import sys
import tomllib
import urllib.request

if __package__:
    from .decoder import SOURCES
else:
    from decoder import SOURCES

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "src/travel_photo_mapper"


def release_pins():
    lock = (ROOT / "requirements-release.lock").read_text(encoding="utf-8")
    pins = {}
    for line in lock.replace("\\\n", " ").splitlines():
        if not line or line.startswith("#"):
            continue
        requirement, *hashes = line.split("--hash=sha256:")
        name, version = requirement.split(";")[0].strip().split("==")
        if name in pins or not hashes or not all(re.fullmatch("[0-9a-f]{64}", h.strip()) for h in hashes):
            raise ValueError(f"Missing, duplicate or invalid lock entry for {name}")
        pins[name] = version
    pins["pillow-heif"] = SOURCES["pillow_heif"][0]
    project = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    direct = project["build-system"]["requires"].copy()
    for filename in ("requirements.txt", "requirements-build.txt"):
        direct.extend((ROOT / filename).read_text(encoding="utf-8").splitlines())
    for item in direct:
        if not item or item.startswith("#"):
            continue
        match = re.fullmatch(r"([\w.-]+)(?:==|>=)([0-9.]+)(?:,<([0-9.]+))?", item.split(";")[0].strip())
        if not match:
            raise ValueError(f"Review requirement syntax: {item}")
        name, minimum, upper = match.groups()
        pin = pins[name.lower()]
        if pin != minimum:
            raise ValueError(f"Review changed version for {name}. Expected {minimum}, got {pin}")
        if upper and tuple(map(int, pin.split("."))) >= tuple(map(int, upper.split("."))):
            raise ValueError(f"Pin outside supported range for {name}")
    return pins


def map_assets():
    assets = {}
    for relative in ("ui/map_widget.py", "services/html_album_service.py"):
        text = (PACKAGE / relative).read_text(encoding="utf-8")
        matches = re.findall(r"""https://unpkg.com/([^"']+)(?:" integrity="|', ')(sha384-[a-zA-Z0-9+/]{64})""", text)
        if not matches or len(matches) != text.count("https://unpkg.com/"):
            raise ValueError(f"Missing resource integrity hash in {relative}")
        for path, digest in matches:
            if assets.setdefault(path, digest) != digest:
                raise ValueError(f"Conflicting hashes for {path}")
    return assets


def inventory():
    packages = {("PyPI", name, version) for name, version in release_pins().items()}
    for path in map_assets():
        name, rest = path.rsplit("@", 1)
        packages.add(("npm", name, rest.split("/")[0]))
    return sorted(packages)


def audit(packages):
    queries = [{"package": {"ecosystem": e, "name": n}, "version": v} for e, n, v in packages]
    request = urllib.request.Request("https://api.osv.dev/v1/querybatch",
                                     data=json.dumps({"queries": queries}).encode(),
                                     headers={"Content-Type": "application/json"})
    with urllib.request.urlopen(request, timeout=60) as response:
        results = json.load(response)["results"]
    findings = 0
    for (_, name, version), result in zip(packages, results, strict=True):
        if result.get("next_page_token") or "error" in result:
            raise RuntimeError(f"Incomplete OSV result for {name}")
        for record in result.get("vulns", []):
            findings += 1
            print(f"{name} {version} https://osv.dev/vulnerability/{record['id']}")
    return findings


def main():
    packages = inventory()
    count = audit(packages)
    print(f"OSV checked {len(packages)} Python and npm packages, {count} advisory records.")
    for path, expected in map_assets().items():
        with urllib.request.urlopen("https://unpkg.com/" + path, timeout=30) as response:
            digest = hashlib.sha384(response.read()).digest()
        if "sha384-" + base64.b64encode(digest).decode() != expected:
            raise ValueError(f"Map asset integrity mismatch for {path}")
    print("Map resource hashes verified. Review native libraries separately.")
    return int(bool(count))


if __name__ == "__main__":
    sys.exit(main())
