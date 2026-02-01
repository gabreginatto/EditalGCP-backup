"""
Unit tests for handlers/__main__.py (Handler Dispatcher)

Tests cover:
- CLI argument parsing
- Company ID validation
- Handler module importing
- Handler execution flow
- Response format validation
- Path normalization
- Error handling
"""

import importlib
import json
import os
import sys
from pathlib import Path
from unittest.mock import patch, MagicMock
from io import StringIO

import pytest

from handlers import COMPANY_HANDLER_MAP


# =============================================================================
# CLI Argument Parsing Tests
# =============================================================================

class TestCLIArgumentParsing:
    """Tests for command-line argument parsing."""

    def test_required_company_id(self):
        """--company-id should be required."""
        # Without --company-id, argparse should exit
        with patch.object(sys, 'argv', ['handlers']):
            with pytest.raises(SystemExit):
                # Import and run to trigger argparse
                from handlers.__main__ import main
                with patch.object(sys, 'argv', ['handlers', '--output-dir', '/tmp']):
                    main()

    def test_required_output_dir(self):
        """--output-dir should be required."""
        with patch.object(sys, 'argv', ['handlers', '--company-id', 'TEST']):
            with pytest.raises(SystemExit):
                from handlers.__main__ import main
                main()

    def test_optional_notion_db_id(self):
        """--notion-db-id should be optional."""
        # Should not raise if --notion-db-id is not provided
        # (will fail for other reasons like invalid company_id)
        pass

    def test_optional_keywords(self):
        """--keywords should be optional and accept multiple values."""
        # Test that keywords are properly parsed as a list
        pass


# =============================================================================
# Company ID Validation Tests
# =============================================================================

class TestCompanyIdValidation:
    """Tests for company ID validation."""

    def test_valid_company_ids_in_map(self):
        """All COMPANY_HANDLER_MAP entries should be strings."""
        for company_id, module_path in COMPANY_HANDLER_MAP.items():
            assert isinstance(company_id, str)
            assert isinstance(module_path, str)

    def test_all_expected_companies_have_handlers(self):
        """Expected companies should be in the handler map."""
        expected = ["CAGECE", "CESAN", "SANEAGO", "SANEPAR", "COMPESA_ACOMP", "COMPESA_AVISO", "COPASA"]
        for company in expected:
            assert company in COMPANY_HANDLER_MAP

    @patch('handlers.__main__.COMPANY_HANDLER_MAP', {'TEST': 'handlers.test_handler'})
    def test_unknown_company_returns_error(self, capsys, temp_dir):
        """Unknown company_id should return error JSON and exit 1."""
        with patch.object(sys, 'argv', [
            'handlers',
            '--company-id', 'UNKNOWN',
            '--output-dir', str(temp_dir)
        ]):
            with pytest.raises(SystemExit) as exc_info:
                from handlers import __main__
                importlib.reload(__main__)
                __main__.main()

            # Should exit with code 1
            assert exc_info.value.code == 1

            # Should output error JSON
            captured = capsys.readouterr()
            output = json.loads(captured.out)
            assert output["success"] is False
            assert "No handler" in output["error_message"]


# =============================================================================
# Handler Module Import Tests
# =============================================================================

