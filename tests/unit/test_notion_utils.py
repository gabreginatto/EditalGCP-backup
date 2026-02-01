"""
Unit tests for utils/notion_utils.py

Tests cover:
- initialize_notion_client: Notion client initialization
- get_existing_tender_ids: Querying existing tender IDs
- create_tender_page: Creating tender pages
- _convert_to_iso_date: Date conversion
- _generate_enhanced_summary: Summary generation
- NotionAPIError: Custom exception class
"""

import json
import os
from datetime import datetime
from unittest.mock import patch, MagicMock

import pytest

# Try to import notion_utils, skip all tests if dependencies not available
try:
    from utils.notion_utils import (
        initialize_notion_client,
        get_existing_tender_ids,
        create_tender_page,
        _convert_to_iso_date,
        _generate_enhanced_summary,
        NotionAPIError,
        NOTION_API_URL,
        NOTION_VERSION,
    )
    NOTION_AVAILABLE = True
except ImportError:
    NOTION_AVAILABLE = False


pytestmark = pytest.mark.skipif(not NOTION_AVAILABLE, reason="Notion dependencies not available")


# =============================================================================
# NotionAPIError Exception Tests
# =============================================================================

class TestNotionAPIError:
    """Tests for NotionAPIError exception class."""

    def test_is_exception(self):
        """Should be an Exception subclass."""
        assert issubclass(NotionAPIError, Exception)

    def test_can_be_raised(self):
        """Should be raisable with a message."""
        with pytest.raises(NotionAPIError, match="Notion error"):
            raise NotionAPIError("Notion error")

    def test_can_be_caught(self):
        """Should be catchable."""
        try:
            raise NotionAPIError("Test error")
        except NotionAPIError as e:
            assert str(e) == "Test error"


# =============================================================================
# initialize_notion_client Tests
# =============================================================================

class TestInitializeNotionClient:
    """Tests for initialize_notion_client function."""

    def test_raises_error_when_token_not_set(self, monkeypatch):
        """Should raise ValueError when NOTION_TOKEN not set."""
        monkeypatch.delenv("NOTION_TOKEN", raising=False)

        with pytest.raises(ValueError, match="NOTION_TOKEN environment variable not set"):
            initialize_notion_client()

    def test_returns_token_when_set(self, monkeypatch):
        """Should return token when NOTION_TOKEN is set."""
        monkeypatch.setenv("NOTION_TOKEN", "secret_test_token_123")

        result = initialize_notion_client()

        assert result == "secret_test_token_123"


# =============================================================================
# get_existing_tender_ids Tests
# =============================================================================

