"""A release is one small file: which model runs, with which settings, and what to expect of it."""

from dataclasses import asdict, dataclass, fields
from pathlib import Path

import yaml


@dataclass(frozen=True)
class Expected:
    """How often this release and the live one should give the same answer, as shares of real complaints."""

    against: str  # the live release it was measured against
    same_product: float
    same_to_person: float


@dataclass(frozen=True)
class Release:
    name: str
    model: str
    threshold: float
    expected: Expected | None = None  # only the first release has none
    fault: str | None = None  # a bug planted to test the canary


def read(path: Path) -> Release:
    record = yaml.safe_load(path.read_text())
    record["name"] = record.pop("release", None)
    if unknown := set(record) - {field.name for field in fields(Release)}:
        raise ValueError(f"{path} has settings that do not exist: {', '.join(sorted(unknown))}")
    if record["name"] != path.stem:
        raise ValueError(f"{path.name} says it is release {record['name']!r}")
    if record.get("expected"):
        record["expected"] = Expected(**record["expected"])
    return Release(**record)


def write(release: Release, folder: Path) -> Path:
    path = folder / f"{release.name}.yaml"
    record = {key: value for key, value in asdict(release).items() if value is not None}
    path.write_text(yaml.safe_dump({"release": record.pop("name"), **record}, sort_keys=False))
    return path
