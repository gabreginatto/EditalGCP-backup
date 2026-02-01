import os
import requests
import json
from datetime import datetime
import re

NOTION_API_URL = "https://api.notion.com/v1"
NOTION_VERSION = "2022-06-28"

class NotionAPIError(Exception):
    """Custom exception for Notion API errors."""
    pass

def initialize_notion_client():
    """Initializes and returns the Notion API token from environment variables."""
    token = os.getenv("NOTION_TOKEN")
    if not token:
        raise ValueError("NOTION_TOKEN environment variable not set.")
    return token

def _get_headers(token):
    """Returns the standard headers for Notion API requests."""
    return {
        "Authorization": f"Bearer {token}",
        "Content-Type": "application/json",
        "Notion-Version": NOTION_VERSION,
    }

def get_existing_tender_ids(database_id: str, tender_id_property_name: str = "ID Licitação") -> set[str]:
    """
    Retrieves existing tender IDs from a Notion database to avoid duplicates.

    Args:
        database_id: The ID of the Notion database.
        tender_id_property_name: The name of the property in Notion that stores the tender ID.
                                Defaults to 'ID Licitação'.

    Returns:
        A set of existing tender IDs.

    Raises:
        NotionAPIError: If the API request fails.
    """
    token = initialize_notion_client()
    headers = _get_headers(token)
    url = f"{NOTION_API_URL}/databases/{database_id}/query"
    
    existing_ids = set()
    has_more = True
    start_cursor = None

    while has_more:
        payload = {}
        if start_cursor:
            payload["start_cursor"] = start_cursor

        response = None  # Initialize to avoid NameError in exception handlers
        try:
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()  # Raises HTTPError for bad responses (4XX or 5XX)
            data = response.json()
        except requests.exceptions.RequestException as e:
            raise NotionAPIError(f"Failed to query Notion database {database_id}: {e}") from e
        except json.JSONDecodeError as e:
            response_text = response.text if response else "No response available"
            raise NotionAPIError(f"Failed to parse JSON response from Notion API for database {database_id}: {e}. Response text: {response_text}") from e

        for page in data.get("results", []):
            properties = page.get("properties", {})
            tender_id_obj = properties.get(tender_id_property_name, {})
            
            # Handle different property types for tender ID (rich_text or title)
            if tender_id_obj:
                if tender_id_obj.get("type") == "rich_text" and tender_id_obj.get("rich_text"):
                    tender_text = tender_id_obj["rich_text"][0].get("plain_text")
                    if tender_text:
                         existing_ids.add(tender_text)
                elif tender_id_obj.get("type") == "title" and tender_id_obj.get("title"):
                    tender_text = tender_id_obj["title"][0].get("plain_text")
                    if tender_text:
                        existing_ids.add(tender_text)
        
        has_more = data.get("has_more", False)
        start_cursor = data.get("next_cursor")

    return existing_ids

