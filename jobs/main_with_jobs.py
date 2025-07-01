import os
import json
import logging
import subprocess
from datetime import datetime, timezone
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

# Environment variables
FLASK_APP_SECURITY_TOKEN = os.getenv("FLASK_APP_SECURITY_TOKEN")
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
REGION = "us-central1"
JOB_NAME = "edital-gcp-processor"

def trigger_processing_job(company_id: str, notion_database_id: str, keywords: list = None):
    """
    Trigger a Cloud Run Job to handle the processing using gcloud subprocess
    Returns immediately while job runs in background
    """
    try:
        job_execution_name = f"{JOB_NAME}-{company_id.lower()}-{int(datetime.now().timestamp())}"
        
        logger.info(f"🚀 Triggering job for {company_id}: {job_execution_name}")
        
        # Prepare command arguments for the job processor
        job_args = [
            "--company-id", company_id,
            "--notion-db-id", notion_database_id,
            "--job-name", job_execution_name
        ]
        
        # Add keywords if provided
        if keywords:
            job_args.extend(["--keywords"] + keywords)
        
        logger.info(f"📋 Job arguments: {job_args}")
        
        # Build gcloud command to execute the job with command arguments
        args_string = ",".join(job_args)
        cmd = [
            "gcloud", "run", "jobs", "execute", JOB_NAME,
            "--region", REGION,
            "--async",
            f"--args={args_string}"
        ]
        
        logger.info(f"🔧 Executing command: {' '.join(cmd)}")
        
        # Execute the gcloud command
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=30
        )
        
        if result.returncode == 0:
            logger.info(f"✅ Job triggered successfully for {company_id}")
            logger.info(f"📋 Command output: {result.stdout}")
            
            return {
                "success": True,
                "job_execution_name": job_execution_name,
                "operation_name": result.stdout.strip(),
                "message": f"Processing job started for {company_id}",
                "status": "job_triggered"
            }
        else:
            logger.error(f"❌ gcloud command failed for {company_id}")
            logger.error(f"📋 Command stderr: {result.stderr}")
            return {
                "success": False,
                "error": f"gcloud command failed: {result.stderr}",
                "status": "job_trigger_error"
            }
    
    except Exception as e:
        logger.error(f"❌ Job trigger error for {company_id}: {e}", exc_info=True)
        return {
            "success": False,
            "error": f"Job trigger error: {str(e)}",
            "status": "job_trigger_error"
        }

def create_company_webhook_with_jobs(company_id: str):
    """Factory function to create company-specific webhook handlers that trigger jobs."""
    def company_webhook():
        logger.info(f"📨 Received request on /webhook/{company_id.lower()}")
        
        # 1. Validate token
        auth_token = request.headers.get('X-Auth-Token')
        if not FLASK_APP_SECURITY_TOKEN:
            logger.error("CRITICAL: FLASK_APP_SECURITY_TOKEN is not set in the environment.")
            return jsonify({"success": False, "error": "Server configuration error: missing security token."}), 500
        
        if auth_token != FLASK_APP_SECURITY_TOKEN:
            logger.warning(f"Invalid or missing token. Received: {auth_token}")
            return jsonify({"success": False, "error": "Unauthorized"}), 401
        
        # 2. Extract company data
        data = {"company_id": company_id}
        
        # Check if Notion sent any data
        try:
            request_data = request.get_json()
            if request_data:
                logger.info(f"📋 Received data from Notion: {request_data}")
                data.update(request_data)
        except:
            pass
        
        # 3. Get company configuration (lightweight import)
        try:
            from config.app_config import get_company_config
            company_cfg = get_company_config(company_id)
            if not company_cfg:
                logger.error(f"❌ No configuration found for company_id: {company_id}")
                return jsonify({"success": False, "error": f"No configuration for {company_id}"}), 400
            
            # Get configuration values
            notion_database_id = data.get("notion_database_id") or company_cfg.get("notion_database_id")
            keywords = data.get("keywords") or company_cfg.get("handler_keywords", [])
            
            if not notion_database_id:
                logger.error(f"❌ Missing notion_database_id for company {company_id}")
                return jsonify({"success": False, "error": "Missing notion_database_id"}), 400
            
            logger.info(f"📋 Webhook Parameters:")
            logger.info(f"   Company: {company_id}")
            logger.info(f"   Notion DB: {notion_database_id}")
            logger.info(f"   Keywords: {keywords}")
            
            # 4. Trigger Cloud Run Job (this is fast and returns immediately)
            job_result = trigger_processing_job(
                company_id=company_id,
                notion_database_id=notion_database_id,
                keywords=keywords
            )
            
            if job_result["success"]:
                logger.info(f"✅ Job triggered successfully for {company_id}")
                return jsonify({
                    "success": True,
                    "message": f"Processing job started for company {company_id}",
                    "job_execution_name": job_result.get("job_execution_name"),
                    "status": "job_triggered"
                }), 202  # Accepted - processing in background
            else:
                logger.error(f"❌ Job trigger failed for {company_id}: {job_result.get('error')}")
                return jsonify({
                    "success": False,
                    "error": job_result.get("error"),
                    "status": "job_trigger_failed"
                }), 500
                
        except Exception as e:
            logger.error(f"❌ Webhook processing error for {company_id}: {e}", exc_info=True)
            return jsonify({
                "success": False,
                "error": f"Webhook processing error: {str(e)}",
                "status": "webhook_error"
            }), 500
    
    # Set unique function name for Flask routing
    company_webhook.__name__ = f'{company_id.lower()}_webhook'
    return company_webhook

