"""
Smoke tests for handler execution against live sites.

These tests verify that handlers can:
1. Connect to their target websites
2. Navigate to the tender listing pages
3. Parse at least basic page structure
4. Return valid response format

IMPORTANT: These tests require:
- Playwright installed with browsers
- Network access to company websites
- May be slow (30-60+ seconds per test)

Run with: pytest tests/integration/test_handlers_smoke.py -v --run-smoke
Skip by default unless --run-smoke is passed.
"""

import importlib
import json
import os
import shutil
import tempfile
from pathlib import Path
from typing import Dict, Any

import pytest

from handlers import COMPANY_HANDLER_MAP


# Note: pytest_configure, pytest_addoption, and pytest_collection_modifyitems
# are defined in tests/conftest.py to avoid duplication


# =============================================================================
# Fixtures
# =============================================================================

@pytest.fixture
def handler_output_dir():
    """Create a temporary directory for handler output."""
    temp_dir = Path(tempfile.mkdtemp(prefix="handler_smoke_test_"))
    yield temp_dir
    # Cleanup
    if temp_dir.exists():
        shutil.rmtree(temp_dir)


@pytest.fixture
def default_keywords():
    """Default keywords for testing - using POLIMEROS keywords."""
    return ["polímero", "PAM", "acrilamida"]


# =============================================================================
# Response Validation Helpers
# =============================================================================

def validate_handler_response(response: Dict[str, Any], company_id: str) -> None:
    """Validate handler response has correct structure."""
    assert isinstance(response, dict), "Response should be a dictionary"
    assert 'success' in response, "Response missing 'success' field"
    assert 'company_id' in response, "Response missing 'company_id' field"
    assert 'new_tenders_processed' in response, "Response missing 'new_tenders_processed' field"

    assert isinstance(response['success'], bool), "'success' should be boolean"
    assert response['company_id'] == company_id, f"company_id mismatch: {response['company_id']} != {company_id}"
    assert isinstance(response['new_tenders_processed'], list), "'new_tenders_processed' should be a list"

    # If there are processed tenders, validate their structure
    for tender in response['new_tenders_processed']:
        assert isinstance(tender, dict), "Each tender should be a dictionary"
        assert 'tender_id' in tender, "Tender missing 'tender_id'"
        assert 'title' in tender, "Tender missing 'title'"
        assert 'source_url' in tender, "Tender missing 'source_url'"
        assert 'downloaded_zip_path' in tender, "Tender missing 'downloaded_zip_path'"


# =============================================================================
# Smoke Tests for Each Handler
# =============================================================================

