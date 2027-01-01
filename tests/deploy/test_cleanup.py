"""A mistake here costs money, so the script is tried against a pretend Azure."""

import os
import subprocess

AZ = """#!/usr/bin/env bash
cd "$(dirname "$0")"
echo "$1 $2" >> calls
if [ "$2" = list ]; then
  [ -s broken ] && { sed -i.old 1d broken; exit 1; }
  cat resources
else
  [ -s busy ] && { sed -i.old 1d busy; exit 1; }
  shift 3
  echo "$@" >> removed
  : > resources
fi
"""


def clean(folder, resources="", **troubles):
    (folder / "az").write_text(AZ)
    (folder / "az").chmod(0o755)
    for name, text in {"resources": resources, **{k: "x\n" * times for k, times in troubles.items()}}.items():
        (folder / name).write_text(text)
    environment = {**os.environ, "PATH": f"{folder}:{os.environ['PATH']}", "WAIT": "0"}
    done = subprocess.run(["infra/cleanup.sh"], env=environment, capture_output=True, text=True)
    removed = folder / "removed"
    return done.returncode, removed.read_text().split() if removed.exists() else []


def test_everything_in_the_group_is_removed(tmp_path):
    assert clean(tmp_path, "/cluster\n/registry\n") == (0, ["/cluster", "/registry"])


def test_an_empty_group_is_fine(tmp_path):
    assert clean(tmp_path) == (0, [])


def test_it_tries_again_when_azure_does_not_answer_or_is_busy(tmp_path):
    assert clean(tmp_path, "/cluster\n", broken=2, busy=3) == (0, ["/cluster"])


def test_it_fails_when_something_stays(tmp_path):
    assert clean(tmp_path, "/cluster\n", busy=20) == (1, [])


def test_it_fails_when_azure_never_answers(tmp_path):
    assert clean(tmp_path, broken=20) == (1, [])
