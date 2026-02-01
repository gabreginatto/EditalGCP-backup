#!/usr/bin/env python3
"""
Shared utilities for all procurement handlers.

This module extracts common patterns from individual handlers to reduce code
duplication while preserving handler-specific scraping logic. Each handler
maintains its own site-specific navigation, selectors, and download strategies.

Shared functionality includes:
- Logging configuration
- Output directory setup
- State management (processed items tracking)
- Filename sanitization
- ZIP archive creation
- Common constants

Usage:
    from handlers.handler_utils import (
        setup_handler_logging,
        setup_output_directories,
        StateManager,
        clean_filename,
        create_zip_archive,
        ARCHIVE_SUBDIR,
        LOG_SUBDIR,
    )
"""

import json
import logging
import os
import re
import sys
import tempfile
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Optional, Set, Any, Union

# File locking for concurrent access (Unix: fcntl, Windows: msvcrt)
try:
    import fcntl
    HAS_FCNTL = True
except ImportError:
    HAS_FCNTL = False
    try:
        import msvcrt
        HAS_MSVCRT = True
    except ImportError:
        HAS_MSVCRT = False


# =============================================================================
# Directory Structure Constants
# =============================================================================

ARCHIVE_SUBDIR = "archives"
LOG_SUBDIR = "logs"
SCREENSHOTS_SUBDIR = "screenshots"
TEMP_SUBDIR = "temp"
PDF_SUBDIR = "pdfs"
DEBUG_SUBDIR = "debug"
DOWNLOADS_SUBDIR = "downloads"

# State file naming template - use company_id.lower()
STATE_FILE_TEMPLATE = "processed_{company_id}.json"


# =============================================================================
# Logging Configuration
# =============================================================================

def setup_handler_logging(
    output_dir: Union[str, Path],
    handler_name: str,
    company_id: str,
    log_level: int = logging.INFO,
    file_log_level: int = logging.DEBUG,
) -> logging.Logger:
    """
    Standardized logging setup for all procurement handlers.

    Creates both file and console handlers with appropriate formatting.
    File handler captures DEBUG level for troubleshooting, console shows INFO.

    Args:
        output_dir: Base output directory for the handler run
        handler_name: Name of the handler (e.g., "SANEAGO", "COPASA")
        company_id: Company identifier for log file naming
        log_level: Console logging level (default: INFO)
        file_log_level: File logging level (default: DEBUG)

    Returns:
        Configured logger instance

    Example:
        logger = setup_handler_logging("/tmp/output", "SANEAGO", "SANEAGO")
        logger.info("Handler started")
    """
    logger_name = f"{handler_name}Handler_{company_id}"
    logger = logging.getLogger(logger_name)

    # Clear any existing handlers to prevent duplicate logging
    if logger.handlers:
        logger.handlers.clear()
    logger.propagate = False  # Prevent duplicate logs in parent loggers

    # Create log directory
    log_dir = Path(output_dir) / LOG_SUBDIR
    log_dir.mkdir(parents=True, exist_ok=True)

    # Generate timestamped log filename
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_filename = f"dynamic_handler_{handler_name.lower()}_{company_id}_{timestamp}.log"
    log_file_path = log_dir / log_filename

    # File handler with detailed format
    file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
    file_handler.setLevel(file_log_level)
    file_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - [%(name)s:%(lineno)d] - %(message)s'
    )
    file_handler.setFormatter(file_formatter)

    # Console handler with simpler format - use stderr to avoid corrupting JSON output
    console_handler = logging.StreamHandler(sys.stderr)
    console_handler.setLevel(log_level)
    console_formatter = logging.Formatter(
        '%(asctime)s - %(levelname)s - %(message)s'
    )
    console_handler.setFormatter(console_formatter)

    # Add handlers
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    logger.setLevel(min(log_level, file_log_level))

    logger.info(f"Logging initialized for {handler_name} handler (Company: {company_id})")
    logger.debug(f"Log file: {log_file_path}")

    return logger


# =============================================================================
# Output Directory Setup
# =============================================================================

