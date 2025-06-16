import os
import requests
import json
import re
from datetime import datetime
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

def extract_markdown_data(markdown_path: str) -> dict:
    """
    Extract structured data from EditalAnalyzer markdown file.
    
    Args:
        markdown_path: Path to the markdown analysis file
        
    Returns:
        Dictionary with extracted data for Notion fields
    """
    try:
        with open(markdown_path, 'r', encoding='utf-8') as f:
            content = f.read()
        
        data = {}
        
        # Extract basic information with multiple patterns
        processo_match = re.search(r'\*\*Processo:\*\* (.+)', content) or re.search(r'processo de licitação (.+?) da', content, re.IGNORECASE)
        if processo_match:
            data['processo'] = processo_match.group(1).strip()
        
        # Smart city/municipality extraction (prioritize cities over states)
        cidade_match = (re.search(r'\*\*Cidade:\*\* (.+)', content) or 
                       re.search(r'## 1\. Cidade/Município\s*\*\s*(.+?)\s*\(', content, re.MULTILINE))
        
        if cidade_match and hasattr(cidade_match, 'group') and cidade_match.group(1):
            municipio_text = cidade_match.group(1).strip()
            
            # Extract city from "City (STATE)" or "City - STATE" patterns
            city_state_match = re.search(r'([A-Za-zÀ-ÿ\s]+?)(?:\s*[\(\-]\s*[A-Za-zÀ-ÿ]+|$)', municipio_text)
            if city_state_match:
                city = city_state_match.group(1).strip()
                # Avoid common states as cities
                brazilian_states = ['Paraná', 'São Paulo', 'Rio de Janeiro', 'Minas Gerais', 'Bahia', 'Goiás', 'Ceará', 'Pernambuco', 'Amazonas']
                if city not in brazilian_states:
                    data['municipio'] = city
                else:
                    # If only state found, try to find a city mentioned elsewhere
                    city_patterns = [
                        r'(?:sede|matriz|localizada?)\s+em\s+([A-Za-zÀ-ÿ\s]+)',
                        r'([A-Za-zÀ-ÿ\s]+)\s*[-/]\s*[A-Z]{2}',  # City - ST pattern
                        r'Município\s+de\s+([A-Za-zÀ-ÿ\s]+)'
                    ]
                    for pattern in city_patterns:
                        city_search = re.search(pattern, content, re.IGNORECASE)
                        if city_search:
                            potential_city = city_search.group(1).strip()
                            if potential_city not in brazilian_states:
                                data['municipio'] = potential_city
                                break
                    else:
                        data['municipio'] = municipio_text  # Fallback to original
            else:
                data['municipio'] = municipio_text
        
        # Try multiple patterns for object/title
        objeto_match = (re.search(r'\*\*Objeto:\*\* (.+)', content) or
                       re.search(r'## 3\. Objeto da Licitação\s*\*\s*(.+?)(?:\s*\(|$)', content, re.MULTILINE | re.DOTALL))
        if objeto_match:
            titulo = objeto_match.group(1).strip()
            # Clean up the title
            titulo = titulo.replace('*', '').replace('\n', ' ').strip()
            if len(titulo) > 100:
                titulo = titulo[:97] + "..."
            data['titulo'] = titulo
        
        organizacao_match = re.search(r'\*\*Organização:\*\* (.+)', content)
        if organizacao_match:
            data['organizacao'] = organizacao_match.group(1).strip()
        
        # Extract financial information
        valor_matches = re.findall(r'R\$\s*[\d.,]+', content)
        if valor_matches:
            data['valor_licitacao'] = valor_matches[0]
        else:
            data['valor_licitacao'] = "Valor não especificado"
        
        # Extract products for summary generation - get the most relevant sections
        produtos_sections = []
        
        # Try to get object description first
        object_section = re.search(r'## 3\. Objeto da Licitação(.*?)(?=##|$)', content, re.DOTALL)
        if object_section:
            produtos_sections.append(object_section.group(1).strip())
        
        # Then technical specifications
        tech_section = re.search(r'## 4\. Especificações Técnicas(.*?)(?=##|$)', content, re.DOTALL)
        if tech_section:
            produtos_sections.append(tech_section.group(1).strip())
        
        # And lotes table
        lotes_section = re.search(r'## 10\. Lotes e Itens(.*?)(?=##|$)', content, re.DOTALL)
        if lotes_section:
            produtos_sections.append(lotes_section.group(1).strip())
        
        # Combine all sections for better context
        if produtos_sections:
            data['produtos_content'] = '\n\n'.join(produtos_sections)
        else:
            # Fallback to any content that mentions products or specifications
            fallback = re.search(r'(hidrômetro|produto|aquisição|especificação).*', content, re.IGNORECASE | re.DOTALL)
            data['produtos_content'] = fallback.group(0)[:2000] if fallback else content[:1000]
        
        return data
        
    except Exception as e:
        print(f"Error extracting markdown data: {e}")
        return {}

