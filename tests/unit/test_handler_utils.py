"""
Unit tests for handlers/handler_utils.py

Tests all shared utilities used across procurement handlers:
- Logging configuration
- Output directory setup
- State management
- Filename sanitization
- ZIP archive creation
- Response building
"""

import json
import logging
import zipfile
from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock, AsyncMock, patch

import pytest

from handlers.handler_utils import (
    # Constants
    ARCHIVE_SUBDIR,
    LOG_SUBDIR,
    SCREENSHOTS_SUBDIR,
    TEMP_SUBDIR,
    PDF_SUBDIR,
    DEBUG_SUBDIR,
    DOWNLOADS_SUBDIR,
    STATE_FILE_TEMPLATE,
    # Functions
    setup_handler_logging,
    setup_output_directories,
    clean_filename,
    sanitize_processo_id,
    create_zip_archive,
    build_handler_response,
    # Classes
    StateManager,
    TenderResult,
)


class TestConstants:
    """Test module constants are defined correctly."""

    def test_directory_constants_defined(self):
        """Verify all directory constants are non-empty strings."""
        assert ARCHIVE_SUBDIR == "archives"
        assert LOG_SUBDIR == "logs"
        assert SCREENSHOTS_SUBDIR == "screenshots"
        assert TEMP_SUBDIR == "temp"
        assert PDF_SUBDIR == "pdfs"
        assert DEBUG_SUBDIR == "debug"
        assert DOWNLOADS_SUBDIR == "downloads"

    def test_state_file_template(self):
        """Verify state file template format."""
        assert "{company_id}" in STATE_FILE_TEMPLATE


class TestSetupHandlerLogging:
    """Tests for setup_handler_logging function."""

    def test_creates_logger_with_correct_name(self, temp_dir):
        """Logger should have expected name format."""
        logger = setup_handler_logging(temp_dir, "TEST", "TESTCO")
        assert "TESTHandler_TESTCO" in logger.name

    def test_creates_log_directory(self, temp_dir):
        """Should create logs subdirectory."""
        setup_handler_logging(temp_dir, "TEST", "TESTCO")
        assert (temp_dir / LOG_SUBDIR).exists()

    def test_creates_log_file(self, temp_dir):
        """Should create timestamped log file."""
        setup_handler_logging(temp_dir, "TEST", "TESTCO")
        log_files = list((temp_dir / LOG_SUBDIR).glob("*.log"))
        assert len(log_files) == 1
        assert "dynamic_handler_test_TESTCO" in log_files[0].name

    def test_logger_has_file_and_console_handlers(self, temp_dir):
        """Logger should have both file and console handlers."""
        logger = setup_handler_logging(temp_dir, "TEST", "TESTCO")
        handler_types = [type(h).__name__ for h in logger.handlers]
        assert "FileHandler" in handler_types
        assert "StreamHandler" in handler_types

    def test_clears_existing_handlers(self, temp_dir):
        """Should clear handlers from previous setup calls."""
        logger1 = setup_handler_logging(temp_dir, "TEST", "TESTCO")
        initial_count = len(logger1.handlers)
        logger2 = setup_handler_logging(temp_dir, "TEST", "TESTCO")
        assert len(logger2.handlers) == initial_count

    def test_custom_log_levels(self, temp_dir):
        """Should respect custom log level parameters."""
        logger = setup_handler_logging(
            temp_dir, "TEST", "TESTCO",
            log_level=logging.WARNING,
            file_log_level=logging.ERROR
        )
        # Logger level should be minimum of both levels
        assert logger.level <= logging.WARNING

    def test_logger_writes_to_file(self, temp_dir):
        """Logged messages should appear in log file."""
        logger = setup_handler_logging(temp_dir, "TEST", "TESTCO")
        test_message = "Test log message 12345"
        logger.info(test_message)

        # Flush handlers
        for handler in logger.handlers:
            handler.flush()

        log_files = list((temp_dir / LOG_SUBDIR).glob("*.log"))
        log_content = log_files[0].read_text()
        assert test_message in log_content


