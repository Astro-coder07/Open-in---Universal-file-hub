import os
import pytest

# Disable rate limiting before app.main is imported
os.environ["RATE_LIMIT_ENABLED"] = "false"

from app.config import settings


@pytest.fixture(autouse=True)
def _isolated_storage(tmp_path, monkeypatch):
    """Ensure tests write uploaded and converted files to pytest's tmp_path."""
    monkeypatch.setattr(settings, "storage_dir", str(tmp_path))
