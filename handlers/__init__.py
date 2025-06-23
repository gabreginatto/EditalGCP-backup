# This file makes the 'handlers' directory a Python package.
# It could also contain a factory function or common utilities for handlers if needed.

# Example: A mapping of company_id to handler module names
# This would be used by handlers/__main__.py
COMPANY_HANDLER_MAP = {
    "CAGECE": "handlers.dynamic_handler_CAGECE",
    "CESAN": "handlers.dynamic_handler_CESAN",
    "SANEAGO": "handlers.dynamic_handler_SANEAGO",
    "SANEPAR": "handlers.dynamic_handler_SANEPAR",
    "COMPESA": "handlers.dynamic_handler_COMPESA",  # Combined COMPESA handler
    "COMPESA_ACOMP": "handlers.dynamic_handler_COMPESA_acompanhamento",
    "COMPESA_AVISO": "handlers.dynamic_handler_COMPESA_aviso",
    "COPASA": "handlers.dynamic_handler_COPASA",
    # COPASA keyword-specific variants (use same handler with different keywords)
    "COPASA-TUBOS": "handlers.dynamic_handler_COPASA",
    "COPASA-MEDIDORES": "handlers.dynamic_handler_COPASA", 
    "COPASA-POLIMEROS": "handlers.dynamic_handler_COPASA",
}
