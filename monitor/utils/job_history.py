#!/usr/bin/env python3
"""
Job History Manager - Cloud Storage-based job execution history

Provides persistent job execution history using Cloud Storage.
Designed for minimal costs with automatic cleanup.

Features:
- Store job completion summaries in Cloud Storage
- Organize by date for easy querying
- Automatic cleanup of old data
- Cost-effective (~$0.02/month for typical usage)
"""

import json
import logging
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional
from pathlib import Path
from google.cloud import storage
import os

logger = logging.getLogger(__name__)

class JobHistoryManager:
    """Manages job execution history in Cloud Storage"""
    
    def __init__(self, bucket_name: str = "edital-job-history"):
        self.bucket_name = bucket_name
        self.client = storage.Client()
        self.bucket = self.client.bucket(bucket_name)
        
    def save_job_completion(self, job_data: Dict) -> bool:
        """
        Save job completion summary to Cloud Storage
        
        Args:
            job_data: Dictionary containing job execution details
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Ensure required fields
            required_fields = ['job_id', 'company_id', 'status', 'start_time']
            for field in required_fields:
                if field not in job_data:
                    logger.error(f"Missing required field: {field}")
                    return False
            
            # Add completion timestamp
            completion_time = datetime.now(timezone.utc)
            job_data['completion_time'] = completion_time.isoformat()
            
            # Calculate duration if start_time is available
            if 'start_time' in job_data:
                try:
                    start_time = datetime.fromisoformat(job_data['start_time'].replace('Z', '+00:00'))
                    duration = (completion_time - start_time).total_seconds()
                    job_data['duration_seconds'] = duration
                except Exception as e:
                    logger.warning(f"Could not calculate duration: {e}")
            
            # Generate storage path: YYYY/MM/DD/job-id.json
            date_path = completion_time.strftime("%Y/%m/%d")
            blob_path = f"{date_path}/{job_data['job_id']}.json"
            
            # Upload to Cloud Storage
            blob = self.bucket.blob(blob_path)
            blob.upload_from_string(
                json.dumps(job_data, indent=2, ensure_ascii=False),
                content_type='application/json'
            )
            
            logger.info(f"✅ Saved job history: gs://{self.bucket_name}/{blob_path}")
            return True
            
        except Exception as e:
            logger.error(f"❌ Failed to save job history: {e}")
            return False
    
    def get_recent_jobs(self, hours: int = 24) -> List[Dict]:
        """
        Get job history from the last N hours
        
        Args:
            hours: Number of hours to look back
            
        Returns:
            List of job summaries sorted by completion time (newest first)
        """
        try:
            end_time = datetime.now(timezone.utc)
            start_time = end_time - timedelta(hours=hours)
            
            jobs = []
            
            # Generate date paths to check (current day and previous day)
            dates_to_check = []
            current_date = start_time.date()
            while current_date <= end_time.date():
                dates_to_check.append(current_date.strftime("%Y/%m/%d"))
                current_date += timedelta(days=1)
            
            # Check each date path
            for date_path in dates_to_check:
                try:
                    # List blobs for this date
                    blobs = self.client.list_blobs(
                        self.bucket,
                        prefix=f"{date_path}/",
                        delimiter="/"
                    )
                    
                    for blob in blobs:
                        try:
                            # Check if blob was created within our time range
                            if blob.time_created and blob.time_created >= start_time:
                                # Download and parse job data
                                content = blob.download_as_text()
                                job_data = json.loads(content)
                                
                                # Verify completion time is within range
                                if 'completion_time' in job_data:
                                    completion_time = datetime.fromisoformat(
                                        job_data['completion_time'].replace('Z', '+00:00')
                                    )
                                    if completion_time >= start_time:
                                        jobs.append(job_data)
                                        
                        except Exception as e:
                            logger.warning(f"Failed to parse job data from {blob.name}: {e}")
                            continue
                            
                except Exception as e:
                    logger.warning(f"Failed to list blobs for date {date_path}: {e}")
                    continue
            
            # Sort by completion time (newest first)
            jobs.sort(key=lambda x: x.get('completion_time', ''), reverse=True)
            
            logger.info(f"📊 Retrieved {len(jobs)} jobs from last {hours} hours")
            return jobs[:50]  # Limit to last 50 jobs
            
        except Exception as e:
            logger.error(f"❌ Failed to get recent jobs: {e}")
            return []
    
    def cleanup_old_jobs(self, days_to_keep: int = 30) -> int:
        """
        Clean up job history older than specified days
        
        Args:
            days_to_keep: Number of days of history to keep
            
        Returns:
            Number of files deleted
        """
        try:
            cutoff_date = datetime.now(timezone.utc) - timedelta(days=days_to_keep)
            deleted_count = 0
            
            # List all blobs in the bucket
            blobs = self.client.list_blobs(self.bucket)
            
            for blob in blobs:
                try:
                    # Check if blob is older than cutoff
                    if blob.time_created and blob.time_created < cutoff_date:
                        blob.delete()
                        deleted_count += 1
                        logger.debug(f"Deleted old job history: {blob.name}")
                        
                except Exception as e:
                    logger.warning(f"Failed to delete blob {blob.name}: {e}")
                    continue
            
            if deleted_count > 0:
                logger.info(f"🧹 Cleaned up {deleted_count} old job history files")
            
            return deleted_count
            
        except Exception as e:
            logger.error(f"❌ Failed to cleanup old jobs: {e}")
            return 0

# Convenience functions for easy import
def save_job_completion(job_data: Dict) -> bool:
    """Save job completion summary"""
    manager = JobHistoryManager()
    return manager.save_job_completion(job_data)

def get_recent_jobs(hours: int = 24) -> List[Dict]:
    """Get recent job history"""
    manager = JobHistoryManager()
    return manager.get_recent_jobs(hours)

def cleanup_old_jobs(days_to_keep: int = 30) -> int:
    """Clean up old job history"""
    manager = JobHistoryManager()
    return manager.cleanup_old_jobs(days_to_keep)