def extract_data_with_ai(markdown_content: str, project_id: str = "editalgcp") -> dict:
    """
    Use AI to extract structured data from markdown content including título, município, and generate ResumoAI.
    
    Args:
        markdown_content: Full markdown content from EditalAnalyzer
        project_id: Google Cloud project ID
        
    Returns:
        Dictionary with extracted data: título, município, resumo_ai, processo, valor_licitacao
    """
    try:
        # Initialize Vertex AI
        vertexai.init(project=project_id, location="us-central1")
        model = GenerativeModel("gemini-2.0-flash-001")
        
        prompt = f"""
        Analise este documento de licitação e extraia as seguintes informações em formato JSON:

        FORMATO DE RESPOSTA (JSON):
        {{
            "titulo": "objeto principal da licitação (máximo 100 caracteres)",
            "municipio": "cidade onde será executado o projeto",
            "resumo_ai": "resumo detalhado focado no produto/serviço (máximo 300 caracteres)",
            "processo": "número do processo (ex: PE 1345/25)",
            "valor_licitacao": "valor em R$ se encontrado"
        }}

        INSTRUÇÕES ESPECÍFICAS:
        1. TÍTULO: Extraia o objeto principal da licitação de forma clara e concisa
        2. MUNICÍPIO: Procure por cidade/município no documento. Evite estados e foque em nomes de cidades brasileiras. Se encontrar informações sobre endereços, extraia apenas o nome da cidade.
        3. RESUMO_AI: Foque no produto/serviço sendo adquirido com especificações técnicas importantes
        4. PROCESSO: Identifique APENAS números de processo (ex: PE 142/2024, 2025/12345). IGNORE termos como "CONSOLIDATED_BUDGET", "GENERAL", etc.
        5. VALOR: Procure por valores em R$ no documento

        DOCUMENTO PARA ANALISAR:
        {markdown_content[:4000]}

        IMPORTANTE: Responda APENAS com o JSON válido, sem explicações adicionais.
        """
        
        response = model.generate_content(
            prompt,
            generation_config={
                "max_output_tokens": 300,
                "temperature": 0.1,
            }
        )
        
        if hasattr(response, 'text'):
            import json
            try:
                # Clean up the response and parse JSON
                json_text = response.text.strip()
                if json_text.startswith('```json'):
                    json_text = json_text.replace('```json', '').replace('```', '').strip()
                
                extracted_data = json.loads(json_text)
                
                # Validate and clean the extracted data
                result = {
                    'titulo': extracted_data.get('titulo', 'Título não especificado')[:100],
                    'municipio': extracted_data.get('municipio', ''),
                    'resumo_ai': extracted_data.get('resumo_ai', 'Resumo não disponível')[:300],
                    'processo': extracted_data.get('processo', ''),
                    'valor_licitacao': extracted_data.get('valor_licitacao', 'Valor não especificado')
                }
                
                return result
                
            except json.JSONDecodeError as e:
                print(f"Error parsing AI response as JSON: {e}")
                print(f"AI Response: {response.text}")
                return generate_fallback_data(markdown_content)
        else:
            return generate_fallback_data(markdown_content)
            
    except Exception as e:
        print(f"Error in AI extraction: {e}")
        return generate_fallback_data(markdown_content)

