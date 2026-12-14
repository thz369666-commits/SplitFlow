"""Non-destructive desktop output naming shared by both split modes."""
from itertools import count
from pathlib import Path


def numbered(target: Path, directory: bool = False):
    yield target
    name, suffix = (target.name, "") if directory else (target.stem, target.suffix)
    for number in count(2):
        yield target.with_name(f"{name} ({number}){suffix}")


def new_folder(root: Path, name: str) -> Path:
    root.mkdir(parents=True, exist_ok=True)
    for path in numbered(root / name, directory=True):
        try:
            path.mkdir()
            return path
        except FileExistsError:
            continue


def write_unique(target: Path, data: bytes) -> Path:
    # Create exclusively. A preflight existence check cannot protect concurrent runs.
    for path in numbered(target):
        try:
            handle = path.open("xb")
        except FileExistsError:
            continue
        except PermissionError:
            if path.is_dir():
                continue
            raise
        with handle:
            handle.write(data)
        return path


def part_name(stem: str, number: int) -> str:
    return f"{stem}-part{number:02d}.pdf"

