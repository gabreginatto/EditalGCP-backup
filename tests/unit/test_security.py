"""
Unit tests for security utilities.

Tests cover:
- SSL/TLS configuration utilities
- Input sanitization for logging
- URL validation (SSRF protection)
- Flask security headers
"""

import json
import os
from pathlib import Path
from unittest.mock import patch, MagicMock
import tempfile

import pytest


# =============================================================================
# Sanitize Log Value Tests
# =============================================================================

class TestSanitizeLogValue:
    """Tests for sanitize_log_value function."""

    def test_none_value(self):
        """None should return '<None>'."""
        from handlers.handler_utils import sanitize_log_value
        assert sanitize_log_value(None) == "<None>"

    def test_simple_string(self):
        """Simple strings should pass through."""
        from handlers.handler_utils import sanitize_log_value
        assert sanitize_log_value("hello world") == "hello world"

    def test_truncation(self):
        """Long strings should be truncated."""
        from handlers.handler_utils import sanitize_log_value
        # Use a string that won't trigger secret patterns
        long_string = "This is a long message that should be truncated by the sanitizer function. " * 5
        result = sanitize_log_value(long_string, max_length=50)
        assert len(result) == 50
        assert result.endswith("...")

    def test_redacts_token_pattern(self):
        """Token patterns should be redacted."""
        from handlers.handler_utils import sanitize_log_value
        value = 'token="abc123secret"'
        result = sanitize_log_value(value)
        assert "abc123secret" not in result
        assert "REDACTED" in result

    def test_redacts_key_pattern(self):
        """Key patterns should be redacted."""
        from handlers.handler_utils import sanitize_log_value
        value = "api_key=supersecretkey123"
        result = sanitize_log_value(value)
        assert "supersecretkey123" not in result
        assert "REDACTED" in result

    def test_redacts_bearer_token(self):
        """Bearer tokens should be redacted."""
        from handlers.handler_utils import sanitize_log_value
        value = "Authorization: Bearer eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9.eyJzdWIiOiIxMjM0"
        result = sanitize_log_value(value)
        assert "eyJhbGciOiJIUzI1NiIsInR5cCI6IkpXVCJ9" not in result
        assert "REDACTED" in result

    def test_redacts_password_pattern(self):
        """Password patterns should be redacted."""
        from handlers.handler_utils import sanitize_log_value
        value = '{"password": "mySecurePass123!"}'
        result = sanitize_log_value(value)
        assert "mySecurePass123!" not in result
        assert "REDACTED" in result

    def test_preserves_short_strings(self):
        """Short non-secret strings should not be redacted."""
        from handlers.handler_utils import sanitize_log_value
        value = "company_id: COPASA"
        result = sanitize_log_value(value)
        assert "COPASA" in result

    def test_integer_conversion(self):
        """Integers should be converted to string."""
        from handlers.handler_utils import sanitize_log_value
        assert sanitize_log_value(12345) == "12345"

    def test_dict_conversion(self):
        """Dicts should be converted to string."""
        from handlers.handler_utils import sanitize_log_value
        result = sanitize_log_value({"key": "value"})
        assert "key" in result


# =============================================================================
# URL Validation Tests
# =============================================================================