def setup_output_directories(
    base_dir: Union[str, Path],
    logger: Optional[logging.Logger] = None,
    additional_dirs: Optional[List[str]] = None,
) -> Dict[str, Path]:
    """
    Create standardized output directory structure for handler runs.

    Creates a consistent directory layout that all handlers can rely on:
    - archives/: ZIP files of downloaded documents
    - logs/: Handler execution logs
    - screenshots/: Debug screenshots from browser automation
    - temp/: Temporary files during processing
    - pdfs/: Extracted/generated PDF files
    - debug/: Debug artifacts

    Args:
        base_dir: Base output directory path
        logger: Optional logger for status messages
        additional_dirs: Optional list of additional subdirectory names to create

    Returns:
        Dictionary mapping directory names to Path objects

    Example:
        dirs = setup_output_directories("/tmp/handler_output")
        zip_path = dirs['archive'] / "tender_123.zip"
    """
    base_path = Path(base_dir).resolve()

    # Standard directory structure
    output_dirs = {
        'base': base_path,
        'archive': base_path / ARCHIVE_SUBDIR,
        'logs': base_path / LOG_SUBDIR,
        'screenshots': base_path / SCREENSHOTS_SUBDIR,
        'temp': base_path / TEMP_SUBDIR,
        'pdf': base_path / PDF_SUBDIR,
        'debug': base_path / DEBUG_SUBDIR,
        'downloads': base_path / TEMP_SUBDIR / DOWNLOADS_SUBDIR,
        'state': base_path,  # State file goes in base directory
    }

    # Add any additional custom directories
    if additional_dirs:
        for dir_name in additional_dirs:
            output_dirs[dir_name] = base_path / dir_name

    # Create all directories
    for dir_name, dir_path in output_dirs.items():
        if dir_name == 'state':
            continue  # 'state' is just a reference to base, not a separate dir
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
            if logger:
                logger.debug(f"Directory ensured: {dir_path}")
        except OSError as e:
            if logger:
                logger.error(f"Failed to create directory {dir_path}: {e}")
            raise

    if logger:
        logger.info(f"Output directories set up at: {base_path}")

    return output_dirs


# =============================================================================
# State Management
# =============================================================================