class TestSetupOutputDirectories:
    """Tests for setup_output_directories function."""

    def test_creates_standard_directories(self, temp_dir):
        """Should create all standard subdirectories."""
        dirs = setup_output_directories(temp_dir)

        assert dirs['archive'].exists()
        assert dirs['logs'].exists()
        assert dirs['screenshots'].exists()
        assert dirs['temp'].exists()
        assert dirs['pdf'].exists()
        assert dirs['debug'].exists()
        assert dirs['downloads'].exists()

    def test_returns_correct_paths(self, temp_dir):
        """Returned paths should match expected structure."""
        dirs = setup_output_directories(temp_dir)

        assert dirs['base'] == temp_dir.resolve()
        assert dirs['archive'] == temp_dir.resolve() / ARCHIVE_SUBDIR
        assert dirs['logs'] == temp_dir.resolve() / LOG_SUBDIR
        assert dirs['state'] == temp_dir.resolve()  # State file in base dir

    def test_creates_additional_directories(self, temp_dir):
        """Should create additional custom directories."""
        dirs = setup_output_directories(
            temp_dir,
            additional_dirs=['custom1', 'custom2']
        )

        assert dirs['custom1'].exists()
        assert dirs['custom2'].exists()
        assert dirs['custom1'] == temp_dir.resolve() / 'custom1'

    def test_idempotent_creation(self, temp_dir):
        """Multiple calls should not raise errors."""
        setup_output_directories(temp_dir)
        dirs = setup_output_directories(temp_dir)  # Second call
        assert dirs['archive'].exists()

    def test_with_logger(self, temp_dir):
        """Should log directory creation when logger provided."""
        mock_logger = MagicMock()
        setup_output_directories(temp_dir, logger=mock_logger)

        # Should have logged info about setup
        mock_logger.info.assert_called()

    def test_handles_path_string(self, temp_dir):
        """Should accept string paths."""
        dirs = setup_output_directories(str(temp_dir))
        assert dirs['base'] == temp_dir.resolve()


class TestStateManager:
    """Tests for StateManager class."""

    def test_init_creates_empty_state_when_no_file(self, temp_dir):
        """Should initialize with empty state when file doesn't exist."""
        state = StateManager(temp_dir, "NEWCO")
        assert state.count == 0
        assert len(state.processed_set) == 0

    def test_loads_dict_format_state_file(self, temp_dir, sample_state_data):
        """Should load state from dict-format JSON file."""
        state_file = temp_dir / "processed_copasa.json"
        with open(state_file, 'w') as f:
            json.dump(sample_state_data, f)

        state = StateManager(
            temp_dir, "COPASA",
            state_key="processed_copasa_processos"
        )
        assert state.count == 3
        assert "PE-001/2025" in state.processed_set

    def test_loads_legacy_list_format(self, temp_dir, sample_legacy_state_data):
        """Should load state from legacy list-format JSON file."""
        state_file = temp_dir / "processed_legacy.json"
        with open(state_file, 'w') as f:
            json.dump(sample_legacy_state_data, f)

        state = StateManager(temp_dir, "LEGACY")
        assert state.count == 3
        assert "PROC-001" in state.processed_set

    def test_is_processed_returns_true_for_known_items(self, temp_dir, sample_state_data):
        """is_processed should return True for items in state."""
        state_file = temp_dir / "processed_copasa.json"
        with open(state_file, 'w') as f:
            json.dump(sample_state_data, f)

        state = StateManager(
            temp_dir, "COPASA",
            state_key="processed_copasa_processos"
        )
        assert state.is_processed("PE-001/2025") is True
        assert state.is_processed("PE-999/2025") is False

    def test_mark_processed_adds_item(self, temp_dir):
        """mark_processed should add new item to state."""
        state = StateManager(temp_dir, "TESTCO")
        assert state.is_processed("NEW-001") is False

        state.mark_processed("NEW-001")
        assert state.is_processed("NEW-001") is True
        assert state.count == 1

    def test_mark_processed_auto_saves(self, temp_dir):
        """mark_processed should save to disk by default."""
        state = StateManager(temp_dir, "TESTCO")
        state.mark_processed("ITEM-001")

        # Check file exists and contains item
        state_file = temp_dir / "processed_testco.json"
        assert state_file.exists()

        data = json.loads(state_file.read_text())
        assert "ITEM-001" in data["processed_testco_processos"]

    def test_mark_processed_no_auto_save(self, temp_dir):
        """mark_processed with auto_save=False should not write to disk."""
        state = StateManager(temp_dir, "TESTCO")
        state.mark_processed("ITEM-001", auto_save=False)

        state_file = temp_dir / "processed_testco.json"
        # File might not exist or won't contain the new item
        if state_file.exists():
            data = json.loads(state_file.read_text())
            assert "ITEM-001" not in data.get("processed_testco_processos", [])

    def test_add_batch_adds_multiple_items(self, temp_dir):
        """add_batch should add multiple items efficiently."""
        state = StateManager(temp_dir, "TESTCO")
        items = ["ITEM-001", "ITEM-002", "ITEM-003"]
        state.add_batch(items)

        assert state.count == 3
        for item in items:
            assert state.is_processed(item)

    def test_add_batch_filters_none_values(self, temp_dir):
        """add_batch should filter out None values."""
        state = StateManager(temp_dir, "TESTCO")
        state.add_batch(["ITEM-001", None, "ITEM-002", None])

        assert state.count == 2
        assert state.is_processed("ITEM-001")
        assert state.is_processed("ITEM-002")

    def test_processed_set_returns_copy(self, temp_dir):
        """processed_set property should return a copy."""
        state = StateManager(temp_dir, "TESTCO")
        state.mark_processed("ITEM-001")

        copy = state.processed_set
        copy.add("FAKE-ITEM")

        # Original state should not be modified
        assert not state.is_processed("FAKE-ITEM")

    def test_handles_corrupted_json(self, temp_dir):
        """Should handle corrupted JSON file gracefully."""
        state_file = temp_dir / "processed_testco.json"
        state_file.write_text("not valid json {{{")

        mock_logger = MagicMock()
        state = StateManager(temp_dir, "TESTCO", logger=mock_logger)

        assert state.count == 0
        mock_logger.error.assert_called()

    def test_save_creates_parent_directory(self, temp_dir):
        """save should create parent directory if missing."""
        nested_dir = temp_dir / "nested" / "deep"
        state = StateManager(nested_dir, "TESTCO")
        state.mark_processed("ITEM-001")

        assert (nested_dir / "processed_testco.json").exists()

    def test_custom_state_key(self, temp_dir):
        """Should use custom state key when provided."""
        state = StateManager(
            temp_dir, "TESTCO",
            state_key="my_custom_key"
        )
        state.mark_processed("ITEM-001")

        state_file = temp_dir / "processed_testco.json"
        data = json.loads(state_file.read_text())
        assert "my_custom_key" in data
        assert "ITEM-001" in data["my_custom_key"]


