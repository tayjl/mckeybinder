from pathlib import Path

import pytest

FIXTURE = Path(__file__).parent / "fixtures" / "ftb_one_options.txt"


@pytest.fixture
def ftb_one_text() -> str:
    return FIXTURE.read_bytes().decode("utf-8")


@pytest.fixture
def ftb_one_path(tmp_path) -> Path:
    """Writable copy of the real FTB One options.txt (never touches a real instance)."""
    dest = tmp_path / "options.txt"
    dest.write_bytes(FIXTURE.read_bytes())
    return dest
