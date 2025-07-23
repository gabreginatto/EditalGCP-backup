#!/usr/bin/env python3
"""
Cloud Run Job Processor for EditalGCP
Handles long-running tender processing tasks triggered by webhooks
"""

import os
import sys
import json
import logging
import argparse
from datetime import datetime, timezone

# Configure logging for job environment
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

def setup_job_environment():
    """Setup job environment and validate required environment variables"""
    required_env_vars = [
        'NOTION_TOKEN',
        'GDRIVE_SA_KEY_PATH',
        'GOOGLE_APPLICATION_CREDENTIALS'
    ]
    
    missing_vars = []
    for var in required_env_vars:
        if not os.getenv(var):
            missing_vars.append(var)
    
    if missing_vars:
        logger.error(f"Missing required environment variables: {missing_vars}")
        return False
    
    logger.info("✅ Job environment setup complete")
    return True

def process_company_job(company_id: str, notion_database_id: str, keywords: list = None):
    """
    Process a single company tender scraping job
    This is the main job processing function that replaces background processing
    """
    job_start_time = datetime.now(timezone.utc)
    logger.info(f"🚀 Starting job processing for company: {company_id}")
    
    try:
        # Import heavy modules only when needed (maintains lazy loading benefit)
        from utils.common_utils import create_temp_run_dir, cleanup_temp_dir, CommonUtilsError
        from utils.gdrive_utils import upload_tender_files, GDriveError
        from utils.notion_utils import create_tender_entry_from_analysis, NotionAPIError
        from config.app_config import get_company_config
        logger.info("✅ Heavy modules imported successfully")
        
        # Import analyzer
        try:
            from analyzers import analyze_zip
            logger.info("✅ EditalAnalyzer imported successfully")
        except ImportError as e:
            logger.error(f"❌ Failed to import analyzers module: {e}")
            def analyze_zip(zip_path: str, company_id: str | None = None) -> str:
                raise ImportError("analyzers module not properly configured")
        
        # Get company configuration
        company_cfg = get_company_config(company_id)
        if not company_cfg:
            logger.error(f"❌ No configuration found for company_id: {company_id}")
            return {"success": False, "error": f"No configuration for {company_id}"}
        
        # Setup processing parameters
        target_gdrive_folder_id = company_cfg.get("gdrive_folder_id")
        final_keywords = keywords or company_cfg.get("handler_keywords", [])
        
        if not notion_database_id:
            logger.error(f"❌ Missing notion_database_id for company {company_id}")
            return {"success": False, "error": "Missing notion_database_id"}
        
        if not target_gdrive_folder_id:
            logger.warning(f"⚠️ Missing gdrive_folder_id for company {company_id}")
        
        logger.info(f"📋 Job Parameters:")
        logger.info(f"   Company: {company_id}")
        logger.info(f"   Notion DB: {notion_database_id}")
        logger.info(f"   GDrive Folder: {target_gdrive_folder_id}")
        logger.info(f"   Keywords: {final_keywords}")
        
        # Create temporary directory for this job
        temp_dir = None
        job_id = f"{company_id}_{int(job_start_time.timestamp())}"
        results = {"success": True, "processed_tenders": [], "errors": [], "job_id": job_id}
        
        # Update job status: Starting
        try:
            from utils.job_status import update_job_status, create_bucket_if_not_exists
            # Ensure bucket exists
            create_bucket_if_not_exists()
            update_job_status(job_id, "started", company_id=company_id, log_entry="🚀 Starting job processing")
        except Exception as e:
            logger.warning(f"Failed to update job status: {e}")
        
        try:
            # Create temp dir
            logger.info("📁 Creating temporary job directory...")
            temp_dir = create_temp_run_dir(prefix=f"JOB_{company_id}_")
            logger.info(f"✅ Job directory created: {temp_dir}")
            
            # Update job status: Environment Ready
            try:
                update_job_status(job_id, "processing", company_id=company_id, log_entry="✅ Job directory created")
            except Exception as e:
                logger.warning(f"Failed to update job status: {e}")
            
            # Run handler subprocess (same as before, but in job context)
            import subprocess
            handler_command = [
                'python',
                '-m', 'handlers',
                '--company-id', company_id,
                '--notion-db-id', notion_database_id,
                '--output-dir', temp_dir
            ]
            if final_keywords and isinstance(final_keywords, list):
                handler_command.extend(['--keywords'] + final_keywords)
            
            logger.info(f"🔄 Executing handler: {' '.join(handler_command)}")
            
            # Update job status: Handler Running
            try:
                update_job_status(job_id, "processing", company_id=company_id, log_entry="🔄 Executing handler")
            except Exception as e:
                logger.warning(f"Failed to update job status: {e}")
            
            process = subprocess.run(handler_command, stdout=subprocess.PIPE, stderr=subprocess.PIPE, 
                                   text=True, check=False, timeout=1200)  # 20 minute timeout for jobs
            
            if process.returncode != 0:
                error_msg = f"Handler failed for {company_id}. Return code: {process.returncode}. Stderr: {process.stderr.strip()}"
                logger.error(f"❌ {error_msg}")
                
                # Update job status: Error
                try:
                    update_job_status(job_id, "error", company_id=company_id, error_count=1, message=error_msg, log_entry="❌ Handler failed")
                except Exception as e:
                    logger.warning(f"Failed to update job status: {e}")
                
                results["errors"].append(error_msg)
                return results
            
            logger.info(f"✅ Handler completed successfully")
            logger.info(f"📋 Handler output: {process.stdout.strip()}")
            
            # Update job status: Handler Complete
            try:
                update_job_status(job_id, "processing", company_id=company_id, log_entry="✅ Handler completed successfully")
            except Exception as e:
                logger.warning(f"Failed to update job status: {e}")
            
            # Parse handler output
            try:
                stdout_lines = process.stdout.strip().split('\n')
                json_line = None
                
                for line in reversed(stdout_lines):
                    line = line.strip()
                    if line.startswith('{') and line.endswith('}'):
                        json_line = line
                        break
                
                if not json_line:
                    logger.warning(f"⚠️ No JSON output found in handler response")
                    # If no new tenders, that's actually success
                    results["message"] = f"Job completed for {company_id}. No new tenders found."
                    return results
                
                handler_output = json.loads(json_line)
                logger.info(f"📊 Parsed handler output: {handler_output}")
                
            except json.JSONDecodeError as e:
                error_msg = f"Failed to parse handler JSON output: {e}"
                logger.error(f"❌ {error_msg}")
                results["errors"].append(error_msg)
                return results
            
            # Process each tender found
            processed_tenders_info = []
            new_tenders = handler_output.get("new_tenders_processed", [])
            
            if not new_tenders:
                logger.info(f"✅ Job completed successfully. No new tenders found for {company_id}")
                results["message"] = f"Job completed for {company_id}. No new tenders to process."
                return results
            
            logger.info(f"🔄 Processing {len(new_tenders)} new tenders...")
            
            for tender in new_tenders:
                tender_id = tender.get("tender_id")
                tender_title = tender.get("title")
                downloaded_zip_path = tender.get("downloaded_zip_path")
                source_url = tender.get("source_url")
                
                if not all([tender_id, tender_title, downloaded_zip_path, source_url]):
                    logger.warning(f"⚠️ Skipping tender due to missing data: {tender}")
                    results["errors"].append(f"Incomplete tender data: {tender_id or 'Unknown ID'}")
                    continue
                
                # Ensure absolute path
                if not os.path.isabs(downloaded_zip_path):
                    current_zip_path = os.path.join(temp_dir, downloaded_zip_path)
                else:
                    current_zip_path = downloaded_zip_path
                
                if not os.path.exists(current_zip_path):
                    logger.error(f"❌ ZIP file not found: {current_zip_path}")
                    results["errors"].append(f"ZIP file missing for {tender_id}: {current_zip_path}")
                    continue
                
                logger.info(f"🔄 Processing tender: {tender_id} - {tender_title}")
                
                try:
                    # AI Analysis
                    logger.info(f"🤖 Analyzing ZIP for tender {tender_id}")
                    markdown_path = analyze_zip(current_zip_path, company_id=company_id)
                    logger.info(f"✅ Analysis completed: {markdown_path}")
                    
                    # Google Drive Upload
                    logger.info(f"📁 Uploading to Google Drive...")
                    upload_result = upload_tender_files(
                        zip_path=current_zip_path,
                        markdown_path=markdown_path,
                        object_name=tender_title,
                        process_number=tender_id,
                        parent_folder_id=target_gdrive_folder_id
                    )
                    
                    if upload_result.get("success"):
                        zip_link = upload_result.get("zip_link")
                        markdown_link = upload_result.get("markdown_link")
                        logger.info(f"✅ Files uploaded to Google Drive")
                        logger.info(f"📎 ZIP link: {zip_link}")
                        logger.info(f"📄 Markdown link: {markdown_link}")
                    else:
                        error_msg = f"Google Drive upload failed for {tender_id}: {upload_result.get('error', 'Unknown error')}"
                        logger.error(f"❌ {error_msg}")
                        results["errors"].append(error_msg)
                        # Continue with null links for Notion integration
                        zip_link = None
                        markdown_link = None
                    
                    # Notion Database Integration
                    logger.info(f"📊 Creating Notion entry...")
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
                            "tender_title": tender_title,
                            "notion_page_id": notion_result.get("page_id"),
                            "notion_page_url": notion_result.get("notion_url"),
                            "zip_link": zip_link,
                            "markdown_link": markdown_link
                        })
                    else:
                        error_msg = f"Notion integration failed for {tender_id}: {notion_result.get('log')}"
                        logger.error(f"❌ {error_msg}")
                        results["errors"].append(error_msg)
                
                except Exception as e:
                    error_msg = f"Error processing tender {tender_id}: {str(e)}"
                    logger.error(f"❌ {error_msg}", exc_info=True)
                    results["errors"].append(error_msg)
            
            # Finalize results
            results["processed_tenders"] = processed_tenders_info
            job_duration = (datetime.now(timezone.utc) - job_start_time).total_seconds()
            
            if not results["errors"]:
                results["message"] = f"✅ Job completed successfully for {company_id}. Processed {len(processed_tenders_info)} tenders in {job_duration:.1f}s"
                results["success"] = True
            else:
                results["message"] = f"⚠️ Job completed with {len(results['errors'])} errors for {company_id}. Processed {len(processed_tenders_info)} tenders in {job_duration:.1f}s"
                results["success"] = len(processed_tenders_info) > 0  # Success if at least some tenders processed
            
            logger.info(f"🎯 Job Results: {results['message']}")
            
            # Update job status: Completed
            try:
                final_status = "completed" if results["success"] else "error"
                update_job_status(
                    job_id, 
                    final_status, 
                    company_id=company_id, 
                    tender_count=len(processed_tenders_info), 
                    error_count=len(results["errors"]), 
                    message=results["message"],
                    log_entry="🎉 Job completed"
                )
            except Exception as e:
                logger.warning(f"Failed to update final job status: {e}")
            
            return results
            
        finally:
            # Cleanup temp directory
            if temp_dir and os.path.exists(temp_dir):
                logger.info(f"🧹 Cleaning up job directory: {temp_dir}")
                try:
                    cleanup_temp_dir(temp_dir)
                    logger.info("✅ Cleanup completed")
                except Exception as cleanup_error:
                    logger.error(f"❌ Cleanup failed: {cleanup_error}")
    
    except Exception as e:
        job_duration = (datetime.now(timezone.utc) - job_start_time).total_seconds()
        error_msg = f"Critical job error for {company_id} after {job_duration:.1f}s: {str(e)}"
        logger.error(f"❌ {error_msg}", exc_info=True)
        
        # Update job status: Critical Error
        try:
            critical_job_id = f"{company_id}_{int(job_start_time.timestamp())}"
            from utils.job_status import update_job_status
            update_job_status(
                critical_job_id, 
                "error", 
                company_id=company_id, 
                error_count=1, 
                message=error_msg,
                log_entry="❌ Critical job error"
            )
        except Exception as status_error:
            logger.warning(f"Failed to update critical error job status: {status_error}")
        
        return {
            "success": False,
            "error": error_msg,
            "job_id": f"{company_id}_{int(job_start_time.timestamp())}",
            "processed_tenders": [],
            "errors": [error_msg]
        }