def create_tender_page(
    database_id: str,
    tender_id: str,
    title: str,
    source_url: str,
    downloaded_zip_path: str | None = None, # To be used later for GDrive link
    ai_summary: str | None = None,
    status: str = "Novo", # Default status
    company_id: str | None = None,
    gdrive_link: str | None = None,
    analysis_data: dict | None = None,  # NEW: AI analyzer output
    markdown_gdrive_link: str | None = None,  # NEW: Markdown analysis in Google Drive
    additional_properties: dict | None = None
) -> dict:
    """
    Creates a new page in a Notion database for a tender with AI analysis integration.

    Args:
        database_id: The ID of the Notion database where the page will be created.
        tender_id: The unique identifier for the tender (e.g., 'SANEAGO-123/2024').
        title: The title or object of the tender.
        source_url: The URL where the tender was found.
        downloaded_zip_path: Local path to the downloaded ZIP file (kept for potential future use, not directly sent to Notion).
        ai_summary: AI-generated summary of the tender document.
        status: The current status of the tender (e.g., 'Novo', 'Em Análise', 'Arquivado').
        company_id: The ID of the company associated with the tender (kept for compatibility).
        gdrive_link: The shareable Google Drive link for the tender ZIP documents.
        analysis_data: Parsed JSON data from AI analyzer with processo details.
        markdown_gdrive_link: Google Drive link to the comprehensive markdown analysis.
        additional_properties: A dictionary of other properties to set, with keys as Notion property names
                               and values as their corresponding Notion property objects.
                               Example: {"Número Processo": {"rich_text": [{"text": {"content": "12345"}}]}}

    Returns:
        The JSON response from the Notion API after creating the page.

    Raises:
        NotionAPIError: If the API request fails.
    """
    token = initialize_notion_client()
    headers = _get_headers(token)
    url = f"{NOTION_API_URL}/pages"

    properties = {
        "Name": {"title": [{"text": {"content": tender_id}}]}, 
        "Título (Objeto)": {"rich_text": [{"text": {"content": title}}]}, 
        "URL Fonte": {"url": source_url},
        "Status": {"rich_text": [{"text": {"content": status}}]},
        "Data Descoberta": {"date": {"start": datetime.utcnow().isoformat()}},
    }

    # Add AI analysis data if available
    if analysis_data:
        # Financial information
        if analysis_data.get("estimated_total_value"):
            properties["Valor da Licitação"] = {
                "rich_text": [{"text": {"content": analysis_data["estimated_total_value"]}}]
            }
        
        # Process information - only set date if conversion succeeds (non-empty)
        if analysis_data.get("opening_date"):
            iso_date = _convert_to_iso_date(analysis_data["opening_date"])
            if iso_date:
                properties["Data de Abertura"] = {"date": {"start": iso_date}}
            else:
                logging.warning(f"Could not convert opening_date to ISO format: {analysis_data['opening_date']}")

        if analysis_data.get("proposal_deadline"):
            iso_date = _convert_to_iso_date(analysis_data["proposal_deadline"])
            if iso_date:
                properties["Prazo Propostas"] = {"date": {"start": iso_date}}
            else:
                logging.warning(f"Could not convert proposal_deadline to ISO format: {analysis_data['proposal_deadline']}")
        
        if analysis_data.get("city"):
            properties["Município"] = {"rich_text": [{"text": {"content": analysis_data["city"]}}]}
        
        if analysis_data.get("processo_id"):
            properties["Processo/Edital"] = {
                "rich_text": [{"text": {"content": analysis_data["processo_id"]}}]
            }
        
        # Technical information
        if analysis_data.get("evaluation_criteria"):
            criteria_text = ", ".join(analysis_data["evaluation_criteria"])
            properties["Critério Julgamento"] = {"rich_text": [{"text": {"content": criteria_text}}]}
        
        # Count items from lotes
        total_items = 0
        if analysis_data.get("lotes"):
            for lote in analysis_data["lotes"]:
                if lote.get("items"):
                    total_items += len(lote["items"])
        if total_items > 0:
            properties["Total de Itens"] = {"number": total_items}
        
        # Documents analyzed
        if analysis_data.get("documents_analyzed"):
            docs_text = " | ".join(analysis_data["documents_analyzed"])
            properties["Docs Analisados"] = {
                "rich_text": [{"text": {"content": docs_text}}]
            }
        
        # Mark as AI analyzed
        properties["Analisado por IA"] = {"rich_text": [{"text": {"content": "Sim"}}]}

    if company_id:
        properties["Empresa (ID)"] = {"rich_text": [{"text": {"content": company_id}}]} 
    
    # Enhanced AI summary with markdown preview and links
    if ai_summary or analysis_data:
        summary_content = _generate_enhanced_summary(ai_summary, analysis_data, markdown_gdrive_link)
        properties["Resumo AI"] = {"rich_text": [{"text": {"content": summary_content[:2000]}}]}

    if gdrive_link:
        properties["Link Drive"] = {"url": gdrive_link}
    
    if markdown_gdrive_link:
        properties["Link Análise"] = {"url": markdown_gdrive_link}

    if additional_properties:
        properties.update(additional_properties)

    page_data = {
        "parent": {"database_id": database_id},
        "properties": properties,
    }

    response = None  # Initialize to avoid NameError in exception handlers
    try:
        response = requests.post(url, headers=headers, json=page_data)
        response.raise_for_status()
        return response.json()
    except requests.exceptions.RequestException as e:
        error_content = response.text if response else "No response content"
        try:
            error_details = response.json() if response else {}
        except json.JSONDecodeError:
            error_details = {}
        raise NotionAPIError(
            f"Failed to create Notion page for tender {tender_id} in database {database_id}: {e}. "
            f"Status: {response.status_code if response else 'N/A'}. Response: {error_content}. Details: {error_details}"
        ) from e
    except json.JSONDecodeError as e:
        response_text = response.text if response else "No response available"
        raise NotionAPIError(f"Failed to parse JSON response when creating Notion page for tender {tender_id}. Response text: {response_text}") from e


