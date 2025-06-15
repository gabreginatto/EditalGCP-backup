# EditalGCP - Brazilian Procurement Document Automation System

EditalGCP is a comprehensive tender/procurement document scraping and analysis system that automates the collection, processing, and organization of public procurement documents from Brazilian water and sanitation companies.

## 🚀 Overview

This system uses a Flask web application with Playwright-based handlers to scrape documents, analyze them, and integrate with Google Drive and Notion for storage and tracking. It currently supports 7 major Brazilian water and sanitation companies with automated procurement document collection.

## 🏗️ Architecture

### Core Components

#### 🌐 Flask Web Application (`app/main.py`)
- **Webhook Endpoint**: `/webhook/trigger-handler` for external triggers
- **Workflow Orchestration**: Handler execution → Document analysis → Cloud storage → Notion integration
- **Authentication**: Secure via `X-Auth-Token` header

#### 🤖 Handler System (`handlers/`)
Company-specific scrapers using Playwright for browser automation:
- **CAGECE** - Companhia de Água e Esgoto do Ceará
- **CESAN** - Companhia Espírito Santense de Saneamento
- **COMPESA** - Companhia Pernambucana de Saneamento (Acompanhamento + Aviso)
- **COPASA** - Companhia de Saneamento de Minas Gerais
- **SANEAGO** - Saneamento de Goiás S.A.
- **SANEPAR** - Companhia de Saneamento do Paraná

Each handler implements a standardized `run_handler()` function with consistent interface and returns structured tender data.

#### 🛠️ Utility Modules (`utils/`)
- **`common_utils.py`**: Temporary directory management and file operations
- **`gdrive_utils.py`**: Google Drive integration for file uploads and sharing
- **`notion_utils.py`**: Notion API integration for tender page creation

#### 🧠 AI Analysis System (`analyzers/`)
- **`edital_analyzer.py`**: Gemini 2.0 Flash-powered document analysis
- **Comprehensive Analysis**: Extract structured data from procurement documents
- **Financial Focus**: Intensive search for R$ and US$ values across all documents
- **Technical Specifications**: Preserve detailed technical requirements and specifications
- **Multi-Document Support**: Process ZIP archives with multiple PDFs
- **Production Optimized**: Automatic cleanup of intermediate files

#### ⚙️ Configuration (`config/app_config.py`)
- Company-specific settings including target URLs, Google Drive folders, and Notion databases
- Centralized configuration mapping via `COMPANY_CONFIG`

## 🔧 Development Commands

### Running the Application

```bash
# Local development
python app/main.py

# Production with Gunicorn
gunicorn --bind 0.0.0.0:8080 app.main:app --timeout 900
```

### Running Tests

```bash
# Run unit tests
pytest tests/

# Run specific test
pytest tests/unit/test_main_app.py
```

### Handler Development and Testing

```bash
# Test individual handler via dispatcher
python -m handlers --company-id COPASA --output-dir ./test_output --keywords "edital" "licitacao"

# Direct handler testing (example)
python handlers/dynamic_handler_COPASA.py --output-dir ./test_copasa_output --keywords "edital"
```

### AI Document Analysis

```bash
# Test document analyzer with ZIP file
python analyzers/edital_analyzer.py

# Test with specific file
python -c "
import asyncio
from analyzers.edital_analyzer import EditalAnalyzer

async def test():
    analyzer = EditalAnalyzer('your-gcp-project-id')
    await analyzer.initialize()
    result = await analyzer.analyze_file('/path/to/tender.zip')
    print(result)

asyncio.run(test())
"
```

### Docker Operations

```bash
# Build image
docker build -t edital-gcp .

# Run container
docker run -p 8080:8080 edital-gcp
```

## 🌍 Environment Variables

Required environment variables:
- `FLASK_APP_SECURITY_TOKEN`: Authentication token for webhook endpoint
- `NOTION_TOKEN`: Notion API token for database operations
- `GDRIVE_SA_KEY_PATH`: Path to Google Drive service account key file
- `GOOGLE_CLOUD_PROJECT_ID`: Google Cloud Project ID for Vertex AI/Gemini integration

### AI Analysis Setup
For document analysis capabilities:
1. Set up Google Cloud Vertex AI with Gemini 2.0 Flash model access
2. Configure service account credentials for Vertex AI
3. Ensure proper IAM permissions for AI Platform API

## 📁 File Organization

The system maintains organized output directories:
- `archives/`: Downloaded ZIP files and extracted contents
- `logs/`: Handler execution logs with timestamps
- `screenshots/`: Browser screenshots for debugging
- `temp/`: Temporary files during processing
- `processed_*.json`: State files tracking processed items

## 🔌 Handler Interface Requirements

When creating new handlers, ensure:
1. Implement `run_handler()` with the standard signature:
   ```python
   def run_handler(company_id: str, output_dir: str, keywords: List[str], 
                   notion_database_id: Optional[str] = None) -> Dict[str, Any]
   ```
2. Return list of tender dictionaries with required fields:
   ```python
   {
       "success": bool,
       "company_id": str,
       "new_tenders_processed": [
           {
               "tender_id": str,
               "title": str,
               "downloaded_zip_path": str,
               "source_url": str
           }
       ],
       "error_message": Optional[str]
   }
   ```
3. Save files to provided `output_dir` with proper subdirectory structure
4. Use consistent logging format with timestamps
5. Handle errors gracefully and return appropriate status
6. Implement JSON-based processed IDs tracking for deduplication

## 🚀 Key Features

