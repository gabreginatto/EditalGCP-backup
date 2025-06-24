# Application Configuration - Environment Variable Based
# 
# This module loads company-specific configurations from environment variables
# instead of hardcoded dictionaries. All configurations are now managed via .env file.

import os
import logging

logger = logging.getLogger(__name__)

# Supported company IDs
SUPPORTED_COMPANIES = ['COPASA', 'SANEPAR', 'SANEAGO', 'COMPESA', 'CAGECE', 'CESAN']

def get_company_config(company_id: str) -> dict | None:
    """
    Retrieves the configuration for a given company_id from environment variables.
    
    Args:
        company_id: The company identifier (e.g., 'SANEPAR', 'COPASA', 'COPASA-TUBOS')
        
    Returns:
        Dictionary with company configuration or None if company not supported
        
    Raises:
        ValueError: If required environment variables are missing
    """
    # Extract base company for supported company check (handles COPASA-TUBOS -> COPASA)
    base_company = company_id.split('-')[0] if '-' in company_id else company_id
    
    if base_company not in SUPPORTED_COMPANIES:
        logger.warning(f"Unsupported base company: {base_company} from company_id: {company_id}. Supported: {SUPPORTED_COMPANIES}")
        return None
    
    # Define keywords by type (much cleaner than repeating for each company)
    KEYWORD_TYPES = {
        "TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
        "MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
        "POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
        "DEFAULT": ["edital", "licitacao"]
    }
    
    # Extract keyword type from company_id (e.g., "COPASA-TUBOS" -> "TUBOS")
    def get_keyword_type(company_id_with_type):
        if '-' in company_id_with_type:
            return company_id_with_type.split('-')[1]
        return "DEFAULT"
    
    keyword_type = get_keyword_type(company_id)
    keywords = KEYWORD_TYPES.get(keyword_type, KEYWORD_TYPES["DEFAULT"])
    
    # Load configuration from environment variables using base company
    config = {
        "notion_database_id": os.getenv(f"{base_company}_NOTION_DB_ID"),
        "gdrive_folder_id": os.getenv(f"{base_company}_GDRIVE_FOLDER_ID"),
        "handler_keywords": keywords
    }
    
    # Validate required fields
    if not config["notion_database_id"]:
        raise ValueError(f"Missing required environment variable: {base_company}_NOTION_DB_ID")
    
    if not config["gdrive_folder_id"]:
        raise ValueError(f"Missing required environment variable: {base_company}_GDRIVE_FOLDER_ID")
    
    logger.info(f"Loaded configuration for {company_id}: DB={config['notion_database_id'][:8]}..., Folder={config['gdrive_folder_id'][:8]}...")
    
    return config

def validate_all_company_configs() -> dict:
    """
    Validates configuration for all supported companies.
    
    Returns:
        Dictionary with validation results for each company
    """
    results = {}
    
    for company_id in SUPPORTED_COMPANIES:
        try:
            config = get_company_config(company_id)
            results[company_id] = {
                "status": "success",
                "config": config
            }
        except ValueError as e:
            results[company_id] = {
                "status": "error",
                "error": str(e)
            }
        except Exception as e:
            results[company_id] = {
                "status": "error", 
                "error": f"Unexpected error: {str(e)}"
            }
    
    return results

# Legacy support for existing code during transition
COMPANY_CONFIG = {}  # Empty dict to maintain compatibility

if __name__ == '__main__':
    print("--- Testing app_config.py ---")
    test_ids = ["EXAMPLE_COMPANY_1", "NON_EXISTENT_COMPANY", "SANEAGO"]
    for cid in test_ids:
        config = get_company_config(cid)
        if config:
            print(f"Config for {cid}:")
            for key, value in config.items():
                print(f"  {key}: {value}")
        else:
            print(f"No config found for {cid}.")
    print("--- Finished app_config.py tests ---")
