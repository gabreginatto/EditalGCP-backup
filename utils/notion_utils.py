import os
import requests
import json
import re
from datetime import datetime
from typing import Dict, Optional, Any
import vertexai
from vertexai.generative_models import GenerativeModel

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

def parse_markdown_fields(markdown_content: str, zip_filename: Optional[str] = None) -> Dict[str, str]:
    """
    Parse the analysis markdown to extract key information for Notion fields.
    
    This function looks for structured fields in the markdown content:
    - **Processo** (process ID code)
    - **Organização** (organization/company name)
    - **Cidade** (city or location)
    - **Objeto** (object/title of procurement)
    - **Data de Abertura** (opening date)
    
    Args:
        markdown_content: Full markdown content from analyzer
        zip_filename: Optional ZIP filename to extract process ID as fallback
        
    Returns:
        Dictionary with extracted fields
    """
    data = {}
    
    # Extract basic information with multiple patterns
    processo_patterns = [
        r'\*\*Processo:\*\* (.+)',
        r'processo de licitação (.+?) da',
        r'Processo número (.+?)(?:\s|$)',
        r'CPLI[:\s]+(.+?)(?:\s|$)',
        r'PE[:\s-]*(\d+/\d+)',
        r'LS[:\s-]*(\d+/\d+)',
        r'LICITAÇÃO\s+(?:SANEAGO|SANEPAR|COPASA|CAGECE|CESAN|COMPESA)\s+Nº\s*(\d+[\w\-/]*\d+)',
        r'(\d{4,5}[/-]\d{4})',  # Pattern like 17170-2022 or 17170/2022
    ]
    
    processo_found = False
    extracted_processo = None
    for pattern in processo_patterns:
        match = re.search(pattern, markdown_content, re.IGNORECASE)
        if match:
            processo = match.group(1).strip()
            # Skip if it's a template placeholder
            if not ("_" in processo or "Não especificado" in processo):
                data['Processo'] = processo
                extracted_processo = processo
                processo_found = True
                break
    
    # Smart fallback: Use filename if content process doesn't match expected ZIP pattern
    if zip_filename:
        # Extract expected process ID from ZIP filename
        expected_processo = None
        filename_patterns = [
            r'([A-Z]+)_(\d{4,5}[/-]\d{4})',  # SANEAGO_17170-2022
            r'([A-Z]+)_.*?(\d{4,5}[/-]\d{4})',  # Any format with process in middle
            r'([A-Z]+)_.*?_(\d{10,})\.zip',  # COPASA_ANEXOS_ONLY_CONJUNTOS_MOTOBOMBAS_0520250090.zip (10+ digits)
            r'([A-Z]+)_.*?PE[_-]?(\d+)[_-].*\.zip',  # SANEPAR_*_PE_1322_* format
            r'([A-Z]+)_.*?(\d{3,4})\.zip',  # Generic 3-4 digit process numbers
        ]
        
        for pattern in filename_patterns:
            match = re.search(pattern, zip_filename, re.IGNORECASE)
            if match and len(match.groups()) >= 2:
                company = match.group(1)
                expected_processo = match.group(2)
                break
        
        # Use fallback if: 1) No process found, or 2) Found process doesn't match filename expectation
        if expected_processo:
            if not processo_found:
                data['Processo'] = expected_processo
                print(f"🔄 Fallback: No process found in content, using '{expected_processo}' from filename '{zip_filename}'")
            elif extracted_processo and expected_processo != extracted_processo:
                # Always prefer the filename-based process for primary identification
                data['Processo'] = expected_processo
                print(f"🔄 Smart Fallback: Content had '{extracted_processo}', but using primary process '{expected_processo}' from filename '{zip_filename}'")
    
    # Legacy fallback for cases where no pattern match above
    elif not processo_found and zip_filename:
        filename_patterns = [
            r'([A-Z]+)_(\d{4,5}[/-]\d{4})',  # SANEAGO_17170-2022
            r'([A-Z]+)_.*?(\d{4,5}[/-]\d{4})',  # Any format with process in middle
            r'([A-Z]+)_.*?_(\d{10,})\.zip',  # COPASA_ANEXOS_ONLY_CONJUNTOS_MOTOBOMBAS_0520250090.zip (10+ digits)
            r'([A-Z]+)_.*?PE[_-]?(\d+)[_-].*\.zip',  # SANEPAR_*_PE_1322_* format
            r'([A-Z]+)_.*?(\d{3,4})\.zip',  # Generic 3-4 digit process numbers
        ]
        
        for pattern in filename_patterns:
            match = re.search(pattern, zip_filename, re.IGNORECASE)
            if match:
                if len(match.groups()) >= 2:
                    # Extract process ID from filename
                    company = match.group(1)
                    process_id = match.group(2)
                    data['Processo'] = process_id
                    print(f"🔄 Fallback: Extracted process '{process_id}' from filename '{zip_filename}'")
                    break
    
    # Extract organization
    org_patterns = [
        r'\*\*Organização:\*\* (.+)',
        r'\*\*Empresa:\*\* (.+)',
        r'\*\*Órgão:\*\* (.+)',
        r'Company: (.+)',
        r'Companhia[:\s]+(.+?)(?:\s|$)'
    ]
    
    for pattern in org_patterns:
        match = re.search(pattern, markdown_content, re.IGNORECASE)
        if match:
            data['Organização'] = match.group(1).strip()
            break
    
    # Extract city/municipality with smart filtering
    cidade_patterns = [
        r'\*\*Cidade:\*\* (.+)',
        r'\*\*Município:\*\* (.+)',
        r'## 1\. Cidade/Município\s*\*\s*(.+?)\s*\(',
        r'(?:sede|matriz|localizada?)\s+em\s+([A-Za-zÀ-ÿ\s]+)',
        r'([A-Za-zÀ-ÿ\s]+)\s*[-/]\s*[A-Z]{2}',
        r'Município\s+de\s+([A-Za-zÀ-ÿ\s]+)'
    ]
    
    for pattern in cidade_patterns:
        match = re.search(pattern, markdown_content, re.IGNORECASE | re.MULTILINE)
        if match:
            cidade_text = match.group(1).strip()
            # Filter out common Brazilian states
            brazilian_states = ['Paraná', 'São Paulo', 'Rio de Janeiro', 'Minas Gerais', 'Bahia', 'Goiás', 'Ceará', 'Pernambuco', 'Amazonas']
            if cidade_text not in brazilian_states and len(cidade_text) > 2:
                data['Cidade'] = cidade_text
                break
    
    # Extract object/title
    objeto_patterns = [
        r'\*\*Objeto:\*\* (.+)',
        r'## Objeto da Licitação\s*\*\s*(.+?)(?:\s*\(|$)',
        r'## 3\. Objeto da Licitação\s*\*\s*(.+?)(?:##|$)',
        r'Title: (.+)',
        r'Título[:\s]+(.+?)(?:\s|$)'
    ]
    
    for pattern in objeto_patterns:
        match = re.search(pattern, markdown_content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        if match:
            titulo = match.group(1).strip()
            # Clean up the title
            titulo = titulo.replace('*', '').replace('\n', ' ').strip()
            if len(titulo) > 100:
                titulo = titulo[:97] + "..."
            data['Objeto'] = titulo
            break
    
    # Extract opening date
    date_patterns = [
        r'\*\*Data de Abertura:\*\* (.+)',
        r'Data de abertura[:\s]+(.+?)(?:\s|$)',
        r'Abertura[:\s]+(.+?)(?:\s|$)',
        r'(\d{1,2}/\d{1,2}/\d{4})'  # Any date format
    ]
    
    for pattern in date_patterns:
        match = re.search(pattern, markdown_content, re.IGNORECASE)
        if match:
            data['Data de Abertura'] = match.group(1).strip()
            break
    
    # Extract estimated total value
    valor_patterns = [
        r'\*\*Valor Total Estimado:\*\* (R\$\s*[\d.,]+)',
        r'Valor Total Estimado[:\s]+(R\$\s*[\d.,]+)',
        r'Valor estimado[:\s]+(R\$\s*[\d.,]+)',
        r'## INFORMAÇÕES FINANCEIRAS.*?\*\*Valor Total Estimado:\*\* (R\$\s*[\d.,]+)',
        r'estimated_total_value["\s:]+(["\']R\$\s*[\d.,]+["\'])',
    ]
    
    for pattern in valor_patterns:
        match = re.search(pattern, markdown_content, re.IGNORECASE | re.MULTILINE | re.DOTALL)
        if match:
            valor = match.group(1).strip()
            # Clean up the value format
            valor = valor.replace('"', '').replace("'", '').strip()
            data['Valor'] = valor
            break
    
    return data

def generate_resumo_ai(markdown_content: str, use_ai: bool = True, project_id: str = "editalgcp") -> str:
    """
    Generate a concise "Resumo AI" summary of the tender's products or scope.
    
    Args:
        markdown_content: Full markdown content from analyzer
        use_ai: Whether to use AI model for summary generation
        project_id: Google Cloud project ID for Vertex AI
        
    Returns:
        Concise summary (max 300 characters)
    """
    if use_ai:
        try:
            # Initialize Vertex AI
            vertexai.init(project=project_id, location="us-central1")
            model = GenerativeModel("gemini-2.0-flash-001")
            
            prompt = f"""
            Analise este documento de licitação e gere um resumo CONCISO (máximo 280 caracteres) focado nos PRODUTOS/SERVIÇOS sendo adquiridos.
            
            FORMATO OBRIGATÓRIO:
            "Licitação para [produto principal] - [quantidade/características técnicas principais]"
            
            EXEMPLOS:
            - "Licitação para hidrômetros velocimétricos - 500 unidades DN 25/40/50, transmissão magnética"
            - "Licitação para reagentes químicos - 1200 unidades ácidos, sais e soluções para laboratório"
            - "Licitação para equipamentos elétricos - transformadores, cabos e materiais de distribuição"
            
            INSTRUÇÕES:
            1. Identifique o produto/serviço principal
            2. Inclua quantidades se disponíveis
            3. Mencione características técnicas importantes
            4. Mantenha SEMPRE abaixo de 280 caracteres
            
            DOCUMENTO:
            {markdown_content[:4000]}
            
            RESPONDA APENAS com o resumo no formato especificado:
            """
            
            response = model.generate_content(
                prompt,
                generation_config={
                    "max_output_tokens": 100,
                    "temperature": 0.1,
                }
            )
            
            if hasattr(response, 'text') and response.text:
                summary = response.text.strip()
                # Clean up any quotes or formatting
                summary = summary.replace('"', '').replace("'", '').strip()
                # Ensure it's under 300 characters
                if len(summary) > 300:
                    summary = summary[:297] + "..."
                return summary
                
        except Exception as e:
            print(f"AI summary generation failed: {e}")
            # Fall back to rule-based approach
            pass
    
    # Fallback: Rule-based summary generation
    return generate_fallback_summary(markdown_content)

def extract_core_object_title(resumo_ai: str) -> str:
    """
    Extract a concise 4-5 word title from the Resumo AI focusing on the actual products.
    
    Args:
        resumo_ai: The full Resumo AI text
        
    Returns:
        Concise 4-5 word title (e.g., "Bomba submersível centrífuga", "Hidrômetros velocimétricos")
    """
    if not resumo_ai:
        return "Objeto não especificado"
    
    # Remove common administrative words
    exclude_words = {
        'licitação', 'para', 'registro', 'de', 'preços', 'aquisição', 'contratação', 
        'fornecimento', 'serviços', 'com', 'em', 'da', 'do', 'das', 'dos', 'na', 'no',
        'unidades', 'itens', 'peças', 'processo', 'edital', '-', 'e', 'ou', 'a', 'o'
    }
    
    # Extract product-focused keywords using common patterns
    product_patterns = [
        # Specific equipment patterns
        r'(?:conjunto\s+)?(?:moto)?bomba[s]?\s+(?:submersível|centrífuga|anfíbia)?',
        r'hidrômetro[s]?\s+(?:velocimétrico[s]?)?',
        r'reagente[s]?\s+(?:químico[s]?|diverse[s]?|laboratório)?',
        r'equipamento[s]?\s+(?:elétrico[s]?|proteção|respiratório[s]?)?',
        r'material[ais]?\s+(?:construção|elétrico[s]?|hidráulico[s]?)?',
        r'tubos?\s+(?:pvc|ferro|aço|polietileno)?',
        r'válvula[s]?\s+(?:gaveta|borboleta|redutora)?',
        r'motores?\s+(?:elétrico[s]?|indução)?',
        r'transformador[es]?',
        r'cabo[s]?\s+(?:elétrico[s]?|alimentação)?',
        r'filtro[s]?',
        r'sensor[es]?',
        r'medidor[es]?\s+(?:vazão)?'
    ]
    
    # Look for product patterns first
    for pattern in product_patterns:
        matches = re.findall(pattern, resumo_ai, re.IGNORECASE)
        if matches:
            # Clean and return the first match
            product = matches[0].strip()
            # Capitalize first letter of each word
            product = ' '.join(word.capitalize() for word in product.split())
            return product
    
    # Fallback: Extract meaningful words and limit to 4-5 words
    words = re.findall(r'\b\w+\b', resumo_ai.lower())
    meaningful_words = []
    
    for word in words:
        if (len(word) > 3 and 
            word not in exclude_words and 
            not word.isdigit() and
            len(meaningful_words) < 5):
            meaningful_words.append(word.capitalize())
    
    if meaningful_words:
        return ' '.join(meaningful_words[:4])  # Limit to 4 words max
    
    return "Produtos diversos"

def generate_fallback_summary(markdown_content: str) -> str:
    """
    Generate summary using rule-based approach when AI is not available.
    
    Args:
        markdown_content: Full markdown content
        
    Returns:
        Generated summary string
    """
    # Extract key product information from tables and sections
    products = []
    quantities = []
    
    # Look for common procurement terms
    product_patterns = [
        r'hidrômetro[s]?',
        r'reagente[s]?',
        r'equipamento[s]?',
        r'material[ais]?',
        r'serviço[s]?',
        r'fornecimento',
        r'aquisição'
    ]
    
    for pattern in product_patterns:
        matches = re.findall(pattern, markdown_content, re.IGNORECASE)
        if matches:
            products.extend(matches)
    
    # Extract quantities
    qty_patterns = [
        r'(\d+)\s*(?:unidades?|itens?|peças?)',
        r'Total.*?(\d+)',
        r'quantidade.*?(\d+)'
    ]
    
    for pattern in qty_patterns:
        matches = re.findall(pattern, markdown_content, re.IGNORECASE)
        if matches:
            quantities.extend(matches)
    
    # Build summary
    if products:
        main_product = products[0].lower()
        if quantities:
            qty = quantities[0]
            summary = f"Licitação para {main_product} - {qty} unidades com especificações técnicas"
        else:
            summary = f"Licitação para {main_product} com especificações técnicas detalhadas"
    else:
        # Generic fallback
        summary = "Licitação para produtos/serviços conforme especificações técnicas"
    
    # Ensure length limit
    if len(summary) > 300:
        summary = summary[:297] + "..."
    
    return summary

def determine_notion_database(company_name: str) -> str:
    """
    Determine the correct Notion database ID based on company.
    
    Args:
        company_name: Company identifier (e.g., "SANEAGO", "COPASA-TUBOS")
        
    Returns:
        Notion database ID
        
    Raises:
        ValueError: If database ID not found for company
    """
    # Extract base company for environment variable lookup (handles COPASA-TUBOS -> COPASA)
    base_company = company_name.split('-')[0] if '-' in company_name else company_name
    db_env_var = f"{base_company.upper()}_NOTION_DB_ID"
    database_id = os.getenv(db_env_var)
    
    if not database_id:
        # Fall back to default database
        database_id = os.getenv("NOTION_DATABASE_ID")
    
    if not database_id:
        raise ValueError(f"Notion database ID not found. Set {db_env_var} or NOTION_DATABASE_ID environment variable. Base company: {base_company}")
    
    return database_id

def create_notion_entry(
    md_path: str,
    zip_link: str,
    md_link: str,
    source_url: Optional[str] = None,
    company_name: Optional[str] = None,
    database_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Create a complete Notion database entry from analysis results.
    
    This function:
    1. Parses the markdown for key fields (Processo, Organização, Cidade, Objeto, Data de Abertura)
    2. Generates a short "Resumo AI" summary using AI or fallback logic
    3. Identifies the correct Notion database for the company
    4. Maps fields to Notion properties
    5. Creates the Notion page entry
    6. Returns structured result with links and field info
    
    Args:
        md_path: Path to the markdown analysis file
        zip_link: Direct link to ZIP file in Google Drive
        md_link: Direct link to markdown file in Google Drive
        source_url: Original tender source URL (optional)
        company_name: Company identifier (defaults to COMPANY_NAME env var)
        database_id: Notion database ID (auto-determined if not provided)
        
    Returns:
        Dictionary containing:
        - notion_url: URL of the newly created Notion page
        - fields: Dictionary of parsed fields (Processo, Organização, etc.)
        - resumo_ai: Generated summary text
        - status: Success/error status
        - log: Additional log information
        
    Raises:
        FileNotFoundError: If markdown file doesn't exist
        NotionAPIError: If Notion API calls fail
        ValueError: If required configuration is missing
    """
    if not os.path.exists(md_path):
        raise FileNotFoundError(f"Markdown file not found: {md_path}")
    
    try:
        # Step 1: Read and parse markdown content
        with open(md_path, 'r', encoding='utf-8') as f:
            markdown_content = f.read()
        
        # Step 2: Parse key fields from markdown
        # Extract ZIP filename from the markdown file path for fallback process ID extraction
        from pathlib import Path
        md_filename = Path(md_path).name
        # Try to extract original ZIP name from markdown filename patterns
        zip_filename = None
        if "_detailed.md" in md_filename:
            # Extract base name from detailed markdown file
            # e.g., "Saneago_17170-2022_20250620_162703_detailed.md" -> "Saneago_17170-2022"
            base_name = md_filename.replace("_detailed.md", "").split("_20")[0]
            zip_filename = f"{base_name}.zip"
        elif "_analysis.md" in md_filename:
            base_name = md_filename.replace("_analysis.md", "").split("_20")[0]
            zip_filename = f"{base_name}.zip"
        
        fields = parse_markdown_fields(markdown_content, zip_filename)
        
        # Step 3: Generate Resumo AI summary
        resumo_ai = generate_resumo_ai(markdown_content, use_ai=True)
        
        # Step 3.5: Extract concise object title from Resumo AI
        object_title = extract_core_object_title(resumo_ai)
        
        # Step 4: Determine company and database
        if not company_name:
            # Try to infer from markdown path or fields
            md_path_upper = md_path.upper()
            if "COPASA" in md_path_upper:
                company_name = "COPASA"
            elif "SANEPAR" in md_path_upper:
                company_name = "SANEPAR"
            elif "SANEAGO" in md_path_upper:
                company_name = "SANEAGO"
            elif "COMPESA" in md_path_upper:
                company_name = "COMPESA"
            elif "CAGECE" in md_path_upper:
                company_name = "CAGECE"
            elif "CESAN" in md_path_upper:
                company_name = "CESAN"
            else:
                # Try to extract from fields
                company_name = fields.get("Organização", "").split()[0] if fields.get("Organização") else None
            if not company_name:
                raise ValueError("company_name not provided and cannot be determined from context")
        
        if not database_id:
            database_id = determine_notion_database(company_name)
        
        if not source_url:
            source_url = "https://example.com/source"  # Default placeholder
        
        # Step 5: Prepare Notion properties
        # Create unique page title using process and base company (COPASA-TUBOS -> COPASA)
        base_company = company_name.split('-')[0] if '-' in company_name else company_name
        processo = fields.get("Processo", "UNKNOWN")
        page_title = f"{base_company}_{processo}"
        
        # Map fields to Notion properties using correct schema
        additional_properties = {}
        
        if fields.get("Cidade"):
            additional_properties["Município"] = {"rich_text": [{"text": {"content": fields["Cidade"]}}]}
        
        if fields.get("Processo"):
            additional_properties["Processo/Edital"] = {"rich_text": [{"text": {"content": fields["Processo"]}}]}
        
        # Note: Schema doesn't have "Data de Abertura" field, so we skip it
        # The date will be captured in Data Descoberta instead
        
        # Add analysis link
        additional_properties["Link Análise"] = {"url": md_link}
        
        # Add Valor da Licitação if available
        if fields.get("Valor"):
            additional_properties["Valor da Licitação"] = {"rich_text": [{"text": {"content": fields["Valor"]}}]}
        
        # Step 6: Create Notion page
        token = initialize_notion_client()
        headers = _get_headers(token)
        url = f"{NOTION_API_URL}/pages"
        
        properties = {
            "Name": {"title": [{"text": {"content": page_title}}]},
            "Título (Objeto)": {"rich_text": [{"text": {"content": object_title}}]},
            "URL Fonte": {"url": source_url},
            "Status": {"rich_text": [{"text": {"content": "Novo"}}]},
            "Data Descoberta": {"date": {"start": datetime.utcnow().isoformat()[:10]}},  # Date only format
            "Resumo AI": {"rich_text": [{"text": {"content": resumo_ai[:2000]}}]},  # Notion limit
            "Link Drive": {"url": zip_link},
            "Empresa (ID)": {"rich_text": [{"text": {"content": base_company}}]}
        }
        
        # Add additional properties
        properties.update(additional_properties)
        
        page_data = {
            "parent": {"database_id": database_id},
            "properties": properties,
        }
        
        response = requests.post(url, headers=headers, json=page_data)
        response.raise_for_status()
        notion_response = response.json()
        
        # Step 7: Return structured result
        return {
            "notion_url": notion_response.get("url"),
            "fields": fields,
            "resumo_ai": resumo_ai,
            "status": "SUCCESS",
            "log": f"Created Notion page with ID: {notion_response.get('id')}",
            "page_id": notion_response.get("id")
        }
        
    except requests.exceptions.RequestException as e:
        error_msg = f"Notion API error: {e}"
        if hasattr(e, 'response') and e.response:
            error_msg += f" Response: {e.response.text}"
        return {
            "notion_url": None,
            "fields": fields if 'fields' in locals() else {},
            "resumo_ai": resumo_ai if 'resumo_ai' in locals() else "",
            "status": "ERROR",
            "log": error_msg
        }
    except Exception as e:
        return {
            "notion_url": None,
            "fields": fields if 'fields' in locals() else {},
            "resumo_ai": resumo_ai if 'resumo_ai' in locals() else "",
            "status": "ERROR",
            "log": f"Unexpected error: {str(e)}"
        }

# Legacy functions for backward compatibility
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

        try:
            response = requests.post(url, headers=headers, json=payload)
            response.raise_for_status()  # Raises HTTPError for bad responses (4XX or 5XX)
            data = response.json()
        except requests.exceptions.RequestException as e:
            raise NotionAPIError(f"Failed to query Notion database {database_id}: {e}") from e
        except json.JSONDecodeError as e:
             raise NotionAPIError(f"Failed to parse JSON response from Notion API for database {database_id}: {e}. Response text: {response.text}") from e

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
    additional_properties: dict | None = None
) -> dict:
    """
    Creates a new page in a Notion database for a tender.

    Args:
        database_id: The ID of the Notion database where the page will be created.
        tender_id: The unique identifier for the tender (e.g., 'SANEAGO-123/2024').
        title: The title or object of the tender.
        source_url: The URL where the tender was found.
        downloaded_zip_path: Local path to the downloaded ZIP file (kept for potential future use, not directly sent to Notion).
        ai_summary: AI-generated summary of the tender document.
        status: The current status of the tender (e.g., 'Novo', 'Em Análise', 'Arquivado').
        company_id: The ID of the company associated with the tender.
        gdrive_link: The shareable Google Drive link for the tender documents.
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

    if company_id:
        properties["Empresa (ID)"] = {"rich_text": [{"text": {"content": company_id}}]} 
    
    if ai_summary:
        summary_content = ai_summary[:2000] # Notion API limit
        properties["Resumo AI"] = {"rich_text": [{"text": {"content": summary_content}}]} 

    if gdrive_link:
        properties["Link Drive"] = {"url": gdrive_link} 

    if additional_properties:
        properties.update(additional_properties)

    page_data = {
        "parent": {"database_id": database_id},
        "properties": properties,
    }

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
        raise NotionAPIError(f"Failed to parse JSON response when creating Notion page for tender {tender_id}. Response text: {response.text}") from e

# Legacy extraction functions - kept for compatibility
def extract_markdown_data(markdown_path: str) -> dict:
    """Legacy function for backward compatibility. Use parse_markdown_fields() instead."""
    with open(markdown_path, 'r', encoding='utf-8') as f:
        content = f.read()
    # Extract ZIP filename for fallback
    from pathlib import Path
    md_filename = Path(markdown_path).name
    zip_filename = None
    if "_detailed.md" in md_filename:
        base_name = md_filename.replace("_detailed.md", "").split("_20")[0]
        zip_filename = f"{base_name}.zip"
    elif "_analysis.md" in md_filename:
        base_name = md_filename.replace("_analysis.md", "").split("_20")[0]
        zip_filename = f"{base_name}.zip"
    return parse_markdown_fields(content, zip_filename)

def extract_data_with_ai(markdown_content: str, project_id: str = "editalgcp") -> dict:
    """Legacy function for backward compatibility."""
    fields = parse_markdown_fields(markdown_content, None)  # No filename available for this function
    resumo = generate_resumo_ai(markdown_content, use_ai=True, project_id=project_id)
    
    return {
        'titulo': fields.get('Objeto', 'Título não especificado'),
        'municipio': fields.get('Cidade', ''),
        'resumo_ai': resumo,
        'processo': fields.get('Processo', ''),
        'valor_licitacao': 'Valor não especificado'
    }

def create_tender_entry_from_analysis(
    markdown_path: str,
    zip_link: str,
    markdown_link: str,
    source_url: str,
    company_id: str,
    tender_id: str,
    database_id: str = "2110e84fecbd80c59835d0d6cc2e7b80"
) -> dict:
    """Legacy function for backward compatibility. Use create_notion_entry() instead."""
    # Extract base company for proper handling (COPASA-TUBOS -> COPASA)
    base_company = company_id.split('-')[0] if '-' in company_id else company_id
    return create_notion_entry(
        md_path=markdown_path,
        zip_link=zip_link,
        md_link=markdown_link,
        source_url=source_url,
        company_name=base_company,
        database_id=database_id
    )

if __name__ == '__main__':
    # Example Usage: python -m utils.notion_utils
    # Ensure .env file has NOTION_TOKEN="secret_..."
    
    print("Attempting to initialize Notion client...")
    try:
        token = initialize_notion_client()
        print(f"Notion client initialized. Token: {token[:5]}...")
    except ValueError as e:
        print(f"Error: {e}")
        exit(1)
    
    print("\nNotion utils script finished.")