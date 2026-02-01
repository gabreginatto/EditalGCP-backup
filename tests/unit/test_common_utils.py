"""
Unit tests for utils/common_utils.py

Tests cover:
- create_temp_run_dir: Temporary directory creation
- cleanup_temp_dir: Temporary directory cleanup
- CommonUtilsError: Custom exception class
"""

import os
import tempfile
import shutil
from pathlib import Path
from unittest.mock import patch, MagicMock
from datetime import datetime

import pytest

from utils.common_utils import (
    create_temp_run_dir,
    cleanup_temp_dir,
    CommonUtilsError,
)


# =============================================================================
# CommonUtilsError Exception Tests
# =============================================================================

class TestCommonUtilsError:
    """Tests for CommonUtilsError exception class."""

    def test_is_exception(self):
        """Should be an Exception subclass."""
        assert issubclass(CommonUtilsError, Exception)

    def test_can_be_raised(self):
        """Should be raisable with a message."""
        with pytest.raises(CommonUtilsError, match="Test error"):
            raise CommonUtilsError("Test error")

    def test_can_be_caught(self):
        """Should be catchable."""
        try:
            raise CommonUtilsError("Test")
        except CommonUtilsError as e:
            assert str(e) == "Test"


# =============================================================================
# create_temp_run_dir Tests
# =============================================================================

class TestCreateTempRunDir:
    """Tests for create_temp_run_dir function."""

    def test_creates_directory_in_system_temp(self):
        """Should create directory in system temp when no base specified."""
        temp_dir = create_temp_run_dir()

        try:
            assert os.path.exists(temp_dir)
            assert os.path.isdir(temp_dir)
        finally:
            shutil.rmtree(temp_dir, ignore_errors=True)

    def test_creates_directory_with_custom_base(self, temp_dir):
        """Should create directory in specified base directory."""
        result = create_temp_run_dir(base_temp_dir=str(temp_dir))

        assert os.path.exists(result)
        assert str(temp_dir) in result

    def test_creates_base_directory_if_not_exists(self, temp_dir):
        """Should create base directory if it doesn't exist."""
        non_existent_base = temp_dir / "nested" / "deep" / "base"
        assert not non_existent_base.exists()

        result = create_temp_run_dir(base_temp_dir=str(non_existent_base))

        assert os.path.exists(result)
        assert non_existent_base.exists()

    def test_returns_absolute_path(self, temp_dir):
        """Should return an absolute path."""
        result = create_temp_run_dir(base_temp_dir=str(temp_dir))

        assert os.path.isabs(result)

    def test_uses_custom_prefix(self, temp_dir):
        """Should use custom prefix in directory name."""
        result = create_temp_run_dir(base_temp_dir=str(temp_dir), prefix="myprefix_")

        dir_name = os.path.basename(result)
        assert dir_name.startswith("myprefix_")

    def test_default_prefix_is_run(self):
        """Should use 'run_' as default prefix."""
        result = create_temp_run_dir()

        try:
            dir_name = os.path.basename(result)
            assert dir_name.startswith("run_")
        finally:
            shutil.rmtree(result, ignore_errors=True)

    def test_includes_timestamp_in_name(self, temp_dir):
        """Directory name should include timestamp."""
        result = create_temp_run_dir(base_temp_dir=str(temp_dir))

        dir_name = os.path.basename(result)
        # Should contain date pattern like 20250201
        assert any(char.isdigit() for char in dir_name)
        # Should have format like prefix_YYYYMMDD_HHMMSS_microseconds
        parts = dir_name.split('_')
        assert len(parts) >= 4  # prefix + date + time + microseconds

    def test_creates_unique_directories(self, temp_dir):
        """Multiple calls should create unique directories."""
        dir1 = create_temp_run_dir(base_temp_dir=str(temp_dir))
        dir2 = create_temp_run_dir(base_temp_dir=str(temp_dir))

        assert dir1 != dir2
        assert os.path.exists(dir1)
        assert os.path.exists(dir2)

    @pytest.mark.skipif(os.geteuid() == 0, reason="Test skipped when running as root")
    def test_raises_error_on_permission_denied(self, temp_dir):
        """Should raise CommonUtilsError on permission denied."""
        # Create a read-only directory
        readonly_dir = temp_dir / "readonly"
        readonly_dir.mkdir()
        os.chmod(readonly_dir, 0o444)

        try:
            with pytest.raises(CommonUtilsError):
                create_temp_run_dir(base_temp_dir=str(readonly_dir / "subdir"))
        finally:
            os.chmod(readonly_dir, 0o755)

    @patch('tempfile.mkdtemp')
    def test_handles_system_temp_error(self, mock_mkdtemp):
        """Should raise CommonUtilsError when system temp creation fails."""
        mock_mkdtemp.side_effect = OSError("Disk full")

        with pytest.raises(CommonUtilsError, match="Failed to create temporary directory"):
            create_temp_run_dir()

    def test_empty_prefix_allowed(self, temp_dir):
        """Should allow empty prefix."""
        result = create_temp_run_dir(base_temp_dir=str(temp_dir), prefix="")

        assert os.path.exists(result)


