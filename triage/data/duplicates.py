"""Finds complaints that are copies of the same letter.

Many complaints are templates with a few details changed. If one copy is trained on and another is tested on, the test
only measures memory. So copies get one group name, and a group stays on one side.

Two complaints are copies when they open with the same words, or when most of their five-word runs are the same.
"""

import re
import zlib
from collections.abc import Sequence
from functools import lru_cache

import numpy as np
from scipy.sparse import coo_matrix
from scipy.sparse.csgraph import connected_components

OPENING_WORDS = 20
RUN = 5
# 9 bands of 7: two texts that share 80% of their runs are found 88% of the time, two that share 50% only 7%.
BANDS, ROWS = 9, 7
KEYS = 1 + BANDS

_WORD = re.compile(r"[a-z']+")
_MASK = re.compile(r"x{2,}")
_random = np.random.Generator(np.random.PCG64(20261229))
_MULTIPLY = _random.integers(1, 2**63, size=BANDS * ROWS, dtype=np.uint64) | np.uint64(1)
_ADD = _random.integers(0, 2**63, size=BANDS * ROWS, dtype=np.uint64)
_MIX = _random.integers(1, 2**63, size=max(RUN, ROWS, OPENING_WORDS), dtype=np.uint64) | np.uint64(1)


def words(text: str) -> list[str]:
    """The words of a complaint without CFPB's XXXX masks, numbers and punctuation."""
    return [w for w in _WORD.findall(text.lower()) if not _MASK.fullmatch(w)]


def fingerprint(text: str) -> np.ndarray:
    """Ten keys. Two complaints that share any key at the same place are copies."""
    found = words(text)
    if not found:
        return np.zeros(KEYS, dtype=np.uint64)  # no key at all, see `group`
    codes = np.fromiter((_code(w) for w in found), dtype=np.uint64, count=len(found))
    opening = codes[:OPENING_WORDS]
    # Its length is part of the key, so a short text only matches the same short text.
    mixed = (opening * _MIX[: len(opening)]).sum(keepdims=True, dtype=np.uint64)
    keys = mix(mixed + np.uint64(len(opening)))
    if len(codes) < OPENING_WORDS:
        return np.concatenate([keys, np.zeros(BANDS, dtype=np.uint64)])
    runs = np.lib.stride_tricks.sliding_window_view(codes, RUN)
    hashed = np.unique(mix((runs * _MIX[:RUN]).sum(axis=1, dtype=np.uint64)))
    lowest = mix(hashed[:, None] * _MULTIPLY + _ADD).min(axis=0).reshape(BANDS, ROWS)
    bands = mix((lowest * _MIX[:ROWS]).sum(axis=1, dtype=np.uint64))
    return np.concatenate([keys, bands])


def group(ids: Sequence[int], fingerprints: Sequence[np.ndarray] | np.ndarray) -> np.ndarray:
    """For each complaint, the lowest id among its copies."""
    ids = np.asarray(ids, dtype=np.int64)
    prints = np.asarray(fingerprints, dtype=np.uint64).reshape(len(ids), KEYS)
    left, right = [], []
    for column in prints.T:
        order = np.argsort(column, kind="stable")
        same = (column[order][1:] == column[order][:-1]) & (column[order][1:] != 0)
        left.append(order[:-1][same].astype(np.int32))
        right.append(order[1:][same].astype(np.int32))
    left, right = np.concatenate(left), np.concatenate(right)
    links = coo_matrix((np.ones(len(left), dtype=bool), (left, right)), shape=(len(ids), len(ids)))
    count, member = connected_components(links, directed=False)
    lowest = np.full(count, np.iinfo(np.int64).max)
    np.minimum.at(lowest, member, ids)
    return lowest[member]


@lru_cache(maxsize=200_000)
def _code(word: str) -> int:
    data = word.encode()
    return zlib.crc32(data) << 32 | zlib.crc32(data[::-1] + b"#")


def mix(value: np.ndarray) -> np.ndarray:
    """Spread the bits of 64-bit numbers (the splitmix64 finish)."""
    with np.errstate(over="ignore"):
        value = np.asarray(value, dtype=np.uint64)
        value = (value ^ (value >> np.uint64(30))) * np.uint64(0xBF58476D1CE4E5B9)
        value = (value ^ (value >> np.uint64(27))) * np.uint64(0x94D049BB133111EB)
        return value ^ (value >> np.uint64(31))