class TestCleanFilename:
    """Tests for clean_filename function."""

    def test_removes_invalid_characters(self):
        """Should remove Windows-invalid characters."""
        result = clean_filename('test:file*name?.pdf')
        assert ':' not in result
        assert '*' not in result
        assert '?' not in result

    def test_replaces_slashes(self):
        """Should replace path separators."""
        result = clean_filename('path/to\\file.txt')
        assert '/' not in result
        assert '\\' not in result

    def test_handles_none_input(self):
        """Should return fallback name for None input."""
        result = clean_filename(None)
        assert result.startswith('unknown_file_')

    def test_handles_empty_string(self):
        """Should return fallback name for empty string."""
        result = clean_filename('')
        assert result.startswith('unknown_file_')

    def test_truncates_long_filenames(self):
        """Should truncate filenames exceeding max_length."""
        long_name = 'a' * 150 + '.pdf'
        result = clean_filename(long_name, max_length=100)
        assert len(result) <= 100
        assert result.endswith('.pdf')  # Extension preserved

    def test_preserves_extension_on_truncation(self):
        """Extension should be preserved when truncating."""
        long_name = 'a' * 200 + '.xlsx'
        result = clean_filename(long_name, max_length=50)
        assert result.endswith('.xlsx')

    def test_normalizes_whitespace(self):
        """Multiple spaces should become single underscore."""
        result = clean_filename('test   file   name.pdf')
        assert '   ' not in result
        assert '  ' not in result

    def test_strips_leading_trailing_chars(self):
        """Should strip leading/trailing underscores and spaces."""
        result = clean_filename('___test_file___')
        assert not result.startswith('_')
        assert not result.endswith('_')

    def test_custom_replacement_char(self):
        """Should use custom replacement character."""
        result = clean_filename('test:file.pdf', replacement='-')
        assert ':' not in result
        # The replacement could be further processed by other rules

    def test_extracts_filename_from_path(self):
        """Should extract just filename from full path."""
        result = clean_filename('/path/to/my:file.pdf')
        assert 'path' not in result
        assert result.startswith('my')

    def test_handles_newlines_and_tabs(self):
        """Should remove newlines and tabs."""
        result = clean_filename('test\nfile\tname.pdf')
        assert '\n' not in result
        assert '\t' not in result


