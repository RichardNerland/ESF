import pytest


@pytest.fixture(autouse=True)
def _isolated_data_dir(tmp_path, monkeypatch):
    """Never let tests touch the real data/ directory."""
    monkeypatch.setenv("ESF_DATA_DIR", str(tmp_path / "data"))
    from esf import config
    config.paths.cache_clear()
    yield
    config.paths.cache_clear()