def _convert_to_iso_date(date_str: str) -> str:
    """Convert Brazilian date format to ISO format for Notion."""
    if not date_str:
        return ""
    
    # Try different date formats
    date_formats = [
        '%d/%m/%Y',      # 25/06/2025
        '%d-%m-%Y',      # 25-06-2025
        '%d.%m.%Y',      # 25.06.2025
        '%d/%m/%y',      # 25/06/25
        '%d-%m-%y',      # 25-06-25
        '%d.%m.%y',      # 25.06.25
        '%Y-%m-%d',      # 2025-06-25 (ISO already)
    ]
    
    for date_format in date_formats:
        try:
            parsed_date = datetime.strptime(date_str.strip(), date_format)
            return parsed_date.strftime('%Y-%m-%d')
        except ValueError:
            continue
    
    # If no format works, return empty string
    return ""


def _generate_enhanced_summary(ai_summary: str | None, analysis_data: dict | None, markdown_link: str | None) -> str:
    """Generate enhanced summary with key info and links."""
    summary_parts = []
    
    # Add existing AI summary if available
    if ai_summary:
        summary_parts.append(ai_summary)
    
    # Add key analysis data
    if analysis_data:
        key_info = []
        
        if analysis_data.get("estimated_total_value"):
            key_info.append(f"💰 Valor: {analysis_data['estimated_total_value']}")
        
        if analysis_data.get("opening_date"):
            key_info.append(f"📅 Abertura: {analysis_data['opening_date']}")
        
        if analysis_data.get("city"):
            key_info.append(f"🌍 Município: {analysis_data['city']}")
        
        if analysis_data.get("lotes"):
            total_items = sum(len(lote.get("items", [])) for lote in analysis_data["lotes"])
            key_info.append(f"📦 Itens: {total_items}")
        
        if key_info:
            summary_parts.append("🔍 INFORMAÇÕES PRINCIPAIS:\n" + "\n".join(key_info))
    
    # Add link to full analysis
    if markdown_link:
        summary_parts.append(f"📋 Análise completa: {markdown_link}")
    
    return "\n\n".join(summary_parts)


if __name__ == '__main__':
    # Example Usage: python -m utils.notion_utils
    # Ensure .env file has NOTION_TOKEN="secret_..."
    # from dotenv import load_dotenv
    # load_dotenv()

    print("Attempting to initialize Notion client...")
    try:
        token = initialize_notion_client()
        print(f"Notion client initialized. Token: {token[:5]}...")
    except ValueError as e:
        print(f"Error: {e}")
        exit(1)

    # Example DB ID for testing - replace with your actual DB ID
    # TEST_DB_ID = "your_actual_notion_database_id_here" 
    # TENDER_ID_PROP_NAME = "ID Licitação" # Or whatever your ID property is named

    # if TEST_DB_ID != "your_actual_notion_database_id_here":
    #     print(f"\n--- Testing get_existing_tender_ids from {TEST_DB_ID} ---")
    #     try:
    #         existing_ids = get_existing_tender_ids(TEST_DB_ID, tender_id_property_name=TENDER_ID_PROP_NAME)
    #         print(f"Found {len(existing_ids)} IDs: {existing_ids if existing_ids else 'None found or DB empty/misconfigured.'}")
    #     except NotionAPIError as e:
    #         print(f"Notion API Error: {e}")
    #     except Exception as e:
    #         print(f"An unexpected error occurred: {e}")

    #     print(f"\n--- Testing create_tender_page in {TEST_DB_ID} ---")
    #     test_tender_id = f"TEST-UTIL-{datetime.now().strftime('%Y%m%d%H%M%S')}"
    #     try:
    #         page = create_tender_page(
    #             database_id=TEST_DB_ID,
    #             tender_id=test_tender_id,
    #             title="Test Page via Script @ " + datetime.now().strftime('%H:%M'),
    #             source_url="http://example.com/source",
    #             ai_summary="This is an AI summary for the test page.",
    #             company_id="TESTCO",
    #             gdrive_link="http://example.com/gdrive",
    #             status="Em Análise"
    #         )
    #         print(f"Page created successfully! ID: {page.get('id')}, URL: {page.get('url')}")
    #     except NotionAPIError as e:
    #         print(f"Notion API Error: {e}")
    #     except Exception as e:
    #         print(f"An unexpected error occurred: {e}")
    # else:
    #     print("\nSkipping Notion API tests: TEST_DB_ID not set in script.")
    
    print("\nNotion utils script finished.")