class TestGetExistingTenderIds:
    """Tests for get_existing_tender_ids function."""

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_returns_set_of_ids(self, mock_init, mock_post, monkeypatch):
        """Should return a set of tender IDs."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {
                    "properties": {
                        "ID Licitação": {
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "PE-001/2025"}]
                        }
                    }
                },
                {
                    "properties": {
                        "ID Licitação": {
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "PE-002/2025"}]
                        }
                    }
                }
            ],
            "has_more": False,
            "next_cursor": None
        }
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = get_existing_tender_ids("test_db_id")

        assert isinstance(result, set)
        assert "PE-001/2025" in result
        assert "PE-002/2025" in result

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_handles_title_property_type(self, mock_init, mock_post):
        """Should handle title property type."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {
                    "properties": {
                        "ID Licitação": {
                            "type": "title",
                            "title": [{"plain_text": "PE-TITLE-001"}]
                        }
                    }
                }
            ],
            "has_more": False,
            "next_cursor": None
        }
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = get_existing_tender_ids("test_db_id")

        assert "PE-TITLE-001" in result

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_handles_pagination(self, mock_init, mock_post):
        """Should handle paginated results."""
        mock_init.return_value = "test_token"

        # First page
        first_response = MagicMock()
        first_response.json.return_value = {
            "results": [
                {"properties": {"ID Licitação": {"type": "rich_text", "rich_text": [{"plain_text": "PE-001"}]}}}
            ],
            "has_more": True,
            "next_cursor": "cursor123"
        }
        first_response.raise_for_status = MagicMock()

        # Second page
        second_response = MagicMock()
        second_response.json.return_value = {
            "results": [
                {"properties": {"ID Licitação": {"type": "rich_text", "rich_text": [{"plain_text": "PE-002"}]}}}
            ],
            "has_more": False,
            "next_cursor": None
        }
        second_response.raise_for_status = MagicMock()

        mock_post.side_effect = [first_response, second_response]

        result = get_existing_tender_ids("test_db_id")

        assert len(result) == 2
        assert "PE-001" in result
        assert "PE-002" in result
        assert mock_post.call_count == 2

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_uses_custom_property_name(self, mock_init, mock_post):
        """Should use custom tender ID property name."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [
                {
                    "properties": {
                        "Custom ID": {
                            "type": "rich_text",
                            "rich_text": [{"plain_text": "CUSTOM-001"}]
                        }
                    }
                }
            ],
            "has_more": False
        }
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = get_existing_tender_ids("db_id", tender_id_property_name="Custom ID")

        assert "CUSTOM-001" in result

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_raises_error_on_request_failure(self, mock_init, mock_post):
        """Should raise NotionAPIError on request failure."""
        import requests
        mock_init.return_value = "test_token"
        mock_post.side_effect = requests.exceptions.RequestException("Connection failed")

        with pytest.raises(NotionAPIError, match="Failed to query Notion database"):
            get_existing_tender_ids("test_db_id")

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_returns_empty_set_for_empty_database(self, mock_init, mock_post):
        """Should return empty set for empty database."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "results": [],
            "has_more": False
        }
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = get_existing_tender_ids("test_db_id")

        assert result == set()


# =============================================================================
# create_tender_page Tests
# =============================================================================

