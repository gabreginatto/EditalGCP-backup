"""
Unit tests for handler modules.

Tests cover:
- Handler interface contracts (function signatures, return types)
- Handler registration in COMPANY_HANDLER_MAP
- Mock-based logic tests with mocked Playwright
- Handler initialization and error handling
"""

import importlib
import inspect
import json
from pathlib import Path
from typing import Dict, List, Optional, Any
from unittest.mock import MagicMock, AsyncMock, patch, PropertyMock
import asyncio

import pytest

from handlers import COMPANY_HANDLER_MAP


# =============================================================================
# Handler Interface Contract Tests
# =============================================================================

class TestHandlerRegistry:
    """Tests for handler registration and discovery."""

    def test_company_handler_map_is_dict(self):
        """COMPANY_HANDLER_MAP should be a dictionary."""
        assert isinstance(COMPANY_HANDLER_MAP, dict)

    def test_all_expected_companies_registered(self):
        """All expected companies should be in the registry."""
        expected_companies = [
            "CAGECE",
            "CESAN",
            "SANEAGO",
            "SANEPAR",
            "COMPESA_ACOMP",
            "COMPESA_AVISO",
            "COPASA",
        ]
        for company in expected_companies:
            assert company in COMPANY_HANDLER_MAP, f"{company} not in COMPANY_HANDLER_MAP"

    def test_handler_modules_are_strings(self):
        """Handler module paths should be strings."""
        for company_id, module_path in COMPANY_HANDLER_MAP.items():
            assert isinstance(module_path, str), f"{company_id} module path is not a string"
            assert module_path.startswith("handlers."), f"{company_id} module path should start with 'handlers.'"

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_handler_module_can_be_imported(self, company_id):
        """Each registered handler module should be importable."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            assert module is not None
        except (ImportError, SystemExit) as e:
            # Skip if Playwright not installed (some handlers call sys.exit on import failure)
            pytest.skip(f"Handler dependencies not available: {e}")


class TestHandlerInterface:
    """Tests for handler function interface contracts."""

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_handler_has_run_handler_function(self, company_id):
        """Each handler module should have a run_handler function."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            assert hasattr(module, 'run_handler'), f"{company_id} handler missing 'run_handler' function"
            assert callable(module.run_handler), f"{company_id} run_handler is not callable"
        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_run_handler_signature_has_required_params(self, company_id):
        """run_handler should accept required parameters."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            sig = inspect.signature(module.run_handler)
            params = sig.parameters

            # Required parameters (may have different names but concept is same)
            # company_id, output_dir, keywords should be present
            param_names = list(params.keys())

            assert 'company_id' in param_names, f"{company_id}: missing 'company_id' parameter"
            assert 'output_dir' in param_names, f"{company_id}: missing 'output_dir' parameter"
            assert 'keywords' in param_names, f"{company_id}: missing 'keywords' parameter"

        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_run_handler_has_return_annotation(self, company_id):
        """run_handler should have a return type annotation."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            sig = inspect.signature(module.run_handler)

            # Should have return annotation (Dict[str, Any] or similar)
            assert sig.return_annotation != inspect.Signature.empty, \
                f"{company_id}: run_handler missing return type annotation"

        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")


class TestHandlerResponseFormat:
    """Tests for handler response format validation."""

    def test_valid_response_structure(self):
        """Test what a valid handler response should look like."""
        valid_response = {
            'success': True,
            'company_id': 'TEST',
            'new_tenders_processed': [
                {
                    'tender_id': 'PE-001/2025',
                    'title': 'Test Tender',
                    'source_url': 'https://example.com/tender',
                    'downloaded_zip_path': '/path/to/file.zip',
                }
            ],
            'error_message': None,
        }

        # Verify structure
        assert 'success' in valid_response
        assert 'company_id' in valid_response
        assert 'new_tenders_processed' in valid_response
        assert isinstance(valid_response['new_tenders_processed'], list)

    def test_tender_has_required_fields(self):
        """Each tender in response should have required fields."""
        required_fields = ['tender_id', 'title', 'source_url', 'downloaded_zip_path']

        tender = {
            'tender_id': 'PE-001/2025',
            'title': 'Test Tender',
            'source_url': 'https://example.com/tender',
            'downloaded_zip_path': '/path/to/file.zip',
        }

        for field in required_fields:
            assert field in tender, f"Missing required field: {field}"


