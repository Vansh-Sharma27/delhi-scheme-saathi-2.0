"""Deployment secrets must not enter the SAM build tree."""

from zipfile import ZipFile

import pytest

from scripts import stage_aws_source


def test_stage_excludes_credentials_and_previous_builds(tmp_path, monkeypatch):
    root = tmp_path / "repo"
    monkeypatch.setattr(stage_aws_source, "ROOT", root)
    source = {*stage_aws_source.BUILD_FILES, "src/dss/settings.py", "data/all_schemes.json"}
    excluded = {".env.aws-deploy", "aws-credentials.env", ".aws-sam/old.py", "src/dss/.env"}
    for name in source | excluded:
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("test data", encoding="utf-8")
    archive = tmp_path / "source.zip"

    stage_aws_source.stage(archive)

    with ZipFile(archive) as bundle:
        assert set(bundle.namelist()) == source

    original = archive.read_bytes()
    with pytest.raises(FileExistsError):
        stage_aws_source.stage(archive)
    assert archive.read_bytes() == original


def test_stage_rejects_missing_required_assets_before_creating_archive(tmp_path, monkeypatch):
    monkeypatch.setattr(stage_aws_source, "ROOT", tmp_path)
    archive = tmp_path / "source.zip"
    with pytest.raises(ValueError, match="Invalid AWS build input"):
        stage_aws_source.stage(archive)
    assert not archive.exists()
