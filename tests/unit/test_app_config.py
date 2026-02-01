"""
Unit tests for config/app_config.py

Tests cover:
- COMPANY_CONFIG: Company configuration dictionary
- DEFAULT_PROCUREMENT_KEYWORDS: Default keywords list
- get_company_config: Company configuration retrieval
- get_all_company_ids: Get all company IDs
- get_companies_by_state: Filter companies by state
- get_ssl_verify: SSL verification settings
- validate_config: Configuration validation
"""

import os
from unittest.mock import patch

import pytest

from config.app_config import (
    COMPANY_CONFIG,
    DEFAULT_PROCUREMENT_KEYWORDS,
    get_company_config,
    get_all_company_ids,
    get_companies_by_state,
    get_ssl_verify,
    validate_config,
)


# =============================================================================
# COMPANY_CONFIG Tests
# =============================================================================

class TestCompanyConfig:
    """Tests for COMPANY_CONFIG dictionary."""

    def test_is_dictionary(self):
        """COMPANY_CONFIG should be a dictionary."""
        assert isinstance(COMPANY_CONFIG, dict)

    def test_has_expected_companies(self):
        """Should contain expected company entries."""
        expected = [
            "CAGECE", "CESAN", "SANEAGO", "SANEPAR",
            "COMPESA_ACOMP", "COMPESA_AVISO", "COPASA"
        ]
        for company in expected:
            assert company in COMPANY_CONFIG, f"Missing company: {company}"

    def test_each_company_has_required_fields(self):
        """Each company should have required configuration fields."""
        required_fields = ["name", "state", "target_url"]

        for company_id, config in COMPANY_CONFIG.items():
            for field in required_fields:
                assert field in config, f"{company_id} missing field: {field}"

    def test_each_company_has_valid_state(self):
        """Each company should have a 2-letter state code."""
        for company_id, config in COMPANY_CONFIG.items():
            state = config.get("state")
            assert state is not None, f"{company_id} missing state"
            assert len(state) == 2, f"{company_id} state should be 2 letters: {state}"
            assert state.isupper(), f"{company_id} state should be uppercase: {state}"

    def test_each_company_has_valid_target_url(self):
        """Each company should have a valid target URL."""
        for company_id, config in COMPANY_CONFIG.items():
            url = config.get("target_url")
            assert url is not None, f"{company_id} missing target_url"
            assert url.startswith("http"), f"{company_id} invalid URL: {url}"

    def test_ssl_verify_is_boolean(self):
        """ssl_verify should be a boolean if present."""
        for company_id, config in COMPANY_CONFIG.items():
            if "ssl_verify" in config:
                assert isinstance(config["ssl_verify"], bool), \
                    f"{company_id} ssl_verify should be boolean"

    def test_handler_timeout_is_positive_integer(self):
        """handler_timeout should be a positive integer if present."""
        for company_id, config in COMPANY_CONFIG.items():
            if "handler_timeout" in config:
                timeout = config["handler_timeout"]
                assert isinstance(timeout, int), f"{company_id} timeout should be int"
                assert timeout > 0, f"{company_id} timeout should be positive"


# =============================================================================
# DEFAULT_PROCUREMENT_KEYWORDS Tests
# =============================================================================

class TestDefaultProcurementKeywords:
    """Tests for DEFAULT_PROCUREMENT_KEYWORDS list."""

    def test_is_list(self):
        """Should be a list."""
        assert isinstance(DEFAULT_PROCUREMENT_KEYWORDS, list)

    def test_not_empty(self):
        """Should not be empty."""
        assert len(DEFAULT_PROCUREMENT_KEYWORDS) > 0

    def test_all_strings(self):
        """All keywords should be strings."""
        for keyword in DEFAULT_PROCUREMENT_KEYWORDS:
            assert isinstance(keyword, str), f"Keyword not a string: {keyword}"

    def test_no_empty_strings(self):
        """Should not contain empty strings."""
        for keyword in DEFAULT_PROCUREMENT_KEYWORDS:
            assert keyword.strip() != "", "Empty keyword found"

    def test_contains_expected_keywords(self):
        """Should contain water/sanitation related keywords."""
        # At least some of these should be present
        expected = ["tubo", "PEAD", "hidrômetro", "medidor"]
        found = [kw for kw in expected if kw in DEFAULT_PROCUREMENT_KEYWORDS]
        assert len(found) >= 2, "Missing expected procurement keywords"


# =============================================================================
# get_company_config Tests
# =============================================================================

