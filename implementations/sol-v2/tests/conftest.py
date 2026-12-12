from collections.abc import Iterator
from pathlib import Path

import pytest
from starlette.testclient import TestClient

from backend.main import create_app


@pytest.fixture
def client(tmp_path: Path) -> Iterator[TestClient]:
    with TestClient(create_app(tmp_path)) as test_client:
        yield test_client