class TestCreateTenderPage:
    """Tests for create_tender_page function."""

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_creates_basic_page(self, mock_init, mock_post):
        """Should create page with basic properties."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {
            "id": "page_id_123",
            "url": "https://notion.so/page/123"
        }
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        result = create_tender_page(
            database_id="db_123",
            tender_id="PE-001/2025",
            title="Test Tender",
            source_url="https://example.com/tender"
        )

        assert result["id"] == "page_id_123"

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_includes_required_properties(self, mock_init, mock_post):
        """Should include all required properties."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "page_123"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        create_tender_page(
            database_id="db_123",
            tender_id="PE-001",
            title="Test Title",
            source_url="https://test.com"
        )

        call_args = mock_post.call_args
        page_data = call_args[1]['json']
        properties = page_data['properties']

        assert 'Name' in properties
        assert 'Título (Objeto)' in properties
        assert 'URL Fonte' in properties
        assert 'Status' in properties
        assert 'Data Descoberta' in properties

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_includes_optional_ai_summary(self, mock_init, mock_post):
        """Should include AI summary when provided."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "page_123"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        create_tender_page(
            database_id="db_123",
            tender_id="PE-001",
            title="Test",
            source_url="https://test.com",
            ai_summary="This is an AI-generated summary"
        )

        call_args = mock_post.call_args
        properties = call_args[1]['json']['properties']

        assert 'Resumo AI' in properties

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_includes_gdrive_link(self, mock_init, mock_post):
        """Should include Google Drive link when provided."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "page_123"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        create_tender_page(
            database_id="db_123",
            tender_id="PE-001",
            title="Test",
            source_url="https://test.com",
            gdrive_link="https://drive.google.com/file/xyz"
        )

        call_args = mock_post.call_args
        properties = call_args[1]['json']['properties']

        assert 'Link Drive' in properties
        assert properties['Link Drive']['url'] == "https://drive.google.com/file/xyz"

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_includes_company_id(self, mock_init, mock_post):
        """Should include company ID when provided."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "page_123"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        create_tender_page(
            database_id="db_123",
            tender_id="PE-001",
            title="Test",
            source_url="https://test.com",
            company_id="COPASA"
        )

        call_args = mock_post.call_args
        properties = call_args[1]['json']['properties']

        assert 'Empresa (ID)' in properties

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_includes_analysis_data(self, mock_init, mock_post):
        """Should include AI analysis data when provided."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "page_123"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        analysis_data = {
            "estimated_total_value": "R$ 1.000.000,00",
            "opening_date": "25/06/2025",
            "city": "Belo Horizonte",
            "processo_id": "PE-001/2025",
            "lotes": [{"items": [1, 2, 3]}]
        }

        create_tender_page(
            database_id="db_123",
            tender_id="PE-001",
            title="Test",
            source_url="https://test.com",
            analysis_data=analysis_data
        )

        call_args = mock_post.call_args
        properties = call_args[1]['json']['properties']

        assert 'Valor da Licitação' in properties
        assert 'Data de Abertura' in properties
        assert 'Município' in properties
        assert 'Analisado por IA' in properties

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_raises_error_on_api_failure(self, mock_init, mock_post):
        """Should raise NotionAPIError on API failure."""
        import requests
        mock_init.return_value = "test_token"
        mock_post.side_effect = requests.exceptions.RequestException("API Error")

        with pytest.raises(NotionAPIError, match="Failed to create Notion page"):
            create_tender_page(
                database_id="db_123",
                tender_id="PE-001",
                title="Test",
                source_url="https://test.com"
            )

    @patch('utils.notion_utils.requests.post')
    @patch('utils.notion_utils.initialize_notion_client')
    def test_includes_additional_properties(self, mock_init, mock_post):
        """Should include additional properties when provided."""
        mock_init.return_value = "test_token"
        mock_response = MagicMock()
        mock_response.json.return_value = {"id": "page_123"}
        mock_response.raise_for_status = MagicMock()
        mock_post.return_value = mock_response

        additional = {
            "Custom Field": {"rich_text": [{"text": {"content": "custom value"}}]}
        }

        create_tender_page(
            database_id="db_123",
            tender_id="PE-001",
            title="Test",
            source_url="https://test.com",
            additional_properties=additional
        )

        call_args = mock_post.call_args
        properties = call_args[1]['json']['properties']

        assert 'Custom Field' in properties


# =============================================================================
# _convert_to_iso_date Tests
# =============================================================================

class TestConvertToIsoDate:
    """Tests for _convert_to_iso_date function."""

    def test_converts_brazilian_format_dd_mm_yyyy(self):
        """Should convert DD/MM/YYYY format."""
        result = _convert_to_iso_date("25/06/2025")
        assert result == "2025-06-25"

    def test_converts_brazilian_format_with_dash(self):
        """Should convert DD-MM-YYYY format."""
        result = _convert_to_iso_date("25-06-2025")
        assert result == "2025-06-25"

    def test_converts_brazilian_format_with_dot(self):
        """Should convert DD.MM.YYYY format."""
        result = _convert_to_iso_date("25.06.2025")
        assert result == "2025-06-25"

    def test_converts_short_year(self):
        """Should convert DD/MM/YY format."""
        result = _convert_to_iso_date("25/06/25")
        assert result == "2025-06-25"

    def test_passes_through_iso_format(self):
        """Should pass through ISO format."""
        result = _convert_to_iso_date("2025-06-25")
        assert result == "2025-06-25"

    def test_returns_empty_for_invalid_format(self):
        """Should return empty string for invalid format."""
        result = _convert_to_iso_date("invalid date")
        assert result == ""

    def test_returns_empty_for_empty_input(self):
        """Should return empty string for empty input."""
        result = _convert_to_iso_date("")
        assert result == ""

    def test_returns_empty_for_none(self):
        """Should return empty string for None."""
        result = _convert_to_iso_date(None)
        assert result == ""

    def test_handles_whitespace(self):
        """Should handle whitespace around date."""
        result = _convert_to_iso_date("  25/06/2025  ")
        assert result == "2025-06-25"