def generate_fallback_data(markdown_content: str) -> dict:
    """Fallback extraction using regex patterns."""
    data = {}
    
    # Try to extract título from object section
    objeto_match = re.search(r'## Objeto da Licitação\s*\*\s*(.+?)(?:\s*\(|$)', markdown_content, re.MULTILINE | re.DOTALL)
    if objeto_match:
        titulo = objeto_match.group(1).strip().replace('*', '').replace('\n', ' ')
        data['titulo'] = titulo[:100] if len(titulo) > 100 else titulo
    else:
        data['titulo'] = 'Título não especificado'
    
    # Try to extract município
    cidade_match = re.search(r'## Cidade/Município.*?Priorização:\*\*\s*(.+?),', markdown_content, re.DOTALL)
    if not cidade_match:
        cidade_match = re.search(r'\*\s*(.+?)\s*\(.*Anexo', markdown_content)
    if cidade_match:
        data['municipio'] = cidade_match.group(1).strip()
    else:
        data['municipio'] = ''
    
    # Try to extract processo
    processo_match = re.search(r'(PE\s*\d+/\d+)', markdown_content, re.IGNORECASE)
    if processo_match:
        data['processo'] = processo_match.group(1)
    else:
        data['processo'] = ''
    
    # Try to extract value
    valor_match = re.search(r'R\$\s*[\d.,]+', markdown_content)
    if valor_match:
        data['valor_licitacao'] = valor_match.group(0)
    else:
        data['valor_licitacao'] = 'Valor não especificado'
    
    # Generate simple summary
    data['resumo_ai'] = f"Licitação para {data['titulo'][:50]}..." if data['titulo'] != 'Título não especificado' else 'Resumo não disponível'
    
    return data

def generate_product_summary(produtos_content: str, project_id: str = "editalgcp") -> str:
    """
    Generate a concise 200-character product summary using Vertex AI.
    
    Args:
        produtos_content: Content about products from markdown
        project_id: Google Cloud project ID
        
    Returns:
        Concise product summary (max 200 chars)
    """
    try:
        # Initialize Vertex AI
        vertexai.init(project=project_id, location="us-central1")
        model = GenerativeModel("gemini-2.0-flash-001")
        
        prompt = f"""
        Crie um resumo CONCISO (máximo 180 caracteres) focado nos PRODUTOS sendo adquiridos para uma licitação.
        
        FORMATO OBRIGATÓRIO:
        "Licitação para [produto principal] - [quantidade total] unidades - [características técnicas principais]"
        
        EXEMPLOS:
        - "Licitação para hidrômetros velocimétricos - 500 unidades - DN 25/40/50, transmissão magnética, R100"
        - "Licitação para reagentes químicos - 1200 unidades - ácidos, sais e soluções para laboratório"
        
        EXTRAIR DO CONTEÚDO:
        1. Produto principal (hidrômetro, reagente, equipamento, etc.)
        2. Quantidade total de unidades 
        3. Características técnicas mais importantes
        
        CONTEÚDO PARA ANALISAR:
        {produtos_content[:3000]}
        
        IMPORTANTE: Retorne APENAS o resumo no formato especificado, sem explicações adicionais.
        """
        
        response = model.generate_content(
            prompt,
            generation_config={
                "max_output_tokens": 100,
                "temperature": 0.1,
            }
        )
        
        if hasattr(response, 'text'):
            summary = response.text.strip()
            # Clean up any quotes or extra formatting
            summary = summary.replace('"', '').replace("'", '').strip()
            # Ensure it's under 200 characters
            if len(summary) > 200:
                summary = summary[:197] + "..."
            return summary
        else:
            return "Resumo não disponível"
            
    except Exception as e:
        print(f"Error generating product summary: {e}")
        return "Erro ao gerar resumo"

