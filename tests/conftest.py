from pathlib import Path


def pytest_sessionstart():
    directory = Path(__file__).resolve().parents[1] / ".scratch"
    if directory.is_symlink():
        raise RuntimeError("refusing symlink test scratch directory")
    directory.mkdir(mode=0o700, exist_ok=True)
