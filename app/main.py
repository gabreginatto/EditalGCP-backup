import os
import subprocess
import json
import logging
import threading
from flask import Flask, request, jsonify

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
        
        # IMMEDIATE RESPONSE with lazy import approach
        return process_webhook_immediate_response_lazy(data)
    
    # Set a unique function name for Flask routing
    company_webhook.__name__ = f'{company_id.lower()}_webhook'
    return company_webhook

def process_webhook_immediate_response_lazy(data: dict):
    """IMPROVED: Immediate response with lazy imports and locking - no blocking imports at startup."""
    try:
        company_id = data.get("company_id")
        if not company_id:
            logger.warning(f"Missing company_id in payload. Data: {data}")
            return jsonify({"success": False, "error": "Missing required parameter: company_id"}), 400

        # STEP 2: Add locking check - lazy import the lock system
        try:
            from utils.simple_lock import webhook_lock
            
            # Check if already processing
            if webhook_lock.is_locked(company_id):
                logger.warning(f"🔒 Webhook for {company_id} is already processing, rejecting duplicate")
                return jsonify({
                    "success": False, 
                    "error": f"Processing already in progress for {company_id}",
                    "status": "duplicate_rejected"
                }), 409  # Conflict status
            
            # Try to acquire lock
            if not webhook_lock.acquire_lock(company_id):
                logger.warning(f"🔒 Failed to acquire lock for {company_id}")
                return jsonify({
                    "success": False, 
                    "error": f"Unable to process {company_id} at this time",
                    "status": "lock_failed"
                }), 503  # Service unavailable
                
            logger.info(f"🔓 Lock acquired for {company_id}")
            
        except ImportError as e:
            logger.error(f"❌ Failed to import locking system: {e}")
            # Continue without locking if import fails
            webhook_lock = None

        logger.info(f"✅ Processing webhook for {company_id} - immediate response with lazy imports and locking")

        # Start background processing (imports happen here, not at startup)
        def background_processing():
            """Background processing function that runs after responding to Notion."""
            try:
                logger.info(f"🔄 Background processing started for {company_id}")
                # Lazy imports - only import when actually needed
                process_company_webhook_background_lazy(data, company_id)
                logger.info(f"✅ Background processing completed for {company_id}")
            except Exception as e:
                logger.error(f"❌ Background processing failed for {company_id}: {e}", exc_info=True)
            finally:
                # STEP 3: Always release lock when processing is done
                try:
                    if webhook_lock is not None:
                        webhook_lock.release_lock(company_id)
                        logger.info(f"🔓 Lock released for {company_id}")
                except:
                    # If locking system fails, log but don't crash
                    logger.warning(f"Failed to release lock for {company_id}")

        # Start background processing
        processing_thread = threading.Thread(
            target=background_processing,
            name=f"webhook_processor_{company_id}",
            daemon=True
        )
        processing_thread.start()

        # Return immediate success response
        logger.info(f"✅ Immediate response sent for {company_id}")
        return jsonify({
            "success": True, 
            "message": f"Processing started for company {company_id}",
            "status": "processing_started"
        }), 202  # Accepted status

    except Exception as e:
        logger.error(f"Error in webhook processing for {company_id}: {e}", exc_info=True)
        return jsonify({"success": False, "error": f"Error processing webhook: {e}"}), 500


