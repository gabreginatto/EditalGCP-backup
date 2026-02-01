"""
Unit tests for utils/gdrive_utils.py

Tests cover:
- initialize_gdrive_service: Google Drive service initialization
- upload_file_to_gdrive: File upload to Google Drive
- create_folder_in_gdrive: Folder creation
- create_shareable_link: Creating shareable links
- create_organized_folder_name: Folder name generation
- upload_with_organized_structure: Organized uploads
- GDriveError: Custom exception class
"""

import os
from pathlib import Path
from unittest.mock import patch, MagicMock, PropertyMock

import pytest

# Try to import gdrive_utils, skip all tests if dependencies not available
try:
    from utils.gdrive_utils import (
        initialize_gdrive_service,
        upload_file_to_gdrive,
        create_folder_in_gdrive,
        create_shareable_link,
        create_organized_folder_name,
        upload_with_organized_structure,
        GDriveError,
        SCOPES,
    )
    GDRIVE_AVAILABLE = True
except ImportError:
    GDRIVE_AVAILABLE = False


pytestmark = pytest.mark.skipif(not GDRIVE_AVAILABLE, reason="Google Drive dependencies not available")


# =============================================================================
# GDriveError Exception Tests
# =============================================================================

class TestGDriveError:
    """Tests for GDriveError exception class."""

    def test_is_exception(self):
        """Should be an Exception subclass."""
        assert issubclass(GDriveError, Exception)

    def test_can_be_raised(self):
        """Should be raisable with a message."""
        with pytest.raises(GDriveError, match="Drive error"):
            raise GDriveError("Drive error")

    def test_can_be_caught(self):
        """Should be catchable."""
        try:
            raise GDriveError("Test error")
        except GDriveError as e:
            assert str(e) == "Test error"


# =============================================================================
# initialize_gdrive_service Tests
# =============================================================================

class TestInitializeGDriveService:
    """Tests for initialize_gdrive_service function."""

    def test_raises_error_when_env_not_set(self, monkeypatch):
        """Should raise ValueError when GDRIVE_SA_KEY_PATH not set."""
        monkeypatch.delenv("GDRIVE_SA_KEY_PATH", raising=False)

        with pytest.raises(ValueError, match="GDRIVE_SA_KEY_PATH environment variable not set"):
            initialize_gdrive_service()

    def test_raises_error_when_file_not_found(self, monkeypatch):
        """Should raise ValueError when key file doesn't exist."""
        monkeypatch.setenv("GDRIVE_SA_KEY_PATH", "/nonexistent/path/key.json")

        with pytest.raises(ValueError, match="Service account key file not found"):
            initialize_gdrive_service()

    @patch('utils.gdrive_utils.build')
    @patch('utils.gdrive_utils.service_account.Credentials.from_service_account_file')
    def test_initializes_with_correct_scopes(self, mock_creds, mock_build, temp_dir, monkeypatch):
        """Should use correct scopes for credentials."""
        key_file = temp_dir / "key.json"
        key_file.write_text('{"type": "service_account"}')
        monkeypatch.setenv("GDRIVE_SA_KEY_PATH", str(key_file))

        mock_creds.return_value = MagicMock()
        mock_build.return_value = MagicMock()

        initialize_gdrive_service()

        mock_creds.assert_called_once()
        call_args = mock_creds.call_args
        assert call_args[1]['scopes'] == SCOPES

    @patch('utils.gdrive_utils.build')
    @patch('utils.gdrive_utils.service_account.Credentials.from_service_account_file')
    def test_builds_drive_service(self, mock_creds, mock_build, temp_dir, monkeypatch):
        """Should build drive v3 service."""
        key_file = temp_dir / "key.json"
        key_file.write_text('{"type": "service_account"}')
        monkeypatch.setenv("GDRIVE_SA_KEY_PATH", str(key_file))

        mock_creds.return_value = MagicMock()
        mock_service = MagicMock()
        mock_build.return_value = mock_service

        result = initialize_gdrive_service()

        mock_build.assert_called_once_with(
            'drive', 'v3',
            credentials=mock_creds.return_value,
            cache_discovery=False
        )
        assert result == mock_service

    @patch('utils.gdrive_utils.build')
    @patch('utils.gdrive_utils.service_account.Credentials.from_service_account_file')
    def test_raises_gdrive_error_on_build_failure(self, mock_creds, mock_build, temp_dir, monkeypatch):
        """Should raise GDriveError when build fails."""
        key_file = temp_dir / "key.json"
        key_file.write_text('{"type": "service_account"}')
        monkeypatch.setenv("GDRIVE_SA_KEY_PATH", str(key_file))

        mock_creds.return_value = MagicMock()
        mock_build.side_effect = Exception("Build failed")

        with pytest.raises(GDriveError, match="Failed to initialize Google Drive service"):
            initialize_gdrive_service()


