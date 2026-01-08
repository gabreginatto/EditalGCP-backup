"""
Application Configuration for EditalGCP.

This module defines company-specific configurations for the procurement
document scraping and analysis system. Each company entry maps to a
handler in handlers/__init__.py.

Environment Variables:
    For each company, you can override gdrive_folder_id and notion_database_id
    using environment variables:
    - {COMPANY_ID}_GDRIVE_FOLDER_ID
    - {COMPANY_ID}_NOTION_DATABASE_ID

    Example:
        export COPASA_GDRIVE_FOLDER_ID="1abc..."
        export COPASA_NOTION_DATABASE_ID="xyz..."
"""

import os
from typing import Optional, List


# =============================================================================
# Default Keywords
# =============================================================================

# Common keywords used across multiple handlers for water/sanitation procurement
DEFAULT_PROCUREMENT_KEYWORDS = [
    "tubo",
    "polietileno",
    "PEAD",
    "polimero",
    "PAM",
    "hidrômetro",
    "medidor",
]


# =============================================================================
# Company Configurations
# =============================================================================

# SSL/TLS Notes:
# Some Brazilian government and company websites use self-signed certificates,
# expired certificates, or have SSL configuration issues. The `ssl_verify` flag
# controls whether SSL certificate verification is performed for HTTP requests.
# Setting to False is necessary for sites with certificate issues but should be
# used only when required.

COMPANY_CONFIG = {
    # -------------------------------------------------------------------------
    # CAGECE - Companhia de Água e Esgoto do Ceará
    # -------------------------------------------------------------------------
    "CAGECE": {
        "name": "Companhia de Água e Esgoto do Ceará",
        "state": "CE",
        "target_url": "https://s2gpr.sefaz.ce.gov.br/licita-web/paginas/licita/PublicacaoList.seam",
        "gdrive_folder_id": os.getenv("CAGECE_GDRIVE_FOLDER_ID", ""),
        "notion_database_id": os.getenv("CAGECE_NOTION_DATABASE_ID", ""),
        "handler_keywords": DEFAULT_PROCUREMENT_KEYWORDS,
        "handler_timeout": 600,  # 10 minutes - complex calendar navigation
        "ssl_verify": True,  # Government site with valid certificate
        "search_params": {
            "organization_label": "COMPANHIA DE AGUA E ESGOTO DO CEARA",
            "acquisition_nature_label": "EQUIPAMENTOS E MATERIAL PERMANENTE",
        },
    },

    # -------------------------------------------------------------------------
    # CESAN - Companhia Espírito Santense de Saneamento
    # -------------------------------------------------------------------------
    "CESAN": {
        "name": "Companhia Espírito Santense de Saneamento",
        "state": "ES",
        "target_url": "https://compras.cesan.com.br/consultarLicitacao.php",
        "gdrive_folder_id": os.getenv("CESAN_GDRIVE_FOLDER_ID", ""),
        "notion_database_id": os.getenv("CESAN_NOTION_DATABASE_ID", ""),
        "handler_keywords": DEFAULT_PROCUREMENT_KEYWORDS,
        "handler_timeout": 300,
        "ssl_verify": True,
        "target_year": "2025",
    },

    # -------------------------------------------------------------------------
    # SANEAGO - Saneamento de Goiás S/A
    # -------------------------------------------------------------------------
    "SANEAGO": {
        "name": "Saneamento de Goiás S/A",
        "state": "GO",
        "target_url": "https://www.saneago.com.br/#/fornecedores",
        "gdrive_folder_id": os.getenv("SANEAGO_GDRIVE_FOLDER_ID", ""),
        "notion_database_id": os.getenv("SANEAGO_NOTION_DATABASE_ID", ""),
        "handler_keywords": DEFAULT_PROCUREMENT_KEYWORDS,
        "handler_timeout": 300,
        "ssl_verify": True,
        "notes": "Angular SPA with iframe-based procurement listing",
    },

    # -------------------------------------------------------------------------
    # SANEPAR - Companhia de Saneamento do Paraná
    # -------------------------------------------------------------------------
    "SANEPAR": {
        "name": "Companhia de Saneamento do Paraná",
        "state": "PR",
        "target_url": "https://licitacoes.sanepar.com.br/",
        "gdrive_folder_id": os.getenv("SANEPAR_GDRIVE_FOLDER_ID", ""),
        "notion_database_id": os.getenv("SANEPAR_NOTION_DATABASE_ID", ""),
        "handler_keywords": DEFAULT_PROCUREMENT_KEYWORDS,
        "handler_timeout": 600,  # Generates PDFs from Lote tables
        "ssl_verify": False,  # Site has SSL certificate issues
        "notes": "ASP.NET WebForms with VIEWSTATE handling",
    },

    # -------------------------------------------------------------------------
    # COMPESA (Acompanhamento) - Companhia Pernambucana de Saneamento
    # -------------------------------------------------------------------------
    "COMPESA_ACOMP": {
        "name": "Companhia Pernambucana de Saneamento (Acompanhamento)",
        "state": "PE",
        "target_url": "https://portalscl.compesa.com.br:8743/webrunstudio/form.jsp?sys=SCL&action=openform&formID=7&align=0&mode=-1&goto=-1&filter=&scrolling=yes",
        "gdrive_folder_id": os.getenv("COMPESA_GDRIVE_FOLDER_ID", ""),
        "notion_database_id": os.getenv("COMPESA_NOTION_DATABASE_ID", ""),
        "handler_keywords": DEFAULT_PROCUREMENT_KEYWORDS,
        "handler_timeout": 600,
        "ssl_verify": False,  # Portal uses self-signed certificate
        "notes": "Uses WebRunStudio portal - Acompanhamento mode",
    },

    # -------------------------------------------------------------------------
    # COMPESA (Aviso) - Companhia Pernambucana de Saneamento
    # -------------------------------------------------------------------------
    "COMPESA_AVISO": {
        "name": "Companhia Pernambucana de Saneamento (Aviso)",
        "state": "PE",
        "target_url": "https://portalscl.compesa.com.br:8743/webrunstudio/form.jsp?sys=SCL&action=openform&formID=7&align=0&mode=-1&goto=-1&filter=&scrolling=yes",
        "gdrive_folder_id": os.getenv("COMPESA_GDRIVE_FOLDER_ID", ""),
        "notion_database_id": os.getenv("COMPESA_NOTION_DATABASE_ID", ""),
        "handler_keywords": DEFAULT_PROCUREMENT_KEYWORDS,
        "handler_timeout": 600,
        "ssl_verify": False,  # Portal uses self-signed certificate
        "cnpj": "39.726.816/0001-32",
        "notes": "Uses WebRunStudio portal - Aviso mode with multi-step popups",
    },

    # -------------------------------------------------------------------------
    # COPASA - Companhia de Saneamento de Minas Gerais
    # -------------------------------------------------------------------------
    "COPASA": {
        "name": "Companhia de Saneamento de Minas Gerais",
        "state": "MG",
        "target_url": "https://www2.copasa.com.br/PortalComprasPrd/#/pesquisa/oAno=2025&oModalidade=PREGAO_ELETRONICO&oEstagioSigla=HO",
        "gdrive_folder_id": os.getenv("COPASA_GDRIVE_FOLDER_ID", ""),
        "notion_database_id": os.getenv("COPASA_NOTION_DATABASE_ID", ""),
        "handler_keywords": DEFAULT_PROCUREMENT_KEYWORDS,
        "handler_timeout": 900,  # Long timeout for SAP UI5 scrolling
        "ssl_verify": False,  # SAP UI5 portal has SSL issues
        "notes": "SAP UI5 interface with virtualized scrolling, Anexos-only processing",
    },
}