class StateManager:
    """
    Manages processed item state for deduplication across handler runs.

    Tracks which tenders/processes have already been processed to avoid
    re-downloading documents. State is persisted to a JSON file.

    Supports both legacy formats (list or dict with custom keys) for
    backwards compatibility with existing state files.

    Attributes:
        state_file: Path to the JSON state file
        state_key: Key used in JSON dict format

    Example:
        state = StateManager(output_dir, "COPASA")

        if not state.is_processed("PE-123/2025"):
            # Process the tender
            state.mark_processed("PE-123/2025")
    """

    def __init__(
        self,
        output_dir: Union[str, Path],
        company_id: str,
        state_key: Optional[str] = None,
        logger: Optional[logging.Logger] = None,
    ):
        """
        Initialize state manager.

        Args:
            output_dir: Directory containing the state file
            company_id: Company identifier for state file naming
            state_key: Custom key for dict format (default: processed_{company}_processos)
            logger: Optional logger for status messages
        """
        self.output_dir = Path(output_dir)
        self.company_id = company_id.lower()
        self.state_file = self.output_dir / f"processed_{self.company_id}.json"
        self.state_key = state_key or f"processed_{self.company_id}_processos"
        self.logger = logger
        self._processed: Set[str] = set()
        self._load()

    def _load(self) -> None:
        """Load processed items from state file."""
        if not self.state_file.exists():
            if self.logger:
                self.logger.info(f"State file not found ({self.state_file}). Starting fresh.")
            return

        try:
            with open(self.state_file, 'r', encoding='utf-8') as f:
                data = json.load(f)

            # Handle multiple formats for backwards compatibility
            if isinstance(data, list):
                # Legacy format: plain list
                self._processed = set(item for item in data if item is not None)
            elif isinstance(data, dict):
                # Dict format with state key
                items = data.get(self.state_key, [])
                self._processed = set(item for item in items if item is not None)
            else:
                self._processed = set()

            if self.logger:
                self.logger.info(f"Loaded {len(self._processed)} processed items from {self.state_file}")

        except json.JSONDecodeError as e:
            if self.logger:
                self.logger.error(f"JSON decode error in {self.state_file}: {e}. Starting fresh.")
            self._processed = set()
        except IOError as e:
            if self.logger:
                self.logger.error(f"IO error loading {self.state_file}: {e}. Starting fresh.")
            self._processed = set()

    def save(self) -> bool:
        """
        Save processed items to state file with atomic write and file locking.

        Uses file locking to prevent race conditions when multiple processes
        are updating the same state file concurrently.

        Returns:
            True if save was successful, False otherwise
        """
        lock_file = None
        lock_path = self.state_file.with_suffix('.lock')

        try:
            self.output_dir.mkdir(parents=True, exist_ok=True)

            # Acquire exclusive lock
            lock_file = open(lock_path, 'w')
            if HAS_FCNTL:
                fcntl.flock(lock_file.fileno(), fcntl.LOCK_EX)
            elif HAS_MSVCRT:
                msvcrt.locking(lock_file.fileno(), msvcrt.LK_LOCK, 1)

            # Re-read state file to merge any changes made by other processes
            if self.state_file.exists():
                try:
                    with open(self.state_file, 'r', encoding='utf-8') as f:
                        existing_data = json.load(f)
                    if isinstance(existing_data, dict):
                        existing_items = set(existing_data.get(self.state_key, []))
                        self._processed.update(existing_items)
                except (json.JSONDecodeError, IOError):
                    pass  # Proceed with current state if merge fails

            # Filter out None values and sort for consistent output
            valid_items = sorted([item for item in self._processed if item is not None])
            data = {self.state_key: valid_items}

            # Write to temp file first, then atomically rename
            temp_fd, temp_path = tempfile.mkstemp(
                dir=self.output_dir,
                prefix=f'.{self.state_file.stem}_',
                suffix='.tmp'
            )
            try:
                with os.fdopen(temp_fd, 'w', encoding='utf-8') as f:
                    json.dump(data, f, indent=2, ensure_ascii=False)
                # Atomic rename (on same filesystem)
                os.replace(temp_path, self.state_file)
            except Exception:
                # Clean up temp file on failure
                try:
                    os.unlink(temp_path)
                except OSError:
                    pass
                raise

            if self.logger:
                self.logger.debug(f"Saved {len(valid_items)} processed items to {self.state_file}")
            return True

        except (IOError, TypeError, OSError) as e:
            if self.logger:
                self.logger.error(f"Error saving state file {self.state_file}: {e}")
            return False
        finally:
            # Release lock and close lock file
            if lock_file:
                try:
                    if HAS_FCNTL:
                        fcntl.flock(lock_file.fileno(), fcntl.LOCK_UN)
                    elif HAS_MSVCRT:
                        msvcrt.locking(lock_file.fileno(), msvcrt.LK_UNLCK, 1)
                    lock_file.close()
                except Exception:
                    pass

    def is_processed(self, item_id: str) -> bool:
        """Check if an item has been processed."""
        return item_id in self._processed

    def mark_processed(self, item_id: str, auto_save: bool = True) -> None:
        """
        Mark an item as processed.

        Args:
            item_id: The identifier to mark as processed
            auto_save: Whether to immediately save to disk (default: True)
        """
        if item_id and item_id not in self._processed:
            self._processed.add(item_id)
            if auto_save:
                self.save()

    def add_batch(self, item_ids: List[str], auto_save: bool = True) -> None:
        """
        Add multiple items as processed.

        Args:
            item_ids: List of identifiers to mark as processed
            auto_save: Whether to save after adding all items
        """
        for item_id in item_ids:
            if item_id:
                self._processed.add(item_id)
        if auto_save:
            self.save()

    @property
    def processed_set(self) -> Set[str]:
        """Get a copy of the processed items set."""
        return self._processed.copy()

    @property
    def count(self) -> int:
        """Get the number of processed items."""
        return len(self._processed)


# =============================================================================
# Filename Utilities
# =============================================================================

def clean_filename(
    filename: Optional[str],
    max_length: int = 100,
    replacement: str = '_',
) -> str:
    """
    Sanitize a filename for filesystem safety.

    Removes or replaces characters that are problematic on various filesystems
    (Windows, Linux, macOS). Also handles overly long filenames.

    Args:
        filename: Original filename (may include path components)
        max_length: Maximum allowed filename length (default: 100)
        replacement: Character to replace invalid chars with (default: '_')

    Returns:
        Sanitized filename safe for filesystem use

    Example:
        clean_filename('Test: File <name>.pdf')  # Returns 'Test_File_name_.pdf'
        clean_filename(None)  # Returns 'unknown_file_1234567890'
    """
    if not filename:
        return f"unknown_file_{int(datetime.now().timestamp())}"

    # Extract just the filename if a path was provided
    filename = Path(filename).name

    # Replace problematic characters
    # These are invalid on Windows: \ / * ? : " < > |
    # Also replace newlines and other control characters
    filename = re.sub(r'[\\/*?:"<>|\n\r\t]', replacement, filename)

    # Replace multiple spaces/underscores with single underscore
    filename = re.sub(r'[\s_]+', '_', filename)

    # Remove leading/trailing underscores and spaces
    filename = filename.strip('_ ')

    # Handle length limit while preserving extension
    if len(filename) > max_length:
        name, ext = Path(filename).stem, Path(filename).suffix
        # Ensure extension fits within max_length
        ext = ext[:max_length] if len(ext) > max_length else ext
        # Truncate name to fit
        name = name[:max_length - len(ext)]
        filename = name + ext

    # Final fallback if filename is empty after cleaning
    if not filename:
        return f"cleaned_empty_{int(datetime.now().timestamp())}"

    return filename