# Register all webhook endpoints (same as before, but now they trigger jobs)
@app.route('/webhook/copasa-tubos', methods=['POST'])
def copasa_tubos_webhook():
    return create_company_webhook_with_jobs('COPASA-TUBOS')()

@app.route('/webhook/copasa-medidores', methods=['POST'])
def copasa_medidores_webhook():
    return create_company_webhook_with_jobs('COPASA-MEDIDORES')()

@app.route('/webhook/copasa-polimeros', methods=['POST'])
def copasa_polimeros_webhook():
    return create_company_webhook_with_jobs('COPASA-POLIMEROS')()

@app.route('/webhook/sanepar-tubos', methods=['POST'])
def sanepar_tubos_webhook():
    return create_company_webhook_with_jobs('SANEPAR-TUBOS')()

@app.route('/webhook/sanepar-medidores', methods=['POST'])
def sanepar_medidores_webhook():
    return create_company_webhook_with_jobs('SANEPAR-MEDIDORES')()

@app.route('/webhook/sanepar-polimeros', methods=['POST'])
def sanepar_polimeros_webhook():
    return create_company_webhook_with_jobs('SANEPAR-POLIMEROS')()

@app.route('/webhook/saneago-tubos', methods=['POST'])
def saneago_tubos_webhook():
    return create_company_webhook_with_jobs('SANEAGO-TUBOS')()

@app.route('/webhook/saneago-medidores', methods=['POST'])
def saneago_medidores_webhook():
    return create_company_webhook_with_jobs('SANEAGO-MEDIDORES')()

@app.route('/webhook/saneago-polimeros', methods=['POST'])
def saneago_polimeros_webhook():
    return create_company_webhook_with_jobs('SANEAGO-POLIMEROS')()

@app.route('/webhook/compesa-tubos', methods=['POST'])
def compesa_tubos_webhook():
    return create_company_webhook_with_jobs('COMPESA-TUBOS')()

@app.route('/webhook/compesa-medidores', methods=['POST'])
def compesa_medidores_webhook():
    return create_company_webhook_with_jobs('COMPESA-MEDIDORES')()

@app.route('/webhook/compesa-polimeros', methods=['POST'])
def compesa_polimeros_webhook():
    return create_company_webhook_with_jobs('COMPESA-POLIMEROS')()

@app.route('/webhook/cagece-tubos', methods=['POST'])
def cagece_tubos_webhook():
    return create_company_webhook_with_jobs('CAGECE-TUBOS')()

@app.route('/webhook/cagece-medidores', methods=['POST'])
def cagece_medidores_webhook():
    return create_company_webhook_with_jobs('CAGECE-MEDIDORES')()

@app.route('/webhook/cagece-polimeros', methods=['POST'])
def cagece_polimeros_webhook():
    return create_company_webhook_with_jobs('CAGECE-POLIMEROS')()

@app.route('/webhook/cesan-tubos', methods=['POST'])
def cesan_tubos_webhook():
    return create_company_webhook_with_jobs('CESAN-TUBOS')()

@app.route('/webhook/cesan-medidores', methods=['POST'])
def cesan_medidores_webhook():
    return create_company_webhook_with_jobs('CESAN-MEDIDORES')()

@app.route('/webhook/cesan-polimeros', methods=['POST'])
def cesan_polimeros_webhook():
    return create_company_webhook_with_jobs('CESAN-POLIMEROS')()

@app.route('/webhook/trigger-handler', methods=['POST'])
def trigger_handler_webhook():
    """General webhook endpoint that can trigger jobs for any company"""
    logger.info("📨 Received request on /webhook/trigger-handler")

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
        
        company_id = data.get("company_id")
        if not company_id:
            logger.error("Missing company_id in payload")
            return jsonify({"success": False, "error": "Missing required parameter: company_id"}), 400
        
        # Use the job-based processing
        from config.app_config import get_company_config
        company_cfg = get_company_config(company_id)
        if not company_cfg:
            logger.error(f"No configuration found for company_id: {company_id}")
            return jsonify({"success": False, "error": f"No configuration for {company_id}"}), 400
        
        notion_database_id = data.get("notion_database_id") or company_cfg.get("notion_database_id")
        keywords = data.get("keywords") or company_cfg.get("handler_keywords", [])
        
        if not notion_database_id:
            logger.error(f"Missing notion_database_id for company {company_id}")
            return jsonify({"success": False, "error": "Missing notion_database_id"}), 400
        
        # Trigger job
        job_result = trigger_processing_job(
            company_id=company_id,
            notion_database_id=notion_database_id,
            keywords=keywords
        )
        
        if job_result["success"]:
            return jsonify({
                "success": True,
                "message": f"Processing job started for company {company_id}",
                "job_execution_name": job_result.get("job_execution_name"),
                "status": "job_triggered"
            }), 202
        else:
            return jsonify({
                "success": False,
                "error": job_result.get("error"),
                "status": "job_trigger_failed"
            }), 500
            
    except Exception as e:
        logger.error(f"Error processing request: {e}", exc_info=True)
        return jsonify({"success": False, "error": f"Error processing request: {e}"}), 500

if __name__ == '__main__':
    logger.info("Starting Flask application with Cloud Run Jobs integration.")
    app.run(host='0.0.0.0', port=int(os.getenv('PORT', 8080)), debug=True)