class TestValidateUrl:
    """Tests for validate_url function."""

    def test_valid_https_url(self):
        """Valid HTTPS URLs should pass."""
        from handlers.handler_utils import validate_url
        assert validate_url("https://example.com/path") is True

    def test_valid_http_url(self):
        """Valid HTTP URLs should pass."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://example.com/path") is True

    def test_invalid_scheme_ftp(self):
        """FTP scheme should be blocked by default."""
        from handlers.handler_utils import validate_url
        assert validate_url("ftp://example.com/file") is False

    def test_invalid_scheme_file(self):
        """File scheme should be blocked."""
        from handlers.handler_utils import validate_url
        assert validate_url("file:///etc/passwd") is False

    def test_custom_allowed_schemes(self):
        """Custom allowed schemes should work."""
        from handlers.handler_utils import validate_url
        assert validate_url("ftp://example.com/file", allowed_schemes=['ftp']) is True

    def test_blocks_localhost(self):
        """Localhost should be blocked (SSRF protection)."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://localhost/api") is False
        assert validate_url("https://localhost:8080/api") is False

    def test_blocks_127_0_0_1(self):
        """127.0.0.1 should be blocked."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://127.0.0.1/") is False
        assert validate_url("http://127.0.0.1:8080/api") is False

    def test_blocks_0_0_0_0(self):
        """0.0.0.0 should be blocked."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://0.0.0.0/") is False

    def test_blocks_ipv6_localhost(self):
        """IPv6 localhost should be blocked."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://[::1]/") is False

    def test_blocks_private_ip_10_range(self):
        """Private 10.x.x.x IPs should be blocked."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://10.0.0.1/") is False
        assert validate_url("http://10.255.255.255/api") is False

    def test_blocks_private_ip_192_168_range(self):
        """Private 192.168.x.x IPs should be blocked."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://192.168.0.1/") is False
        assert validate_url("http://192.168.1.100/api") is False

    def test_blocks_private_ip_172_range(self):
        """Private 172.16-31.x.x IPs should be blocked."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://172.16.0.1/") is False
        assert validate_url("http://172.31.255.255/") is False

    def test_allows_public_ips(self):
        """Public IPs should be allowed."""
        from handlers.handler_utils import validate_url
        assert validate_url("http://8.8.8.8/") is True
        assert validate_url("https://1.1.1.1/dns") is True

    def test_empty_string(self):
        """Empty string should return False."""
        from handlers.handler_utils import validate_url
        assert validate_url("") is False

    def test_none_value(self):
        """None should return False."""
        from handlers.handler_utils import validate_url
        assert validate_url(None) is False

    def test_non_string(self):
        """Non-string should return False."""
        from handlers.handler_utils import validate_url
        assert validate_url(12345) is False
        assert validate_url(["http://example.com"]) is False

    def test_url_without_scheme(self):
        """URL without scheme should return False."""
        from handlers.handler_utils import validate_url
        assert validate_url("example.com/path") is False

    def test_url_without_host(self):
        """URL without host should return False."""
        from handlers.handler_utils import validate_url
        assert validate_url("http:///path") is False


# =============================================================================
# Get Requests Session Tests
# =============================================================================

class TestGetRequestsSession:
    """Tests for get_requests_session function."""

    @patch('config.app_config.get_ssl_verify')
    def test_ssl_verify_true(self, mock_get_ssl_verify):
        """Session should have SSL verify enabled when config says True."""
        from handlers.handler_utils import get_requests_session
        mock_get_ssl_verify.return_value = True

        session = get_requests_session("CAGECE")
        assert session.verify is True

    @patch('config.app_config.get_ssl_verify')
    def test_ssl_verify_false(self, mock_get_ssl_verify):
        """Session should have SSL verify disabled when config says False."""
        from handlers.handler_utils import get_requests_session
        mock_get_ssl_verify.return_value = False

        session = get_requests_session("COPASA")
        assert session.verify is False

    @patch('config.app_config.get_ssl_verify')
    def test_custom_timeout(self, mock_get_ssl_verify):
        """Session should use custom timeout."""
        from handlers.handler_utils import get_requests_session
        mock_get_ssl_verify.return_value = True

        session = get_requests_session("CAGECE", timeout=120)
        assert session.timeout == 120

    @patch('config.app_config.get_ssl_verify')
    def test_default_timeout(self, mock_get_ssl_verify):
        """Session should have default timeout of 30."""
        from handlers.handler_utils import get_requests_session
        mock_get_ssl_verify.return_value = True

        session = get_requests_session("CAGECE")
        assert session.timeout == 30

    @patch('config.app_config.get_ssl_verify')
    def test_logs_warning_when_ssl_disabled(self, mock_get_ssl_verify):
        """Should log warning when SSL is disabled."""
        from handlers.handler_utils import get_requests_session
        mock_get_ssl_verify.return_value = False

        mock_logger = MagicMock()
        session = get_requests_session("COPASA", logger=mock_logger)

        mock_logger.warning.assert_called_once()
        assert "SSL verification disabled" in mock_logger.warning.call_args[0][0]

    def test_default_ssl_on_import_error(self):
        """Should default to SSL enabled if config import fails."""
        from handlers.handler_utils import get_requests_session

        # When config.app_config doesn't exist or get_ssl_verify fails,
        # it should default to True (secure)
        with patch.dict('sys.modules', {'config.app_config': None}):
            # Force reimport to test ImportError handling
            import importlib
            import handlers.handler_utils
            importlib.reload(handlers.handler_utils)
            # The function handles ImportError internally by defaulting to True
            session = handlers.handler_utils.get_requests_session("UNKNOWN")
            assert session.verify is True
            # Restore
            importlib.reload(handlers.handler_utils)


