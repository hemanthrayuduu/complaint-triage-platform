import pytest

from triage.release.release import Expected, Release, read, write

SECOND = Release("002", "2025-03", 0.5, Expected("001", 0.922, 0.884))


def test_a_release_survives_its_file(tmp_path):
    for release in (Release("001", "2021-12", 0.5), SECOND, Release("002-slow", "2025-03", 0.5, None, "slow")):
        path = write(release, tmp_path)
        assert path == tmp_path / f"{release.name}.yaml"
        assert read(path) == release


def test_the_file_reads_like_a_release(tmp_path):
    assert write(SECOND, tmp_path).read_text() == (
        "release: '002'\nmodel: 2025-03\nthreshold: 0.5\n"
        "expected:\n  against: '001'\n  same_product: 0.922\n  same_to_person: 0.884\n"
    )


def test_a_mistyped_setting_is_not_ignored(tmp_path):
    path = tmp_path / "003.yaml"
    path.write_text("release: '003'\nmodel: 2025-03\ntreshold: 0.1\n")

    with pytest.raises(ValueError, match="treshold"):
        read(path)


def test_the_name_in_the_file_is_the_name_of_the_file(tmp_path):
    path = tmp_path / "003.yaml"
    path.write_text("release: '002'\nmodel: 2025-03\nthreshold: 0.5\n")

    with pytest.raises(ValueError, match="003.yaml says it is release '002'"):
        read(path)