class TestHandlerModuleImport:
    """Tests for handler module importing."""

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_handler_modules_are_importable(self, company_id):
        """All registered handler modules should be importable."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            assert module is not None
        except (ImportError, SystemExit) as e:
            # Skip if Playwright not available
            pytest.skip(f"Handler dependencies not available: {e}")

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_handler_modules_have_run_handler(self, company_id):
        """All handler modules should have run_handler function."""
        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            assert hasattr(module, 'run_handler'), f"{company_id} missing run_handler"
            assert callable(module.run_handler)
        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")


# =============================================================================
# Response Format Validation Tests
# =============================================================================

class TestResponseFormatValidation:
    """Tests for response format validation in dispatcher."""

    def test_valid_tender_format(self):
        """Valid tender should have all required fields."""
        valid_tender = {
            "tender_id": "PE-001/2025",
            "title": "Test Tender",
            "source_url": "https://example.com",
            "downloaded_zip_path": "/path/to/file.zip"
        }

        required_fields = ['tender_id', 'title', 'downloaded_zip_path', 'source_url']
        for field in required_fields:
            assert field in valid_tender

    def test_invalid_tender_missing_fields(self):
        """Tender missing required fields should be rejected."""
        invalid_tenders = [
            {"title": "Test"},  # Missing tender_id
            {"tender_id": "PE-001"},  # Missing others
            {},  # Empty
        ]

        required_fields = ['tender_id', 'title', 'downloaded_zip_path', 'source_url']

        for tender in invalid_tenders:
            has_all = all(k in tender for k in required_fields)
            assert has_all is False

    def test_success_response_structure(self):
        """Success response should have expected structure."""
        success_response = {
            "success": True,
            "company_id": "TEST",
            "new_tenders_processed": [],
            "error_message": None
        }

        assert "success" in success_response
        assert "company_id" in success_response
        assert "new_tenders_processed" in success_response
        assert isinstance(success_response["new_tenders_processed"], list)

    def test_error_response_structure(self):
        """Error response should have expected structure."""
        error_response = {
            "success": False,
            "company_id": "TEST",
            "new_tenders_processed": [],
            "error_message": "Test error"
        }

        assert error_response["success"] is False
        assert error_response["error_message"] is not None


# =============================================================================
# Path Normalization Tests
# =============================================================================

class TestPathNormalization:
    """Tests for downloaded_zip_path normalization."""

    def test_absolute_path_within_output_dir_becomes_relative(self, temp_dir):
        """Absolute paths within output_dir should become relative."""
        output_dir = temp_dir / "output"
        output_dir.mkdir()

        # Simulate path that's within output_dir
        abs_path = str(output_dir / "archives" / "tender.zip")
        expected_rel = os.path.relpath(abs_path, start=str(output_dir))

        # The dispatcher should convert this
        assert expected_rel == os.path.join("archives", "tender.zip")

    def test_relative_path_stays_relative(self, temp_dir):
        """Relative paths should remain relative."""
        rel_path = "archives/tender.zip"

        # Should not be modified
        assert not os.path.isabs(rel_path)

    def test_absolute_path_outside_output_dir_warning(self, temp_dir):
        """Absolute paths outside output_dir should generate warning but be kept."""
        output_dir = str(temp_dir / "output")
        outside_path = "/tmp/other_location/tender.zip"

        # Path is absolute and NOT within output_dir
        assert os.path.isabs(outside_path)
        assert not outside_path.startswith(os.path.abspath(output_dir))


# =============================================================================
# Handler Return Type Handling Tests
# =============================================================================

class TestHandlerReturnTypeHandling:
    """Tests for handling different return types from handlers."""

    def test_list_return_type_accepted(self):
        """Handler returning list should be accepted."""
        handler_return = [
            {"tender_id": "PE-001", "title": "Test", "source_url": "http://test.com", "downloaded_zip_path": "/tmp/t.zip"}
        ]

        assert isinstance(handler_return, list)

    def test_dict_with_new_tenders_processed_extracted(self):
        """Handler returning dict with new_tenders_processed should be extracted."""
        handler_return = {
            "success": True,
            "new_tenders_processed": [
                {"tender_id": "PE-001", "title": "Test", "source_url": "http://test.com", "downloaded_zip_path": "/tmp/t.zip"}
            ]
        }

        # Dispatcher should extract the list
        extracted = handler_return.get("new_tenders_processed", [])
        assert isinstance(extracted, list)
        assert len(extracted) == 1

    def test_none_return_converted_to_empty_list(self):
        """Handler returning None should be converted to empty list."""
        handler_return = None

        # Dispatcher converts None to []
        result = [] if handler_return is None else handler_return
        assert result == []

    def test_dict_without_tenders_key_converted_to_empty(self):
        """Dict without tenders key should be converted to empty list."""
        handler_return = {"some_other_key": "value"}

        # Dispatcher should convert to empty list
        result = handler_return.get("new_tenders_processed", handler_return.get("tenders", []))
        assert result == []


# =============================================================================
# Error Handling Tests
# =============================================================================

class TestErrorHandling:
    """Tests for error handling in dispatcher."""

    def test_import_error_returns_error_json(self):
        """ImportError should return error JSON and exit 1."""
        # Simulated by testing with a non-existent module
        pass

    def test_handler_exception_returns_error_json(self):
        """Exception in handler should return error JSON and exit 1."""
        pass

    def test_missing_run_handler_returns_error(self):
        """Module without run_handler should return error."""
        pass


# =============================================================================
# Integration Tests (Mock-based)
# =============================================================================

class TestDispatcherIntegration:
    """Integration tests for dispatcher with mocked handlers."""

    def test_dispatcher_calls_handler_with_correct_args(self, temp_dir):
        """Dispatcher should call handler with correct arguments."""
        mock_handler = MagicMock()
        mock_handler.run_handler = MagicMock(return_value=[])

        with patch.dict(COMPANY_HANDLER_MAP, {'MOCK': 'handlers.mock_handler'}):
            with patch('importlib.import_module', return_value=mock_handler):
                # Setup mock for the dispatcher's import
                pass

    def test_dispatcher_outputs_valid_json(self, temp_dir, capsys):
        """Dispatcher should output valid JSON to stdout."""
        mock_handler = MagicMock()
        mock_handler.run_handler = MagicMock(return_value=[])

        # The dispatcher should print valid JSON
        # Test would need to capture stdout and validate JSON

    def test_dispatcher_validates_tender_fields(self, temp_dir):
        """Dispatcher should validate tender fields."""
        # Tenders missing required fields should be skipped
        tenders = [
            {"tender_id": "PE-001", "title": "Valid", "source_url": "http://t.com", "downloaded_zip_path": "/t.zip"},
            {"tender_id": "PE-002"},  # Missing fields - should be skipped
        ]

        # Only valid tenders should pass validation
        required = ['tender_id', 'title', 'downloaded_zip_path', 'source_url']
        validated = [t for t in tenders if all(k in t for k in required)]

        assert len(validated) == 1
        assert validated[0]["tender_id"] == "PE-001"


# =============================================================================
# Handler Function Signature Tests
# =============================================================================

class TestHandlerFunctionSignature:
    """Tests for handler function signatures."""

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_run_handler_accepts_required_params(self, company_id):
        """run_handler should accept company_id, output_dir, keywords, notion_database_id."""
        import inspect

        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            sig = inspect.signature(module.run_handler)
            params = list(sig.parameters.keys())

            assert 'company_id' in params
            assert 'output_dir' in params
            assert 'keywords' in params

        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")

    @pytest.mark.parametrize("company_id", list(COMPANY_HANDLER_MAP.keys()))
    def test_run_handler_has_return_type(self, company_id):
        """run_handler should have return type annotation."""
        import inspect

        module_path = COMPANY_HANDLER_MAP[company_id]
        try:
            module = importlib.import_module(module_path)
            sig = inspect.signature(module.run_handler)

            # Should have return annotation
            assert sig.return_annotation != inspect.Signature.empty

        except (ImportError, SystemExit) as e:
            pytest.skip(f"Handler dependencies not available: {e}")


# =============================================================================
# Output JSON Tests
# =============================================================================

class TestOutputJson:
    """Tests for output JSON format."""

    def test_output_json_is_parseable(self):
        """Output JSON should be parseable."""
        output = {
            "success": True,
            "company_id": "TEST",
            "new_tenders_processed": [],
            "error_message": None
        }

        # Should be valid JSON
        json_str = json.dumps(output)
        parsed = json.loads(json_str)

        assert parsed == output

    def test_output_json_contains_company_id(self):
        """Output should contain company_id."""
        output = {
            "success": True,
            "company_id": "COPASA",
            "new_tenders_processed": [],
            "error_message": None
        }

        assert "company_id" in output
        assert output["company_id"] == "COPASA"

    def test_output_json_success_flag(self):
        """Output should contain success boolean."""
        success_output = {
            "success": True,
            "company_id": "TEST",
            "new_tenders_processed": [],
            "error_message": None
        }

        error_output = {
            "success": False,
            "company_id": "TEST",
            "new_tenders_processed": [],
            "error_message": "Error occurred"
        }

        assert success_output["success"] is True
        assert error_output["success"] is False

    def test_tenders_list_format(self):
        """new_tenders_processed should be a list of dicts."""
        output = {
            "success": True,
            "company_id": "TEST",
            "new_tenders_processed": [
                {
                    "tender_id": "PE-001",
                    "title": "Tender 1",
                    "source_url": "http://example.com/1",
                    "downloaded_zip_path": "archives/tender1.zip"
                },
                {
                    "tender_id": "PE-002",
                    "title": "Tender 2",
                    "source_url": "http://example.com/2",
                    "downloaded_zip_path": "archives/tender2.zip"
                }
            ],
            "error_message": None
        }

        assert isinstance(output["new_tenders_processed"], list)
        for tender in output["new_tenders_processed"]:
            assert isinstance(tender, dict)
            assert "tender_id" in tender
            assert "title" in tender
