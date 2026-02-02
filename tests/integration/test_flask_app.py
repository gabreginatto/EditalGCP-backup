"""
Integration tests for Flask application endpoints.

Tests the webhook endpoint and request handling flow including:
- Health check endpoints
- Authentication validation
- Request payload validation
- Error handling
- Response formats
"""

import json
import importlib
import os
import sys
from unittest.mock import patch, MagicMock

import pytest


# =============================================================================
# Health Check Endpoint Tests
# =============================================================================

class TestHealthEndpoints:
    """Tests for health check endpoints."""

    def test_health_endpoint_returns_200(self, flask_test_client):
        """Health endpoint should return 200."""
        response = flask_test_client.get('/health')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["status"] == "healthy"
        assert "timestamp" in data
        assert "version" in data

    def test_info_endpoint_returns_app_info(self, flask_test_client):
        """Info endpoint should return application information."""
        response = flask_test_client.get('/info')
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["app_name"] == "EditalGCP"
        assert "version" in data
        assert "uptime_seconds" in data
        assert "config_status" in data

    def test_ready_endpoint_checks_config(self, flask_test_client, monkeypatch):
        """Ready endpoint should check configuration status."""
        response = flask_test_client.get('/ready')
        # May return 200 or 503 depending on config
        assert response.status_code in [200, 503]
        data = json.loads(response.data)
        assert "status" in data
        assert data["status"] in ["ready", "not_ready"]


# =============================================================================
# Authentication Tests
# =============================================================================

class TestWebhookAuthentication:
    """Tests for webhook authentication."""

    def test_missing_auth_token_returns_401(self, flask_test_client):
        """Request without auth token should return 401."""
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            json={"company_id": "COPASA"}
        )
        assert response.status_code == 401
        data = json.loads(response.data)
        assert data["success"] is False
        assert "Unauthorized" in data["error"]

    def test_invalid_auth_token_returns_401(self, flask_test_client):
        """Request with wrong auth token should return 401."""
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "wrong_token"},
            json={"company_id": "COPASA"}
        )
        assert response.status_code == 401
        data = json.loads(response.data)
        assert data["success"] is False

    def test_valid_auth_token_not_rejected(self, flask_test_client):
        """Request with valid auth token should not be rejected for auth."""
        # Note: May fail for other reasons (missing config etc) but not auth
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )
        # Should not be 401
        assert response.status_code != 401


class TestWebhookPayloadValidation:
    """Tests for webhook payload validation."""

    def test_missing_json_payload_returns_400(self, flask_test_client):
        """Request without JSON body should return 400."""
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            data="not json",
            content_type="text/plain"
        )
        assert response.status_code == 400
        data = json.loads(response.data)
        assert data["success"] is False

    def test_missing_company_id_returns_400(self, flask_test_client):
        """Request without company_id should return 400."""
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"some_field": "value"}
        )
        assert response.status_code == 400
        data = json.loads(response.data)
        assert "company_id" in data["error"].lower()

    def test_invalid_company_id_returns_400(self, flask_test_client):
        """Request with unknown company_id should return 400."""
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "NONEXISTENT_COMPANY"}
        )
        assert response.status_code == 400
        data = json.loads(response.data)
        assert "Configuration not found" in data["error"] or "not found" in data["error"].lower()


class TestWebhookHandlerExecution:
    """Tests for handler subprocess execution flow."""

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_successful_handler_execution(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        flask_test_client
    ):
        """Handler should execute and process results."""
        # Setup mocks
        mock_get_config.return_value = {
            "notion_database_id": "test-notion-db-id",
            "gdrive_folder_id": "test-gdrive-folder",
            "handler_keywords": ["edital"]
        }
        mock_temp_dir.return_value = "/tmp/test_run"
        mock_gdrive_init.return_value = MagicMock()

        # Mock subprocess to return valid JSON with no tenders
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

        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        # Should complete successfully
        assert response.status_code == 200
        data = json.loads(response.data)
        assert data["success"] is True

        # Cleanup should be called
        mock_cleanup.assert_called_once()

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_handler_subprocess_failure(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        flask_test_client
    ):
        """Handler subprocess failure should be handled gracefully."""
        mock_get_config.return_value = {
            "notion_database_id": "test-notion-db-id",
            "gdrive_folder_id": "test-gdrive-folder",
            "handler_keywords": ["edital"]
        }
        mock_temp_dir.return_value = "/tmp/test_run"
        mock_gdrive_init.return_value = MagicMock()

        # Mock subprocess to return failure with valid JSON
        mock_process = MagicMock()
        mock_process.returncode = 1
        mock_process.stdout = json.dumps({
            "success": False,
            "company_id": "COPASA",
            "new_tenders_processed": [],
            "error_message": "Handler timeout"
        })
        mock_process.stderr = "Error occurred"
        mock_subprocess.return_value = mock_process

        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        data = json.loads(response.data)
        # Should include error info
        assert len(data.get("errors", [])) > 0 or not data.get("success", True)

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_handler_invalid_json_output(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        flask_test_client
    ):
        """Invalid JSON from handler should be handled."""
        mock_get_config.return_value = {
            "notion_database_id": "test-notion-db-id",
            "gdrive_folder_id": "test-gdrive-folder",
            "handler_keywords": ["edital"]
        }
        mock_temp_dir.return_value = "/tmp/test_run"
        mock_gdrive_init.return_value = MagicMock()

        # Mock subprocess to return invalid JSON
        mock_process = MagicMock()
        mock_process.returncode = 0
        mock_process.stdout = "not valid json {{"
        mock_process.stderr = ""
        mock_subprocess.return_value = mock_process

        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 500
        data = json.loads(response.data)
        assert data["success"] is False


