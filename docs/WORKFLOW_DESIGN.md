# EditalGCP Webhook-Driven Processing Workflow

## 🔄 Complete End-to-End Flow Design

```mermaid
graph TD
    A[Notion Database Button] -->|Webhook Trigger| B[Flask App /webhook/trigger-handler]
    B --> C{Validate Auth Token}
    C -->|Invalid| D[Return 401 Unauthorized]
    C -->|Valid| E[Extract Company ID from Payload]
    E --> F[Load Company Config from Environment]
    F --> G[Route to Company Handler]
    G --> H[Execute Handler Subprocess]
    H --> I[Download New Processos]
    I --> J[Save ZIP Files & Process JSONs]
    J --> K[For Each New ZIP File]
    K --> L[EditalAnalyzer Processing]
    L --> M[Generate Markdown Analysis]
    M --> N[GDrive Utils - Upload Files]
    N --> O[Create Company Subfolder]
    O --> P[Upload ZIP + Markdown]
    P --> Q[Generate Direct Links]
    Q --> R[Notion Utils - Database Entry]
    R --> S[Extract Data from Markdown]
    S --> T[Generate AI Summary]
    T --> U[Create Notion Page Entry]
    U --> V[Return Success Response]
```

## 📋 Detailed Step Analysis

### **Step 1: Webhook Trigger**
- **Source**: Notion database button press
- **Payload**: `{"company_id": "SANEPAR", "trigger_source": "notion_button"}`
- **Headers**: `X-Auth-Token: {FLASK_APP_SECURITY_TOKEN}`

### **Step 2: Flask App Routing** 
- **Endpoint**: `/webhook/trigger-handler`
- **Authentication**: Validate `X-Auth-Token` against environment variable
- **Company Resolution**: Map company_id to environment variables

### **Step 3: Handler Execution**
- **Subprocess Call**: `python -m handlers --company-id {COMPANY} --output-dir {TEMP_DIR} --keywords {DEFAULT_KEYWORDS}`
- **Environment Integration**: Load company-specific folders/databases from `.env`
- **Output**: JSON with new tenders processed

### **Step 4: Document Analysis**
- **EditalAnalyzer**: Process each ZIP file with Gemini 2.0 Flash
- **Chunking Strategy**: Handle large budget PDFs with multiple lotes
- **Output**: Comprehensive markdown analysis file

### **Step 5: Google Drive Integration**
- **upload_tender_files()**: Create company-specific subfolder with date
- **File Uploads**: ZIP + Markdown with direct access links
- **Organization**: `{Company_Object}_{Date}` folder structure

### **Step 6: Notion Database Integration**
- **extract_markdown_data()**: Parse structured data from analysis
- **generate_product_summary()**: AI-powered 180-char summaries
- **create_tender_entry_from_analysis()**: Complete database entry creation

## 🔧 Required System Modifications

### **1. Main.py Webhook Endpoint - CRITICAL UPDATES NEEDED**

#### Issues Found:
- ❌ **Hardcoded analyze_zip import**: Uses placeholder function
- ❌ **Config mismatch**: Uses app_config.py instead of environment variables  
- ❌ **Outdated gdrive integration**: Doesn't use enhanced upload_tender_files()
- ❌ **Missing EditalAnalyzer integration**: No proper analysis workflow

#### Required Changes:
```python
# Replace placeholder analyze_zip with proper EditalAnalyzer integration
from analyzers.edital_analyzer import EditalAnalyzer

# Update to use environment variables for company configuration
def get_company_env_config(company_id: str) -> dict:
    return {
        "notion_db_id": os.getenv(f"{company_id}_NOTION_DB_ID"),
        "gdrive_folder_id": os.getenv(f"{company_id}_GDRIVE_FOLDER_ID"),
        "keywords": ["edital", "licitacao"]  # Default keywords
    }

# Replace gdrive integration with enhanced upload_tender_files
from utils.gdrive_utils import upload_tender_files
from utils.notion_utils import create_tender_entry_from_analysis
```

### **2. App Config - REPLACE WITH ENVIRONMENT VARIABLES**

#### Current Issues:
- ❌ **Hardcoded configurations**: Only SANEPAR configured
- ❌ **Missing companies**: No COPASA, CESAN, CAGECE, COMPESA, SANEAGO
- ❌ **Static structure**: Doesn't use .env file organization

#### Required Changes:
```python
# config/app_config.py - UPDATE TO USE ENVIRONMENT VARIABLES
import os

def get_company_config(company_id: str) -> dict:
    """Load company configuration from environment variables."""
    config = {
        "notion_database_id": os.getenv(f"{company_id}_NOTION_DB_ID"),
        "gdrive_folder_id": os.getenv(f"{company_id}_GDRIVE_FOLDER_ID"),
        "handler_keywords": ["edital", "licitacao"]  # Default
    }
    
    # Validate required fields
    if not config["notion_database_id"]:
        raise ValueError(f"Missing {company_id}_NOTION_DB_ID in environment")
    if not config["gdrive_folder_id"]:
        raise ValueError(f"Missing {company_id}_GDRIVE_FOLDER_ID in environment")
        
    return config
```

