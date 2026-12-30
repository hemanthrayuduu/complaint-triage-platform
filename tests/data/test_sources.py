import hashlib
import threading
from functools import partial
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer

import pytest

from triage.data.sources import DamagedFile, Source, fetch


class Quiet(SimpleHTTPRequestHandler):
    def log_message(self, *args):
        pass


@pytest.fixture
def site(tmp_path):
    """A small web server with one archive on it. Gives its address and the archive's content."""
    folder = tmp_path / "site"
    folder.mkdir()
    (folder / "one.zip").write_bytes(b"complaints")
    server = ThreadingHTTPServer(("127.0.0.1", 0), partial(Quiet, directory=folder))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{server.server_port}"
    server.shutdown()
    server.server_close()


def source(site, content=b"complaints"):
    return Source(name="one.zip", url=f"{site}/one.zip", sha256=hashlib.sha256(content).hexdigest())


def test_fetch_saves_the_file(site, tmp_path):
    fetch([source(site)], tmp_path / "raw")

    assert (tmp_path / "raw" / "one.zip").read_bytes() == b"complaints"


def test_fetch_refuses_a_file_that_changed_at_the_source(site, tmp_path):
    with pytest.raises(DamagedFile, match="one.zip"):
        fetch([source(site, b"what it used to hold")], tmp_path / "raw")

    assert list((tmp_path / "raw").iterdir()) == []


def test_fetch_does_not_download_a_good_file_again(tmp_path):
    (tmp_path / "one.zip").write_bytes(b"complaints")

    fetch([source("http://127.0.0.1:1")], tmp_path)  # nothing listens there


def test_fetch_replaces_a_half_finished_file(site, tmp_path):
    (tmp_path / "one.zip").write_bytes(b"compl")

    fetch([source(site)], tmp_path)

    assert (tmp_path / "one.zip").read_bytes() == b"complaints"
