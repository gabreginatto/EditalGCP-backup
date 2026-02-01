"""
Unit tests for app/main.py

Tests cover:
- Response helper functions (make_error_response, make_success_response)
- Decorators (require_auth, require_json)
- Request validation (validate_company_request)
- Health check endpoints
- Security headers
- Graceful shutdown handling
"""

import json
import os
from datetime import datetime
from unittest.mock import patch, MagicMock, ANY

import pytest

# Import app components
try:
    from app.main import (
        app,
        make_error_response,
        make_success_response,
        validate_company_request,
        APP_VERSION,
    )
    APP_AVAILABLE = True
except ImportError:
    APP_AVAILABLE = False


pytestmark = pytest.mark.skipif(not APP_AVAILABLE, reason="Flask app not available")


# =============================================================================
# Response Helper Tests
# =============================================================================

class TestMakeErrorResponse:
    """Tests for make_error_response function."""

    def test_basic_error_response(self):
        """Should return error response with correct structure."""
        with app.app_context():
            response, status_code = make_error_response("Test error", 400)
            data = json.loads(response.get_data(as_text=True))

        assert status_code == 400
        assert data["success"] is False
        assert data["error"] == "Test error"
        assert "timestamp" in data

    def test_error_response_default_status_code(self):
        """Should default to status code 400."""
        with app.app_context():
            response, status_code = make_error_response("Default error")

        assert status_code == 400

    def test_error_response_custom_error_code(self):
        """Should include custom error code when provided."""
        with app.app_context():
            response, status_code = make_error_response(
                "Auth failed",
                status_code=401,
                error_code="AUTH_FAILED"
            )
            data = json.loads(response.get_data(as_text=True))

        assert data["error_code"] == "AUTH_FAILED"

    def test_error_response_auto_error_code(self):
        """Should auto-generate error code from status when not provided."""
        with app.app_context():
            response, status_code = make_error_response("Not found", 404)
            data = json.loads(response.get_data(as_text=True))

        assert data["error_code"] == "ERR_404"

    def test_error_response_with_details(self):
        """Should include details when provided."""
        with app.app_context():
            response, status_code = make_error_response(
                "Validation error",
                details={"field": "company_id", "reason": "required"}
            )
            data = json.loads(response.get_data(as_text=True))

        assert "details" in data
        assert data["details"]["field"] == "company_id"

    def test_error_response_timestamp_format(self):
        """Timestamp should be in ISO format with Z suffix."""
        with app.app_context():
            response, _ = make_error_response("Test error")
            data = json.loads(response.get_data(as_text=True))

        assert data["timestamp"].endswith("Z")
        # Should be parseable as ISO format
        timestamp = data["timestamp"].rstrip("Z")
        datetime.fromisoformat(timestamp)  # Will raise if invalid


class TestMakeSuccessResponse:
    """Tests for make_success_response function."""

    def test_basic_success_response(self):
        """Should return success response with correct structure."""
        with app.app_context():
            response, status_code = make_success_response({"result": "ok"})
            data = json.loads(response.get_data(as_text=True))

        assert status_code == 200
        assert data["success"] is True
        assert data["result"] == "ok"
        assert "timestamp" in data

    def test_success_response_custom_status_code(self):
        """Should support custom status codes."""
        with app.app_context():
            response, status_code = make_success_response(
                {"created": True},
                status_code=201
            )

        assert status_code == 201

    def test_success_response_with_message(self):
        """Should include message when provided."""
        with app.app_context():
            response, status_code = make_success_response(
                {"count": 5},
                message="Successfully processed 5 items"
            )
            data = json.loads(response.get_data(as_text=True))

        assert data["message"] == "Successfully processed 5 items"

    def test_success_response_without_message(self):
        """Should not include message key when not provided."""
        with app.app_context():
            response, status_code = make_success_response({"data": "value"})
            data = json.loads(response.get_data(as_text=True))

        assert "message" not in data

    def test_success_response_preserves_data_keys(self):
        """Should preserve all data keys in response."""
        with app.app_context():
            response, status_code = make_success_response({
                "tenders": [1, 2, 3],
                "count": 3,
                "has_more": False
            })
            data = json.loads(response.get_data(as_text=True))

        assert data["tenders"] == [1, 2, 3]
        assert data["count"] == 3
        assert data["has_more"] is False