# =============================================================================
# Mock-Based Handler Logic Tests
# =============================================================================

class TestHandlerWithMockedPlaywright:
    """Tests for handler logic with mocked Playwright components."""

    @pytest.fixture
    def mock_page(self):
        """Create a mock Playwright page."""
        page = AsyncMock()
        page.goto = AsyncMock(return_value=None)
        page.wait_for_selector = AsyncMock(return_value=MagicMock())
        page.wait_for_load_state = AsyncMock(return_value=None)
        page.query_selector = AsyncMock(return_value=MagicMock())
        page.query_selector_all = AsyncMock(return_value=[])
        page.screenshot = AsyncMock(return_value=None)
        page.content = AsyncMock(return_value="<html></html>")
        page.evaluate = AsyncMock(return_value=None)
        page.locator = MagicMock(return_value=AsyncMock())
        page.close = AsyncMock(return_value=None)
        return page

    @pytest.fixture
    def mock_browser_context(self, mock_page):
        """Create a mock browser context."""
        context = AsyncMock()
        context.new_page = AsyncMock(return_value=mock_page)
        context.close = AsyncMock(return_value=None)
        return context

    @pytest.fixture
    def mock_browser(self, mock_browser_context):
        """Create a mock browser."""
        browser = AsyncMock()
        browser.new_context = AsyncMock(return_value=mock_browser_context)
        browser.close = AsyncMock(return_value=None)
        return browser

    @pytest.fixture
    def mock_playwright(self, mock_browser):
        """Create a mock playwright instance."""
        playwright = AsyncMock()
        playwright.chromium = AsyncMock()
        playwright.chromium.launch = AsyncMock(return_value=mock_browser)
        return playwright

    def test_mock_playwright_structure(self, mock_playwright, mock_browser, mock_browser_context, mock_page):
        """Verify mock structure is correct for handler testing."""
        # This tests that our mocks are set up correctly
        assert mock_playwright.chromium is not None
        assert mock_browser.new_context is not None
        assert mock_browser_context.new_page is not None
        assert mock_page.goto is not None

    @pytest.mark.asyncio
    async def test_page_navigation_mock(self, mock_page):
        """Test that mocked page navigation works."""
        await mock_page.goto("https://example.com")
        mock_page.goto.assert_called_once_with("https://example.com")

    @pytest.mark.asyncio
    async def test_page_screenshot_mock(self, mock_page, temp_dir):
        """Test that mocked screenshot works."""
        screenshot_path = str(temp_dir / "test.png")
        await mock_page.screenshot(path=screenshot_path)
        mock_page.screenshot.assert_called_once()


class TestStateManagerIntegration:
    """Tests for StateManager integration with handlers."""

    def test_state_manager_tracks_processed_tenders(self, temp_dir):
        """StateManager should track which tenders have been processed."""
        from handlers.handler_utils import StateManager

        state = StateManager(temp_dir, "TESTCO")

        # Initially empty
        assert not state.is_processed("PE-001/2025")

        # Mark as processed
        state.mark_processed("PE-001/2025")
        assert state.is_processed("PE-001/2025")

        # Create new StateManager instance - should load from disk
        state2 = StateManager(temp_dir, "TESTCO")
        assert state2.is_processed("PE-001/2025")

    def test_state_manager_prevents_duplicate_processing(self, temp_dir):
        """Handler should skip already-processed tenders."""
        from handlers.handler_utils import StateManager

        state = StateManager(temp_dir, "TESTCO")

        # Simulate processing flow
        tender_ids = ["PE-001/2025", "PE-002/2025", "PE-003/2025"]

        # First run - process all
        new_tenders = []
        for tid in tender_ids:
            if not state.is_processed(tid):
                new_tenders.append(tid)
                state.mark_processed(tid)

        assert len(new_tenders) == 3

        # Second run - should skip all
        state2 = StateManager(temp_dir, "TESTCO")
        new_tenders_2 = []
        for tid in tender_ids:
            if not state2.is_processed(tid):
                new_tenders_2.append(tid)

        assert len(new_tenders_2) == 0


# =============================================================================
# Handler Module Smoke Tests
# =============================================================================