class TestWebhookKeywordsHandling:
    """Tests for keyword parameter handling."""

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_custom_keywords_passed_to_handler(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        flask_test_client
    ):
        """Custom keywords from request should be passed to handler."""
        mock_get_config.return_value = {
            "notion_database_id": "test-notion-db-id",
            "gdrive_folder_id": "test-gdrive-folder",
            "handler_keywords": ["default_keyword"]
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

        flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={
                "company_id": "COPASA",
                "keywords": ["custom1", "custom2"]
            }
        )

        # Check subprocess was called with custom keywords
        call_args = mock_subprocess.call_args
        command = call_args[0][0]
        assert "--keywords" in command
        assert "custom1" in command
        assert "custom2" in command


class TestWebhookErrorHandling:
    """Tests for error handling in webhook endpoint."""

    @patch('app.main.create_temp_run_dir')
    @patch('app.main.get_company_config')
    def test_temp_dir_creation_failure(
        self,
        mock_get_config,
        mock_temp_dir,
        flask_test_client
    ):
        """Failure to create temp dir should be handled."""
        from utils.common_utils import CommonUtilsError

        mock_get_config.return_value = {
            "notion_database_id": "test-notion-db-id",
            "gdrive_folder_id": "test-gdrive-folder"
        }
        mock_temp_dir.side_effect = CommonUtilsError("Cannot create temp dir")

        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        assert response.status_code == 500
        data = json.loads(response.data)
        assert data["success"] is False

    def test_missing_security_token_env_returns_500(self, mock_env_vars, monkeypatch):
        """Missing FLASK_APP_SECURITY_TOKEN env var should return 500."""
        monkeypatch.delenv("FLASK_APP_SECURITY_TOKEN", raising=False)

        # Save original module state
        original_module = sys.modules.get('app.main')

        try:
            # Remove cached module to force reload with new env
            if 'app.main' in sys.modules:
                del sys.modules['app.main']

            # Now import fresh - this will read the (missing) env var
            import app.main
            importlib.reload(app.main)

            app_instance = app.main.app
            app_instance.config['TESTING'] = True

            with app_instance.test_client() as client:
                response = client.post(
                    '/webhook/trigger-handler',
                    headers={"X-Auth-Token": "any_token"},
                    json={"company_id": "COPASA"}
                )
                assert response.status_code == 500
        except ImportError as e:
            pytest.skip(f"Flask app dependencies not available: {e}")
        finally:
            # Restore original module state to avoid affecting other tests
            if 'app.main' in sys.modules:
                del sys.modules['app.main']
            if original_module is not None:
                sys.modules['app.main'] = original_module


class TestWebhookResponseFormat:
    """Tests for webhook response format consistency."""

    @patch('app.main.subprocess.run')
    @patch('app.main.create_temp_run_dir')
    @patch('app.main.cleanup_temp_dir')
    @patch('app.main.initialize_gdrive_service')
    @patch('app.main.get_company_config')
    def test_success_response_format(
        self,
        mock_get_config,
        mock_gdrive_init,
        mock_cleanup,
        mock_temp_dir,
        mock_subprocess,
        flask_test_client
    ):
        """Success response should have expected fields."""
        mock_get_config.return_value = {
            "notion_database_id": "test-notion-db-id",
            "gdrive_folder_id": "test-gdrive-folder"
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

        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "test_security_token_123"},
            json={"company_id": "COPASA"}
        )

        data = json.loads(response.data)

        # Check required fields exist
        assert "success" in data
        assert "processed_tenders" in data
        assert "errors" in data

    def test_error_response_format(self, flask_test_client):
        """Error response should have expected fields."""
        response = flask_test_client.post(
            '/webhook/trigger-handler',
            headers={"X-Auth-Token": "wrong_token"},
            json={"company_id": "COPASA"}
        )

        data = json.loads(response.data)
        assert "success" in data
        assert data["success"] is False
        assert "error" in data
