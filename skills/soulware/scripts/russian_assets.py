"""Optional, explicit downloads for local Russian proofreading. No server."""

import argparse
import hashlib
from pathlib import Path
import tempfile
import urllib.request
import zipfile

from rucheck import CACHE, VECTORS, SYNTAX, JAR

ASSETS = {
    VECTORS: (
        "https://storage.yandexcloud.net/natasha-navec/packs/" + VECTORS,
        "f07270833d78523edc5781538d67038e95b43975e4a7ae757c693b687f9cbfca",
    ),
    SYNTAX: (
        "https://storage.yandexcloud.net/natasha-slovnet/packs/" + SYNTAX,
        "0759ce82eaac4430f5b4ac27b2444aa6e4b6501ca38c2f45d62467265383d85e",
    ),
    "LanguageTool-6.5.zip": (
        "https://languagetool.org/download/LanguageTool-6.5.zip",
        "27f3ae5a29efbc8267a5a266908dfec205d16d312af8516e0b5bcec871edea0b",
    ),
}


def install(name):
    url, digest = ASSETS[name]
    CACHE.mkdir(parents=True, exist_ok=True)
    if name.endswith(".zip") and JAR.exists():
        print("Already present:", JAR)
        return
    if not name.endswith(".zip") and (CACHE / name).exists():
        with (CACHE / name).open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Checksum mismatch: " + name)
        print("Verified:", name)
        return
    with tempfile.TemporaryDirectory(dir=CACHE) as folder:
        path = CACHE / name
        existing = path.exists()
        if not existing:
            path = Path(folder) / name
            with (
                urllib.request.urlopen(url, timeout=120) as src,
                path.open("xb") as dst,
            ):
                while block := src.read(1024 * 1024):
                    dst.write(block)
                    if dst.tell() > 260000000:
                        raise ValueError("Unexpected file size")
        with path.open("rb") as f:
            if hashlib.file_digest(f, "sha256").hexdigest() != digest:
                raise ValueError("Checksum mismatch: " + name)
        if name.endswith(".zip"):
            with zipfile.ZipFile(path) as z:
                z.extractall(folder)
            (Path(folder) / JAR.parent.name).rename(JAR.parent)
        elif not existing:
            path.rename(CACHE / name)
        print("Verified:", name)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("component", choices=["syntax", "spelling"])
    for item in (
        [VECTORS, SYNTAX]
        if parser.parse_args().component == "syntax"
        else ["LanguageTool-6.5.zip"]
    ):
        install(item)