### **3. Handlers/__init__.py - ADD MISSING COMPANY MAPPINGS**

#### Current Issues:
- ❌ **Missing COMPESA mapping**: Only has COMPESA_ACOMP/COMPESA_AVISO
- ❌ **No unified COMPESA**: Need simple "COMPESA" identifier

#### Required Changes:
```python
COMPANY_HANDLER_MAP = {
    "CAGECE": "handlers.dynamic_handler_CAGECE",
    "CESAN": "handlers.dynamic_handler_CESAN", 
    "SANEAGO": "handlers.dynamic_handler_SANEAGO",
    "SANEPAR": "handlers.dynamic_handler_SANEPAR",
    "COMPESA": "handlers.dynamic_handler_compesa_acompanhamento",  # Default COMPESA
    "COMPESA_ACOMP": "handlers.dynamic_handler_compesa_acompanhamento",
    "COMPESA_AVISO": "handlers.dynamic_handler_compesa_aviso",
    "COPASA": "handlers.dynamic_handler_copasa",
}
```

### **4. Analyzers Module - CREATE __init__.py**

#### Missing Component:
- ❌ **No analyzers/__init__.py**: Main.py cannot import analyze_zip
- ❌ **No standardized interface**: EditalAnalyzer needs wrapper function

#### Required Changes:
```python
# analyzers/__init__.py - CREATE THIS FILE
from .edital_analyzer import EditalAnalyzer
import asyncio
import os

def analyze_zip(zip_path: str, company_id: str = None) -> str:
    """
    Synchronous wrapper for EditalAnalyzer.
    
    Args:
        zip_path: Path to ZIP file to analyze
        company_id: Company identifier for context
        
    Returns:
        Path to generated markdown analysis file
    """
    async def run_analysis():
        analyzer = EditalAnalyzer(
            project_id=os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp"),
            location="us-central1",
            model_id="gemini-2.0-flash-001"
        )
        await analyzer.initialize()
        result = await analyzer.analyze_file(zip_path)
        return result.get("markdown_path")
    
    return asyncio.run(run_analysis())
```

### **5. GDrive Utils - INTEGRATE ENVIRONMENT VARIABLES**

#### Current Status: ✅ **READY - No Changes Needed**
- upload_tender_files() function is properly implemented
- Environment variable integration works correctly
- Company-specific folder handling is functional

### **6. Notion Utils - INTEGRATE ENVIRONMENT VARIABLES**

#### Current Status: ✅ **READY - No Changes Needed**  
- create_tender_entry_from_analysis() function is properly implemented
- Environment variable integration works correctly
- Company-specific database handling is functional

## 🎯 Implementation Priority

### **Phase 1: Critical Fixes (Required for Basic Functionality)**
1. ✅ **Environment Variables**: Complete .env organization (DONE)
2. 🔧 **Main.py Updates**: Replace analyze_zip integration
3. 🔧 **Config Updates**: Replace hardcoded with environment variables
4. 🔧 **Analyzers Module**: Create __init__.py wrapper
5. 🔧 **Handler Mappings**: Add missing COMPESA mapping

### **Phase 2: Testing & Validation**
1. 🧪 **End-to-End Test**: SANEPAR webhook → complete workflow
2. 🧪 **Multi-Company Test**: Validate all 6 companies work
3. 🧪 **Error Handling**: Test failure scenarios and recovery

### **Phase 3: Production Deployment**
1. 🚀 **Security Review**: Validate auth token implementation
2. 🚀 **Performance Testing**: Load test with multiple concurrent webhooks
3. 🚀 **Monitoring**: Add logging and error tracking

## 🔍 Workflow Validation Checklist

- [ ] **Webhook Authentication**: X-Auth-Token validation works
- [ ] **Company Routing**: All 6 companies map to correct handlers
- [ ] **Environment Loading**: Database/folder IDs load from .env
- [ ] **Handler Execution**: Subprocess calls return proper JSON
- [ ] **Document Analysis**: EditalAnalyzer processes ZIP files
- [ ] **Google Drive Upload**: Files upload to company-specific folders
- [ ] **Notion Integration**: Database entries created with AI summaries
- [ ] **Error Handling**: Failed steps don't crash entire workflow
- [ ] **Cleanup**: Temporary directories removed after processing

## 📊 Expected Performance

- **Processing Time**: 2-5 minutes per processo (includes AI analysis)
- **Cost per Processo**: ~$0.029 (Gemini 2.0 Flash analysis)
- **Concurrent Webhooks**: Support 3-5 simultaneous company triggers
- **File Storage**: Organized by company and date for easy access
- **Database Tracking**: Complete audit trail in Notion

---

**Status**: 🔧 **Ready for Implementation** - Environment variables configured, core components ready, critical fixes identified.