# =============================================================================
# Request Validation Tests
# =============================================================================

class TestValidateCompanyRequest:
    """Tests for validate_company_request function."""

    @patch('app.main.get_company_config')
    def test_missing_company_id(self, mock_get_config):
        """Should return error for missing company_id."""
        error, result = validate_company_request({})

        assert error == "Missing required parameter: company_id"
        assert result is None

    @patch('app.main.get_company_config')
    def test_non_string_company_id(self, mock_get_config):
        """Should return error for non-string company_id."""
        error, result = validate_company_request({"company_id": 123})

        assert "company_id must be a string" in error
        assert result is None

    @patch('app.main.get_company_config')
    def test_unknown_company_id(self, mock_get_config):
        """Should return error for unknown company_id."""
        mock_get_config.return_value = None

        error, result = validate_company_request({"company_id": "UNKNOWN"})

        assert "Configuration not found for company_id" in error
        assert result is None

    @patch('app.main.get_company_config')
    def test_missing_notion_database_id(self, mock_get_config):
        """Should return error when notion_database_id missing from both request and config."""
        mock_get_config.return_value = {
            "gdrive_folder_id": "folder123",
            "handler_keywords": ["test"]
        }

        error, result = validate_company_request({"company_id": "COPASA"})

        assert "Missing notion_database_id" in error
        assert result is None

    @patch('app.main.get_company_config')
    def test_keywords_not_list(self, mock_get_config):
        """Should return error when keywords is not a list."""
        mock_get_config.return_value = {
            "notion_database_id": "db123",
            "gdrive_folder_id": "folder123"
        }

        error, result = validate_company_request({
            "company_id": "COPASA",
            "keywords": "not_a_list"
        })

        assert "keywords must be a list" in error
        assert result is None

    @patch('app.main.get_company_config')
    def test_valid_request_with_notion_from_config(self, mock_get_config):
        """Should succeed with notion_database_id from config."""
        mock_get_config.return_value = {
            "notion_database_id": "config_db123",
            "gdrive_folder_id": "folder123",
            "handler_keywords": ["default_kw"]
        }

        error, result = validate_company_request({"company_id": "COPASA"})

        assert error is None
        assert result is not None
        assert result["company_id"] == "COPASA"
        assert result["notion_database_id"] == "config_db123"
        assert result["keywords"] == ["default_kw"]

    @patch('app.main.get_company_config')
    def test_request_overrides_config(self, mock_get_config):
        """Request values should override config values."""
        mock_get_config.return_value = {
            "notion_database_id": "config_db",
            "gdrive_folder_id": "folder123",
            "handler_keywords": ["config_kw"]
        }

        error, result = validate_company_request({
            "company_id": "COPASA",
            "notion_database_id": "request_db",
            "keywords": ["request_kw"]
        })

        assert error is None
        assert result["notion_database_id"] == "request_db"
        assert result["keywords"] == ["request_kw"]

    @patch('app.main.get_company_config')
    def test_returns_company_config(self, mock_get_config):
        """Should include full company_config in result."""
        mock_config = {
            "notion_database_id": "db123",
            "gdrive_folder_id": "folder123",
            "handler_timeout": 600
        }
        mock_get_config.return_value = mock_config

        error, result = validate_company_request({"company_id": "COPASA"})

        assert result["company_config"] == mock_config
        assert result["gdrive_folder_id"] == "folder123"


# =============================================================================
# Health Check Endpoint Tests
# =============================================================================

