import pytest

# The seed tests use the API suite's fixtures (users, workspaces, the shared database setup)
from plane.tests.conftest import *  # noqa: F401,F403


@pytest.fixture(autouse=True)
def credentials_file(tmp_path, monkeypatch):
    """The seed accounts' sign-in details go to a file of the test's own, never to seed/credentials.md."""
    path = tmp_path / "credentials.md"
    monkeypatch.setenv("SEED_CREDENTIALS_FILE", str(path))
    return path