# =============================================================================
# _generate_enhanced_summary Tests
# =============================================================================

class TestGenerateEnhancedSummary:
    """Tests for _generate_enhanced_summary function."""

    def test_includes_ai_summary(self):
        """Should include AI summary when provided."""
        result = _generate_enhanced_summary(
            ai_summary="This is the AI summary",
            analysis_data=None,
            markdown_link=None
        )

        assert "This is the AI summary" in result

    def test_includes_analysis_data_value(self):
        """Should include estimated value from analysis data."""
        result = _generate_enhanced_summary(
            ai_summary=None,
            analysis_data={"estimated_total_value": "R$ 500.000,00"},
            markdown_link=None
        )

        assert "R$ 500.000,00" in result

    def test_includes_analysis_data_opening_date(self):
        """Should include opening date from analysis data."""
        result = _generate_enhanced_summary(
            ai_summary=None,
            analysis_data={"opening_date": "25/06/2025"},
            markdown_link=None
        )

        assert "25/06/2025" in result

    def test_includes_analysis_data_city(self):
        """Should include city from analysis data."""
        result = _generate_enhanced_summary(
            ai_summary=None,
            analysis_data={"city": "Belo Horizonte"},
            markdown_link=None
        )

        assert "Belo Horizonte" in result

    def test_includes_markdown_link(self):
        """Should include markdown link when provided."""
        result = _generate_enhanced_summary(
            ai_summary=None,
            analysis_data=None,
            markdown_link="https://drive.google.com/analysis.md"
        )

        assert "https://drive.google.com/analysis.md" in result

    def test_combines_all_sections(self):
        """Should combine all sections when all data provided."""
        result = _generate_enhanced_summary(
            ai_summary="AI Summary here",
            analysis_data={
                "estimated_total_value": "R$ 100.000",
                "opening_date": "01/01/2025",
                "city": "São Paulo",
                "lotes": [{"items": [1, 2]}]
            },
            markdown_link="https://link.com"
        )

        assert "AI Summary here" in result
        assert "R$ 100.000" in result
        assert "01/01/2025" in result
        assert "São Paulo" in result
        assert "https://link.com" in result

    def test_calculates_total_items(self):
        """Should calculate total items from lotes."""
        result = _generate_enhanced_summary(
            ai_summary=None,
            analysis_data={
                "lotes": [
                    {"items": [1, 2, 3]},
                    {"items": [4, 5]}
                ]
            },
            markdown_link=None
        )

        assert "5" in result  # 3 + 2 items

    def test_handles_empty_analysis_data(self):
        """Should handle empty analysis data gracefully."""
        result = _generate_enhanced_summary(
            ai_summary=None,
            analysis_data={},
            markdown_link=None
        )

        # Should not raise, may return empty or minimal content
        assert isinstance(result, str)

    def test_handles_all_none(self):
        """Should handle all None inputs gracefully."""
        result = _generate_enhanced_summary(
            ai_summary=None,
            analysis_data=None,
            markdown_link=None
        )

        assert isinstance(result, str)


# =============================================================================
# API Headers Tests
# =============================================================================

class TestAPIHeaders:
    """Tests for API header configuration."""

    def test_notion_api_url_format(self):
        """NOTION_API_URL should be valid."""
        assert NOTION_API_URL.startswith("https://")
        assert "notion.com" in NOTION_API_URL

    def test_notion_version_format(self):
        """NOTION_VERSION should be a date string."""
        # Format: YYYY-MM-DD
        parts = NOTION_VERSION.split("-")
        assert len(parts) == 3
        assert len(parts[0]) == 4  # Year
        assert len(parts[1]) == 2  # Month
        assert len(parts[2]) == 2  # Day
