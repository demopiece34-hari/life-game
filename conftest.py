import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import pytest
from services.google_sheets import LocalJSONStore
from services.authentication import AuthService

@pytest.fixture
def store(tmp_path):
    db = LocalJSONStore(tmp_path / "test_db.json")
    db.ensure_schema()
    return db

@pytest.fixture
def user(store):
    return AuthService(store).create_user("tester", "correct horse battery", "Test User", "test@example.com", "admin")
