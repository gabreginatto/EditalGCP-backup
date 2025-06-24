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
    
    # Company-specific keywords (including keyword-specific variants)
    keywords_map = {
        # COPASA variants
        "COPASA-TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
        "COPASA-MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
        "COPASA-POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
        
        # SANEPAR variants
        "SANEPAR-TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
        "SANEPAR-MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
        "SANEPAR-POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
        
        # SANEAGO variants
        "SANEAGO-TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
        "SANEAGO-MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
        "SANEAGO-POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
        
        # COMPESA variants
        "COMPESA-TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
        "COMPESA-MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
        "COMPESA-POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
        
        # CAGECE variants
        "CAGECE-TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
        "CAGECE-MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
        "CAGECE-POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
        
        # CESAN variants
        "CESAN-TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
        "CESAN-MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
        "CESAN-POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
        
        # Default keywords for fallback
        "DEFAULT": ["edital", "licitacao"]
    }
    
    # Load configuration from environment variables using base company
    config = {
        "notion_database_id": os.getenv(f"{base_company}_NOTION_DB_ID"),
        "gdrive_folder_id": os.getenv(f"{base_company}_GDRIVE_FOLDER_ID"),
        "handler_keywords": keywords_map.get(company_id, keywords_map.get(base_company, keywords_map["DEFAULT"]))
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