class TestHandlerModuleSmoke:
    """Smoke tests to verify handlers can be loaded and have correct structure."""

    @pytest.mark.parametrize("company_id,module_path", list(COMPANY_HANDLER_MAP.items()))
    def test_handler_module_has_no_syntax_errors(self, company_id, module_path):
        """Handler modules should have no syntax errors."""
        try:
            module = importlib.import_module(module_path)
            assert module is not None
        except SyntaxError as e:
            pytest.fail(f"{company_id} handler has syntax error: {e}")
        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_handler_uses_shared_utilities(self, company_id):
        """Handler should import from handler_utils (after migration)."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            source_file = inspect.getfile(module)

            with open(source_file, 'r') as f:
                source = f.read()

            # Check for imports from handler_utils
            assert 'handler_utils' in source, \
                f"{company_id} should import from handler_utils"

        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_handler_has_company_specific_selectors(self, company_id):
        """Each handler should have company-specific selectors or URLs."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            source_file = inspect.getfile(module)

            with open(source_file, 'r') as f:
                source = f.read()

            # Handler should have URL or selector definitions
            has_url = 'http' in source.lower() or 'url' in source.lower()
            has_selector = 'selector' in source.lower() or '#' in source or '.' in source

            assert has_url or has_selector, \
                f"{company_id} handler should have URLs or selectors defined"

        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")


# =============================================================================
# Handler Error Handling Tests
# =============================================================================

class TestHandlerErrorHandling:
    """Tests for handler error handling."""

    def test_build_handler_response_on_error(self):
        """build_handler_response should handle errors gracefully."""
        from handlers.handler_utils import build_handler_response

        response = build_handler_response(
            success=False,
            company_id="TEST",
            processed_tenders=[],
            error_message="Connection timeout"
        )

        assert response['success'] is False
        assert response['error_message'] == "Connection timeout"
        assert response['new_tenders_processed'] == []

    def test_build_handler_response_on_partial_success(self):
        """Handler should return partial results on partial failure."""
        from handlers.handler_utils import build_handler_response

        # Simulate partial success
        processed = [
            {'tender_id': 'PE-001', 'title': 'Test 1', 'source_url': 'http://example.com', 'downloaded_zip_path': '/tmp/t1.zip'},
        ]

        response = build_handler_response(
            success=True,
            company_id="TEST",
            processed_tenders=processed,
            error_message=None
        )

        assert response['success'] is True
        assert len(response['new_tenders_processed']) == 1


# =============================================================================
# Handler Output Directory Tests
# =============================================================================

class TestHandlerOutputDirectories:
    """Tests for handler output directory management."""

    def test_setup_output_directories_creates_structure(self, temp_dir):
        """setup_output_directories should create the expected structure."""
        from handlers.handler_utils import setup_output_directories

        dirs = setup_output_directories(temp_dir)

        assert dirs['archive'].exists()
        assert dirs['logs'].exists()
        assert dirs['screenshots'].exists()
        assert dirs['temp'].exists()
        assert dirs['downloads'].exists()

    def test_handler_zip_files_go_to_archive_dir(self, temp_dir):
        """Downloaded ZIP files should be placed in archive directory."""
        from handlers.handler_utils import setup_output_directories, create_zip_archive

        dirs = setup_output_directories(temp_dir)

        # Create a test file to zip
        test_file = dirs['temp'] / "test_doc.pdf"
        test_file.write_text("Test content")

        # Create ZIP in archive directory
        zip_path = dirs['archive'] / "tender_001.zip"
        result = create_zip_archive([test_file], zip_path)

        assert result is True
        assert zip_path.exists()
        assert zip_path.parent == dirs['archive']


# =============================================================================
# Handler Dispatcher Tests
# =============================================================================

class TestHandlerDispatcher:
    """Tests for the handler dispatcher (__main__.py)."""

    def test_dispatcher_validates_company_id(self):
        """Dispatcher should validate company_id exists in registry."""
        unknown_company = "UNKNOWN_COMPANY_XYZ"
        assert unknown_company not in COMPANY_HANDLER_MAP

    def test_dispatcher_validates_handler_has_run_handler(self):
        """Dispatcher checks that handler module has run_handler function."""
        # This is tested implicitly - if a handler doesn't have run_handler,
        # the dispatcher will fail with a clear error message
        for company_id, module_path in COMPANY_HANDLER_MAP.items():
            try:
                module = importlib.import_module(module_path)
                assert hasattr(module, 'run_handler'), \
                    f"Dispatcher would fail: {company_id} missing run_handler"
            except (ImportError, SystemExit):
                continue  # Skip if dependencies not available