def process_company_webhook_background_lazy(data: dict, company_id: str):
    """Background processing function for company webhook - imports modules only when needed."""
    try:
        logger.info(f"🔄 Starting background processing for {company_id}")

        # LAZY IMPORTS - Only import when needed in background thread
        try:
            from utils.common_utils import create_temp_run_dir, cleanup_temp_dir, CommonUtilsError
            from utils.gdrive_utils import upload_tender_files, GDriveError
            from utils.notion_utils import create_tender_entry_from_analysis, NotionAPIError
            from config.app_config import get_company_config
            logger.info("✅ Lazy imports successful")
        except ImportError as e:
            logger.error(f"❌ Failed to import required modules: {e}")
            return

        # Lazy import of analyzer (this was likely the blocking import)
        try:
            from analyzers import analyze_zip
            logger.info("✅ EditalAnalyzer lazy import successful")
        except ImportError as e:
            logger.error(f"❌ Failed to import analyzers module: {e}")
            def analyze_zip(zip_path: str, company_id: str | None = None) -> str:
                raise ImportError("analyzers module not properly configured. Please check analyzers/__init__.py")

        company_cfg = get_company_config(company_id)
        if not company_cfg:
            logger.error(f"No configuration found for company_id: {company_id}")
            return

        # Prioritize request payload, fallback to company config, then to defaults
        notion_database_id = data.get("notion_database_id") or company_cfg.get("notion_database_id")
        keywords = data.get("keywords") or company_cfg.get("handler_keywords", [])
        target_gdrive_folder_id = company_cfg.get("gdrive_folder_id")

        if not notion_database_id:
            logger.error(f"Missing notion_database_id for company {company_id} in payload and config.")
            return
        
        if not target_gdrive_folder_id:
            logger.warning(f"Missing gdrive_folder_id in configuration for company {company_id}.")

        logger.info(f"Processing request for Company ID: {company_id}, Notion DB ID: {notion_database_id}, GDrive Folder ID: {target_gdrive_folder_id}")

        temp_dir = None
        results = {"success": True, "processed_tenders": [], "errors": []}

        try:
            # Create temp dir
            logger.info("Creating temporary run directory...")
            temp_dir = create_temp_run_dir(prefix=f"{company_id}_")
            logger.info(f"Temporary directory created: {temp_dir}")

            # Run handler subprocess
            handler_command = [
                'python',
                '-m', 'handlers',
                '--company-id', company_id,
                '--notion-db-id', notion_database_id,
                '--output-dir', temp_dir
            ]
            if keywords and isinstance(keywords, list):
                handler_command.extend(['--keywords'] + keywords)
        
            logger.info(f"Running handler subprocess: {' '.join(handler_command)}")
            process = subprocess.run(handler_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, 
                                   text=True, check=False)

            if process.returncode != 0:
                error_msg = f"Handler subprocess for {company_id} failed. Return code: {process.returncode}. Stderr: {process.stderr.strip()}"
                logger.error(error_msg)
                results["errors"].append(error_msg)

            logger.info(f"Handler subprocess stdout for {company_id}: {process.stdout.strip()}")
            logger.info(f"Handler subprocess stderr for {company_id}: {process.stderr.strip()}")

            # Parse JSON from handler output
            try:
                stdout_lines = process.stdout.strip().split('\n')
                json_line = None
                
                for line in reversed(stdout_lines):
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
                raise CommonUtilsError(error_msg)

            if not handler_output.get("success", False) and not handler_output.get("new_tenders_processed"):
                msg = f"Handler for {company_id} reported failure or no new tenders processed. Message: {handler_output.get('error_message', 'N/A')}"
                logger.warning(msg)
                if handler_output.get('error_message'):
                     results["errors"].append(handler_output.get('error_message'))

            # Process each tender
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
                    # AI Analysis
                    logger.info(f"📋 Analyzing ZIP for tender {tender_id}: {current_zip_path}")
                    markdown_path = analyze_zip(current_zip_path, company_id=company_id)
                    logger.info(f"✅ Analysis completed. Markdown: {markdown_path}")

                    # Google Drive Upload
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

                    # Notion Database Integration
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
                results["success"] = False

            logger.info(f"Finished processing for {company_id}. Results: {results}")

        except Exception as e:
            logger.critical(f"A critical error occurred: {e}", exc_info=True)
            results["errors"].append(f"Critical processing error: {e}")
            results["success"] = False
        finally:
            # Cleanup temp dir
            if temp_dir:
                logger.info(f"Cleaning up temporary directory: {temp_dir}")
                try:
                    cleanup_temp_dir(temp_dir)
                except Exception as cleanup_error:
                    logger.error(f"Failed to cleanup temp directory {temp_dir}: {cleanup_error}")

    except Exception as e:
        logger.error(f"Error in background processing for {company_id}: {e}", exc_info=True)


# Register webhooks
@app.route('/webhook/copasa-tubos', methods=['POST'])
def copasa_tubos_webhook():
    return create_company_webhook('COPASA-TUBOS')()