@pytest.mark.smoke
@pytest.mark.timeout(120)  # 2 minute timeout per test
class TestCOPASAHandler:
    """Smoke tests for COPASA handler."""

    def test_copasa_handler_runs(self, handler_output_dir, default_keywords):
        """COPASA handler should execute without errors."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["COPASA"])
        response = module.run_handler(
            company_id="COPASA",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        validate_handler_response(response, "COPASA")

    def test_copasa_creates_output_structure(self, handler_output_dir, default_keywords):
        """COPASA handler should create expected directory structure."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["COPASA"])
        module.run_handler(
            company_id="COPASA",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        # Check basic directory structure was created
        assert (handler_output_dir / "logs").exists() or \
               (handler_output_dir / "archives").exists(), \
               "Handler should create output directories"


@pytest.mark.smoke
@pytest.mark.timeout(120)
class TestCAGECEHandler:
    """Smoke tests for CAGECE handler."""

    def test_cagece_handler_runs(self, handler_output_dir, default_keywords):
        """CAGECE handler should execute without errors."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["CAGECE"])
        response = module.run_handler(
            company_id="CAGECE",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        validate_handler_response(response, "CAGECE")


@pytest.mark.smoke
@pytest.mark.timeout(120)
class TestCESANHandler:
    """Smoke tests for CESAN handler."""

    def test_cesan_handler_runs(self, handler_output_dir, default_keywords):
        """CESAN handler should execute without errors."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["CESAN"])
        response = module.run_handler(
            company_id="CESAN",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        validate_handler_response(response, "CESAN")


@pytest.mark.smoke
@pytest.mark.timeout(120)
class TestSANEAGOHandler:
    """Smoke tests for SANEAGO handler."""

    def test_saneago_handler_runs(self, handler_output_dir, default_keywords):
        """SANEAGO handler should execute without errors."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["SANEAGO"])
        response = module.run_handler(
            company_id="SANEAGO",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        validate_handler_response(response, "SANEAGO")


@pytest.mark.smoke
@pytest.mark.timeout(120)
class TestSANEPARHandler:
    """Smoke tests for SANEPAR handler."""

    def test_sanepar_handler_runs(self, handler_output_dir, default_keywords):
        """SANEPAR handler should execute without errors."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["SANEPAR"])
        response = module.run_handler(
            company_id="SANEPAR",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        validate_handler_response(response, "SANEPAR")


@pytest.mark.smoke
@pytest.mark.timeout(120)
class TestCOMPESAAcompHandler:
    """Smoke tests for COMPESA Acompanhamento handler."""

    def test_compesa_acomp_handler_runs(self, handler_output_dir, default_keywords):
        """COMPESA ACOMP handler should execute without errors."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["COMPESA_ACOMP"])
        response = module.run_handler(
            company_id="COMPESA_ACOMP",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        validate_handler_response(response, "COMPESA_ACOMP")


@pytest.mark.smoke
@pytest.mark.timeout(120)
class TestCOMPESAAvisoHandler:
    """Smoke tests for COMPESA Aviso handler."""

    def test_compesa_aviso_handler_runs(self, handler_output_dir, default_keywords):
        """COMPESA AVISO handler should execute without errors."""
        pytest.importorskip("playwright")

        module = importlib.import_module(COMPANY_HANDLER_MAP["COMPESA_AVISO"])
        response = module.run_handler(
            company_id="COMPESA_AVISO",
            output_dir=str(handler_output_dir),
            keywords=default_keywords,
            notion_database_id=None
        )

        validate_handler_response(response, "COMPESA_AVISO")


# =============================================================================
# Combined Handler Tests
# =============================================================================

@pytest.mark.smoke
@pytest.mark.timeout(600)  # 10 minutes for all handlers
class TestAllHandlersSmoke:
    """Run smoke tests for all handlers in sequence."""

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_handler_smoke(self, company_id, handler_output_dir, default_keywords):
        """Each handler should run without fatal errors."""
        pytest.importorskip("playwright")

        module_path = COMPANY_HANDLER_MAP[company_id]
        module = importlib.import_module(module_path)

        try:
            response = module.run_handler(
                company_id=company_id,
                output_dir=str(handler_output_dir),
                keywords=default_keywords,
                notion_database_id=None
            )

            validate_handler_response(response, company_id)

            # Log results
            print(f"\n{company_id} Results:")
            print(f"  Success: {response.get('success')}")
            print(f"  Tenders found: {len(response.get('new_tenders_processed', []))}")
            if response.get('error_message'):
                print(f"  Error: {response.get('error_message')}")

        except Exception as e:
            # Even if handler fails, it shouldn't crash completely
            pytest.fail(f"{company_id} handler crashed: {e}")


# =============================================================================
# Quick Connectivity Tests (faster than full smoke)
# =============================================================================

@pytest.mark.smoke
class TestSiteConnectivity:
    """Quick tests to verify sites are accessible."""

    @pytest.fixture
    def urls_to_test(self):
        """URLs that handlers need to access."""
        return {
            "COPASA": "https://compras.copasa.com.br",
            "CAGECE": "https://www10.cagece.com.br",
            "CESAN": "https://cesan.com.br",
            "SANEAGO": "https://compras.saneago.com.br",
            "SANEPAR": "https://licitacoes.sanepar.com.br",
            "COMPESA": "https://www.compesa.com.br",
        }

    @pytest.mark.parametrize("company_id,url", [
        ("COPASA", "https://compras.copasa.com.br"),
        ("CAGECE", "https://www10.cagece.com.br"),
        ("SANEAGO", "https://compras.saneago.com.br"),
    ])
    def test_site_is_reachable(self, company_id, url):
        """Target site should be reachable."""
        requests = pytest.importorskip("requests")

        try:
            response = requests.head(url, timeout=10, verify=False)
            # Accept any response that's not a server error
            assert response.status_code < 500, \
                f"{company_id} site returned {response.status_code}"
        except requests.exceptions.RequestException as e:
            pytest.skip(f"{company_id} site not reachable: {e}")
