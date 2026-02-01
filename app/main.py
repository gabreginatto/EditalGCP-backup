import os
import signal
import subprocess
import json
import logging
import sys
import time
import zipfile
from datetime import datetime
from functools import wraps
from typing import Dict, Any, Optional, Tuple

from flask import Flask, request, jsonify, g

# Assuming utils are in the parent directory and PYTHONPATH is set appropriately or project is structured as a package
# If running Flask dev server from project root, imports should work.
from utils.common_utils import create_temp_run_dir, cleanup_temp_dir, CommonUtilsError
from utils.gdrive_utils import initialize_gdrive_service, upload_file_to_gdrive, create_shareable_link, upload_with_organized_structure, GDriveError
from utils.notion_utils import create_tender_page, NotionAPIError # initialize_notion_client is called within these
from config.app_config import get_company_config

# Import sync version of analyze_zip for use in Flask (sync context)
# analyze_zip is async, so we use analyze_zip_sync wrapper for Flask routes
try:
    from analyzers import analyze_zip_sync
except ImportError:
    def analyze_zip_sync(zip_path: str, company_id: str | None = None) -> str:
        logging.warning(f"analyze_zip_sync function not found or 'analyzers' module missing. Using placeholder for {zip_path}.")
        return f"Placeholder AI summary for {os.path.basename(zip_path)} (Company: {company_id}). Full analysis pending analyzer integration."

app = Flask(__name__)

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

# Application state
APP_START_TIME = datetime.utcnow()
APP_VERSION = os.getenv("APP_VERSION", "1.0.0")
_shutdown_requested = False

# Environment variables (ensure these are set in your environment)
FLASK_APP_SECURITY_TOKEN = os.getenv("FLASK_APP_SECURITY_TOKEN")
# NOTION_TOKEN and GDRIVE_SA_KEY_PATH are used by the utility modules


# =============================================================================
# Graceful Shutdown Handling
# =============================================================================

def handle_shutdown_signal(signum, frame):
    """Handle shutdown signals gracefully."""
    global _shutdown_requested
    signal_name = signal.Signals(signum).name
    logger.info(f"Received {signal_name} signal. Initiating graceful shutdown...")
    _shutdown_requested = True


# Register signal handlers (only in main process, not in Flask debug reloader)
if os.environ.get('WERKZEUG_RUN_MAIN') == 'true' or not app.debug:
    signal.signal(signal.SIGTERM, handle_shutdown_signal)
    signal.signal(signal.SIGINT, handle_shutdown_signal)


# =============================================================================
# Security Headers
# =============================================================================

@app.after_request
def add_security_headers(response):
    """Add security headers to all responses."""
    # Prevent MIME type sniffing
    response.headers['X-Content-Type-Options'] = 'nosniff'

    # Prevent clickjacking
    response.headers['X-Frame-Options'] = 'DENY'

    # XSS protection for legacy browsers
    response.headers['X-XSS-Protection'] = '1; mode=block'

    # Content Security Policy - restrictive for API
    response.headers['Content-Security-Policy'] = "default-src 'none'; frame-ancestors 'none'"

    # Referrer Policy
    response.headers['Referrer-Policy'] = 'strict-origin-when-cross-origin'

    # Permissions Policy - disable unnecessary features
    response.headers['Permissions-Policy'] = 'geolocation=(), microphone=(), camera=()'

    # Cache control for API responses (prevent caching sensitive data)
    if response.content_type and 'application/json' in response.content_type:
        response.headers['Cache-Control'] = 'no-store, no-cache, must-revalidate, private'
        response.headers['Pragma'] = 'no-cache'
        response.headers['Expires'] = '0'

    # HSTS - only enable if using HTTPS (check via X-Forwarded-Proto for proxied requests)
    forwarded_proto = request.headers.get('X-Forwarded-Proto', 'http')
    if request.is_secure or forwarded_proto == 'https':
        response.headers['Strict-Transport-Security'] = 'max-age=31536000; includeSubDomains'

    return response


# =============================================================================
# Response Helpers
# =============================================================================