# =============================================================================
# upload_file_to_gdrive Tests
# =============================================================================

class TestUploadFileToGDrive:
    """Tests for upload_file_to_gdrive function."""

    def test_raises_error_for_nonexistent_file(self, temp_dir):
        """Should raise FileNotFoundError for nonexistent file."""
        mock_service = MagicMock()
        fake_path = str(temp_dir / "nonexistent.txt")

        with pytest.raises(FileNotFoundError, match="File to upload not found"):
            upload_file_to_gdrive(mock_service, fake_path, "folder123")

    def test_uses_original_filename_when_not_specified(self, temp_dir):
        """Should use original filename when file_name is None."""
        test_file = temp_dir / "original_name.txt"
        test_file.write_text("test content")

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "file123"}
        mock_files.create.return_value = mock_create
        mock_service.files.return_value = mock_files

        upload_file_to_gdrive(mock_service, str(test_file), "folder123")

        call_args = mock_files.create.call_args
        assert call_args[1]['body']['name'] == "original_name.txt"

    def test_uses_custom_filename_when_specified(self, temp_dir):
        """Should use custom filename when provided."""
        test_file = temp_dir / "original.txt"
        test_file.write_text("test content")

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "file123"}
        mock_files.create.return_value = mock_create
        mock_service.files.return_value = mock_files

        upload_file_to_gdrive(
            mock_service, str(test_file), "folder123",
            file_name="custom_name.txt"
        )

        call_args = mock_files.create.call_args
        assert call_args[1]['body']['name'] == "custom_name.txt"

    def test_sets_parent_folder(self, temp_dir):
        """Should set parent folder ID."""
        test_file = temp_dir / "test.txt"
        test_file.write_text("test content")

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "file123"}
        mock_files.create.return_value = mock_create
        mock_service.files.return_value = mock_files

        upload_file_to_gdrive(mock_service, str(test_file), "folder123")

        call_args = mock_files.create.call_args
        assert call_args[1]['body']['parents'] == ["folder123"]

    def test_returns_file_id_on_success(self, temp_dir):
        """Should return file ID on successful upload."""
        test_file = temp_dir / "test.txt"
        test_file.write_text("test content")

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "uploaded_file_id_123"}
        mock_files.create.return_value = mock_create
        mock_service.files.return_value = mock_files

        result = upload_file_to_gdrive(mock_service, str(test_file), "folder123")

        assert result == "uploaded_file_id_123"

    def test_uses_resumable_upload_for_large_files(self, temp_dir):
        """Should use resumable upload for files > 5MB."""
        test_file = temp_dir / "large.txt"
        # Create file > 5MB
        test_file.write_bytes(b"x" * (6 * 1024 * 1024))

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "file123"}
        mock_files.create.return_value = mock_create
        mock_service.files.return_value = mock_files

        with patch('utils.gdrive_utils.MediaFileUpload') as mock_media:
            upload_file_to_gdrive(mock_service, str(test_file), "folder123")
            mock_media.assert_called_once()
            call_args = mock_media.call_args
            assert call_args[1]['resumable'] is True

    def test_uses_simple_upload_for_small_files(self, temp_dir):
        """Should use simple upload for files <= 5MB."""
        test_file = temp_dir / "small.txt"
        test_file.write_text("small content")

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "file123"}
        mock_files.create.return_value = mock_create
        mock_service.files.return_value = mock_files

        with patch('utils.gdrive_utils.MediaFileUpload') as mock_media:
            upload_file_to_gdrive(mock_service, str(test_file), "folder123")
            mock_media.assert_called_once()
            call_args = mock_media.call_args
            assert call_args[1]['resumable'] is False

    def test_raises_gdrive_error_on_http_error(self, temp_dir):
        """Should raise GDriveError on HTTP error."""
        from googleapiclient.errors import HttpError

        test_file = temp_dir / "test.txt"
        test_file.write_text("test content")

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_create = MagicMock()
        mock_response = MagicMock()
        mock_response.status = 403
        mock_create.execute.side_effect = HttpError(mock_response, b"Access denied")
        mock_files.create.return_value = mock_create
        mock_service.files.return_value = mock_files

        with pytest.raises(GDriveError, match="API error occurred during file upload"):
            upload_file_to_gdrive(mock_service, str(test_file), "folder123")


