import os
import subprocess
import json
import logging
from flask import Flask, request, jsonify

# Enhanced imports with proper integrations
from utils.common_utils import create_temp_run_dir, cleanup_temp_dir, CommonUtilsError
from utils.gdrive_utils import upload_tender_files, GDriveError
from utils.notion_utils import create_tender_entry_from_analysis, NotionAPIError
from config.app_config import get_company_config

# Proper analyzer integration
try:
    from analyzers import analyze_zip
    logger = logging.getLogger(__name__)
    logger.info("✅ EditalAnalyzer integration loaded successfully")
except ImportError as e:
    logger = logging.getLogger(__name__)
    logger.error(f"❌ Failed to import analyzers module: {e}")
    def analyze_zip(zip_path: str, company_id: str | None = None) -> str:
        raise ImportError("analyzers module not properly configured. Please check analyzers/__init__.py")

app = Flask(__name__)

# Configure logging
logging.basicConfig(level=logging.INFO,
                    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

@app.route('/health', methods=['GET'])
def health_check():
    """Health check endpoint for container monitoring."""
    return jsonify({"status": "healthy"}), 200

# Environment variables (ensure these are set in your environment)
FLASK_APP_SECURITY_TOKEN = os.getenv("FLASK_APP_SECURITY_TOKEN")
# NOTION_TOKEN and GDRIVE_SA_KEY_PATH are used by the utility modules

def create_company_webhook(company_id: str):
    """Factory function to create company-specific webhook handlers."""
    def company_webhook():
        logger.info(f"Received request on /webhook/{company_id.lower()}")
        
        # 1. Validate token
        auth_token = request.headers.get('X-Auth-Token')
        if not FLASK_APP_SECURITY_TOKEN:
            logger.error("CRITICAL: FLASK_APP_SECURITY_TOKEN is not set in the environment.")
            return jsonify({"success": False, "error": "Server configuration error: missing security token."}), 500
        
        if auth_token != FLASK_APP_SECURITY_TOKEN:
            logger.warning(f"Invalid or missing token. Received: {auth_token}")
            return jsonify({"success": False, "error": "Unauthorized"}), 401
        
        # Set company_id directly since it's known from the route
        data = {"company_id": company_id}
        
        # Check if Notion sent any data (it might send selected properties)
        try:
            request_data = request.get_json()
            if request_data:
                logger.info(f"Received data from Notion: {request_data}")
                # Merge any incoming data with our company_id
                data.update(request_data)
        except:
            # If no JSON body, that's okay
            pass
        
        # Continue with the existing webhook logic
        return process_company_webhook(data)
    
    # Set a unique function name for Flask routing
    company_webhook.__name__ = f'{company_id.lower()}_webhook'
    return company_webhook

# Register keyword-specific webhooks for all companies

# COPASA keyword-specific webhooks
@app.route('/webhook/copasa-tubos', methods=['POST'])
def copasa_tubos_webhook():
    return create_company_webhook('COPASA-TUBOS')()

@app.route('/webhook/copasa-medidores', methods=['POST'])
def copasa_medidores_webhook():
    return create_company_webhook('COPASA-MEDIDORES')()

@app.route('/webhook/copasa-polimeros', methods=['POST'])
def copasa_polimeros_webhook():
    return create_company_webhook('COPASA-POLIMEROS')()

# SANEPAR keyword-specific webhooks
@app.route('/webhook/sanepar-tubos', methods=['POST'])
def sanepar_tubos_webhook():
    return create_company_webhook('SANEPAR-TUBOS')()

@app.route('/webhook/sanepar-medidores', methods=['POST'])
def sanepar_medidores_webhook():
    return create_company_webhook('SANEPAR-MEDIDORES')()

@app.route('/webhook/sanepar-polimeros', methods=['POST'])
def sanepar_polimeros_webhook():
    return create_company_webhook('SANEPAR-POLIMEROS')()

# SANEAGO keyword-specific webhooks
@app.route('/webhook/saneago-tubos', methods=['POST'])
def saneago_tubos_webhook():
    return create_company_webhook('SANEAGO-TUBOS')()

@app.route('/webhook/saneago-medidores', methods=['POST'])
def saneago_medidores_webhook():
    return create_company_webhook('SANEAGO-MEDIDORES')()

@app.route('/webhook/saneago-polimeros', methods=['POST'])
def saneago_polimeros_webhook():
    return create_company_webhook('SANEAGO-POLIMEROS')()

# COMPESA keyword-specific webhooks
@app.route('/webhook/compesa-tubos', methods=['POST'])
def compesa_tubos_webhook():
    return create_company_webhook('COMPESA-TUBOS')()

@app.route('/webhook/compesa-medidores', methods=['POST'])
def compesa_medidores_webhook():
    return create_company_webhook('COMPESA-MEDIDORES')()

@app.route('/webhook/compesa-polimeros', methods=['POST'])
def compesa_polimeros_webhook():
    return create_company_webhook('COMPESA-POLIMEROS')()

# CAGECE keyword-specific webhooks
@app.route('/webhook/cagece-tubos', methods=['POST'])
def cagece_tubos_webhook():
    return create_company_webhook('CAGECE-TUBOS')()

@app.route('/webhook/cagece-medidores', methods=['POST'])
def cagece_medidores_webhook():
    return create_company_webhook('CAGECE-MEDIDORES')()

@app.route('/webhook/cagece-polimeros', methods=['POST'])
def cagece_polimeros_webhook():
    return create_company_webhook('CAGECE-POLIMEROS')()

# CESAN keyword-specific webhooks
@app.route('/webhook/cesan-tubos', methods=['POST'])
def cesan_tubos_webhook():
    return create_company_webhook('CESAN-TUBOS')()

@app.route('/webhook/cesan-medidores', methods=['POST'])
def cesan_medidores_webhook():
    return create_company_webhook('CESAN-MEDIDORES')()

@app.route('/webhook/cesan-polimeros', methods=['POST'])
def cesan_polimeros_webhook():
    return create_company_webhook('CESAN-POLIMEROS')()

# Keep the original generic webhook for backward compatibility
@app.route('/webhook/trigger-handler', methods=['POST'])
def trigger_handler_webhook():
    logger.info("Received request on /webhook/trigger-handler")

    # 1. Validate token
    auth_token = request.headers.get('X-Auth-Token')
    if not FLASK_APP_SECURITY_TOKEN:
        logger.error("CRITICAL: FLASK_APP_SECURITY_TOKEN is not set in the environment.")
        return jsonify({"success": False, "error": "Server configuration error: missing security token."}), 500
    
    if auth_token != FLASK_APP_SECURITY_TOKEN:
        logger.warning(f"Invalid or missing token. Received: {auth_token}")
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    # Extract parameters from request
    try:
        data = request.get_json()
        if data is None:
            logger.warning("Request payload is not JSON or is empty.")
            return jsonify({"success": False, "error": "Invalid request: payload must be JSON."}), 400
        
        return process_company_webhook(data)
    except Exception as e:
        logger.error(f"Error processing request: {e}", exc_info=True)
        return jsonify({"success": False, "error": f"Error processing request: {e}"}), 500

def process_company_webhook(data: dict):
    """Process webhook for a specific company."""
    try:
        company_id = data.get("company_id")
        if not company_id:
            logger.warning(f"Missing company_id in payload. Data: {data}")
            return jsonify({"success": False, "error": "Missing required parameter: company_id"}), 400

        company_cfg = get_company_config(company_id)
        if not company_cfg:
            logger.warning(f"No configuration found for company_id: {company_id}")
            return jsonify({"success": False, "error": f"Configuration not found for company_id: {company_id}"}), 400

        # Prioritize request payload, fallback to company config, then to defaults
        notion_database_id = data.get("notion_database_id") or company_cfg.get("notion_database_id")
        keywords = data.get("keywords") or company_cfg.get("handler_keywords", [])
        target_gdrive_folder_id = company_cfg.get("gdrive_folder_id") # This comes from config primarily

        if not notion_database_id:
            logger.warning(f"Missing notion_database_id for company {company_id} in payload and config.")
            return jsonify({"success": False, "error": f"Missing notion_database_id for company {company_id}"}), 400
        
        if not target_gdrive_folder_id:
            logger.warning(f"Missing gdrive_folder_id in configuration for company {company_id}.")
            # Decide if this is fatal or just a warning for upload skip
            # For now, this will cause uploads to be skipped later, which is handled.

        logger.info(f"Processing request for Company ID: {company_id}, Notion DB ID: {notion_database_id}, GDrive Folder ID: {target_gdrive_folder_id}")

        temp_dir = None
        results = {"success": True, "processed_tenders": [], "errors": []}

        try:
            # 2. Create temp dir
            logger.info("Creating temporary run directory...")
            temp_dir = create_temp_run_dir(prefix=f"{company_id}_")
            logger.info(f"Temporary directory created: {temp_dir}")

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
        
            logger.info(f"Running handler subprocess: {' '.join(handler_command)}")
            # Redirect stderr to prevent log output from mixing with JSON stdout
            process = subprocess.run(handler_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, 
                                   text=True, check=False)

            if process.returncode != 0:
                error_msg = f"Handler subprocess for {company_id} failed. Return code: {process.returncode}. Stderr: {process.stderr.strip()}"
                logger.error(error_msg)
                results["errors"].append(error_msg)
                # Even if handler fails, we might have partial results or want to report failure clearly.
                # The workflow implies parsing JSON even on failure, so let's try.

            logger.info(f"Handler subprocess stdout for {company_id}: {process.stdout.strip()}")
            logger.info(f"Handler subprocess stderr for {company_id}: {process.stderr.strip()}")

            # 4. Parse JSON from handler output (extract only the JSON part)
            try:
                # The handler may output logs to stdout before the JSON, find the JSON part
                stdout_lines = process.stdout.strip().split('\n')
                json_line = None
                
                # Look for the JSON output (should start with { and end with })
                for line in reversed(stdout_lines):  # Check from the end
                    line = line.strip()
                    if line.startswith('{') and line.endswith('}'):
                        json_line = line
                        break
                
                if not json_line:
                    error_msg = f"No valid JSON found in handler output for {company_id}. Raw output: {process.stdout.strip()}"
                    logger.error(error_msg)
                    results["errors"].append(error_msg)
                    raise CommonUtilsError(error_msg)
                
                handler_output = json.loads(json_line)
                logger.info(f"Parsed handler output for {company_id}: {handler_output}")
            except json.JSONDecodeError as e:
                error_msg = f"Failed to parse JSON output from handler for {company_id}: {e}. JSON line: {json_line if 'json_line' in locals() else 'Not found'}"
                logger.error(error_msg)
                results["errors"].append(error_msg)
                # If JSON parsing fails, we cannot proceed with tender processing
                raise CommonUtilsError(error_msg) # Propagate to main try-except for cleanup

            if not handler_output.get("success", False) and not handler_output.get("new_tenders_processed"):
                msg = f"Handler for {company_id} reported failure or no new tenders processed. Message: {handler_output.get('error_message', 'N/A')}"
                logger.warning(msg)
                if handler_output.get('error_message'):
                     results["errors"].append(handler_output.get('error_message'))
                # No new tenders to process, but not necessarily a fatal error for the webhook itself

            # 5. Enhanced workflow: Analysis → Drive Upload → Notion Integration
            processed_tenders_info = []
            for tender in handler_output.get("new_tenders_processed", []):
                tender_id = tender.get("tender_id")
                tender_title = tender.get("title")
                downloaded_zip_path = tender.get("downloaded_zip_path")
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
            
                logger.info(f"🔄 Processing tender: {tender_id} - {tender_title}")

                try:
                    # Step 1: AI Analysis with EditalAnalyzer
                    logger.info(f"📋 Analyzing ZIP for tender {tender_id}: {current_zip_path}")
                    markdown_path = analyze_zip(current_zip_path, company_id=company_id)
                    logger.info(f"✅ Analysis completed. Markdown: {markdown_path}")

                    # Step 2: Google Drive Upload with enhanced utils
                    logger.info(f"📁 Uploading files to Google Drive for {tender_id}...")
                    upload_result = upload_tender_files(
                        zip_path=current_zip_path,
                        markdown_path=markdown_path,
                        object_name=tender_title,
                        process_number=tender_id,
                        parent_folder_id=target_gdrive_folder_id
                    )
                    
                    zip_link = upload_result.get("zip_link")
                    markdown_link = upload_result.get("markdown_link")
                    logger.info(f"✅ Files uploaded successfully")

                    # Step 3: Notion Database Integration
                    logger.info(f"📊 Creating Notion database entry for {tender_id}...")
                    notion_result = create_tender_entry_from_analysis(
                        markdown_path=markdown_path,
                        zip_link=zip_link,
                        markdown_link=markdown_link,
                        source_url=source_url,
                        company_id=company_id,
                        tender_id=tender_id,
                        database_id=notion_database_id
                    )
                    
                    if notion_result.get("status") == "SUCCESS":
                        logger.info(f"✅ Notion entry created: {notion_result.get('notion_url')}")
                        processed_tenders_info.append({
                            "tender_id": tender_id,
                            "notion_page_id": notion_result.get("page_id"),
                            "notion_page_url": notion_result.get("notion_url"),
                            "zip_link": zip_link,
                            "markdown_link": markdown_link
                        })
                    else:
                        results["errors"].append(f"Notion integration failed for {tender_id}: {notion_result.get('log')}")

                except Exception as e:
                    logger.error(f"❌ Error processing tender {tender_id}: {e}", exc_info=True)
                    results["errors"].append(f"Processing Error ({tender_id}): {e}")
        
            results["processed_tenders"] = processed_tenders_info
            if not results["errors"]:
                results["message"] = f"Successfully processed request for company {company_id}. {len(processed_tenders_info)} new tenders handled."
            else:
                results["message"] = f"Request for company {company_id} processed with {len(results['errors'])} errors. {len(processed_tenders_info)} tenders handled."
                results["success"] = False # Mark overall success as False if any errors occurred during processing

            logger.info(f"Finished processing for {company_id}. Results: {results}")
            return jsonify(results), 200 if results["success"] else 500

        except CommonUtilsError as e:
            logger.critical(f"A critical CommonUtilsError occurred: {e}", exc_info=True)
            results["errors"].append(f"Critical processing error: {e}")
            results["success"] = False
            return jsonify(results), 500
        except Exception as e:
            logger.critical(f"An unexpected critical error occurred: {e}", exc_info=True)
            results["errors"].append(f"Unexpected critical error: {e}")
            results["success"] = False
            return jsonify(results), 500
        finally:
            # 8. Cleanup temp dir
            if temp_dir:
                logger.info(f"Cleaning up temporary directory: {temp_dir}")
                try:
                    cleanup_temp_dir(temp_dir)
                except CommonUtilsError as e:
                    logger.error(f"Failed to cleanup temp_dir {temp_dir}: {e}", exc_info=True)
                    # This error during cleanup shouldn't fail the main response if processing was otherwise ok
                    if results.get("success", True): # if not already marked as failed
                        results["errors"].append(f"Cleanup Error: {e}") # Add to errors but don't change status
    except Exception as e:
        logger.error(f"Error in process_company_webhook: {e}", exc_info=True)
        return jsonify({"success": False, "error": f"Error processing webhook: {e}"}), 500

if __name__ == '__main__':
    # For local development: flask run --host=0.0.0.0 --port=8080
    # Ensure FLASK_APP=app/main.py is set in your environment, along with other required env vars.
    logger.info("Starting Flask application for local development.")
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', 8080)), debug=True)