def create_tender_entry_from_analysis(
    markdown_path: str,
    zip_link: str,
    markdown_link: str,
    source_url: str,
    company_id: str,
    tender_id: str,
    database_id: str = "2110e84fecbd80c59835d0d6cc2e7b80"
) -> dict:
    """
    Create a complete Notion database entry from analysis results.
    
    Args:
        markdown_path: Path to the markdown analysis file
        zip_link: Direct link to ZIP file in Google Drive
        markdown_link: Direct link to markdown file in Google Drive
        source_url: Original tender source URL
        company_id: Company identifier (e.g., 'SANEPAR')
        tender_id: Tender identifier (e.g., '134625')
        database_id: Notion database ID
        
    Returns:
        Result dictionary with success status
    """
    try:
        # Read the full markdown content
        with open(markdown_path, 'r', encoding='utf-8') as f:
            markdown_content = f.read()
        
        # Use AI to extract all data including título, município, and ResumoAI
        ai_data = extract_data_with_ai(markdown_content)
        
        print(f"🤖 AI extracted data: {ai_data}")
        
        # Enhanced fallback logic for processo number and name creation
        processo_number = ai_data.get('processo')
        
        # Validate that processo contains at least one digit, if not use fallback
        import re
        if not processo_number or processo_number in ['', 'Processo não especificado'] or not re.search(r'\d', processo_number):
            if company_id == 'CAGECE':
                # For CAGECE, format as 2025/XXXXX based on tender_id
                if len(tender_id) == 5:  # e.g., "00668" -> "2025/00668"
                    processo_number = f"2025/{tender_id}"
                else:
                    processo_number = tender_id
            elif company_id == 'COPASA':
                # For COPASA, tender_id is already in correct format (e.g., "0520253054")
                processo_number = tender_id
            elif company_id == 'SANEPAR':
                # For SANEPAR, format as PE-XXXX/25 based on tender_id
                processo_number = f"PE-{tender_id}/25"
            elif company_id == 'CESAN':
                # For CESAN, tender_id is already formatted (e.g., "PREGÃO ELETRÔNICO PEL 142/2024")
                processo_number = tender_id
            elif company_id == 'SANEAGO':
                # For SANEAGO, format as LS-XXXX/YYYY based on tender_id (e.g., "17170/2022" -> "LS-17170/2022")
                processo_number = f"LS-{tender_id}"
            else:
                # Default fallback for other companies
                processo_number = tender_id
            
            print(f"🔧 Using fallback processo: {processo_number} (from tender_id: {tender_id})")
        
        # Create unique name using process number format: COMPANY_ProcessNumber
        name = f"{company_id}_{processo_number}"
        
        # Prepare additional properties with enhanced fallback
        additional_properties = {}
        
        if ai_data.get('municipio'):
            additional_properties["Município"] = {"rich_text": [{"text": {"content": ai_data['municipio']}}]}
        
        # Always add processo information (either from AI or fallback)
        additional_properties["Processo/Edital"] = {"rich_text": [{"text": {"content": processo_number}}]}
        
        if ai_data.get('valor_licitacao'):
            additional_properties["Valor da Licitação"] = {"rich_text": [{"text": {"content": ai_data['valor_licitacao']}}]}
        
        # Add analysis link
        additional_properties["Link Análise"] = {"url": markdown_link}
        
        # Create the page
        result = create_tender_page(
            database_id=database_id,
            tender_id=name,
            title=ai_data.get('titulo', 'Título não especificado'),
            source_url=source_url,
            ai_summary=ai_data.get('resumo_ai', 'Resumo não disponível'),
            status="Novo",
            company_id=company_id,
            gdrive_link=zip_link,
            additional_properties=additional_properties
        )
        
        print(f"✅ Notion entry created successfully!")
        print(f"📝 Page ID: {result.get('id')}")
        print(f"🔗 Page URL: {result.get('url')}")
        
        return {
            "success": True,
            "page_id": result.get('id'),
            "page_url": result.get('url'),
            "notion_name": name
        }
        
    except Exception as e:
        print(f"❌ Error creating Notion entry: {e}")
        return {
            "success": False,
            "error": str(e)
        }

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