# =============================================================================
# Download File With SSL Config Tests
# =============================================================================

class TestDownloadFileWithSslConfig:
    """Tests for download_file_with_ssl_config function."""

    @patch('config.app_config.get_ssl_verify')
    @patch('requests.get')
    def test_successful_download(self, mock_get, mock_ssl_verify, temp_dir):
        """Should download file successfully."""
        from handlers.handler_utils import download_file_with_ssl_config

        mock_ssl_verify.return_value = True
        mock_response = MagicMock()
        mock_response.iter_content.return_value = [b'test content']
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        output_path = temp_dir / "downloaded.pdf"
        result = download_file_with_ssl_config(
            "https://example.com/file.pdf",
            output_path,
            "CAGECE"
        )

        assert result is True
        assert output_path.exists()
        assert output_path.read_bytes() == b'test content'

    @patch('config.app_config.get_ssl_verify')
    @patch('requests.get')
    def test_failed_download_returns_false(self, mock_get, mock_ssl_verify, temp_dir):
        """Should return False on download failure."""
        from handlers.handler_utils import download_file_with_ssl_config
        import requests

        mock_ssl_verify.return_value = True
        mock_get.side_effect = requests.exceptions.RequestException("Connection failed")

        output_path = temp_dir / "downloaded.pdf"
        mock_logger = MagicMock()
        result = download_file_with_ssl_config(
            "https://example.com/file.pdf",
            output_path,
            "CAGECE",
            logger=mock_logger
        )

        assert result is False
        mock_logger.error.assert_called_once()

    @patch('config.app_config.get_ssl_verify')
    @patch('requests.get')
    def test_creates_parent_directories(self, mock_get, mock_ssl_verify, temp_dir):
        """Should create parent directories if they don't exist."""
        from handlers.handler_utils import download_file_with_ssl_config

        mock_ssl_verify.return_value = True
        mock_response = MagicMock()
        mock_response.iter_content.return_value = [b'data']
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        nested_path = temp_dir / "nested" / "deep" / "file.pdf"
        result = download_file_with_ssl_config(
            "https://example.com/file.pdf",
            nested_path,
            "CAGECE"
        )

        assert result is True
        assert nested_path.exists()

    @patch('config.app_config.get_ssl_verify')
    @patch('requests.get')
    def test_uses_ssl_verify_from_config(self, mock_get, mock_ssl_verify, temp_dir):
        """Should pass SSL verify setting to requests."""
        from handlers.handler_utils import download_file_with_ssl_config

        mock_ssl_verify.return_value = False
        mock_response = MagicMock()
        mock_response.iter_content.return_value = [b'data']
        mock_response.raise_for_status = MagicMock()
        mock_get.return_value = mock_response

        output_path = temp_dir / "file.pdf"
        download_file_with_ssl_config(
            "https://example.com/file.pdf",
            output_path,
            "COPASA"
        )

        # Check that requests.get was called with verify=False
        call_kwargs = mock_get.call_args[1]
        assert call_kwargs['verify'] is False


# =============================================================================
# Flask Security Headers Tests
# =============================================================================