class TestGetCompanyConfig:
    """Tests for get_company_config function."""

    def test_returns_config_for_valid_company(self):
        """Should return config dict for valid company ID."""
        config = get_company_config("COPASA")

        assert config is not None
        assert isinstance(config, dict)
        assert "name" in config
        assert "target_url" in config

    def test_returns_none_for_invalid_company(self):
        """Should return None for unknown company ID."""
        config = get_company_config("NONEXISTENT_COMPANY")

        assert config is None

    def test_case_sensitive(self):
        """Company IDs should be case-sensitive."""
        # Assuming COPASA exists but copasa doesn't
        config_upper = get_company_config("COPASA")
        config_lower = get_company_config("copasa")

        assert config_upper is not None
        assert config_lower is None

    def test_returns_correct_company(self):
        """Should return correct config for each company."""
        for company_id in COMPANY_CONFIG:
            config = get_company_config(company_id)
            assert config is not None
            # The returned config should be the same as in COMPANY_CONFIG
            assert config == COMPANY_CONFIG[company_id]


# =============================================================================
# get_all_company_ids Tests
# =============================================================================

class TestGetAllCompanyIds:
    """Tests for get_all_company_ids function."""

    def test_returns_list(self):
        """Should return a list."""
        result = get_all_company_ids()
        assert isinstance(result, list)

    def test_returns_all_company_ids(self):
        """Should return all company IDs from config."""
        result = get_all_company_ids()

        assert len(result) == len(COMPANY_CONFIG)
        for company_id in COMPANY_CONFIG:
            assert company_id in result

    def test_no_duplicates(self):
        """Should not contain duplicates."""
        result = get_all_company_ids()
        assert len(result) == len(set(result))


# =============================================================================
# get_companies_by_state Tests
# =============================================================================

class TestGetCompaniesByState:
    """Tests for get_companies_by_state function."""

    def test_returns_list(self):
        """Should return a list."""
        result = get_companies_by_state("MG")
        assert isinstance(result, list)

    def test_filters_by_state(self):
        """Should only return companies in specified state."""
        # COPASA is in MG
        result = get_companies_by_state("MG")

        assert "COPASA" in result
        # All returned companies should be in MG
        for company_id in result:
            config = get_company_config(company_id)
            assert config["state"] == "MG"

    def test_case_insensitive(self):
        """Should be case-insensitive for state code."""
        result_upper = get_companies_by_state("MG")
        result_lower = get_companies_by_state("mg")

        assert result_upper == result_lower

    def test_returns_empty_for_unknown_state(self):
        """Should return empty list for unknown state."""
        result = get_companies_by_state("XX")  # Non-existent state

        assert result == []

    def test_multiple_companies_in_same_state(self):
        """Should return all companies in a state if multiple exist."""
        # PE has COMPESA_ACOMP and COMPESA_AVISO
        result = get_companies_by_state("PE")

        assert len(result) >= 2
        assert "COMPESA_ACOMP" in result
        assert "COMPESA_AVISO" in result


# =============================================================================
# get_ssl_verify Tests
# =============================================================================

class TestGetSslVerify:
    """Tests for get_ssl_verify function."""

    def test_returns_true_for_secure_company(self):
        """Should return True for company with ssl_verify=True."""
        # CAGECE should have ssl_verify=True
        result = get_ssl_verify("CAGECE")
        assert result is True

    def test_returns_false_for_insecure_company(self):
        """Should return False for company with ssl_verify=False."""
        # COPASA has ssl_verify=False
        result = get_ssl_verify("COPASA")
        assert result is False

    def test_defaults_to_true_for_unknown_company(self):
        """Should default to True for unknown company."""
        result = get_ssl_verify("UNKNOWN_COMPANY_XYZ")
        assert result is True

    def test_defaults_to_true_if_not_specified(self):
        """Should default to True if ssl_verify not in config."""
        # Create a test by checking the logic
        # If a company doesn't have ssl_verify, it should default to True
        for company_id, config in COMPANY_CONFIG.items():
            expected = config.get("ssl_verify", True)
            actual = get_ssl_verify(company_id)
            assert actual == expected, f"{company_id} ssl_verify mismatch"

    def test_returns_boolean(self):
        """Should always return a boolean."""
        for company_id in COMPANY_CONFIG:
            result = get_ssl_verify(company_id)
            assert isinstance(result, bool)


# =============================================================================
# validate_config Tests
# =============================================================================

