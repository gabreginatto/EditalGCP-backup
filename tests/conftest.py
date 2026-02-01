"""
Pytest configuration and shared fixtures for EditalGCP tests.
"""

import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Generator, Dict, Any

import pytest


# =============================================================================
# Pytest Configuration
# =============================================================================

def pytest_configure(config):
    """Register custom markers."""
    config.addinivalue_line(
        "markers", "smoke: mark test as smoke test (requires live network access and Playwright)"
    )
    config.addinivalue_line(
        "markers", "slow: mark test as slow (may take >30 seconds)"
    )
    config.addinivalue_line(
        "markers", "timeout(seconds): set a timeout for the test (requires pytest-timeout)"
    )


def pytest_addoption(parser):
    """Add custom command line options."""
    try:
        parser.addoption(
            "--run-smoke",
            action="store_true",
            default=False,
            help="Run smoke tests against live websites (requires Playwright)"
        )
    except ValueError:
        pass  # Option already added


def pytest_collection_modifyitems(config, items):
    """Skip smoke tests unless --run-smoke is passed."""
    if config.getoption("--run-smoke", default=False):
        return

    skip_smoke = pytest.mark.skip(reason="Need --run-smoke option to run smoke tests")
    for item in items:
        if "smoke" in item.keywords:
            item.add_marker(skip_smoke)


@pytest.fixture
def temp_dir() -> Generator[Path, None, None]:
    """Create a temporary directory for test file operations."""
    temp_path = Path(tempfile.mkdtemp(prefix="edital_test_"))
    yield temp_path
    # Cleanup after test
    if temp_path.exists():
        shutil.rmtree(temp_path)


@pytest.fixture
def sample_state_data() -> Dict[str, Any]:
    """Sample state data in the dict format."""
    return {
        "processed_copasa_processos": [
            "PE-001/2025",
            "PE-002/2025",
            "PE-003/2025",
        ]
    }


@pytest.fixture
def sample_legacy_state_data() -> list:
    """Sample state data in legacy list format."""
    return [
        "PROC-001",
        "PROC-002",
        "PROC-003",
    ]


@pytest.fixture
def state_file_dict(temp_dir: Path, sample_state_data: Dict) -> Path:
    """Create a state file with dict format."""
    state_file = temp_dir / "processed_copasa.json"
    with open(state_file, 'w', encoding='utf-8') as f:
        json.dump(sample_state_data, f)
    return state_file


@pytest.fixture
def state_file_list(temp_dir: Path, sample_legacy_state_data: list) -> Path:
    """Create a state file with legacy list format."""
    state_file = temp_dir / "processed_legacy.json"
    with open(state_file, 'w', encoding='utf-8') as f:
        json.dump(sample_legacy_state_data, f)
    return state_file


@pytest.fixture
def sample_files(temp_dir: Path) -> list:
    """Create sample files for ZIP archive testing."""
    files = []
    for i in range(3):
        file_path = temp_dir / f"document_{i}.txt"
        file_path.write_text(f"Content of document {i}")
        files.append(file_path)
    return files


@pytest.fixture
def sample_pdf_content() -> bytes:
    """Minimal PDF-like content for testing."""
    return b"%PDF-1.4\nSample PDF content\n%%EOF"


@pytest.fixture
def mock_env_vars(monkeypatch):
    """Set up mock environment variables for testing."""
    monkeypatch.setenv("FLASK_APP_SECURITY_TOKEN", "test_security_token_123")
    monkeypatch.setenv("NOTION_TOKEN", "test_notion_token")
    monkeypatch.setenv("GDRIVE_SA_KEY_PATH", "/fake/path/to/key.json")


@pytest.fixture
def sample_tender_data() -> Dict[str, Any]:
    """Sample tender data returned by handlers."""
    return {
        "tender_id": "PE-123/2025",
        "title": "Pregão Eletrônico para Aquisição de Materiais",
        "source_url": "https://example.com/tender/123",
        "downloaded_zip_path": "/tmp/tender_123.zip",
    }


@pytest.fixture
def sample_handler_response() -> Dict[str, Any]:
    """Sample handler subprocess output."""
    return {
        "success": True,
        "company_id": "COPASA",
        "new_tenders_processed": [
            {
                "tender_id": "PE-123/2025",
                "title": "Test Tender 1",
                "source_url": "https://example.com/1",
                "downloaded_zip_path": "/tmp/tender_1.zip",
            },
            {
                "tender_id": "PE-124/2025",
                "title": "Test Tender 2",
                "source_url": "https://example.com/2",
                "downloaded_zip_path": "/tmp/tender_2.zip",
            },
        ],
        "error_message": None,
    }


@pytest.fixture
def flask_test_client(mock_env_vars):
    """Create Flask test client.

    Skips tests if required dependencies (Flask, google-cloud) are not installed.
    Note: We need to patch the module-level FLASK_APP_SECURITY_TOKEN variable
    because it's read at module import time before our fixtures run.
    """
    try:
        import app.main as app_module
        # Patch the module-level variable that was read at import time
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app_module.app.config['TESTING'] = True
        try:
            with app_module.app.test_client() as client:
                yield client
        finally:
            # Restore original value
            app_module.FLASK_APP_SECURITY_TOKEN = original_token
    except ImportError as e:
        pytest.skip(f"Flask app dependencies not available: {e}")