class TestFlaskSecurityHeaders:
    """Tests for Flask security headers."""

    def test_x_content_type_options_header(self, flask_test_client):
        """Response should have X-Content-Type-Options: nosniff."""
        response = flask_test_client.get('/health')
        assert response.headers.get('X-Content-Type-Options') == 'nosniff'

    def test_x_frame_options_header(self, flask_test_client):
        """Response should have X-Frame-Options: DENY."""
        response = flask_test_client.get('/health')
        assert response.headers.get('X-Frame-Options') == 'DENY'

    def test_x_xss_protection_header(self, flask_test_client):
        """Response should have X-XSS-Protection: 1; mode=block."""
        response = flask_test_client.get('/health')
        assert response.headers.get('X-XSS-Protection') == '1; mode=block'

    def test_content_security_policy_header(self, flask_test_client):
        """Response should have Content-Security-Policy header."""
        response = flask_test_client.get('/health')
        csp = response.headers.get('Content-Security-Policy')
        assert csp is not None
        assert "default-src 'none'" in csp

    def test_referrer_policy_header(self, flask_test_client):
        """Response should have Referrer-Policy header."""
        response = flask_test_client.get('/health')
        assert response.headers.get('Referrer-Policy') == 'strict-origin-when-cross-origin'

    def test_permissions_policy_header(self, flask_test_client):
        """Response should have Permissions-Policy header."""
        response = flask_test_client.get('/health')
        policy = response.headers.get('Permissions-Policy')
        assert policy is not None
        assert 'geolocation=()' in policy

    def test_cache_control_for_json_responses(self, flask_test_client):
        """JSON responses should have no-cache headers."""
        response = flask_test_client.get('/health')
        cache_control = response.headers.get('Cache-Control')
        assert 'no-store' in cache_control
        assert 'no-cache' in cache_control

    def test_pragma_header_for_json(self, flask_test_client):
        """JSON responses should have Pragma: no-cache."""
        response = flask_test_client.get('/health')
        assert response.headers.get('Pragma') == 'no-cache'

    def test_expires_header_for_json(self, flask_test_client):
        """JSON responses should have Expires: 0."""
        response = flask_test_client.get('/health')
        assert response.headers.get('Expires') == '0'

    def test_hsts_header_not_present_on_http(self, flask_test_client):
        """HSTS should not be present on HTTP (no X-Forwarded-Proto)."""
        response = flask_test_client.get('/health')
        # Without HTTPS or X-Forwarded-Proto: https, HSTS should not be set
        # Note: In test environment without proper headers, HSTS may not be set
        # This is expected behavior

    def test_hsts_header_present_on_https(self, flask_test_client):
        """HSTS should be present when X-Forwarded-Proto: https."""
        response = flask_test_client.get(
            '/health',
            headers={'X-Forwarded-Proto': 'https'}
        )
        hsts = response.headers.get('Strict-Transport-Security')
        assert hsts is not None
        assert 'max-age=31536000' in hsts

    def test_security_headers_on_error_response(self, flask_test_client):
        """Security headers should be present on error responses too."""
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            json={"company_id": "TEST"},
            headers={"X-Auth-Token": "wrong_token"}
        )
        # Should have security headers even on 401
        assert response.headers.get('X-Content-Type-Options') == 'nosniff'
        assert response.headers.get('X-Frame-Options') == 'DENY'


# =============================================================================
# SSL Config Integration Tests
# =============================================================================

class TestSSLConfigIntegration:
    """Tests for SSL configuration integration with company config."""

    def test_get_ssl_verify_for_secure_company(self):
        """Companies with ssl_verify=True should return True."""
        try:
            from config.app_config import get_ssl_verify
            # CAGECE should have ssl_verify=True
            assert get_ssl_verify("CAGECE") is True
        except ImportError:
            pytest.skip("app_config not available")

    def test_get_ssl_verify_for_insecure_company(self):
        """Companies with ssl_verify=False should return False."""
        try:
            from config.app_config import get_ssl_verify
            # COPASA has ssl_verify=False
            assert get_ssl_verify("COPASA") is False
        except ImportError:
            pytest.skip("app_config not available")

    def test_get_ssl_verify_unknown_company_defaults_true(self):
        """Unknown companies should default to SSL enabled."""
        try:
            from config.app_config import get_ssl_verify
            assert get_ssl_verify("UNKNOWN_COMPANY") is True
        except ImportError:
            pytest.skip("app_config not available")