def sanitize_processo_id(processo_id: str) -> str:
    """
    Clean a processo/tender ID for use in filenames.

    Specifically handles the slash characters common in Brazilian
    tender IDs (e.g., "PE-123/2025" -> "PE-123-2025").

    Args:
        processo_id: Original processo identifier

    Returns:
        Sanitized string safe for filenames
    """
    if not processo_id:
        return 'UNKNOWN_PROCESSO'

    # Replace slashes and other problematic chars with hyphens
    sanitized = re.sub(r'[\\/*?:"<>|\n\r]', '-', processo_id)
    sanitized = sanitized.strip('- ')

    return sanitized or 'UNKNOWN_PROCESSO'


# =============================================================================
# Archive Creation
# =============================================================================

def create_zip_archive(
    file_paths: List[Union[str, Path]],
    output_path: Union[str, Path],
    logger: Optional[logging.Logger] = None,
    compression: int = zipfile.ZIP_DEFLATED,
) -> bool:
    """
    Create a ZIP archive containing multiple files.

    Files are stored in the archive using just their filename (no path).
    Empty file lists or missing files are handled gracefully.

    Args:
        file_paths: List of file paths to include in the archive
        output_path: Path for the output ZIP file
        logger: Optional logger for status messages
        compression: ZIP compression method (default: ZIP_DEFLATED)

    Returns:
        True if archive was created successfully, False otherwise

    Example:
        success = create_zip_archive(
            ["/tmp/doc1.pdf", "/tmp/doc2.pdf"],
            "/output/tender_123.zip",
            logger=logger
        )
    """
    if not file_paths:
        if logger:
            logger.warning(f"No files provided to create zip: {output_path}")
        return False

    output_path = Path(output_path)

    try:
        # Ensure output directory exists
        output_path.parent.mkdir(parents=True, exist_ok=True)

        files_added = 0
        with zipfile.ZipFile(output_path, 'w', compression) as zipf:
            for file_path in file_paths:
                fp = Path(file_path)
                if fp.exists():
                    # Store using just the filename, not full path
                    zipf.write(fp, fp.name)
                    files_added += 1
                    if logger:
                        logger.debug(f"Added {fp.name} to {output_path.name}")
                else:
                    if logger:
                        logger.warning(f"File not found, cannot add to zip: {file_path}")

        if files_added > 0:
            if logger:
                logger.info(f"Created ZIP archive: {output_path} ({files_added} files)")
            return True
        else:
            # No files were added, remove empty zip
            if output_path.exists():
                output_path.unlink()
            if logger:
                logger.warning(f"No valid files found for ZIP: {output_path}")
            return False

    except Exception as e:
        if logger:
            logger.error(f"Error creating ZIP archive {output_path}: {e}", exc_info=True)
        # Clean up partial ZIP file
        if output_path.exists():
            try:
                output_path.unlink()
            except Exception as rm_err:
                if logger:
                    logger.error(f"Failed to remove partial zip {output_path}: {rm_err}")
        return False


# =============================================================================
# Handler Result Types
# =============================================================================

