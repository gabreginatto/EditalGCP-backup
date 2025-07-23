# EditalGCP - Brazilian Procurement Document Automation System

EditalGCP is a comprehensive tender/procurement document scraping and analysis system that automates the collection, processing, and organization of public procurement documents from Brazilian water and sanitation companies.

## 🚀 Overview

This system uses a Flask web application with Playwright-based handlers to scrape documents, analyze them, and integrate with Google Drive and Notion for storage and tracking. It currently supports 7 major Brazilian water and sanitation companies with automated procurement document collection.

## 🏗️ Architecture

EditalGCP uses a **Cloud Run Jobs** architecture for scalable, reliable processing of procurement documents. The system separates immediate webhook responses from long-running background processing tasks.

### Core Jobs Architecture

#### 🚀 Cloud Run Jobs Infrastructure

**Two-Service Architecture:**

1. **Webhook Service** (Cloud Run Service)
   - **jobs/Dockerfile.webhook** - Webhook container build configuration
   - **jobs/main_with_jobs.py** - Lightweight webhook service (immediate response)
   - **jobs/cloudbuild.webhook.yaml** - Webhook service deployment

2. **Job Processor** (Cloud Run Job)
   - **jobs/Dockerfile** - Job processor container build configuration
   - **jobs/job_processor.py** - Main processing script (ENTRYPOINT)
   - **jobs/job-config-clean.yaml** - Cloud Run job deployment configuration
   - **jobs/cloudbuild.yaml** - Job processor deployment

**Workflow**: Webhook receives request → Immediate response → Triggers Cloud Run Job → Background processing (up to 30 minutes)

### Essential Application Files