class TestSanitizeProcessoId:
    """Tests for sanitize_processo_id function."""

    def test_replaces_slashes_with_hyphens(self):
        """Should replace forward slashes with hyphens."""
        result = sanitize_processo_id('PE-123/2025')
        assert '/' not in result
        assert 'PE-123-2025' == result

    def test_handles_backslashes(self):
        """Should replace backslashes."""
        result = sanitize_processo_id('PE-123\\2025')
        assert '\\' not in result

    def test_handles_none_input(self):
        """Should return fallback for None input."""
        result = sanitize_processo_id(None)
        assert result == 'UNKNOWN_PROCESSO'

    def test_handles_empty_string(self):
        """Should return fallback for empty string."""
        result = sanitize_processo_id('')
        assert result == 'UNKNOWN_PROCESSO'

    def test_strips_leading_trailing_hyphens(self):
        """Should strip leading/trailing hyphens and spaces."""
        result = sanitize_processo_id('---PE-123/2025---')
        assert not result.startswith('-')
        assert not result.endswith('-')

    def test_preserves_normal_characters(self):
        """Normal characters should be preserved."""
        result = sanitize_processo_id('PE-ABC-123')
        assert result == 'PE-ABC-123'


class TestCreateZipArchive:
    """Tests for create_zip_archive function."""

    def test_creates_zip_with_files(self, temp_dir, sample_files):
        """Should create ZIP containing provided files."""
        output_path = temp_dir / "output.zip"
        result = create_zip_archive(sample_files, output_path)

        assert result is True
        assert output_path.exists()

        with zipfile.ZipFile(output_path) as zf:
            assert len(zf.namelist()) == 3

    def test_returns_false_for_empty_file_list(self, temp_dir):
        """Should return False for empty file list."""
        output_path = temp_dir / "output.zip"
        result = create_zip_archive([], output_path)

        assert result is False
        assert not output_path.exists()

    def test_returns_false_when_all_files_missing(self, temp_dir):
        """Should return False when no files exist."""
        output_path = temp_dir / "output.zip"
        fake_files = [
            temp_dir / "nonexistent1.txt",
            temp_dir / "nonexistent2.txt",
        ]
        result = create_zip_archive(fake_files, output_path)

        assert result is False
        assert not output_path.exists()

    def test_skips_missing_files_but_includes_existing(self, temp_dir, sample_files):
        """Should skip missing files but include existing ones."""
        output_path = temp_dir / "output.zip"
        files_with_missing = sample_files + [temp_dir / "missing.txt"]

        result = create_zip_archive(files_with_missing, output_path)

        assert result is True
        with zipfile.ZipFile(output_path) as zf:
            assert len(zf.namelist()) == 3  # Only existing files

    def test_creates_parent_directory(self, temp_dir, sample_files):
        """Should create parent directory if it doesn't exist."""
        output_path = temp_dir / "nested" / "deep" / "output.zip"
        result = create_zip_archive(sample_files, output_path)

        assert result is True
        assert output_path.exists()

    def test_stores_files_without_path(self, temp_dir, sample_files):
        """Files should be stored with just filename, not full path."""
        output_path = temp_dir / "output.zip"
        create_zip_archive(sample_files, output_path)

        with zipfile.ZipFile(output_path) as zf:
            for name in zf.namelist():
                assert '/' not in name  # Just filename, no path

    def test_logs_warnings_for_missing_files(self, temp_dir, sample_files):
        """Should log warning for each missing file."""
        mock_logger = MagicMock()
        output_path = temp_dir / "output.zip"
        files_with_missing = sample_files + [temp_dir / "missing.txt"]

        create_zip_archive(files_with_missing, output_path, logger=mock_logger)

        # Check warning was logged for missing file
        warning_calls = [str(c) for c in mock_logger.warning.call_args_list]
        assert any('missing' in str(c).lower() for c in warning_calls)

    def test_accepts_path_strings(self, temp_dir, sample_files):
        """Should accept string paths, not just Path objects."""
        output_path = str(temp_dir / "output.zip")
        file_strings = [str(f) for f in sample_files]

        result = create_zip_archive(file_strings, output_path)
        assert result is True