@app.route('/webhook/copasa-medidores', methods=['POST'])
def copasa_medidores_webhook():
    return create_company_webhook('COPASA-MEDIDORES')()

@app.route('/webhook/copasa-polimeros', methods=['POST'])
def copasa_polimeros_webhook():
    return create_company_webhook('COPASA-POLIMEROS')()

@app.route('/webhook/sanepar-tubos', methods=['POST'])
def sanepar_tubos_webhook():
    return create_company_webhook('SANEPAR-TUBOS')()

@app.route('/webhook/sanepar-medidores', methods=['POST'])
def sanepar_medidores_webhook():
    return create_company_webhook('SANEPAR-MEDIDORES')()

@app.route('/webhook/sanepar-polimeros', methods=['POST'])
def sanepar_polimeros_webhook():
    return create_company_webhook('SANEPAR-POLIMEROS')()

@app.route('/webhook/saneago-tubos', methods=['POST'])
def saneago_tubos_webhook():
    return create_company_webhook('SANEAGO-TUBOS')()

@app.route('/webhook/saneago-medidores', methods=['POST'])
def saneago_medidores_webhook():
    return create_company_webhook('SANEAGO-MEDIDORES')()

@app.route('/webhook/saneago-polimeros', methods=['POST'])
def saneago_polimeros_webhook():
    return create_company_webhook('SANEAGO-POLIMEROS')()

@app.route('/webhook/compesa-tubos', methods=['POST'])
def compesa_tubos_webhook():
    return create_company_webhook('COMPESA-TUBOS')()

@app.route('/webhook/compesa-medidores', methods=['POST'])
def compesa_medidores_webhook():
    return create_company_webhook('COMPESA-MEDIDORES')()

@app.route('/webhook/compesa-polimeros', methods=['POST'])
def compesa_polimeros_webhook():
    return create_company_webhook('COMPESA-POLIMEROS')()

@app.route('/webhook/cagece-tubos', methods=['POST'])
def cagece_tubos_webhook():
    return create_company_webhook('CAGECE-TUBOS')()

@app.route('/webhook/cagece-medidores', methods=['POST'])
def cagece_medidores_webhook():
    return create_company_webhook('CAGECE-MEDIDORES')()

@app.route('/webhook/cagece-polimeros', methods=['POST'])
def cagece_polimeros_webhook():
    return create_company_webhook('CAGECE-POLIMEROS')()

@app.route('/webhook/cesan-tubos', methods=['POST'])
def cesan_tubos_webhook():
    return create_company_webhook('CESAN-TUBOS')()

@app.route('/webhook/cesan-medidores', methods=['POST'])
def cesan_medidores_webhook():
    return create_company_webhook('CESAN-MEDIDORES')()

@app.route('/webhook/cesan-polimeros', methods=['POST'])
def cesan_polimeros_webhook():
    return create_company_webhook('CESAN-POLIMEROS')()

@app.route('/webhook/trigger-handler', methods=['POST'])
def trigger_handler_webhook():
    logger.info("Received request on /webhook/trigger-handler")

    auth_token = request.headers.get('X-Auth-Token')
    if not FLASK_APP_SECURITY_TOKEN:
        logger.error("CRITICAL: FLASK_APP_SECURITY_TOKEN is not set in the environment.")
        return jsonify({"success": False, "error": "Server configuration error: missing security token."}), 500
    
    if auth_token != FLASK_APP_SECURITY_TOKEN:
        logger.warning(f"Invalid or missing token. Received: {auth_token}")
        return jsonify({"success": False, "error": "Unauthorized"}), 401

    try:
        data = request.get_json()
        if data is None:
            logger.warning("Request payload is not JSON or is empty.")
            return jsonify({"success": False, "error": "Invalid request: payload must be JSON."}), 400
        
        return process_webhook_immediate_response_lazy(data)
    except Exception as e:
        logger.error(f"Error processing request: {e}", exc_info=True)
        return jsonify({"success": False, "error": f"Error processing request: {e}"}), 500


if __name__ == '__main__':
    logger.info("Starting Flask application for local development.")
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', 8080)), debug=True)