#### 🔧 Core Components
- **analyzers/** - Active tender analysis scripts
- **handlers/** - Company-specific scrapers (7 companies supported)
- **config/app_config.py** - Centralized configuration with keyword types
- **utils/** - All utility modules (gdrive, notion, state, webhooks)
- **persistent_state/** - State persistence for preventing duplicates

#### 📋 Dependencies & Configuration
- **requirements.txt** - All required packages including Google Cloud Run
- **.env** - Environment variables for local development
- **credentials/** - Secure credential storage directory
  - `service-account-key.json` - Google Drive service account  
  - `vertex-ai-key.json` - Vertex AI service account for document analysis

#### 📚 Documentation
- **CLAUDE.md** - Enhanced project documentation with deployment rules
- **[docs/](docs/)** - Detailed documentation including setup, workflow design, and deployment instructions

#### 🤖 Handler System
Company-specific scrapers using Playwright for browser automation:
- **CAGECE** - Companhia de Água e Esgoto do Ceará
- **CESAN** - Companhia Espírito Santense de Saneamento
- **COMPESA** - Companhia Pernambucana de Saneamento (Acompanhamento + Aviso)
- **COPASA** - Companhia de Saneamento de Minas Gerais
- **SANEAGO** - Saneamento de Goiás S.A.
- **SANEPAR** - Companhia de Saneamento do Paraná

Each handler implements a standardized `run_handler()` function with consistent interface and returns structured tender data.

#### 🛠️ Utility Modules
- **`utils/common_utils.py`**: Temporary directory management and file operations
- **`utils/gdrive_utils.py`**: Google Drive integration with fixed folder name sanitization and trailing newline handling
- **`utils/notion_utils.py`**: Notion API integration for tender page creation
- **`utils/state_utils.py`**: Persistent state management with atomic file operations and locking
- **`utils/webhook_lock.py`**: Webhook request locking to prevent duplicate processing

#### 🧠 AI Analysis System
- **`analyzers/edital_analyzer.py`**: Gemini 2.0 Flash-powered document analysis
- **`analyzers/orchestrator.py`**: Analysis workflow orchestration
- **`analyzers/llm_backend.py`**: AI backend with Vertex AI integration
- **`analyzers/models.py`**: Data models for structured analysis output
- **`analyzers/prompt_store.py`**: Centralized prompt management
- **Comprehensive Analysis**: Extract structured data from procurement documents
- **Financial Focus**: Intensive search for R$ and US$ values across all documents
- **Technical Specifications**: Preserve detailed technical requirements and specifications
- **Multi-Document Support**: Process ZIP archives with multiple PDFs
- **Production Optimized**: Automatic cleanup of intermediate files

#### ⚙️ Configuration
- Company-specific settings including target URLs, Google Drive folders, and Notion databases
- Centralized configuration mapping via `COMPANY_CONFIG`

## 🔧 Development Commands

### Cloud Run Jobs Architecture

```bash
# Build and deploy webhook service (Cloud Run Service)
docker build -f jobs/Dockerfile.webhook -t edital-gcp-webhook .
gcloud run deploy edital-gcp-webhook --image=edital-gcp-webhook

# Build and deploy job processor (Cloud Run Job)
docker build -f jobs/Dockerfile -t edital-gcp-job . --platform linux/amd64
gcloud run jobs replace jobs/job-config-clean.yaml --region=us-central1

# Run webhook service locally (triggers jobs)
python jobs/main_with_jobs.py

# Test job processor directly
python jobs/job_processor.py --company-id COPASA --notion-db-id [DB_ID] --keywords "edital" "licitacao"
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
# Build webhook service container (Cloud Run Service)
docker build -f jobs/Dockerfile.webhook -t us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp-webhook:latest .
docker push us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp-webhook:latest

# Build job processor container (Cloud Run Job) - AMD64 for GCP compatibility
docker build -f jobs/Dockerfile -t us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp-job:latest . --platform linux/amd64
docker push us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp-job:latest

# Deploy webhook service
gcloud run deploy edital-gcp-webhook --image=us-central1-docker.pkg.dev/editalgcp/edital-gcp-repo/edital-gcp-webhook:latest --region=us-central1

# Deploy job processor
gcloud run jobs replace jobs/job-config-clean.yaml --region=us-central1
```

## 🌍 Environment Variables

Required environment variables:
- `FLASK_APP_SECURITY_TOKEN`: Authentication token for webhook endpoint
- `NOTION_TOKEN`: Notion API token for database operations
- `GDRIVE_SA_KEY_PATH`: Path to Google Drive service account key file (local: `./credentials/service-account-key.json`, container: `/secrets/gdrive/service-account-key.json`)
- `GOOGLE_APPLICATION_CREDENTIALS`: Path to Vertex AI service account key file (local: `./credentials/vertex-ai-key.json`, container: `/secrets/vertex/vertex-ai-key.json`)
- `GOOGLE_CLOUD_PROJECT_ID`: Google Cloud Project ID for Vertex AI/Gemini integration

### AI Analysis Setup
For document analysis capabilities:
1. Set up Google Cloud Vertex AI with Gemini 2.0 Flash model access
2. Configure service account credentials for Vertex AI
3. Ensure proper IAM permissions for AI Platform API

## 📁 Current Project Structure

```
EditalGCP/
├── 📄 Core Files
│   ├── README.md                    # Project overview and architecture
│   ├── CLAUDE.md                    # Enhanced documentation with deployment rules
│   ├── requirements.txt             # Python dependencies
│   ├── .env                         # Environment variables for local development
│   └── .gitignore                   # Git ignore patterns
│
├── 🗂️ Documentation
│   └── docs/                        # Organized documentation
│       ├── README.md                # Documentation index
│       ├── LOCAL_SETUP.md           # Development setup
│       ├── WORKFLOW_DESIGN.md       # System workflow design
│       ├── IMPLEMENTATION_PLAN.md   # Technical roadmap
│       └── GCP_DEPLOYMENT_HANDOFF.md # Deployment guide
│
├── 🔐 Credentials (Local Only)
│   └── credentials/                 # Secure credential storage
│       ├── README.md                # Security documentation
│       ├── service-account-key.json # Google Drive service account
│       └── vertex-ai-key.json       # Vertex AI service account
│
├── 🚀 Cloud Run Jobs Architecture
│   └── jobs/                        # Cloud deployment components
│       ├── Dockerfile               # Job processor container
│       ├── Dockerfile.webhook       # Webhook service container
│       ├── job_processor.py         # Main job processing script
│       ├── main_with_jobs.py        # Webhook service
│       ├── job-config-clean.yaml    # Job deployment config
│       ├── cloudbuild.yaml          # Job processor build
│       ├── cloudbuild.webhook.yaml  # Webhook service build
│       └── .dockerignore            # Container optimization
│
├── 🤖 Core Application Components
│   ├── handlers/                    # Company-specific scrapers
│   │   ├── __init__.py             # Handler mapping
│   │   ├── __main__.py             # Handler dispatcher
│   │   ├── dynamic_handler_CAGECE.py
│   │   ├── dynamic_handler_CESAN.py
│   │   ├── dynamic_handler_COMPESA_acompanhamento.py
│   │   ├── dynamic_handler_COMPESA_aviso.py
│   │   ├── dynamic_handler_COPASA.py
│   │   ├── dynamic_handler_SANEAGO.py
│   │   └── dynamic_handler_SANEPAR.py
│   │
│   ├── analyzers/                   # AI document analysis
│   │   ├── __init__.py
│   │   ├── analyzer.py              # Main analyzer interface
│   │   ├── edital_analyzer.py       # Legacy analyzer
│   │   ├── orchestrator.py          # Analysis orchestration
│   │   ├── llm_backend.py           # AI backend integration
│   │   ├── models.py                # Data models
│   │   ├── prompt_store.py          # Prompt management
│   │   └── prompts/                 # Jinja2 prompt templates
│   │
│   ├── utils/                       # Utility modules
│   │   ├── __init__.py
│   │   ├── common_utils.py          # File operations
│   │   ├── gdrive_utils.py          # Google Drive integration
│   │   ├── notion_utils.py          # Notion API integration
│   │   ├── state_utils.py           # Persistent state management
│   │   ├── webhook_lock.py          # Request locking
│   │   └── persistent_state/        # State storage directories
│   │
│   └── config/                      # Configuration management
│       ├── __init__.py
│       └── app_config.py            # Centralized configuration
│
├── 💾 State Management
│   └── persistent_state/            # Persistent state across restarts
│       ├── cagece/
│       ├── cesan/
│       ├── compesa/
│       ├── copasa/
│       ├── saneago/
│       └── sanepar/
│
├── 📊 Monitoring & Development
│   ├── monitoring/                  # System monitoring tools
│   │   ├── gcp_monitor.py          # GCP monitoring script
│   │   ├── live_logs.py            # Live log viewer
│   │   └── SAFETY_README.md        # Monitoring safety guide
│   │
│   └── old_architecture/            # Legacy components
│       └── [archived files]         # Previous implementation
│
└── 🏠 Local Development
    └── local_output/                # Local testing output
```

### Output Directory Structure (Handler Generated)

Each handler creates organized output directories:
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

## 🔄 Cloud Run Jobs Workflow

### **Scalable Background Processing**

The system uses Cloud Run Jobs for reliable, scalable processing triggered by webhooks:

```
Notion Button → Webhook Service → Cloud Run Job → Handler → Analyzer → Google Drive → Notion Entry
```

#### **Workflow Steps:**
1. **Webhook Trigger**: Press button in company-specific Notion database
2. **Immediate Response**: Webhook service responds instantly to prevent timeouts
3. **Job Execution**: Cloud Run Job triggered with 30-minute timeout limit
4. **Company Routing**: Automatic handler selection based on company_id
5. **Document Scraping**: Download new processos using predefined keywords
6. **AI Analysis**: Gemini 2.0 Flash analysis with financial/technical extraction
7. **Cloud Storage**: Upload ZIP + Markdown to company-specific Google Drive folders
8. **Database Integration**: Create Notion entries with AI summaries and direct links

#### **Supported Companies with Webhook Integration:**
- **COPASA**: `2100e84fecbd808099c2f982d33bafe5`
- **SANEPAR**: `2110e84fecbd80c59835d0d6cc2e7b80` 
- **SANEAGO**: `2130e84fecbd80a7b3ecdb3c9043ec72`
- **COMPESA**: `2130e84fecbd808c9153d9068f86ea2f`
- **CAGECE**: `2130e84fecbd80209864c0639772a99a`
- **CESAN**: `2130e84fecbd80159b2bca5ed80d9074`

#### **Performance Metrics:**
- **Processing Time**: 2-5 minutes per processo (up to 30 minutes for complex jobs)
- **Cost**: ~$0.029 per analysis (Gemini 2.0 Flash)
- **Scalability**: Unlimited concurrent jobs via Cloud Run
- **Reliability**: Automatic retry and error recovery
- **Organization**: Company-specific folders with date-based structure
- **State Management**: Persistent state prevents duplicate processing across restarts

> 📋 **See WORKFLOW_DESIGN.md for complete technical implementation details**

## 🚀 Key Architecture Features

### Cloud Run Jobs (NEW)
- **🔥 Immediate Response**: Webhook responds instantly while job runs in background
- **⏱️ Extended Processing**: 30-minute timeout for complex document processing
- **📈 Auto-scaling**: Unlimited concurrent job execution
- **🛡️ Reliability**: Built-in retry mechanisms and error recovery
- **💾 Persistent State**: Prevents duplicate processing across container restarts
- **🔧 Containerized**: Fully containerized with Playwright dependencies

## 🔧 Recent Improvements (December 2025)

### ✅ Two-Service Cloud Run Jobs Architecture (NEW)
- **🚀 Webhook Service**: Immediate response Cloud Run Service for webhook requests
- **⚙️ Job Processor**: Background Cloud Run Job for heavy processing (30-minute timeout)
- **🔄 Separate Containers**: Independent scaling and deployment of services
- **📦 Container Optimization**: AMD64 builds for GCP compatibility, .dockerignore optimization
- **🔧 Google Cloud Secret Manager**: Production-ready credential management

### ✅ Persistent State Management (CRITICAL FIX)
- **💾 Solved Duplicate Processing**: Persistent state across container restarts
- **🔒 Atomic Operations**: File locking and backup systems for state management
- **📁 Organized Storage**: `persistent_state/` directory with company-specific folders
- **🛡️ Race Condition Prevention**: Webhook locking to prevent concurrent processing

### ✅ Security & Organization Improvements
- **🔐 Credential Security**: Moved all credentials to secure `credentials/` directory
- **📚 Documentation Organization**: Centralized docs in `docs/` folder with index
- **🚫 Enhanced .gitignore**: Proper credential exclusion and security patterns
- **📖 Security Documentation**: Comprehensive credential handling guidelines

### ✅ Google Drive Integration Fixes
- **🛠️ Fixed Folder Name Sanitization**: Removed forward slashes and invalid characters
- **🧹 Trailing Newline Cleanup**: Fixed API errors from malformed environment variables
- **✅ Proper Error Reporting**: Accurate success/failure reporting for uploads
- **📁 Organized Folder Structure**: Company-specific folder organization

### ✅ AI Document Analysis System
- **🧠 Gemini 2.0 Flash Integration**: Advanced AI-powered document analysis
- **💰 Financial Focus**: Intensive search for R$ and US$ values in all document sections
- **📋 Technical Specifications**: Preserves detailed technical requirements from complex documents
- **📄 Multi-Document Processing**: Handles ZIP archives with multiple PDFs (editals, annexos, planilhas)
- **🔄 Production Optimization**: Automatic cleanup of intermediate files (JSON, PDFs)
- **📊 Structured Output**: Comprehensive markdown reports with financial and technical data
- **💾 Cost Effective**: ~$0.029 per processo analysis with Gemini 2.0 Flash

### ✅ Centralized Configuration Management
- **🎯 Keyword Types**: Centralized keyword management (TUBOS, MEDIDORES, POLIMEROS)
- **🔄 Dynamic Extraction**: Webhook endpoints automatically determine keyword types
- **📉 Reduced Duplication**: 80% reduction in configuration redundancy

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


  python /Users/gabrielreginatto/Desktop/Code/EditalGCP/monitor.py \
    --webhook-url "https://YOUR_WEBHOOK_SERVICE_URL/webhook/sanepar-polimeros" \
    --auth-token "YOUR_FLASK_APP_SECURITY_TOKEN" \
    --json-payload '{"company_id": "SANEPAR-POLIMEROS"}' \
    --service-name "edital-gcp-processor" \
    --region "us-central1" \
    --timeout 1800 \
    --poll-interval 2


    python /Users/gabrielreginatto/Desktop/Code/EditalGCP/monitor.py \
    --webhook-url " https://edital-gcp-webhooks-545777443684.us-central1.run.app/webhook/sanepar-medidores" \
    --auth-token "wiftih-Fahcop-qezgo777" \
    --json-payload '{"company_id": "SANEPAR-MEDIDORES"}' \
    --service-name "edital-gcp-processor" \
    --region "us-central1" \
    --timeout 1800 \
    --poll-interval 2