# =============================================================================
# create_folder_in_gdrive Tests
# =============================================================================

class TestCreateFolderInGDrive:
    """Tests for create_folder_in_gdrive function."""

    def test_returns_existing_folder_if_found(self):
        """Should return existing folder ID if folder exists."""
        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_list = MagicMock()
        mock_list.execute.return_value = {
            "files": [{"id": "existing_folder_id", "name": "Test Folder"}]
        }
        mock_files.list.return_value = mock_list
        mock_service.files.return_value = mock_files

        result = create_folder_in_gdrive(
            mock_service, "Test Folder", "parent123"
        )

        assert result == "existing_folder_id"

    def test_creates_new_folder_if_not_exists(self):
        """Should create new folder if it doesn't exist."""
        mock_service = MagicMock()
        mock_files = MagicMock()

        # List returns empty
        mock_list = MagicMock()
        mock_list.execute.return_value = {"files": []}
        mock_files.list.return_value = mock_list

        # Create returns new folder
        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "new_folder_id"}
        mock_files.create.return_value = mock_create

        mock_service.files.return_value = mock_files

        result = create_folder_in_gdrive(
            mock_service, "New Folder", "parent123"
        )

        assert result == "new_folder_id"
        mock_files.create.assert_called_once()

    def test_sets_folder_metadata_correctly(self):
        """Should set correct folder metadata."""
        mock_service = MagicMock()
        mock_files = MagicMock()

        mock_list = MagicMock()
        mock_list.execute.return_value = {"files": []}
        mock_files.list.return_value = mock_list

        mock_create = MagicMock()
        mock_create.execute.return_value = {"id": "folder123"}
        mock_files.create.return_value = mock_create

        mock_service.files.return_value = mock_files

        create_folder_in_gdrive(
            mock_service, "My Folder", "parent123"
        )

        call_args = mock_files.create.call_args
        body = call_args[1]['body']
        assert body['name'] == "My Folder"
        assert body['parents'] == ["parent123"]
        assert body['mimeType'] == "application/vnd.google-apps.folder"

    def test_raises_gdrive_error_on_api_error(self):
        """Should raise GDriveError on API error."""
        from googleapiclient.errors import HttpError

        mock_service = MagicMock()
        mock_files = MagicMock()
        mock_response = MagicMock()
        mock_response.status = 500
        mock_files.list.side_effect = HttpError(mock_response, b"Server error")
        mock_service.files.return_value = mock_files

        with pytest.raises(GDriveError, match="API error occurred while creating folder"):
            create_folder_in_gdrive(mock_service, "Test", "parent")


# =============================================================================
# create_shareable_link Tests
# =============================================================================

