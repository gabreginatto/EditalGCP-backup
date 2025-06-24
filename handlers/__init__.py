# This file makes the 'handlers' directory a Python package.
# It could also contain a factory function or common utilities for handlers if needed.

# Example: A mapping of company_id to handler module names
# This would be used by handlers/__main__.py
COMPANY_HANDLER_MAP = {
    # Legacy mappings for backward compatibility
    "COMPESA_ACOMP": "handlers.dynamic_handler_COMPESA_acompanhamento",
    "COMPESA_AVISO": "handlers.dynamic_handler_COMPESA_aviso",
    
    # COPASA keyword-specific variants
    "COPASA-TUBOS": "handlers.dynamic_handler_COPASA",
    "COPASA-MEDIDORES": "handlers.dynamic_handler_COPASA", 
    "COPASA-POLIMEROS": "handlers.dynamic_handler_COPASA",
    
    # SANEPAR keyword-specific variants
    "SANEPAR-TUBOS": "handlers.dynamic_handler_SANEPAR",
    "SANEPAR-MEDIDORES": "handlers.dynamic_handler_SANEPAR",
    "SANEPAR-POLIMEROS": "handlers.dynamic_handler_SANEPAR",
    
    # SANEAGO keyword-specific variants
    "SANEAGO-TUBOS": "handlers.dynamic_handler_SANEAGO",
    "SANEAGO-MEDIDORES": "handlers.dynamic_handler_SANEAGO",
    "SANEAGO-POLIMEROS": "handlers.dynamic_handler_SANEAGO",
    
    # COMPESA keyword-specific variants
    "COMPESA-TUBOS": "handlers.dynamic_handler_COMPESA",
    "COMPESA-MEDIDORES": "handlers.dynamic_handler_COMPESA",
    "COMPESA-POLIMEROS": "handlers.dynamic_handler_COMPESA",
    
    # CAGECE keyword-specific variants
    "CAGECE-TUBOS": "handlers.dynamic_handler_CAGECE",
    "CAGECE-MEDIDORES": "handlers.dynamic_handler_CAGECE",
    "CAGECE-POLIMEROS": "handlers.dynamic_handler_CAGECE",
    
    # CESAN keyword-specific variants
    "CESAN-TUBOS": "handlers.dynamic_handler_CESAN",
    "CESAN-MEDIDORES": "handlers.dynamic_handler_CESAN",
    "CESAN-POLIMEROS": "handlers.dynamic_handler_CESAN",
}
