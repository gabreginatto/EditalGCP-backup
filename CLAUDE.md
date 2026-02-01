# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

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

```bash
# Build image
docker build -t edital-gcp .

# Run container
docker run -p 8080:8080 edital-gcp
```

## Environment Variables

Required environment variables:
- `FLASK_APP_SECURITY_TOKEN`: Authentication token for webhook endpoint
- `NOTION_TOKEN`: Notion API token for database operations
- `GDRIVE_SA_KEY_PATH`: Path to Google Drive service account key file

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

---

## Healer Agent Workflow (Autonomous Debugging)

This project includes an autonomous debugging system for fixing handler failures without manual intervention.

### Slash Commands

| Command | Purpose |
|---------|---------|
| `/healer` | Full autonomous debugging agent - runs, diagnoses, fixes, and verifies handlers |
| `/fix-handler {COMPANY}` | Fix a specific company's handler |
| `/fix-all-handlers` | Batch fix all handlers sequentially |

### How It Works

1. **Run Handler**: Execute the handler and observe failures
2. **Diagnose**: Use Playwright MCP tools (`browser_snapshot`, `browser_navigate`) to inspect live page
3. **Fix**: Update Python code (selectors, timing, navigation logic)
4. **Verify**: Re-run until successful
5. **Commit**: Save the fix with descriptive message

### Debugging Infrastructure

```
debugging/
├── __init__.py
├── trace_config.py      # Playwright tracing configuration
├── traced_runner.py     # Run handlers with full tracing
└── portal_patterns.md   # Domain knowledge for each portal
```

### Using MCP Tools for Debugging

```bash
# Navigate to portal
browser_navigate url="https://portal.example.com"

# Get page structure (best for debugging)
browser_snapshot

# Check JavaScript errors
browser_console_messages

# Take screenshot
browser_take_screenshot
```

### Portal-Specific Knowledge

See `debugging/portal_patterns.md` for:
- COPASA: SAP UI5 patterns, virtualized tables
- CESAN: iframe handling
- SANEAGO: Calendar picker, modals
- And more...

### Example Workflow

```bash
# Fix COPASA handler
User: /fix-handler COPASA

# Claude will:
# 1. Run: python handlers/dynamic_handler_copasa.py --output-dir ./test --keywords "teste"
# 2. Observe failure
# 3. Use browser_snapshot to inspect page
# 4. Fix selector in Python code
# 5. Re-run and verify
# 6. Commit fix
```

### Traced Debugging

For detailed traces:
```bash
python -m debugging.traced_runner --company-id COPASA --output-dir ./traces --keywords "teste"
```

This captures:
- Screenshots at each step
- DOM snapshots
- Console messages
- Network requests