### Advanced Web Scraping
- **Playwright Integration**: Robust browser automation with headless/UI modes
- **Calendar Navigation**: Optimized date selection (CAGECE handler supports 1-2 second calendar interaction)
- **Dual Page Support**: Handles both Licitacao.seam (radio-based) and Publicacao.seam (checkbox-based) pages
- **Error Recovery**: Comprehensive error handling and retry mechanisms

### Document Processing
- **Intelligent Downloads**: Automatic file detection and download management
- **ZIP Archive Creation**: Organized document packaging with company prefixes
- **Deduplication**: JSON-based processed IDs tracking prevents reprocessing
- **File Management**: Temporary directory cleanup and organized output structure

### Integration Capabilities
- **Google Drive**: Automated file uploads and sharing
- **Notion**: Database integration for tender tracking
- **Webhook Support**: External trigger capabilities for CI/CD integration

## 📊 Supported Companies

| Company | Handler | Status | Special Features |
|---------|---------|--------|------------------|
| CAGECE | `dynamic_handler_CAGECE.py` | ✅ Active | Calendar optimization, dual page support |
| CESAN | `dynamic_handler_CESAN.py` | ✅ Active | - |
| COMPESA | `dynamic_handler_COMPESA_acompanhamento.py` | ✅ Active | - |
| COMPESA | `dynamic_handler_COMPESA_aviso.py` | ✅ Active | Multi-step popup handling |
| COPASA | `dynamic_handler_COPASA.py` | ✅ Active | Anexos-only processing |
| SANEAGO | `dynamic_handler_SANEAGO.py` | ✅ Active | Multi-keyword search |
| SANEPAR | `dynamic_handler_SANEPAR.py` | ✅ Active | ASP.NET form handling |

## 🔄 Webhook-Driven Processing Workflow

### **Complete End-to-End Automation**

The system supports fully automated processing triggered by Notion database buttons:

```
Notion Button → Webhook → Handler → Analyzer → Google Drive → Notion Entry
```

#### **Workflow Steps:**
1. **Webhook Trigger**: Press button in company-specific Notion database
2. **Company Routing**: Automatic handler selection based on company_id
3. **Document Scraping**: Download new processos using predefined keywords
4. **AI Analysis**: Gemini 2.0 Flash analysis with financial/technical extraction
5. **Cloud Storage**: Upload ZIP + Markdown to company-specific Google Drive folders
6. **Database Integration**: Create Notion entries with AI summaries and direct links

#### **Supported Companies with Webhook Integration:**
- **COPASA**: `2100e84fecbd808099c2f982d33bafe5`
- **SANEPAR**: `2110e84fecbd80c59835d0d6cc2e7b80` 
- **SANEAGO**: `2130e84fecbd80a7b3ecdb3c9043ec72`
- **COMPESA**: `2130e84fecbd808c9153d9068f86ea2f`
- **CAGECE**: `2130e84fecbd80209864c0639772a99a`
- **CESAN**: `2130e84fecbd80159b2bca5ed80d9074`

#### **Performance Metrics:**
- **Processing Time**: 2-5 minutes per processo
- **Cost**: ~$0.029 per analysis (Gemini 2.0 Flash)
- **Concurrent Support**: 3-5 simultaneous company triggers
- **Organization**: Company-specific folders with date-based structure

> 📋 **See WORKFLOW_DESIGN.md for complete technical implementation details**

## 🔧 Recent Improvements

### AI Document Analysis System (NEW)
- **🧠 Gemini 2.0 Flash Integration**: Advanced AI-powered document analysis
- **💰 Financial Focus**: Intensive search for R$ and US$ values in all document sections
- **📋 Technical Specifications**: Preserves detailed technical requirements from complex documents
- **📄 Multi-Document Processing**: Handles ZIP archives with multiple PDFs (editals, annexos, planilhas)
- **🔄 Production Optimization**: Automatic cleanup of intermediate files (JSON, PDFs)
- **📊 Structured Output**: Comprehensive markdown reports with financial and technical data
- **💾 Cost Effective**: ~$0.029 per processo analysis with Gemini 2.0 Flash

### Webhook-Driven Automation (NEW)
- **🎯 One-Click Processing**: Notion button triggers complete workflow
- **🏢 Company-Specific**: Separate databases and Google Drive folders per company
- **🔄 Environment-Driven**: All configurations managed via .env variables
- **📊 Complete Integration**: Handler → Analyzer → Drive → Notion in single flow
- **🛡️ Secure**: Token-based authentication for webhook endpoints

### CAGECE Handler Optimization
- **Calendar Speed**: Reduced from 60+ seconds to 1-2 seconds
- **Dual Page Support**: Both Licitacao.seam and Publicacao.seam pages
- **CSS Selector Fixes**: Proper handling of dynamic IDs with colons
- **Download Patterns**: Click-download-unselect pattern for Publicacao pages

### Universal Improvements
- **Processed IDs Tracking**: All 7 handlers implement complete JSON-based deduplication
- **Error Handling**: Robust timeout management and recovery mechanisms
- **Output Organization**: Standardized directory structure across all handlers

## 🛠️ Contributing

1. Follow the existing handler pattern for new company integrations
2. Implement proper logging and error handling
3. Use the standardized return format
4. Include processed IDs tracking
5. Test with both headless and UI modes
6. Document any special requirements or features

## 📝 License

[Add your license information here]

## 🤝 Support

For issues, feature requests, or contributions, please refer to the project's issue tracker or contact the development team.