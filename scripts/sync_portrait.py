"""Decide whether the profile photo changed, then publish banners only after they validate.

The GitHub profile photo is the default source. A local file is used only when
`--source local` (or BANNER_SOURCE=local) is set explicitly. The stored hash is
written after both SVGs have been validated and replaced.
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import sys
import time
import xml.etree.ElementTree as ET
from pathlib import Path
from urllib.error import HTTPError, URLError
from urllib.parse import parse_qsl, urlencode, urlsplit, urlunsplit
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[1]
ASSETS = ROOT / "assets"
HASH_FILE = ASSETS / "portrait.sha256"
STATE = Path("/tmp/banner-sync")
USER = "MiguelAlvaresv"
PHOTO_BYTES = STATE / "photo.jpg"
PHOTO_HASH = STATE / "photo.sha256"
LOCAL_PHOTO = ASSETS / "portrait.jpg"


class PortraitFetchError(RuntimeError):
    pass


def set_output(key: str, value: str) -> None:
    print(f"{key}={value}")
    output = os.environ.get("GITHUB_OUTPUT")
    if output:
        with open(output, "a", encoding="utf-8") as handle:
            handle.write(f"{key}={value}\n")


def read_url(url: str, headers: dict[str, str], timeout: int = 30, attempts: int = 3) -> bytes:
    last: Exception | None = None
    for attempt in range(attempts):
        try:
            request = Request(url, headers=headers)
            with urlopen(request, timeout=timeout) as response:
                return response.read()
        except (HTTPError, URLError, TimeoutError) as error:
            last = error
            time.sleep(1 + attempt)
    raise PortraitFetchError(f"request failed for {urlsplit(url).netloc}: {last}") from last


def with_size(url: str, size: int = 1024) -> str:
    parts = urlsplit(url)
    query = dict(parse_qsl(parts.query, keep_blank_values=True))
    query["s"] = str(size)
    return urlunsplit(parts._replace(query=urlencode(query)))


def looks_like_image(payload: bytes) -> bool:
    return payload.startswith(b"\xff\xd8") or payload.startswith(b"\x89PNG") or payload[0:4] == b"RIFF"


def github_photo(user: str, token: str | None, avatar_url: str | None) -> bytes:
    headers = {"User-Agent": "profile-banner", "Accept": "application/vnd.github+json"}
    if token:
        headers["Authorization"] = f"Bearer {token}"
    if not avatar_url:
        payload = read_url(f"https://api.github.com/users/{user}", headers)
        try:
            avatar_url = json.loads(payload.decode())["avatar_url"]
        except (UnicodeDecodeError, KeyError, json.JSONDecodeError) as error:
            raise PortraitFetchError("GitHub did not return an avatar URL") from error
        if not isinstance(avatar_url, str) or not avatar_url.startswith("https://"):
            raise PortraitFetchError("GitHub returned an invalid avatar URL")
    image = read_url(with_size(avatar_url), {"User-Agent": "profile-banner"})
    if not looks_like_image(image):
        raise PortraitFetchError("downloaded profile photo is not a JPEG, PNG, or WebP")
    return image


def resolve_photo(source: str, user: str, token: str | None, avatar_url: str | None) -> bytes:
    if source == "local":
        if not LOCAL_PHOTO.is_file():
            raise PortraitFetchError(f"local photo was requested but {LOCAL_PHOTO.name} is missing")
        payload = LOCAL_PHOTO.read_bytes()
        if not looks_like_image(payload):
            raise PortraitFetchError("local photo is not a JPEG, PNG, or WebP")
        return payload
    if source != "github":
        raise PortraitFetchError("photo source must be github or local")
    return github_photo(user, token, avatar_url)


def stored_hash() -> str:
    if not HASH_FILE.is_file():
        return ""
    return HASH_FILE.read_text(encoding="utf-8").strip()


def decide(source: str, force: bool, user: str, token: str | None, avatar_url: str | None) -> None:
    """Fetch and hash the photo. Do not touch the published banners."""
    photo = resolve_photo(source, user, token, avatar_url)
    digest = hashlib.sha256(photo).hexdigest()
    STATE.mkdir(parents=True, exist_ok=True)
    PHOTO_BYTES.write_bytes(photo)
    PHOTO_HASH.write_text(digest + "\n", encoding="utf-8")
    changed = force or digest != stored_hash()
    set_output("changed", "true" if changed else "false")
    if changed:
        print("portrait changed; banners will be regenerated")
    else:
        print("portrait unchanged; existing banners kept")


def validate_published(directory: Path) -> None:
    for name in ("dark.svg", "light.svg"):
        path = directory / name
        if not path.is_file():
            raise PortraitFetchError(f"missing {name}")
        root = ET.parse(path).getroot()
        if not root.tag.endswith("svg"):
            raise PortraitFetchError(f"{name} is not an SVG")
        if root.get("width") != "1180" or root.get("height") != "610":
            raise PortraitFetchError(f"{name} has unexpected dimensions")
        if path.stat().st_size < 50_000:
            raise PortraitFetchError(f"{name} failed validation")


def generate() -> None:
    if not PHOTO_BYTES.is_file() or not PHOTO_HASH.is_file():
        raise PortraitFetchError("no resolved photo; run decide first")
    import subprocess
    out = STATE / "out"
    out.mkdir(parents=True, exist_ok=True)
    script = Path(__file__).with_name("banner.py")
    subprocess.check_call([sys.executable, str(script), "--photo", str(PHOTO_BYTES), "--out", str(out)])
    validate_published(out)
    for name in ("dark.svg", "light.svg"):
        os_replace(out / name, ASSETS / name)
    # Hash is persisted only after both banners are in place.
    temporary = HASH_FILE.with_suffix(".sha256.tmp")
    temporary.write_text(PHOTO_HASH.read_text(encoding="utf-8"), encoding="utf-8")
    os.replace(temporary, HASH_FILE)
    print("banners published")


def os_replace(source: Path, destination: Path) -> None:
    os.replace(source, destination)


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("command", choices=("decide", "generate"))
    parser.add_argument("--source", choices=("github", "local"), default=os.environ.get("BANNER_SOURCE", "github"))
    parser.add_argument("--force", action="store_true", default=os.environ.get("BANNER_FORCE", "").lower() == "true")
    parser.add_argument("--user", default=USER)
    parser.add_argument("--avatar-url", default=None)
    args = parser.parse_args()
    token = os.environ.get("GH_TOKEN") or os.environ.get("GITHUB_TOKEN")
    try:
        if args.command == "decide":
            decide(args.source, args.force, args.user, token, args.avatar_url)
        else:
            generate()
    except PortraitFetchError as error:
        print(f"portrait sync failed: {error}", file=sys.stderr)
        sys.exit(1)


if __name__ == "__main__":
    main()