class TestCreateShareableLink:
    """Tests for create_shareable_link function."""

    def test_creates_permission_and_returns_link(self):
        """Should create permission and return webViewLink."""
        mock_service = MagicMock()
        mock_permissions = MagicMock()
        mock_create = MagicMock()
        mock_permissions.create.return_value = mock_create

        mock_files = MagicMock()
        mock_get = MagicMock()
        mock_get.execute.return_value = {
            "webViewLink": "https://drive.google.com/file/d/abc123/view"
        }
        mock_files.get.return_value = mock_get

        mock_service.permissions.return_value = mock_permissions
        mock_service.files.return_value = mock_files

        result = create_shareable_link(mock_service, "file123")

        assert result == "https://drive.google.com/file/d/abc123/view"

    def test_uses_default_role_and_type(self):
        """Should use reader role and anyone type by default."""
        mock_service = MagicMock()
        mock_permissions = MagicMock()
        mock_create = MagicMock()
        mock_permissions.create.return_value = mock_create

        mock_files = MagicMock()
        mock_get = MagicMock()
        mock_get.execute.return_value = {"webViewLink": "https://..."}
        mock_files.get.return_value = mock_get

        mock_service.permissions.return_value = mock_permissions
        mock_service.files.return_value = mock_files

        create_shareable_link(mock_service, "file123")

        call_args = mock_permissions.create.call_args
        body = call_args[1]['body']
        assert body['role'] == 'reader'
        assert body['type'] == 'anyone'

    def test_uses_custom_role_and_type(self):
        """Should use custom role and type when specified."""
        mock_service = MagicMock()
        mock_permissions = MagicMock()
        mock_create = MagicMock()
        mock_permissions.create.return_value = mock_create

        mock_files = MagicMock()
        mock_get = MagicMock()
        mock_get.execute.return_value = {"webViewLink": "https://..."}
        mock_files.get.return_value = mock_get

        mock_service.permissions.return_value = mock_permissions
        mock_service.files.return_value = mock_files

        create_shareable_link(
            mock_service, "file123",
            role='writer', type='user'
        )

        call_args = mock_permissions.create.call_args
        body = call_args[1]['body']
        assert body['role'] == 'writer'
        assert body['type'] == 'user'

    def test_raises_gdrive_error_on_failure(self):
        """Should raise GDriveError on API failure."""
        from googleapiclient.errors import HttpError

        mock_service = MagicMock()
        mock_permissions = MagicMock()
        mock_response = MagicMock()
        mock_response.status = 403
        mock_permissions.create.side_effect = HttpError(mock_response, b"Forbidden")
        mock_service.permissions.return_value = mock_permissions

        with pytest.raises(GDriveError, match="API error occurred while creating shareable link"):
            create_shareable_link(mock_service, "file123")


# =============================================================================
# create_organized_folder_name Tests
# =============================================================================

class TestCreateOrganizedFolderName:
    """Tests for create_organized_folder_name function."""

    def test_combines_title_and_processo_id(self):
        """Should combine title and processo ID."""
        result = create_organized_folder_name(
            "Test Tender Title",
            "PE-123/2025"
        )

        assert "TEST TENDER TITLE" in result
        assert "PE-123-2025" in result

    def test_replaces_slashes_in_processo_id(self):
        """Should replace slashes with hyphens in processo ID."""
        result = create_organized_folder_name(
            "Title",
            "PE-123/2025"
        )

        assert "/" not in result
        assert "PE-123-2025" in result

    def test_removes_common_prefixes(self):
        """Should remove common prefixes from title."""
        result = create_organized_folder_name(
            "AQUISIÇÃO DE Materiais Diversos",
            "PE-123/2025"
        )

        assert not result.startswith("AQUISIÇÃO DE")

    def test_sanitizes_invalid_characters(self):
        """Should remove invalid GDrive characters."""
        result = create_organized_folder_name(
            'Title with <invalid> "chars"',
            "PE-123/2025"
        )

        assert "<" not in result
        assert ">" not in result
        assert '"' not in result

    def test_limits_length(self):
        """Should limit folder name to 100 characters."""
        long_title = "A" * 200
        result = create_organized_folder_name(long_title, "PE-123/2025")

        assert len(result) <= 100

    def test_ends_with_ellipsis_when_truncated(self):
        """Should end with ... when truncated."""
        long_title = "A" * 200
        result = create_organized_folder_name(long_title, "PE-123/2025")

        assert result.endswith("...")

    def test_normalizes_multiple_spaces(self):
        """Should normalize multiple spaces to single space."""
        result = create_organized_folder_name(
            "Title   with   spaces",
            "PE-123"
        )

        assert "   " not in result
        assert "  " not in result

    def test_handles_backslashes(self):
        """Should replace backslashes in processo ID."""
        result = create_organized_folder_name(
            "Title",
            "PE-123\\2025"
        )

        assert "\\" not in result

    def test_uppercase_title(self):
        """Should convert title to uppercase."""
        result = create_organized_folder_name(
            "lowercase title",
            "PE-123"
        )

        assert "LOWERCASE TITLE" in result


