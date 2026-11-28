"""Prepare a clean SAM build source ZIP; never copy the working directory as-is."""

import argparse
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile

ROOT = Path(__file__).resolve().parents[1]
BUILD_FILES = (
    "sam-template.yaml",
    "requirements.txt",
    "requirements.lock",
    "scripts/aws_seed_handler.py",
    "scripts/seed_data.py",
    "scripts/init-db/01-schema.sql",
    "src/dss/infrastructure/database/rds-ap-south-1-bundle.pem",
)


def stage(archive: Path) -> None:
    src = ROOT / "src"
    files = [ROOT / name for name in BUILD_FILES]
    files.extend(src.rglob("*.py"))
    files.extend((src / "dss/infrastructure/ai/prompts").glob("*.txt"))
    files.extend((ROOT / "data").glob("*.json"))
    for path in files:
        if not path.is_file() or not path.resolve().is_relative_to(ROOT):
            raise ValueError(f"Invalid AWS build input: {path.relative_to(ROOT)}")
    with ZipFile(archive, "x", compression=ZIP_DEFLATED) as bundle:
        for path in sorted(files):
            bundle.write(path, path.relative_to(ROOT).as_posix())


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("archive", type=Path)
    stage(parser.parse_args().archive)