class TestHealthCheckEndpoints:
    """Tests for health check endpoints."""

    @pytest.fixture
    def client(self, mock_env_vars):
        """Create Flask test client with module-level token patched."""
        import app.main as app_module
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app.config['TESTING'] = True
        try:
            with app.test_client() as client:
                yield client
        finally:
            app_module.FLASK_APP_SECURITY_TOKEN = original_token

    def test_health_returns_200(self, client):
        """Health endpoint should return 200."""
        response = client.get('/health')

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["status"] == "healthy"

    def test_health_includes_version(self, client):
        """Health response should include version."""
        response = client.get('/health')
        data = json.loads(response.data)

        assert "version" in data

    def test_health_includes_timestamp(self, client):
        """Health response should include timestamp."""
        response = client.get('/health')
        data = json.loads(response.data)

        assert "timestamp" in data
        assert data["timestamp"].endswith("Z")

    def test_info_returns_app_details(self, client):
        """Info endpoint should return app details."""
        response = client.get('/info')

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["app_name"] == "EditalGCP"
        assert "version" in data
        assert "uptime_seconds" in data
        assert "config_status" in data

    def test_info_config_status_structure(self, client):
        """Config status should have expected fields."""
        response = client.get('/info')
        data = json.loads(response.data)

        config_status = data["config_status"]
        assert "security_token_configured" in config_status
        assert "notion_token_configured" in config_status
        assert "gdrive_configured" in config_status


class TestReadinessEndpoint:
    """Tests for readiness check endpoint."""

    @pytest.fixture
    def client(self, mock_env_vars):
        """Create Flask test client with module-level token patched."""
        import app.main as app_module
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app.config['TESTING'] = True
        try:
            with app.test_client() as client:
                yield client
        finally:
            app_module.FLASK_APP_SECURITY_TOKEN = original_token

    def test_ready_endpoint_exists(self, client):
        """Ready endpoint should exist."""
        response = client.get('/ready')

        # May return 200 or 503 depending on config
        assert response.status_code in [200, 503]

    def test_ready_response_structure(self, client):
        """Ready response should have expected structure."""
        response = client.get('/ready')
        data = json.loads(response.data)

        assert "status" in data
        assert data["status"] in ["ready", "not_ready"]
        assert "timestamp" in data
        assert "version" in data

    def test_ready_includes_uptime(self, client):
        """Ready response should include uptime."""
        response = client.get('/ready')
        data = json.loads(response.data)

        assert "uptime_seconds" in data
        assert isinstance(data["uptime_seconds"], (int, float))

    @patch.dict(os.environ, {
        "FLASK_APP_SECURITY_TOKEN": "test",
        "NOTION_TOKEN": "test",
        "GDRIVE_SA_KEY_PATH": "/tmp/fake_key.json"
    })
    def test_ready_shows_issues_when_not_ready(self, client, monkeypatch):
        """Should show issues when not ready."""
        # File doesn't exist, so should report issue
        response = client.get('/ready')
        data = json.loads(response.data)

        if data["status"] == "not_ready":
            assert "issues" in data
            assert isinstance(data["issues"], list)


# =============================================================================
# Decorator Tests
# =============================================================================