def make_error_response(
    error: str,
    status_code: int = 400,
    error_code: Optional[str] = None,
    details: Optional[Dict[str, Any]] = None
) -> Tuple[Dict[str, Any], int]:
    """Create a standardized error response."""
    response = {
        "success": False,
        "error": error,
        "error_code": error_code or f"ERR_{status_code}",
        "timestamp": datetime.utcnow().isoformat() + "Z",
    }
    if details:
        response["details"] = details
    return jsonify(response), status_code


def make_success_response(
    data: Dict[str, Any],
    message: Optional[str] = None,
    status_code: int = 200
) -> Tuple[Dict[str, Any], int]:
    """Create a standardized success response."""
    response = {
        "success": True,
        "timestamp": datetime.utcnow().isoformat() + "Z",
        **data
    }
    if message:
        response["message"] = message
    return jsonify(response), status_code


# =============================================================================
# Request Validation
# =============================================================================

def require_auth(f):
    """Decorator to require authentication token."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not FLASK_APP_SECURITY_TOKEN:
            logger.error("CRITICAL: FLASK_APP_SECURITY_TOKEN is not set in the environment.")
            return make_error_response(
                "Server configuration error: missing security token.",
                status_code=500,
                error_code="CONFIG_ERROR"
            )

        auth_token = request.headers.get('X-Auth-Token')
        if auth_token != FLASK_APP_SECURITY_TOKEN:
            logger.warning(f"Invalid or missing auth token from {request.remote_addr}")
            return make_error_response(
                "Unauthorized",
                status_code=401,
                error_code="UNAUTHORIZED"
            )

        return f(*args, **kwargs)
    return decorated_function


def require_json(f):
    """Decorator to require JSON payload."""
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not request.is_json:
            return make_error_response(
                "Request must be JSON",
                status_code=400,
                error_code="INVALID_CONTENT_TYPE"
            )

        data = request.get_json(silent=True)
        if data is None:
            return make_error_response(
                "Invalid JSON payload",
                status_code=400,
                error_code="INVALID_JSON"
            )

        g.json_data = data
        return f(*args, **kwargs)
    return decorated_function


def validate_company_request(data: Dict[str, Any]) -> Tuple[Optional[str], Optional[Dict[str, Any]]]:
    """
    Validate company request data.

    Returns:
        Tuple of (error_message, validated_config) - error_message is None on success
    """
    company_id = data.get("company_id")
    if not company_id:
        return "Missing required parameter: company_id", None

    if not isinstance(company_id, str):
        return "company_id must be a string", None

    company_cfg = get_company_config(company_id)
    if not company_cfg:
        return f"Configuration not found for company_id: {company_id}", None

    # Validate and merge config
    notion_database_id = data.get("notion_database_id") or company_cfg.get("notion_database_id")
    if not notion_database_id:
        return f"Missing notion_database_id for company {company_id}", None

    keywords = data.get("keywords") or company_cfg.get("handler_keywords", [])
    if keywords and not isinstance(keywords, list):
        return "keywords must be a list", None

    validated = {
        "company_id": company_id,
        "notion_database_id": notion_database_id,
        "keywords": keywords,
        "gdrive_folder_id": company_cfg.get("gdrive_folder_id"),
        "company_config": company_cfg,
    }

    return None, validated


# =============================================================================
# Health Check Endpoints
# =============================================================================

@app.route('/health', methods=['GET'])
def health_check():
    """
    Basic health check endpoint.

    Returns 200 if the application is running.
    Used by load balancers and container orchestration.
    """
    return jsonify({
        "status": "healthy",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "version": APP_VERSION,
    }), 200


@app.route('/ready', methods=['GET'])
def readiness_check():
    """
    Readiness check endpoint.

    Checks if the application is ready to handle requests.
    Verifies critical configuration is present.
    """
    issues = []

    # Check required environment variables
    if not FLASK_APP_SECURITY_TOKEN:
        issues.append("FLASK_APP_SECURITY_TOKEN not configured")

    if not os.getenv("NOTION_TOKEN"):
        issues.append("NOTION_TOKEN not configured")

    gdrive_key_path = os.getenv("GDRIVE_SA_KEY_PATH")
    if not gdrive_key_path:
        issues.append("GDRIVE_SA_KEY_PATH not configured")
    elif not os.path.exists(gdrive_key_path):
        issues.append(f"GDRIVE_SA_KEY_PATH file not found: {gdrive_key_path}")

    # Check if shutdown is requested
    if _shutdown_requested:
        issues.append("Shutdown in progress")

    uptime_seconds = (datetime.utcnow() - APP_START_TIME).total_seconds()

    if issues:
        return jsonify({
            "status": "not_ready",
            "timestamp": datetime.utcnow().isoformat() + "Z",
            "version": APP_VERSION,
            "uptime_seconds": uptime_seconds,
            "issues": issues,
        }), 503

    return jsonify({
        "status": "ready",
        "timestamp": datetime.utcnow().isoformat() + "Z",
        "version": APP_VERSION,
        "uptime_seconds": uptime_seconds,
    }), 200


@app.route('/info', methods=['GET'])
def app_info():
    """
    Application information endpoint.

    Returns version and configuration status (not values).
    """
    return jsonify({
        "app_name": "EditalGCP",
        "version": APP_VERSION,
        "start_time": APP_START_TIME.isoformat() + "Z",
        "uptime_seconds": (datetime.utcnow() - APP_START_TIME).total_seconds(),
        "config_status": {
            "security_token_configured": bool(FLASK_APP_SECURITY_TOKEN),
            "notion_token_configured": bool(os.getenv("NOTION_TOKEN")),
            "gdrive_configured": bool(os.getenv("GDRIVE_SA_KEY_PATH")),
        }
    }), 200

@app.route('/webhook/trigger-handler', methods=['POST'])
@require_auth
@require_json
def trigger_handler_webhook():
    """
    Main webhook endpoint to trigger handler execution.

    Expects JSON payload with:
    - company_id (required): Company identifier (e.g., "COPASA", "CAGECE")
    - notion_database_id (optional): Override Notion database ID
    - keywords (optional): Override handler keywords
    """
    request_id = f"{datetime.utcnow().strftime('%Y%m%d%H%M%S')}_{os.urandom(4).hex()}"
    logger.info(f"[{request_id}] Processing webhook request from {request.remote_addr}")

    # Check if shutdown is in progress
    if _shutdown_requested:
        logger.warning(f"[{request_id}] Rejecting request - shutdown in progress")
        return make_error_response(
            "Service is shutting down",
            status_code=503,
            error_code="SERVICE_UNAVAILABLE"
        )

    # Validate request data
    data = g.json_data
    error_msg, validated = validate_company_request(data)
    if error_msg:
        logger.warning(f"[{request_id}] Validation failed: {error_msg}")
        return make_error_response(error_msg, status_code=400, error_code="VALIDATION_ERROR")

    company_id = validated["company_id"]
    notion_database_id = validated["notion_database_id"]
    keywords = validated["keywords"]
    target_gdrive_folder_id = validated["gdrive_folder_id"]

    if not target_gdrive_folder_id:
        logger.warning(f"[{request_id}] Missing gdrive_folder_id for company {company_id}")

    logger.info(f"[{request_id}] Processing: Company={company_id}, NotionDB={notion_database_id}")

    temp_dir = None
    gdrive_service = None
    results = {"success": True, "processed_tenders": [], "errors": []}

    try:
        # 2. Create temp dir
        logger.info("Creating temporary run directory...")
        temp_dir = create_temp_run_dir(prefix=f"{company_id}_")
        logger.info(f"Temporary directory created: {temp_dir}")

        # Initialize Google Drive Service (do this once)
        try:
            gdrive_service = initialize_gdrive_service()
            logger.info("Google Drive service initialized.")
        except (ValueError, GDriveError) as e:
            logger.error(f"Failed to initialize Google Drive service: {e}", exc_info=True)
            results["errors"].append(f"GDrive Service Init Error: {e}")
            # Depending on requirements, you might choose to abort or continue without GDrive
            # For now, we'll let it proceed and fail on upload if gdrive_service is None

        # 3. Subprocess.run(['python','-m','handlers', ...])
        handler_command = [
            'python',
            '-m', 'handlers', # Assumes handlers/__main__.py exists and is executable
            '--company-id', company_id,
            '--notion-db-id', notion_database_id,
            '--output-dir', temp_dir
        ]
        if keywords and isinstance(keywords, list):
            handler_command.extend(['--keywords'] + keywords)

        # Get handler timeout from company config (default 600 seconds = 10 minutes)
        handler_timeout = validated.get("company_config", {}).get("handler_timeout", 600)

        logger.info(f"[{request_id}] Running handler subprocess (timeout={handler_timeout}s): {' '.join(handler_command)}")
        try:
            process = subprocess.run(
                handler_command,
                capture_output=True,
                text=True,
                check=False,
                timeout=handler_timeout
            )
        except subprocess.TimeoutExpired:
            error_msg = f"Handler subprocess for {company_id} timed out after {handler_timeout} seconds"
            logger.error(f"[{request_id}] {error_msg}")
            results["errors"].append(error_msg)
            results["success"] = False
            return jsonify(results), 504  # Gateway Timeout

        if process.returncode != 0:
            error_msg = f"Handler subprocess for {company_id} failed. Return code: {process.returncode}. Stderr: {process.stderr.strip()}"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            # Even if handler fails, we might have partial results or want to report failure clearly.
            # The workflow implies parsing JSON even on failure, so let's try.

        logger.info(f"Handler subprocess stdout for {company_id}: {process.stdout.strip()}")
        logger.info(f"Handler subprocess stderr for {company_id}: {process.stderr.strip()}")

        # 4. Parse JSON from handler output
        try:
            handler_output = json.loads(process.stdout)
            logger.info(f"Parsed handler output for {company_id}: {handler_output}")
        except json.JSONDecodeError as e:
            error_msg = f"Failed to parse JSON output from handler for {company_id}: {e}. Raw output: {process.stdout.strip()}"
            logger.error(error_msg)
            results["errors"].append(error_msg)
            # If JSON parsing fails, we cannot proceed with tender processing
            raise CommonUtilsError(error_msg) # Propagate to main try-except for cleanup

        # Check handler success status (separate from having results)
        if not handler_output.get("success", False):
            error_msg = handler_output.get('error_message', 'Handler reported failure without details')
            logger.warning(f"[{request_id}] Handler for {company_id} reported failure: {error_msg}")
            results["errors"].append(error_msg)

        # Check if there are any tenders to process (success with no results is valid)
        if not handler_output.get("new_tenders_processed"):
            logger.info(f"[{request_id}] Handler for {company_id} found no new tenders to process")

        # 5. For each tender invoke analyze_zip()
        # 6. Upload ZIP to Drive (gdrive_utils) get link
        # 7. Build Notion properties and create_tender_page()
        processed_tenders_info = []
        for tender in handler_output.get("new_tenders_processed", []):
            tender_id = tender.get("tender_id")
            tender_title = tender.get("title")
            downloaded_zip_path = tender.get("downloaded_zip_path") # Should be absolute path or relative to temp_dir
            source_url = tender.get("source_url")

            if not all([tender_id, tender_title, downloaded_zip_path, source_url]):
                logger.warning(f"Skipping tender due to missing data: {tender}")
                results["errors"].append(f"Incomplete tender data from handler: {tender_id or 'Unknown ID'}")
                continue
            
            # Ensure downloaded_zip_path is absolute
            if not os.path.isabs(downloaded_zip_path) and temp_dir:
                current_zip_path = os.path.join(temp_dir, downloaded_zip_path)
            else:
                current_zip_path = downloaded_zip_path

            if not os.path.exists(current_zip_path):
                logger.error(f"ZIP file not found for tender {tender_id} at path: {current_zip_path}")
                results["errors"].append(f"ZIP file missing for tender {tender_id}: {current_zip_path}")
                continue

            # Verify ZIP file integrity before processing
            try:
                with zipfile.ZipFile(current_zip_path, 'r') as zf:
                    bad_file = zf.testzip()
                    if bad_file:
                        logger.error(f"Corrupted file in ZIP for tender {tender_id}: {bad_file}")
                        results["errors"].append(f"ZIP file corrupted for tender {tender_id}: contains bad file {bad_file}")
                        continue
            except zipfile.BadZipFile as e:
                logger.error(f"Invalid ZIP file for tender {tender_id} at {current_zip_path}: {e}")
                results["errors"].append(f"ZIP file invalid for tender {tender_id}: {e}")
                continue
            except Exception as e:
                logger.error(f"Error verifying ZIP for tender {tender_id}: {e}")
                results["errors"].append(f"ZIP verification failed for tender {tender_id}: {e}")
                continue

            logger.info(f"Processing tender: {tender_id} - {tender_title}")
            tender_data_for_notion = {
                "tender_id": tender_id,
                "title": tender_title,
                "source_url": source_url,
                "company_id": company_id,
                "status": "Em Análise" # Initial status after processing
            }

            # Invoke analyze_zip_sync() - using sync version for Flask context
            try:
                logger.info(f"Analyzing ZIP for tender {tender_id}: {current_zip_path}")
                # Pass company_id to analyze_zip_sync for context
                ai_summary = analyze_zip_sync(current_zip_path, company_id=company_id)
                tender_data_for_notion["ai_summary"] = ai_summary
                logger.info(f"AI Summary for {tender_id}: {ai_summary[:100] if ai_summary else 'None'}...")
            except Exception as e:
                logger.error(f"Error analyzing ZIP for tender {tender_id}: {e}", exc_info=True)
                results["errors"].append(f"Analysis Error ({tender_id}): {e}")
                tender_data_for_notion["ai_summary"] = f"Error during AI analysis: {e}"
            
            # Upload files to Drive with organized structure
            gdrive_zip_id = None
            gdrive_analysis_id = None
            organized_folder_id = None
            if gdrive_service:
                try:
                    if not target_gdrive_folder_id:
                         logger.warning(f"No gdrive_folder_id configured for company {company_id}, cannot upload {tender_id}")
                         results["errors"].append(f"Missing GDrive folder ID in config for {company_id}, upload skipped for {tender_id}.")
                    else:
                        logger.info(f"Uploading files to Google Drive with organized structure for tender {tender_id}...")
                        
                        # Upload ZIP file to organized subfolder
                        gdrive_zip_name = f"{company_id}_{tender_id.replace('/', '-')}.zip"
                        gdrive_zip_id, organized_folder_id = upload_with_organized_structure(
                            gdrive_service, current_zip_path, target_gdrive_folder_id, 
                            tender_title, tender_id, file_name=gdrive_zip_name
                        )
                        
                        if gdrive_zip_id:
                            logger.info(f"ZIP uploaded to organized folder for tender {tender_id}. File ID: {gdrive_zip_id}")
                            shareable_link = create_shareable_link(gdrive_service, gdrive_zip_id)
                            if shareable_link:
                                tender_data_for_notion["gdrive_zip_url"] = shareable_link
                                logger.info(f"GDrive ZIP shareable link for {tender_id}: {shareable_link}")
                            else:
                                results["errors"].append(f"Failed to create GDrive ZIP shareable link for {tender_id} (File ID: {gdrive_zip_id})")
                        else:
                            results["errors"].append(f"Failed to upload ZIP to GDrive for tender {tender_id}")
                        
                        # Look for and upload analysis markdown file
                        analysis_dir = os.path.join(os.path.dirname(current_zip_path), "analysis_results")
                        if os.path.exists(analysis_dir):
                            # Find the most recent consolidated markdown file
                            markdown_files = [f for f in os.listdir(analysis_dir) if f.endswith('.md') and 'consolidated' in f]
                            if markdown_files:
                                # Sort by modification time to get the most recent
                                markdown_files.sort(key=lambda x: os.path.getmtime(os.path.join(analysis_dir, x)), reverse=True)
                                latest_markdown = markdown_files[0]
                                markdown_path = os.path.join(analysis_dir, latest_markdown)
                                
                                # Upload markdown file to the same organized folder
                                gdrive_analysis_name = f"analysis_{company_id}_{tender_id.replace('/', '-')}.md"
                                gdrive_analysis_id = upload_file_to_gdrive(
                                    gdrive_service, markdown_path, organized_folder_id, 
                                    file_name=gdrive_analysis_name
                                )
                                
                                if gdrive_analysis_id:
                                    logger.info(f"Analysis markdown uploaded for tender {tender_id}. File ID: {gdrive_analysis_id}")
                                    analysis_shareable_link = create_shareable_link(gdrive_service, gdrive_analysis_id)
                                    if analysis_shareable_link:
                                        tender_data_for_notion["gdrive_analysis_url"] = analysis_shareable_link
                                        logger.info(f"GDrive analysis shareable link for {tender_id}: {analysis_shareable_link}")
                                    else:
                                        results["errors"].append(f"Failed to create GDrive analysis shareable link for {tender_id}")
                                else:
                                    results["errors"].append(f"Failed to upload analysis markdown to GDrive for {tender_id}")
                            else:
                                logger.warning(f"No consolidated markdown file found for tender {tender_id}")
                        else:
                            logger.warning(f"Analysis results directory not found for tender {tender_id}")
                            
                except (GDriveError, FileNotFoundError) as e:
                    logger.error(f"Error with GDrive for tender {tender_id}: {e}", exc_info=True)
                    results["errors"].append(f"GDrive Error ({tender_id}): {e}")
            else:
                 logger.warning("GDrive service not available, skipping upload.")
                 results["errors"].append(f"GDrive service not available, upload skipped for {tender_id}.")

            # Build Notion properties and create_tender_page()
            try:
                logger.info(f"Creating Notion page for tender {tender_id} in DB {notion_database_id}...")
                # Additional properties can be passed if needed
                notion_page = create_tender_page(
                    database_id=notion_database_id,
                    tender_id=tender_data_for_notion["tender_id"],
                    title=tender_data_for_notion["title"],
                    source_url=tender_data_for_notion["source_url"],
                    ai_summary=tender_data_for_notion.get("ai_summary"),
                    status=tender_data_for_notion["status"],
                    company_id=tender_data_for_notion["company_id"],
                    gdrive_link=tender_data_for_notion.get("gdrive_zip_url"),
                    markdown_gdrive_link=tender_data_for_notion.get("gdrive_analysis_url")
                )
                logger.info(f"Notion page created for {tender_id}. Page ID: {notion_page.get('id')}")
                processed_tenders_info.append({
                    "tender_id": tender_id,
                    "title": tender_title,
                    "notion_page_id": notion_page.get('id'),
                    "notion_page_url": notion_page.get('url'),
                    "gdrive_zip_url": tender_data_for_notion.get("gdrive_zip_url"),
                    "gdrive_analysis_url": tender_data_for_notion.get("gdrive_analysis_url")
                })
            except NotionAPIError as e:
                logger.error(f"Error creating Notion page for tender {tender_id}: {e}", exc_info=True)
                results["errors"].append(f"Notion Error ({tender_id}): {e}")
        
        results["processed_tenders"] = processed_tenders_info
        results["request_id"] = request_id
        results["company_id"] = company_id

        if not results["errors"]:
            results["message"] = f"Successfully processed {len(processed_tenders_info)} tenders for {company_id}"
            logger.info(f"[{request_id}] Success: {len(processed_tenders_info)} tenders processed")
            return make_success_response(results)
        else:
            results["message"] = f"Processed with {len(results['errors'])} errors. {len(processed_tenders_info)} tenders handled."
            results["success"] = False
            logger.warning(f"[{request_id}] Completed with errors: {len(results['errors'])} errors")
            return jsonify(results), 207  # 207 Multi-Status for partial success

    except CommonUtilsError as e:
        logger.critical(f"[{request_id}] Critical CommonUtilsError: {e}", exc_info=True)
        return make_error_response(
            f"Processing error: {e}",
            status_code=500,
            error_code="PROCESSING_ERROR",
            details={"request_id": request_id, "company_id": company_id}
        )
    except Exception as e:
        logger.critical(f"[{request_id}] Unexpected error: {e}", exc_info=True)
        return make_error_response(
            f"Internal server error",
            status_code=500,
            error_code="INTERNAL_ERROR",
            details={"request_id": request_id}
        )
    finally:
        # Cleanup temp dir
        if temp_dir:
            logger.info(f"[{request_id}] Cleaning up temp directory: {temp_dir}")
            try:
                cleanup_temp_dir(temp_dir)
            except CommonUtilsError as e:
                logger.error(f"[{request_id}] Cleanup failed: {e}", exc_info=True)

if __name__ == '__main__':
    # For local development: flask run --host=0.0.0.0 --port=8080
    # Ensure FLASK_APP=app/main.py is set in your environment, along with other required env vars.
    logger.info("Starting Flask application for local development.")
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', 8080)), debug=True)