def main():
    """Main job entry point"""
    parser = argparse.ArgumentParser(description='EditalGCP Job Processor')
    parser.add_argument('--company-id', required=True, help='Company ID to process')
    parser.add_argument('--notion-db-id', required=True, help='Notion database ID')
    parser.add_argument('--keywords', nargs='*', help='Keywords for filtering')
    parser.add_argument('--job-name', help='Job execution name/ID')
    
    args = parser.parse_args()
    
    logger.info("🚀 EditalGCP Job Processor Starting")
    logger.info(f"📋 Job Parameters:")
    logger.info(f"   Company ID: {args.company_id}")
    logger.info(f"   Notion DB ID: {args.notion_db_id}")
    logger.info(f"   Keywords: {args.keywords}")
    logger.info(f"   Job Name: {args.job_name}")
    
    # Setup environment
    if not setup_job_environment():
        logger.error("❌ Job environment setup failed")
        sys.exit(1)
    
    # Process the job
    try:
        result = process_company_job(
            company_id=args.company_id,
            notion_database_id=args.notion_db_id,
            keywords=args.keywords
        )
        
        # Output final result as JSON for monitoring
        print("=" * 80)
        print("JOB_RESULT_JSON:")
        print(json.dumps(result, indent=2))
        print("=" * 80)
        
        if result.get("success"):
            logger.info(f"✅ Job completed successfully: {result.get('message')}")
            sys.exit(0)
        else:
            logger.error(f"❌ Job failed: {result.get('message', 'Unknown error')}")
            sys.exit(1)
            
    except Exception as e:
        logger.error(f"❌ Critical job failure: {e}", exc_info=True)
        error_result = {
            "success": False,
            "error": f"Critical failure: {str(e)}",
            "job_id": f"{args.company_id}_{int(datetime.now().timestamp())}",
            "processed_tenders": [],
            "errors": [str(e)]
        }
        print("=" * 80)
        print("JOB_RESULT_JSON:")
        print(json.dumps(error_result, indent=2))
        print("=" * 80)
        sys.exit(1)

if __name__ == "__main__":
    main()