# =============================================================================
# cleanup_temp_dir Tests
# =============================================================================

class TestCleanupTempDir:
    """Tests for cleanup_temp_dir function."""

    def test_removes_existing_directory(self, temp_dir):
        """Should remove an existing directory."""
        target = temp_dir / "to_remove"
        target.mkdir()
        (target / "file.txt").write_text("test")

        cleanup_temp_dir(str(target))

        assert not target.exists()

    def test_removes_nested_directories(self, temp_dir):
        """Should remove directories with nested contents."""
        target = temp_dir / "parent"
        nested = target / "child" / "grandchild"
        nested.mkdir(parents=True)
        (nested / "deep_file.txt").write_text("test")

        cleanup_temp_dir(str(target))

        assert not target.exists()

    def test_handles_non_existent_directory(self, temp_dir):
        """Should handle non-existent directory gracefully."""
        non_existent = str(temp_dir / "does_not_exist")

        # Should not raise
        cleanup_temp_dir(non_existent)

    def test_handles_none_input(self):
        """Should handle None input gracefully."""
        # Should not raise
        cleanup_temp_dir(None)

    def test_handles_empty_string(self):
        """Should handle empty string gracefully."""
        # Should not raise
        cleanup_temp_dir("")

    def test_handles_non_string_input(self):
        """Should handle non-string input gracefully."""
        # Should not raise
        cleanup_temp_dir(123)

    @pytest.mark.skipif(os.geteuid() == 0, reason="Test skipped when running as root")
    def test_raises_error_on_permission_denied(self, temp_dir):
        """Should raise CommonUtilsError on permission denied."""
        target = temp_dir / "protected"
        target.mkdir()
        inner = target / "inner"
        inner.mkdir()
        (inner / "file.txt").write_text("test")

        # Make inner directory read-only
        os.chmod(inner, 0o444)

        try:
            with pytest.raises(CommonUtilsError, match="Failed to remove directory"):
                cleanup_temp_dir(str(target))
        finally:
            # Restore permissions for cleanup
            if inner.exists():
                os.chmod(inner, 0o755)

    def test_removes_files_in_directory(self, temp_dir):
        """Should remove all files in directory."""
        target = temp_dir / "with_files"
        target.mkdir()

        for i in range(5):
            (target / f"file_{i}.txt").write_text(f"content {i}")

        cleanup_temp_dir(str(target))

        assert not target.exists()

    def test_logs_cleanup(self, temp_dir, caplog):
        """Should log cleanup actions."""
        import logging
        caplog.set_level(logging.INFO)

        target = temp_dir / "to_cleanup"
        target.mkdir()

        cleanup_temp_dir(str(target))

        assert any("Successfully cleaned up" in record.message for record in caplog.records)

    def test_logs_non_existent(self, temp_dir, caplog):
        """Should log when directory doesn't exist."""
        import logging
        caplog.set_level(logging.INFO)

        non_existent = str(temp_dir / "non_existent")
        cleanup_temp_dir(non_existent)

        assert any("not found" in record.message.lower() for record in caplog.records)


# =============================================================================
# Integration Tests
# =============================================================================

class TestCreateAndCleanup:
    """Integration tests for create and cleanup workflow."""

    def test_create_then_cleanup(self, temp_dir):
        """Should create and then cleanup successfully."""
        created_dir = create_temp_run_dir(base_temp_dir=str(temp_dir))

        assert os.path.exists(created_dir)

        cleanup_temp_dir(created_dir)

        assert not os.path.exists(created_dir)

    def test_multiple_creates_then_cleanup(self, temp_dir):
        """Should handle multiple creates and cleanups."""
        dirs = []
        for i in range(5):
            dirs.append(create_temp_run_dir(base_temp_dir=str(temp_dir), prefix=f"test{i}_"))

        for d in dirs:
            assert os.path.exists(d)

        for d in dirs:
            cleanup_temp_dir(d)

        for d in dirs:
            assert not os.path.exists(d)

    def test_create_add_files_cleanup(self, temp_dir):
        """Should cleanup even with files added after creation."""
        created_dir = create_temp_run_dir(base_temp_dir=str(temp_dir))

        # Add files
        created_path = Path(created_dir)
        (created_path / "test.txt").write_text("test")
        (created_path / "subdir").mkdir()
        (created_path / "subdir" / "nested.txt").write_text("nested")

        cleanup_temp_dir(created_dir)

        assert not os.path.exists(created_dir)

    def test_cleanup_preserves_parent_directory(self, temp_dir):
        """Cleanup should not remove parent directories."""
        base = temp_dir / "base_dir"
        base.mkdir()

        created_dir = create_temp_run_dir(base_temp_dir=str(base))

        cleanup_temp_dir(created_dir)

        assert base.exists()
        assert not os.path.exists(created_dir)
