"""CFPB's archive files: where they are, and what they have to look like."""

import hashlib
import shutil
import urllib.request
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path

import yaml


class DamagedFile(Exception):
    """A downloaded file is not the one this project was built on."""


@dataclass(frozen=True)
class Source:
    name: str
    url: str
    sha256: str


def listed() -> list[Source]:
    """The files in sources.yaml, oldest first."""
    record = yaml.safe_load(Path(__file__).with_name("sources.yaml").read_text())
    return [Source(f["name"], record["base"] + f["name"], f["sha256"]) for f in record["files"]]


def fetch(sources: Iterable[Source], folder: Path) -> list[Path]:
    """Download what is missing or incomplete. A file is only given its name once its hash is right."""
    folder.mkdir(parents=True, exist_ok=True)
    return [_fetch(source, folder) for source in sources]


def _fetch(source: Source, folder: Path) -> Path:
    path = folder / source.name
    if path.exists() and _sha256(path) == source.sha256:
        return path
    part = path.with_suffix(".part")
    try:
        with urllib.request.urlopen(source.url, timeout=60) as reply, part.open("wb") as out:
            shutil.copyfileobj(reply, out, 1 << 20)
        if (found := _sha256(part)) != source.sha256:
            raise DamagedFile(f"{source.name} from {source.url} has hash {found}, expected {source.sha256}")
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)
    return path


def _sha256(path: Path) -> str:
    with path.open("rb") as file:
        return hashlib.file_digest(file, "sha256").hexdigest()