# =============================================================================
# Helper Functions
# =============================================================================

def get_company_config(company_id: str) -> Optional[dict]:
    """
    Retrieves the configuration for a given company_id.

    Args:
        company_id: The company identifier (e.g., "COPASA", "SANEAGO")

    Returns:
        Configuration dictionary or None if company not found
    """
    return COMPANY_CONFIG.get(company_id)


def get_all_company_ids() -> List[str]:
    """Returns a list of all configured company IDs."""
    return list(COMPANY_CONFIG.keys())


def get_companies_by_state(state: str) -> List[str]:
    """
    Get all company IDs for a given Brazilian state.

    Args:
        state: Two-letter state code (e.g., "MG", "SP")

    Returns:
        List of company IDs in that state
    """
    return [
        company_id
        for company_id, config in COMPANY_CONFIG.items()
        if config.get("state", "").upper() == state.upper()
    ]


def get_ssl_verify(company_id: str) -> bool:
    """
    Get the SSL verification setting for a company.

    Args:
        company_id: The company identifier

    Returns:
        True if SSL verification should be enabled, False otherwise.
        Defaults to True if company not found or setting not specified.
    """
    config = get_company_config(company_id)
    if config is None:
        return True  # Default to secure
    return config.get("ssl_verify", True)


def validate_config() -> dict:
    """
    Validate that all required configuration is present.

    Returns:
        Dictionary with 'valid' boolean and 'issues' list
    """
    issues = []

    for company_id, config in COMPANY_CONFIG.items():
        # Check required fields
        if not config.get("target_url"):
            issues.append(f"{company_id}: missing target_url")

        # Check for missing environment-based configs (warning only)
        if not config.get("gdrive_folder_id"):
            issues.append(f"{company_id}: gdrive_folder_id not set (env: {company_id}_GDRIVE_FOLDER_ID)")
        if not config.get("notion_database_id"):
            issues.append(f"{company_id}: notion_database_id not set (env: {company_id}_NOTION_DATABASE_ID)")

    return {
        "valid": len([i for i in issues if "missing" in i]) == 0,
        "issues": issues,
    }


# =============================================================================
# Module Test
# =============================================================================

if __name__ == '__main__':
    print("=" * 60)
    print("EditalGCP Configuration Validator")
    print("=" * 60)

    # Show all configured companies
    print(f"\nConfigured companies ({len(COMPANY_CONFIG)}):")
    for company_id, config in COMPANY_CONFIG.items():
        print(f"  - {company_id}: {config.get('name', 'N/A')} ({config.get('state', '?')})")
        print(f"    URL: {config.get('target_url', 'N/A')[:60]}...")

    # Validate configuration
    print("\n" + "-" * 60)
    print("Configuration Validation:")
    validation = validate_config()

    if validation["valid"]:
        print("  Status: VALID (all required fields present)")
    else:
        print("  Status: INVALID (missing required fields)")

    if validation["issues"]:
        print("\n  Issues/Warnings:")
        for issue in validation["issues"]:
            prefix = "  ERROR: " if "missing" in issue else "  WARN:  "
            print(f"  {prefix}{issue}")
    else:
        print("  No issues found.")

    # Test get_company_config
    print("\n" + "-" * 60)
    print("Testing get_company_config():")
    test_ids = ["COPASA", "SANEAGO", "NONEXISTENT"]
    for cid in test_ids:
        config = get_company_config(cid)
        if config:
            print(f"  {cid}: Found (target: {config['target_url'][:40]}...)")
        else:
            print(f"  {cid}: Not found")

    print("\n" + "=" * 60)
