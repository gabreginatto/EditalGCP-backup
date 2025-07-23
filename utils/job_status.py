#!/usr/bin/env python3
"""
Lightweight job status tracking using Cloud Storage
Alternative to expensive Cloud Logging API calls
"""

import json
import logging
import os
from datetime import datetime, timezone
from typing import Dict, List, Optional
from google.cloud import storage
from google.oauth2 import service_account

logger = logging.getLogger(__name__)

# Cloud Storage configuration
BUCKET_NAME = "edital-job-status"
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")

def get_storage_client():
    """Get authenticated Cloud Storage client"""
    try:
        # Use service account if available
        creds_path = os.getenv("GOOGLE_APPLICATION_CREDENTIALS")
        if creds_path and os.path.exists(creds_path):
            credentials = service_account.Credentials.from_service_account_file(creds_path)
            client = storage.Client(project=PROJECT_ID, credentials=credentials)
        else:
            # Fallback to default credentials
            client = storage.Client(project=PROJECT_ID)
        return client
    except Exception as e:
        logger.warning(f"Could not create storage client: {e}")
        return None

def update_job_status(job_id: str, status: str, tender_count: int = 0, error_count: int = 0, message: str = "", company_id: str = "", log_entry: str = None):
    """Update job status in Cloud Storage"""
    try:
        client = get_storage_client()
        if not client:
            return False
            
        bucket = client.bucket(BUCKET_NAME)
        blob_name = f"jobs/{job_id}.json"
        blob = bucket.blob(blob_name)
        
        # Get existing data or create new
        job_data = {
            "job_id": job_id,
            "company_id": company_id,
            "status": status,
            "tender_count": tender_count,
            "error_count": error_count,
            "message": message,
            "last_updated": datetime.now(timezone.utc).isoformat(),
            "start_time": datetime.now(timezone.utc).isoformat() if status == "started" else None,
            "execution_logs": [],
            "progress": 0,
            "current_step": "🔄 Starting"
        }
        
        # Try to preserve existing data if updating
        if status != "started":
            try:
                existing_data = json.loads(blob.download_as_text())
                if existing_data.get("start_time"):
                    job_data["start_time"] = existing_data["start_time"]
                if existing_data.get("execution_logs"):
                    job_data["execution_logs"] = existing_data["execution_logs"]
                if existing_data.get("progress"):
                    job_data["progress"] = existing_data["progress"]
                if existing_data.get("current_step"):
                    job_data["current_step"] = existing_data["current_step"]
            except:
                pass
        
        # Add log entry if provided
        if log_entry:
            timestamp = datetime.now(timezone.utc).isoformat()
            step_name, progress_pct = get_step_from_message(log_entry)
            log_data = {
                "timestamp": timestamp,
                "status": status,
                "message": log_entry,
                "step": step_name,
                "progress": progress_pct
            }
            job_data["execution_logs"].append(log_data)
            
            # Update job progress
            job_data["progress"] = progress_pct
            job_data["current_step"] = step_name
            
            # Limit logs to prevent excessive storage
            if len(job_data["execution_logs"]) > 100:
                job_data["execution_logs"] = job_data["execution_logs"][-100:]
        
        # Upload updated status
        blob.upload_from_string(json.dumps(job_data, indent=2))
        logger.info(f"✅ Job status updated: {job_id} -> {status}")
        return True
        
    except Exception as e:
        logger.warning(f"Failed to update job status: {e}")
        return False

def get_step_from_message(message: str) -> tuple[str, int]:
    """Extract step name and progress percentage from log message"""
    step_keywords = {
        "Starting job processing": ("🚀 Starting", 5),
        "Job directory created": ("📁 Environment Ready", 10),
        "Executing handler": ("🔄 Handler Running", 20),
        "Handler completed successfully": ("✅ Handler Complete", 40),
        "Processing": ("📊 Processing Tenders", 45),
        "Analyzing ZIP": ("🤖 AI Analyzing", 60),
        "Analysis completed": ("✅ Analysis Done", 75),
        "Uploading to Google Drive": ("📁 Uploading Files", 85),
        "Files uploaded to Google Drive": ("✅ Upload Complete", 90),
        "Creating Notion entry": ("📝 Creating Notion", 95),
        "Notion entry created": ("✅ Notion Complete", 98),
        "Job completed": ("🎉 Job Complete", 100),
        "No new tenders": ("ℹ️ No New Tenders", 100),
        "ERROR": ("❌ Error", 0),
        "Failed": ("❌ Error", 0)
    }
    
    for keyword, (step, progress) in step_keywords.items():
        if keyword.lower() in message.lower():
            return step, progress
    
    return "🔄 Processing", 25

def get_recent_jobs(hours: int = 2) -> List[Dict]:
    """Get recent job statuses from Cloud Storage"""
    try:
        client = get_storage_client()
        if not client:
            return []
            
        bucket = client.bucket(BUCKET_NAME)
        
        # List recent job files
        cutoff_time = datetime.now(timezone.utc).timestamp() - (hours * 3600)
        jobs = []
        
        for blob in bucket.list_blobs(prefix="jobs/"):
            try:
                # Check if file is recent enough
                if blob.time_created.timestamp() < cutoff_time:
                    continue
                    
                # Parse job data
                job_data = json.loads(blob.download_as_text())
                
                # Calculate duration if completed
                if job_data.get("start_time") and job_data.get("last_updated"):
                    start = datetime.fromisoformat(job_data["start_time"].replace('Z', '+00:00'))
                    end = datetime.fromisoformat(job_data["last_updated"].replace('Z', '+00:00'))
                    job_data["duration_seconds"] = (end - start).total_seconds()
                
                jobs.append(job_data)
                
            except Exception as e:
                logger.debug(f"Error parsing job file {blob.name}: {e}")
                continue
        
        # Sort by last_updated descending
        jobs.sort(key=lambda x: x.get("last_updated", ""), reverse=True)
        return jobs[:20]  # Return max 20 recent jobs
        
    except Exception as e:
        logger.warning(f"Failed to get recent jobs: {e}")
        return []

def get_job_logs(job_id: str) -> List[Dict]:
    """Get execution logs for a specific job"""
    try:
        client = get_storage_client()
        if not client:
            return []
            
        bucket = client.bucket(BUCKET_NAME)
        blob_name = f"jobs/{job_id}.json"
        blob = bucket.blob(blob_name)
        
        if not blob.exists():
            return []
            
        job_data = json.loads(blob.download_as_text())
        return job_data.get("execution_logs", [])
        
    except Exception as e:
        logger.warning(f"Failed to get job logs for {job_id}: {e}")
        return []

def create_bucket_if_not_exists():
    """Create the job status bucket if it doesn't exist"""
    try:
        client = get_storage_client()
        if not client:
            return False
            
        bucket = client.bucket(BUCKET_NAME)
        if not bucket.exists():
            bucket = client.create_bucket(BUCKET_NAME, location="US")
            logger.info(f"✅ Created job status bucket: {BUCKET_NAME}")
        
        return True
    except Exception as e:
        logger.warning(f"Failed to create bucket: {e}")
        return False