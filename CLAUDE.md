# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

WHEN BUILDING THE DOCKER IMAGE, ALWAYS CHECK IF ALL THE ENVIRONMENT VARIABLES ARE SET AND VALID.

## Project Overview

EditalGCP is a tender/procurement document scraping and analysis system that automates the collection, processing, and organization of public procurement documents from Brazilian water and sanitation companies. The system uses a Flask web application with Playwright-based handlers to scrape documents, analyze them, and integrate with Google Drive and Notion for storage and tracking.

## Architecture

### Core Components

1. **Flask Web Application** (`app/main.py`)
   - Webhook endpoint `/webhook/trigger-handler` for external triggers
   - Orchestrates the entire workflow: handler execution → document analysis → cloud storage → Notion integration
   - Handles authentication via `X-Auth-Token` header

2. **Handler System** (`handlers/`)
   - Company-specific scrapers using Playwright for browser automation
   - Each handler implements a `run_handler()` function with standardized interface
   - Handlers are mapped in `handlers/__init__.py:COMPANY_HANDLER_MAP`
   - Main dispatcher in `handlers/__main__.py` routes requests to appropriate handlers

3. **Utility Modules** (`utils/`)
   - `common_utils.py`: Temporary directory management and file operations
   - `gdrive_utils.py`: Google Drive integration for file uploads and sharing
   - `notion_utils.py`: Notion API integration for tender page creation

4. **Configuration** (`config/app_config.py`)
   - Company-specific settings including target URLs, Google Drive folders, and Notion databases
   - Centralized configuration mapping via `COMPANY_CONFIG`

### Handler Pattern

All handlers follow a consistent interface:
- Function signature: `run_handler(company_id, output_dir, keywords, notion_database_id)`
- Return format: List of dictionaries with `tender_id`, `title`, `downloaded_zip_path`, `source_url`
- Use Playwright for browser automation and document downloading
- Save files to organized directory structure with archives, logs, screenshots, and temp folders

### Supported Companies

Current handlers support: CAGECE, CESAN, SANEAGO, SANEPAR, COMPESA (both acompanhamento and aviso), COPASA

## Development Commands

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

### Docker Operations

**CRITICAL RULE: Container Deployment Checklist**

Before building/deploying the Docker container, ALWAYS verify:

1. **Environment Variables**: `.env` file exists and contains ALL required variables
2. **Credential Files**: Both credential files exist and are valid:
   - `service-account-key.json` (Google Drive service account)
   - `vertex-ai-key.json` (Vertex AI/Gemini API service account)
3. **Docker Compose Configuration**: Uses `env_file: .env` to load all environment variables
4. **Persistent State**: Verify persistent state volumes are properly mounted for StateManager

```bash
# Pre-deployment verification
ls -la .env service-account-key.json vertex-ai-key.json

# Build image
docker build -t edital-gcp .

# Deploy with docker-compose (PREFERRED METHOD)
docker-compose up -d

# Verify credentials are loaded in container
docker exec <container> env | grep -E "(NOTION|GDRIVE|GOOGLE)"
docker exec <container> ls -la /app/service-account-key.json /app/vertex-ai-key.json
```

**WARNING**: Container will fail to process documents properly if any credentials are missing!

## Environment Variables

Required environment variables in `.env` file:

**Core Application:**
- `FLASK_APP_SECURITY_TOKEN`: Authentication token for webhook endpoint
- `NOTION_TOKEN`: Notion API token for database operations

**Google Services:**
- `GDRIVE_SA_KEY_PATH`: Path to Google Drive service account key file
- `GOOGLE_APPLICATION_CREDENTIALS`: Path to Vertex AI service account key file

**Company-specific Notion Database IDs:**
- `COPASA_NOTION_DB_ID`, `SANEPAR_NOTION_DB_ID`, `SANEAGO_NOTION_DB_ID`
- `COMPESA_NOTION_DB_ID`, `CAGECE_NOTION_DB_ID`, `CESAN_NOTION_DB_ID`

**Company-specific Google Drive Folder IDs:**
- `COPASA_GDRIVE_FOLDER_ID`, `SANEPAR_GDRIVE_FOLDER_ID`, `SANEAGO_GDRIVE_FOLDER_ID`
- `COMPESA_GDRIVE_FOLDER_ID`, `CAGECE_GDRIVE_FOLDER_ID`, `CESAN_GDRIVE_FOLDER_ID`

**RULE**: All variables must be present in `.env` file for proper container operation.

## File Organization

The system maintains organized output directories:
- `archives/`: Downloaded ZIP files and extracted contents
- `logs/`: Handler execution logs with timestamps
- `screenshots/`: Browser screenshots for debugging
- `temp/`: Temporary files during processing
- `processed_*.json`: State files tracking processed items

## Handler Interface Requirements

When creating new handlers, ensure:
1. Implement `run_handler()` with the standard signature
2. Return list of tender dictionaries with required fields
3. Save files to provided `output_dir` with proper subdirectory structure
4. Use consistent logging format with timestamps
5. Handle errors gracefully and return appropriate status