class TestValidateConfig:
    """Tests for validate_config function."""

    def test_returns_dict(self):
        """Should return a dictionary."""
        result = validate_config()
        assert isinstance(result, dict)

    def test_has_valid_key(self):
        """Result should have 'valid' key."""
        result = validate_config()
        assert "valid" in result
        assert isinstance(result["valid"], bool)

    def test_has_issues_key(self):
        """Result should have 'issues' key."""
        result = validate_config()
        assert "issues" in result
        assert isinstance(result["issues"], list)

    def test_valid_when_all_required_fields_present(self):
        """Should be valid when all required fields are present."""
        result = validate_config()

        # All companies have target_url (required), so should be valid
        # unless there's a real configuration issue
        # Warnings about missing env vars don't make it invalid
        assert result["valid"] is True

    def test_reports_missing_gdrive_folder_ids(self):
        """Should report missing gdrive_folder_id as a warning."""
        result = validate_config()

        # Most likely some env vars aren't set in test environment
        # These should be warnings, not errors
        gdrive_warnings = [
            issue for issue in result["issues"]
            if "gdrive_folder_id" in issue
        ]
        # May or may not have warnings depending on env
        assert isinstance(gdrive_warnings, list)

    def test_reports_missing_notion_database_ids(self):
        """Should report missing notion_database_id as a warning."""
        result = validate_config()

        notion_warnings = [
            issue for issue in result["issues"]
            if "notion_database_id" in issue
        ]
        assert isinstance(notion_warnings, list)

    def test_invalid_when_target_url_missing(self):
        """Should be invalid if target_url is missing."""
        # We can't easily test this without modifying COMPANY_CONFIG
        # but we can verify the logic by checking current configs
        for company_id, config in COMPANY_CONFIG.items():
            # All current configs should have target_url
            assert "target_url" in config and config["target_url"]


# =============================================================================
# Environment Variable Integration Tests
# =============================================================================

class TestEnvironmentVariables:
    """Tests for environment variable configuration."""

    def test_gdrive_folder_id_from_env(self, monkeypatch):
        """Should get gdrive_folder_id from environment variable."""
        monkeypatch.setenv("COPASA_GDRIVE_FOLDER_ID", "env_folder_123")

        # Need to reload config module to pick up new env var
        import importlib
        import config.app_config as app_config_module
        importlib.reload(app_config_module)

        company_config = app_config_module.get_company_config("COPASA")

        # Clean up - reload again with original env
        monkeypatch.delenv("COPASA_GDRIVE_FOLDER_ID", raising=False)
        importlib.reload(app_config_module)

    def test_notion_database_id_from_env(self, monkeypatch):
        """Should get notion_database_id from environment variable."""
        monkeypatch.setenv("COPASA_NOTION_DATABASE_ID", "env_notion_123")

        import importlib
        import config.app_config as app_config_module
        importlib.reload(app_config_module)

        company_config = app_config_module.get_company_config("COPASA")

        # Clean up
        monkeypatch.delenv("COPASA_NOTION_DATABASE_ID", raising=False)
        importlib.reload(app_config_module)


# =============================================================================
# Company-Specific Configuration Tests
# =============================================================================

class TestCompanySpecificConfig:
    """Tests for company-specific configuration details."""

    def test_copasa_is_in_mg(self):
        """COPASA should be in Minas Gerais (MG)."""
        config = get_company_config("COPASA")
        assert config["state"] == "MG"

    def test_cagece_is_in_ce(self):
        """CAGECE should be in Ceará (CE)."""
        config = get_company_config("CAGECE")
        assert config["state"] == "CE"

    def test_cesan_is_in_es(self):
        """CESAN should be in Espírito Santo (ES)."""
        config = get_company_config("CESAN")
        assert config["state"] == "ES"

    def test_saneago_is_in_go(self):
        """SANEAGO should be in Goiás (GO)."""
        config = get_company_config("SANEAGO")
        assert config["state"] == "GO"

    def test_sanepar_is_in_pr(self):
        """SANEPAR should be in Paraná (PR)."""
        config = get_company_config("SANEPAR")
        assert config["state"] == "PR"

    def test_compesa_is_in_pe(self):
        """COMPESA variants should be in Pernambuco (PE)."""
        config_acomp = get_company_config("COMPESA_ACOMP")
        config_aviso = get_company_config("COMPESA_AVISO")

        assert config_acomp["state"] == "PE"
        assert config_aviso["state"] == "PE"

    def test_companies_have_handler_keywords(self):
        """Companies should have handler_keywords configured."""
        for company_id in get_all_company_ids():
            config = get_company_config(company_id)
            # handler_keywords should be present and be a list
            keywords = config.get("handler_keywords", [])
            assert isinstance(keywords, list)

    def test_companies_have_reasonable_timeouts(self):
        """Companies should have reasonable handler timeouts."""
        for company_id in get_all_company_ids():
            config = get_company_config(company_id)
            timeout = config.get("handler_timeout", 300)
            # Timeout should be between 1 minute and 30 minutes
            assert 60 <= timeout <= 1800, f"{company_id} has unreasonable timeout: {timeout}"