class TestRequireAuthDecorator:
    """Tests for require_auth decorator."""

    @pytest.fixture
    def client(self, mock_env_vars):
        """Create Flask test client with module-level token patched."""
        import app.main as app_module
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app.config['TESTING'] = True
        try:
            with app.test_client() as client:
                yield client
        finally:
            app_module.FLASK_APP_SECURITY_TOKEN = original_token

    def test_missing_auth_token_returns_401(self, client):
        """Should return 401 for missing auth token."""
        response = client.post(
            '/webhook/trigger-handler',
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 401
        data = json.loads(response.data)
        assert data["success"] is False
        assert data["error_code"] == "UNAUTHORIZED"

    def test_invalid_auth_token_returns_401(self, client):
        """Should return 401 for invalid auth token."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "wrong_token"},
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 401

    def test_valid_auth_token_passes(self, client):
        """Should not return 401 for valid auth token."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        # May fail for other reasons but not auth
        assert response.status_code != 401


class TestRequireJsonDecorator:
    """Tests for require_json decorator."""

    @pytest.fixture
    def client(self, mock_env_vars):
        """Create Flask test client with module-level token patched."""
        import app.main as app_module
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app.config['TESTING'] = True
        try:
            with app.test_client() as client:
                yield client
        finally:
            app_module.FLASK_APP_SECURITY_TOKEN = original_token

    def test_non_json_content_type_returns_400(self, client):
        """Should return 400 for non-JSON content type."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            data="not json",
            content_type="text/plain"
        )

        assert response.status_code == 400
        data = json.loads(response.data)
        assert data["error_code"] == "INVALID_CONTENT_TYPE"

    def test_invalid_json_returns_400(self, client):
        """Should return 400 for invalid JSON."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            data="{invalid json",
            content_type="application/json"
        )

        assert response.status_code == 400
        data = json.loads(response.data)
        assert data["error_code"] == "INVALID_JSON"

    def test_valid_json_passes(self, client):
        """Should pass validation for valid JSON."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "TEST"}
        )

        # Should not be 400 with INVALID_JSON error
        if response.status_code == 400:
            data = json.loads(response.data)
            assert data["error_code"] != "INVALID_JSON"
            assert data["error_code"] != "INVALID_CONTENT_TYPE"


# =============================================================================
# Security Headers Tests
# =============================================================================

class TestSecurityHeaders:
    """Tests for security headers applied to responses."""

    @pytest.fixture
    def client(self, mock_env_vars):
        """Create Flask test client with module-level token patched."""
        import app.main as app_module
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app.config['TESTING'] = True
        try:
            with app.test_client() as client:
                yield client
        finally:
            app_module.FLASK_APP_SECURITY_TOKEN = original_token

    def test_x_content_type_options(self, client):
        """Should have X-Content-Type-Options: nosniff."""
        response = client.get('/health')

        assert response.headers.get('X-Content-Type-Options') == 'nosniff'

    def test_x_frame_options(self, client):
        """Should have X-Frame-Options: DENY."""
        response = client.get('/health')

        assert response.headers.get('X-Frame-Options') == 'DENY'

    def test_x_xss_protection(self, client):
        """Should have X-XSS-Protection."""
        response = client.get('/health')

        assert response.headers.get('X-XSS-Protection') == '1; mode=block'

    def test_content_security_policy(self, client):
        """Should have Content-Security-Policy."""
        response = client.get('/health')

        csp = response.headers.get('Content-Security-Policy')
        assert csp is not None
        assert "default-src 'none'" in csp

    def test_referrer_policy(self, client):
        """Should have Referrer-Policy."""
        response = client.get('/health')

        assert response.headers.get('Referrer-Policy') == 'strict-origin-when-cross-origin'

    def test_permissions_policy(self, client):
        """Should have Permissions-Policy."""
        response = client.get('/health')

        policy = response.headers.get('Permissions-Policy')
        assert policy is not None

    def test_cache_control_for_json(self, client):
        """JSON responses should have no-cache headers."""
        response = client.get('/health')

        cache_control = response.headers.get('Cache-Control')
        assert 'no-store' in cache_control
        assert 'no-cache' in cache_control

    def test_hsts_with_https_header(self, client):
        """Should have HSTS when X-Forwarded-Proto: https."""
        response = client.get(
            '/health',
            headers={'X-Forwarded-Proto': 'https'}
        )

        hsts = response.headers.get('Strict-Transport-Security')
        assert hsts is not None
        assert 'max-age=31536000' in hsts


# =============================================================================
# Webhook Endpoint Tests
# =============================================================================

class TestWebhookEndpoint:
    """Tests for the main webhook endpoint."""

    @pytest.fixture
    def client(self, mock_env_vars):
        """Create Flask test client with module-level token patched."""
        import app.main as app_module
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app.config['TESTING'] = True
        try:
            with app.test_client() as client:
                yield client
        finally:
            app_module.FLASK_APP_SECURITY_TOKEN = original_token

    def test_missing_company_id_returns_400(self, client):
        """Should return 400 when company_id is missing."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"other_field": "value"}
        )

        assert response.status_code == 400
        data = json.loads(response.data)
        assert "company_id" in data["error"].lower()

    def test_unknown_company_returns_400(self, client):
        """Should return 400 for unknown company_id."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "NONEXISTENT_XYZ"}
        )

        assert response.status_code == 400
        data = json.loads(response.data)
        assert "Configuration not found" in data["error"] or "not found" in data["error"].lower()

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_successful_empty_handler_response(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        client
    ):
        """Should handle empty handler response successfully."""
        mock_get_config.return_value = {
            "notion_database_id": "test-db",
            "gdrive_folder_id": "test-folder",
            "handler_keywords": ["test"]
        }
        mock_temp_dir.return_value = "/tmp/test"
        mock_gdrive_init.return_value = MagicMock()

        mock_process = MagicMock()
        mock_process.returncode = 0
        mock_process.stdout = json.dumps({
            "success": True,
            "company_id": "COPASA",
            "new_tenders_processed": [],
            "error_message": None
        })
        mock_process.stderr = ""
        mock_subprocess.return_value = mock_process

        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_handler_timeout_returns_504(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        client
    ):
        """Should return 504 on handler timeout."""
        import subprocess

        mock_get_config.return_value = {
            "notion_database_id": "test-db",
            "gdrive_folder_id": "test-folder",
            "handler_timeout": 1
        }
        mock_temp_dir.return_value = "/tmp/test"
        mock_gdrive_init.return_value = MagicMock()
        mock_subprocess.side_effect = subprocess.TimeoutExpired(cmd="test", timeout=1)

        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 504

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_invalid_json_from_handler_returns_500(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        client
    ):
        """Should return 500 when handler outputs invalid JSON."""
        mock_get_config.return_value = {
            "notion_database_id": "test-db",
            "gdrive_folder_id": "test-folder"
        }
        mock_temp_dir.return_value = "/tmp/test"
        mock_gdrive_init.return_value = MagicMock()

        mock_process = MagicMock()
        mock_process.returncode = 0
        mock_process.stdout = "not valid json {{"
        mock_process.stderr = ""
        mock_subprocess.return_value = mock_process

        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 500

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_cleanup_called_on_success(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        client
    ):
        """Cleanup should be called after successful processing."""
        mock_get_config.return_value = {
            "notion_database_id": "test-db",
            "gdrive_folder_id": "test-folder"
        }
        mock_temp_dir.return_value = "/tmp/test_run"
        mock_gdrive_init.return_value = MagicMock()

        mock_process = MagicMock()
        mock_process.returncode = 0
        mock_process.stdout = json.dumps({
            "success": True,
            "company_id": "COPASA",
            "new_tenders_processed": [],
            "error_message": None
        })
        mock_process.stderr = ""
        mock_subprocess.return_value = mock_process

        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        mock_cleanup.assert_called_once_with("/tmp/test_run")


# =============================================================================
# Graceful Shutdown Tests
# =============================================================================

class TestGracefulShutdown:
    """Tests for graceful shutdown handling."""

    @pytest.fixture
    def client(self, mock_env_vars):
        """Create Flask test client with module-level token patched."""
        import app.main as app_module
        original_token = app_module.FLASK_APP_SECURITY_TOKEN
        app_module.FLASK_APP_SECURITY_TOKEN = "test_security_token_123"
        app.config['TESTING'] = True
        try:
            with app.test_client() as client:
                yield client
        finally:
            app_module.FLASK_APP_SECURITY_TOKEN = original_token

    @patch('app.main._shutdown_requested', True)
    def test_webhook_rejects_during_shutdown(self, client):
        """Webhook should reject requests during shutdown."""
        response = client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 503
        data = json.loads(response.data)
        assert "shutting down" in data["error"].lower()

    @patch('app.main._shutdown_requested', True)
    def test_readiness_shows_shutdown_in_progress(self, client):
        """Readiness check should show shutdown in progress."""
        response = client.get('/ready')

        assert response.status_code == 503
        data = json.loads(response.data)
        assert "shutdown" in str(data.get("issues", [])).lower()