class TenderResult:
    """
    Standardized result for a processed tender.

    Provides a consistent structure for handler output that matches
    the expected format in handlers/__main__.py and app/main.py.
    """

    def __init__(
        self,
        tender_id: str,
        title: str,
        source_url: str,
        downloaded_zip_path: Optional[str] = None,
        **extra_fields: Any,
    ):
        self.tender_id = tender_id
        self.title = title
        self.source_url = source_url
        self.downloaded_zip_path = downloaded_zip_path
        self.extra = extra_fields

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary format expected by the framework."""
        result = {
            'tender_id': self.tender_id,
            'title': self.title,
            'source_url': self.source_url,
            'downloaded_zip_path': self.downloaded_zip_path,
        }
        result.update(self.extra)
        return result

    def is_valid(self) -> bool:
        """Check if result has all required fields."""
        return all([
            self.tender_id,
            self.title,
            self.source_url,
            self.downloaded_zip_path,
        ])


def build_handler_response(
    success: bool,
    company_id: str,
    processed_tenders: List[Union[Dict, TenderResult]],
    error_message: Optional[str] = None,
) -> Dict[str, Any]:
    """
    Build standardized handler response for JSON output.

    Args:
        success: Whether the handler completed successfully
        company_id: Company identifier
        processed_tenders: List of processed tender results
        error_message: Optional error message if success is False

    Returns:
        Dictionary in the format expected by handlers/__main__.py
    """
    # Convert TenderResult objects to dicts
    tender_dicts = []
    for tender in processed_tenders:
        if isinstance(tender, TenderResult):
            tender_dicts.append(tender.to_dict())
        elif isinstance(tender, dict):
            tender_dicts.append(tender)

    return {
        'success': success,
        'company_id': company_id,
        'new_tenders_processed': tender_dicts,
        'error_message': error_message,
    }


# =============================================================================
# Screenshot Utilities
# =============================================================================

async def safe_screenshot(
    page,  # playwright Page object
    filename_prefix: str,
    screenshots_dir: Union[str, Path],
    logger: Optional[logging.Logger] = None,
    full_page: bool = False,
) -> Optional[Path]:
    """
    Take a screenshot safely, handling errors gracefully.

    Args:
        page: Playwright Page object
        filename_prefix: Prefix for the screenshot filename
        screenshots_dir: Directory to save screenshots
        logger: Optional logger for status messages
        full_page: Whether to capture full page (default: False)

    Returns:
        Path to saved screenshot, or None if failed
    """
    try:
        screenshots_path = Path(screenshots_dir)
        screenshots_path.mkdir(parents=True, exist_ok=True)

        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        filename = f"{filename_prefix}_{timestamp}.png"
        filepath = screenshots_path / filename

        await page.screenshot(path=str(filepath), full_page=full_page)

        if logger:
            logger.debug(f"Screenshot saved: {filepath}")
        return filepath

    except Exception as e:
        if logger:
            logger.warning(f"Could not take screenshot '{filename_prefix}': {e}")
        return None


# =============================================================================
# HTTP/SSL Utilities
# =============================================================================

def get_requests_session(
    company_id: str,
    logger: Optional[logging.Logger] = None,
    timeout: int = 30,
) -> 'requests.Session':
    """
    Create a requests session with appropriate SSL settings for a company.

    Uses the company's ssl_verify setting from config to determine whether
    SSL certificate verification should be enabled.

    Args:
        company_id: Company identifier to look up SSL settings
        logger: Optional logger for status messages
        timeout: Default timeout for requests (seconds)

    Returns:
        Configured requests.Session object

    Example:
        session = get_requests_session("COPASA", logger=logger)
        response = session.get("https://example.com/file.pdf")
    """
    import requests
    import urllib3

    # Import config here to avoid circular imports
    try:
        from config.app_config import get_ssl_verify
        ssl_verify = get_ssl_verify(company_id)
    except ImportError:
        ssl_verify = True  # Default to secure

    session = requests.Session()

    if not ssl_verify:
        # Disable SSL verification warnings for this session
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)
        session.verify = False
        if logger:
            logger.warning(f"SSL verification disabled for {company_id} (configured in app_config)")
    else:
        session.verify = True

    # Set reasonable defaults
    session.timeout = timeout

    return session


def download_file_with_ssl_config(
    url: str,
    output_path: Union[str, Path],
    company_id: str,
    logger: Optional[logging.Logger] = None,
    timeout: int = 60,
    chunk_size: int = 8192,
) -> bool:
    """
    Download a file with company-appropriate SSL settings.

    Args:
        url: URL to download from
        output_path: Path to save the downloaded file
        company_id: Company identifier for SSL settings
        logger: Optional logger for status messages
        timeout: Request timeout in seconds
        chunk_size: Size of chunks for streaming download

    Returns:
        True if download was successful, False otherwise

    Raises:
        ValueError: If URL is invalid or unsafe (SSRF protection)
    """
    import requests
    import urllib3

    # Validate URL for security (SSRF protection)
    if not validate_url(url):
        error_msg = f"Invalid or unsafe URL rejected: {sanitize_log_value(url)}"
        if logger:
            logger.error(error_msg)
        raise ValueError(error_msg)

    try:
        from config.app_config import get_ssl_verify
        ssl_verify = get_ssl_verify(company_id)
    except ImportError:
        ssl_verify = True

    if not ssl_verify:
        urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

    output_path = Path(output_path)
    output_path.parent.mkdir(parents=True, exist_ok=True)

    try:
        response = requests.get(
            url,
            stream=True,
            timeout=timeout,
            verify=ssl_verify,
        )
        response.raise_for_status()

        with open(output_path, 'wb') as f:
            for chunk in response.iter_content(chunk_size=chunk_size):
                if chunk:
                    f.write(chunk)

        if logger:
            logger.info(f"Downloaded: {url} -> {output_path.name}")
        return True

    except Exception as e:
        if logger:
            logger.error(f"Failed to download {url}: {e}")
        # Clean up partial file
        if output_path.exists():
            try:
                output_path.unlink()
            except Exception:
                pass
        return False


# =============================================================================
# Input Sanitization
# =============================================================================

def sanitize_log_value(value: Any, max_length: int = 100) -> str:
    """
    Sanitize a value for safe logging (no secrets, truncated if needed).

    Args:
        value: Value to sanitize
        max_length: Maximum length before truncation

    Returns:
        Safe string representation for logging
    """
    if value is None:
        return "<None>"

    str_value = str(value)

    # Mask potential secrets
    secret_patterns = [
        (r'(token|key|secret|password|auth)["\']?\s*[:=]\s*["\']?([^"\'\s,}]+)', r'\1=***REDACTED***'),
        (r'(Bearer\s+)[A-Za-z0-9\-_.]+', r'\1***REDACTED***'),
        (r'([A-Za-z0-9\-_]{20,})', lambda m: m.group(0)[:4] + '***' + m.group(0)[-4:] if len(m.group(0)) > 30 else m.group(0)),
    ]

    for pattern, replacement in secret_patterns:
        if callable(replacement):
            str_value = re.sub(pattern, replacement, str_value)
        else:
            str_value = re.sub(pattern, replacement, str_value, flags=re.IGNORECASE)

    # Truncate if too long
    if len(str_value) > max_length:
        str_value = str_value[:max_length - 3] + "..."

    return str_value


def validate_url(url: str, allowed_schemes: Optional[List[str]] = None) -> bool:
    """
    Validate a URL for security (prevent SSRF attacks).

    Args:
        url: URL to validate
        allowed_schemes: List of allowed URL schemes (default: ['http', 'https'])

    Returns:
        True if URL is valid and safe, False otherwise
    """
    from urllib.parse import urlparse

    if not url or not isinstance(url, str):
        return False

    allowed_schemes = allowed_schemes or ['http', 'https']

    try:
        parsed = urlparse(url)

        # Check scheme
        if parsed.scheme.lower() not in allowed_schemes:
            return False

        # Must have a host
        if not parsed.netloc:
            return False

        # Block localhost and private IPs (basic SSRF protection)
        hostname = parsed.hostname or ''
        blocked_hosts = ['localhost', '127.0.0.1', '0.0.0.0', '::1']
        if hostname.lower() in blocked_hosts:
            return False

        # Block private IP ranges (basic check)
        if hostname.startswith(('10.', '192.168.', '172.16.', '172.17.',
                                '172.18.', '172.19.', '172.20.', '172.21.',
                                '172.22.', '172.23.', '172.24.', '172.25.',
                                '172.26.', '172.27.', '172.28.', '172.29.',
                                '172.30.', '172.31.')):
            return False

        return True

    except Exception:
        return False


# =============================================================================
# Module Exports
# =============================================================================

__all__ = [
    # Constants
    'ARCHIVE_SUBDIR',
    'LOG_SUBDIR',
    'SCREENSHOTS_SUBDIR',
    'TEMP_SUBDIR',
    'PDF_SUBDIR',
    'DEBUG_SUBDIR',
    'DOWNLOADS_SUBDIR',
    'STATE_FILE_TEMPLATE',
    # Functions
    'setup_handler_logging',
    'setup_output_directories',
    'clean_filename',
    'sanitize_processo_id',
    'create_zip_archive',
    'safe_screenshot',
    'build_handler_response',
    'get_requests_session',
    'download_file_with_ssl_config',
    'sanitize_log_value',
    'validate_url',
    # Classes
    'StateManager',
    'TenderResult',
]