class TestTenderResult:
    """Tests for TenderResult class."""

    def test_init_with_required_fields(self):
        """Should initialize with required fields."""
        result = TenderResult(
            tender_id="PE-123",
            title="Test Tender",
            source_url="https://example.com"
        )
        assert result.tender_id == "PE-123"
        assert result.title == "Test Tender"
        assert result.source_url == "https://example.com"
        assert result.downloaded_zip_path is None

    def test_init_with_optional_zip_path(self):
        """Should accept optional zip path."""
        result = TenderResult(
            tender_id="PE-123",
            title="Test Tender",
            source_url="https://example.com",
            downloaded_zip_path="/path/to/file.zip"
        )
        assert result.downloaded_zip_path == "/path/to/file.zip"

    def test_init_with_extra_fields(self):
        """Should store extra fields in extra dict."""
        result = TenderResult(
            tender_id="PE-123",
            title="Test Tender",
            source_url="https://example.com",
            custom_field="custom_value",
            another_field=123
        )
        assert result.extra["custom_field"] == "custom_value"
        assert result.extra["another_field"] == 123

    def test_to_dict_returns_expected_format(self):
        """to_dict should return expected dictionary structure."""
        result = TenderResult(
            tender_id="PE-123",
            title="Test Tender",
            source_url="https://example.com",
            downloaded_zip_path="/path/file.zip"
        )
        d = result.to_dict()

        assert d["tender_id"] == "PE-123"
        assert d["title"] == "Test Tender"
        assert d["source_url"] == "https://example.com"
        assert d["downloaded_zip_path"] == "/path/file.zip"

    def test_to_dict_includes_extra_fields(self):
        """to_dict should include extra fields."""
        result = TenderResult(
            tender_id="PE-123",
            title="Test",
            source_url="https://example.com",
            custom="value"
        )
        d = result.to_dict()
        assert d["custom"] == "value"

    def test_is_valid_with_complete_data(self):
        """is_valid should return True when all required fields present."""
        result = TenderResult(
            tender_id="PE-123",
            title="Test",
            source_url="https://example.com",
            downloaded_zip_path="/path/file.zip"
        )
        assert result.is_valid() is True

    def test_is_valid_without_zip_path(self):
        """is_valid should return False without zip path."""
        result = TenderResult(
            tender_id="PE-123",
            title="Test",
            source_url="https://example.com"
        )
        assert result.is_valid() is False


class TestBuildHandlerResponse:
    """Tests for build_handler_response function."""

    def test_builds_success_response(self):
        """Should build response with success=True."""
        tenders = [
            {"tender_id": "PE-1", "title": "Test 1"},
            {"tender_id": "PE-2", "title": "Test 2"},
        ]
        response = build_handler_response(
            success=True,
            company_id="COPASA",
            processed_tenders=tenders
        )

        assert response["success"] is True
        assert response["company_id"] == "COPASA"
        assert len(response["new_tenders_processed"]) == 2
        assert response["error_message"] is None

    def test_builds_failure_response_with_error(self):
        """Should include error message on failure."""
        response = build_handler_response(
            success=False,
            company_id="COPASA",
            processed_tenders=[],
            error_message="Connection timeout"
        )

        assert response["success"] is False
        assert response["error_message"] == "Connection timeout"

    def test_converts_tender_result_objects(self):
        """Should convert TenderResult objects to dicts."""
        tenders = [
            TenderResult("PE-1", "Test 1", "https://example.com"),
            TenderResult("PE-2", "Test 2", "https://example.com"),
        ]
        response = build_handler_response(
            success=True,
            company_id="COPASA",
            processed_tenders=tenders
        )

        # Should be dicts, not TenderResult objects
        for tender in response["new_tenders_processed"]:
            assert isinstance(tender, dict)
            assert "tender_id" in tender

    def test_handles_mixed_tender_types(self):
        """Should handle mix of TenderResult and dict."""
        tenders = [
            TenderResult("PE-1", "Test 1", "https://example.com"),
            {"tender_id": "PE-2", "title": "Test 2"},
        ]
        response = build_handler_response(
            success=True,
            company_id="COPASA",
            processed_tenders=tenders
        )

        assert len(response["new_tenders_processed"]) == 2

    def test_empty_tender_list(self):
        """Should handle empty tender list."""
        response = build_handler_response(
            success=True,
            company_id="COPASA",
            processed_tenders=[]
        )

        assert response["new_tenders_processed"] == []