# =============================================================================
# upload_with_organized_structure Tests
# =============================================================================

class TestUploadWithOrganizedStructure:
    """Tests for upload_with_organized_structure function."""

    def test_creates_organized_folder(self, temp_dir):
        """Should create organized subfolder."""
        test_file = temp_dir / "test.zip"
        test_file.write_text("test")

        mock_service = MagicMock()
        mock_files = MagicMock()

        # Mock folder creation - folder doesn't exist
        mock_list = MagicMock()
        mock_list.execute.return_value = {"files": []}
        mock_files.list.return_value = mock_list

        # Mock folder creation
        mock_create = MagicMock()
        mock_create.execute.side_effect = [
            {"id": "organized_folder_id"},  # Folder creation
            {"id": "file_id"}  # File upload
        ]
        mock_files.create.return_value = mock_create

        mock_service.files.return_value = mock_files

        with patch('utils.gdrive_utils.create_folder_in_gdrive') as mock_create_folder:
            mock_create_folder.return_value = "organized_folder_id"
            with patch('utils.gdrive_utils.upload_file_to_gdrive') as mock_upload:
                mock_upload.return_value = "file_id"

                result = upload_with_organized_structure(
                    mock_service,
                    str(test_file),
                    "parent_folder_id",
                    "Test Tender Title",
                    "PE-123/2025"
                )

                mock_create_folder.assert_called_once()
                mock_upload.assert_called_once()

    def test_returns_tuple_of_ids(self, temp_dir):
        """Should return tuple of (file_id, folder_id)."""
        test_file = temp_dir / "test.zip"
        test_file.write_text("test")

        mock_service = MagicMock()

        with patch('utils.gdrive_utils.create_folder_in_gdrive') as mock_create_folder:
            mock_create_folder.return_value = "folder_id_123"
            with patch('utils.gdrive_utils.upload_file_to_gdrive') as mock_upload:
                mock_upload.return_value = "file_id_456"

                file_id, folder_id = upload_with_organized_structure(
                    mock_service,
                    str(test_file),
                    "parent",
                    "Title",
                    "PE-123"
                )

                assert file_id == "file_id_456"
                assert folder_id == "folder_id_123"

    def test_uses_custom_filename(self, temp_dir):
        """Should use custom filename when provided."""
        test_file = temp_dir / "original.zip"
        test_file.write_text("test")

        mock_service = MagicMock()

        with patch('utils.gdrive_utils.create_folder_in_gdrive') as mock_create_folder:
            mock_create_folder.return_value = "folder_id"
            with patch('utils.gdrive_utils.upload_file_to_gdrive') as mock_upload:
                mock_upload.return_value = "file_id"

                upload_with_organized_structure(
                    mock_service,
                    str(test_file),
                    "parent",
                    "Title",
                    "PE-123",
                    file_name="custom_name.zip"
                )

                call_args = mock_upload.call_args
                assert call_args[0][3] == "custom_name.zip"  # Fourth positional arg

    def test_raises_error_when_folder_creation_fails(self, temp_dir):
        """Should raise GDriveError when folder creation fails."""
        test_file = temp_dir / "test.zip"
        test_file.write_text("test")

        mock_service = MagicMock()

        with patch('utils.gdrive_utils.create_folder_in_gdrive') as mock_create_folder:
            mock_create_folder.return_value = None  # Folder creation failed

            with pytest.raises(GDriveError, match="Failed to"):
                upload_with_organized_structure(
                    mock_service,
                    str(test_file),
                    "parent",
                    "Title",
                    "PE-123"
                )
