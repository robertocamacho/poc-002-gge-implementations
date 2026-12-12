from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from backend.app import create_app


@pytest.fixture
def data_dir(tmp_path: Path) -> Path:
    return tmp_path / "data"


@pytest.fixture
def client(data_dir: Path) -> Iterator[TestClient]:
    with TestClient(create_app(data_dir)) as test_client:
        yield test_client


def booking(**overrides: object) -> dict[str, object]:
    """A valid reservation body for the seeded room `andes` on a free day."""
    body: dict[str, object] = {
        "room_id": "andes",
        "date": "2027-04-01",
        "start": "09:00",
        "end": "10:00",
        "title": "Planning",
        "attendees": 4,
    }
    body.update(overrides)
    return body
