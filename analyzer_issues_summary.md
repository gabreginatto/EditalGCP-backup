# EditalAnalyzer Refactored - Issues Found

## 1. Nested ZIP Files Not Extracted

The current extractor only extracts PDF files from the main ZIP, ignoring nested ZIP files that contain important documents.

**Example from SANEAGO test:**
```
Main ZIP contains:
- 00-EDITAL_DE_LICITACAO_E_ANEXOS_LS_030_2025.zip (5.2 MB) ❌ NOT EXTRACTED
- 00-EDITAL_DE_LICITACAO_E_ANEXOS_PE_014_2024.zip (4.4 MB) ❌ NOT EXTRACTED
- Various PDF files ✅ Extracted
```

These nested ZIPs likely contain the main edital documents and annexes.

## 2. Overly Aggressive Document Filtering

The `_filter_administrative_documents` method filters out too many important documents:

**Current behavior:**
- ❌ Filters out: 'aviso' (tender notices)
- ❌ Filters out: 'resultado' (results) 
- ❌ Filters out: 'homologacao' (homologation)
- ✅ Only analyzes: TERMO_DE_HOMOLOGAO_PARCIAL

**Problem:** These "administrative" documents often contain crucial procurement information.

## 3. Analysis Results

With current implementation:
- Only 1 out of 6 PDFs analyzed
- 0 items extracted (likely because detailed item lists are in the nested ZIPs)
- Missing main edital document

## Recommended Fixes

### Fix 1: Extract Nested Archives
Modify `_extract_zip_sync` in `extractor.py` to recursively extract nested archives.

### Fix 2: Adjust Document Filtering
Either:
- Remove aggressive filtering for procurement documents
- Make filtering configurable
- Only filter truly non-substantive docs (e.g., 'protocolo', 'recibo')

### Fix 3: Add Debug Logging
Add more detailed logging to show:
- Why documents are filtered
- What's inside nested archives
- Document classification decisions