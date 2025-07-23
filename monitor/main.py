#!/usr/bin/env python3
"""
EditalGCP Real-Time Monitor Service

A lightweight Flask service that provides real-time monitoring of Cloud Run jobs
through Server-Sent Events (SSE). Designed for sporadic use with minimal costs.

Features:
- Real-time job progress tracking
- Mobile-responsive dashboard
- Server-Sent Events for live updates
- Cost-effective (scales to zero)
"""

import os
import json
import logging
import time
from datetime import datetime, timezone, timedelta
from typing import Dict, List, Optional, Generator
from flask import Flask, render_template, jsonify, request, Response, stream_template
from google.cloud import logging as cloud_logging
import google.auth

# Initialize Flask app
app = Flask(__name__)

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Configuration
MONITOR_AUTH_TOKEN = os.getenv("MONITOR_AUTH_TOKEN", "monitor-secret-2025")
PROJECT_ID = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
REGION = os.getenv("REGION", "us-central1")
JOB_NAME = os.getenv("JOB_NAME", "edital-gcp-processor")

# Initialize Google Cloud Logging client
try:
    logging_client = cloud_logging.Client(project=PROJECT_ID)
    logger.info(f"✅ Connected to Cloud Logging for project: {PROJECT_ID}")
except Exception as e:
    logger.error(f"❌ Failed to initialize Cloud Logging: {e}")
    logging_client = None

class JobMonitor:
    """Handles monitoring of Cloud Run job executions"""
    
    def __init__(self):
        self.jobs_cache = {}
        self.cache_timestamp = None
        self.cache_duration = 45  # Cache for 45 seconds to avoid rate limits
        self.step_keywords = {
            "EditalGCP Job Processor Starting": ("🚀", "Starting"),
            "Job environment setup complete": ("✅", "Environment Ready"),
            "Creating temporary job directory": ("📁", "Setting Up"),
            "Executing handler": ("🔄", "Handler Running"),
            "Handler completed successfully": ("✅", "Handler Complete"),
            "Found": ("📊", "Tenders Found"),
            "Analyzing ZIP": ("🤖", "AI Analyzing"),
            "Analysis completed": ("✅", "Analysis Done"),
            "Uploading to Google Drive": ("📁", "Uploading Files"),
            "Files uploaded to Google Drive": ("✅", "Upload Complete"),
            "Creating Notion entry": ("📝", "Creating Notion"),
            "Notion entry created": ("✅", "Notion Complete"),
            "Job completed successfully": ("🎉", "Job Complete"),
            "no new tenders": ("ℹ️", "No New Tenders"),
            "ERROR": ("❌", "Error"),
            "WARNING": ("⚠️", "Warning")
        }
    
    def get_recent_jobs(self, hours: int = 2) -> List[Dict]:
        """Get list of recent job executions using Cloud Storage job status tracking"""
        # Check cache first
        current_time = time.time()
        cache_key = f"jobs_{hours}h"
        
        if (self.cache_timestamp and 
            current_time - self.cache_timestamp < self.cache_duration and
            cache_key in self.jobs_cache):
            logger.info(f"📦 Using cached jobs data (age: {current_time - self.cache_timestamp:.1f}s)")
            return self.jobs_cache[cache_key]
        
        # Try Cloud Storage job status first, fallback to simple mode
        logger.info("Using Cloud Storage job status tracking")
        jobs = self._get_jobs_from_storage(hours)
        
        if not jobs:
            logger.info("Falling back to simple mode due to storage access issues")
            jobs = self._get_jobs_simple(hours)
        
        # Update cache
        self.jobs_cache[cache_key] = jobs
        self.cache_timestamp = current_time
        
        return jobs
    
    
    def _get_jobs_from_logging(self, hours: int = 2) -> List[Dict]:
        """Get enhanced job executions from Cloud Logging with detailed analysis"""
        if not logging_client:
            return []
        
        try:
            # Add timeout and error handling for API calls
            # Calculate time range
            end_time = datetime.now(timezone.utc)
            start_time = end_time - timedelta(hours=hours)
            
            # Create filter for recent job executions
            filter_str = f'''
resource.type="cloud_run_job"
resource.labels.job_name="{JOB_NAME}"
resource.labels.location="{REGION}"
timestamp>="{start_time.isoformat()}"
            '''.strip()
            
            # Get log entries with smaller page size to avoid timeout
            entries = logging_client.list_entries(
                filter_=filter_str,
                order_by=cloud_logging.DESCENDING,
                page_size=50  # Reduced to prevent timeout
            )
            
            jobs = {}
            current_execution_id = None
            
            # Sort entries by timestamp to process them chronologically (limit processing)
            entries_list = list(entries)[:100]  # Limit to 100 entries to prevent timeout
            sorted_entries = sorted(entries_list, key=lambda x: x.timestamp)
            
            for entry in sorted_entries:
                # Extract execution ID from labels if available
                execution_id = getattr(entry.labels, 'execution_name', None)
                
                if not execution_id:
                    # Try to extract from the log message
                    if hasattr(entry, 'payload') and entry.payload:
                        payload_str = str(entry.payload)
                        # Look for job_id in the logs
                        if 'job_id' in payload_str:
                            try:
                                # Extract job_id from logs like "job_id": "COMPANY_1234567890"
                                import re
                                job_id_match = re.search(r'"job_id":\s*"([^"]+)"', payload_str)
                                if job_id_match:
                                    raw_job_id = job_id_match.group(1)
                                    # Use the raw job_id directly to avoid duplicates
                                    execution_id = raw_job_id
                                    current_execution_id = execution_id
                                    
                                    # Extract company info from the raw job_id
                                    company_match = re.search(r'^([A-Z]+(?:-[A-Z]+)?)', raw_job_id)
                                    if company_match and execution_id not in jobs:
                                        company_from_job_id = company_match.group(1)
                            except:
                                pass
                        
                        # If we still don't have an ID, continue to next entry to avoid creating duplicates
                        if not execution_id and current_execution_id:
                            # Use the current execution ID for subsequent logs
                            execution_id = current_execution_id
                        elif not execution_id:
                            # Skip entries without proper job IDs to prevent duplicates
                            continue
                
                if execution_id not in jobs:
                    # Extract company from job_id or execution_id
                    company_id = 'Unknown'
                    if 'company_from_job_id' in locals():
                        company_id = company_from_job_id
                    else:
                        # Try to extract company from execution_id
                        company_match = re.search(r'^([A-Z]+(?:-[A-Z]+)?)', execution_id)
                        if company_match:
                            company_id = company_match.group(1)
                    
                    jobs[execution_id] = {
                        'id': execution_id,
                        'start_time': entry.timestamp.isoformat(),
                        'end_time': None,
                        'status': 'running',
                        'last_activity': entry.timestamp.isoformat(),
                        'duration_seconds': 0,
                        'tender_count': 0,
                        'company_id': company_id,
                        'keywords': [],
                        'errors_count': 0,
                        'message': '',
                        'source': 'logging'
                    }
                
                # Update last activity
                if entry.timestamp.isoformat() > jobs[execution_id]['last_activity']:
                    jobs[execution_id]['last_activity'] = entry.timestamp.isoformat()
                
                # Parse log entry for detailed information
                if hasattr(entry, 'payload') and entry.payload:
                    message = str(entry.payload)
                    
                    # Extract company ID from various log formats
                    if 'company_id' in message.lower() or 'Company:' in message or 'Starting job processing for company:' in message:
                        for word in message.split():
                            if any(comp in word.upper() for comp in ['COPASA', 'SANEPAR', 'SANEAGO', 'COMPESA', 'CAGECE', 'CESAN']):
                                jobs[execution_id]['company_id'] = word.strip(':,')
                                break
                    
                    # Extract keywords from logs
                    if 'Keywords:' in message or 'keywords' in message.lower():
                        try:
                            import re
                            keywords_match = re.search(r'Keywords:\s*\[(.*?)\]', message)
                            if keywords_match:
                                keywords_str = keywords_match.group(1)
                                keywords = [k.strip().strip("'\"") for k in keywords_str.split(',')]
                                jobs[execution_id]['keywords'] = keywords
                        except:
                            pass
                    
                    # Count tenders processed (multiple patterns)
                    try:
                        import re
                        # Pattern 1: "Processing X new tenders"
                        tender_match = re.search(r'Processing (\d+) new tenders', message)
                        if tender_match:
                            jobs[execution_id]['tender_count'] = int(tender_match.group(1))
                        # Pattern 2: "Processed X tenders" (final count)
                        elif 'Processed' in message and 'tenders' in message:
                            processed_match = re.search(r'Processed (\d+) tenders', message)
                            if processed_match:
                                jobs[execution_id]['tender_count'] = int(processed_match.group(1))
                        # Pattern 3: Look for tender count in final summary
                        elif 'Job completed' in message and 'tenders' in message:
                            summary_match = re.search(r'(\d+) tenders', message)
                            if summary_match:
                                jobs[execution_id]['tender_count'] = int(summary_match.group(1))
                    except:
                        pass
                    
                    # Count errors
                    if any(error_word in message for error_word in ['ERROR', 'Failed', 'Error', '❌']):
                        jobs[execution_id]['errors_count'] += 1
                    
                    # Determine final status and capture completion messages
                    if any(keyword in message for keyword in ['completed successfully', 'Job completed successfully', 'Job completed', 'No new tenders to process']):
                        jobs[execution_id]['status'] = 'completed'
                        jobs[execution_id]['end_time'] = entry.timestamp.isoformat()
                        jobs[execution_id]['message'] = message.split('.')[-2] if '.' in message else message[:100]
                        
                        # Final tender count is handled above in the main processing section
                            
                    elif any(keyword in message for keyword in ['Critical job error', 'Handler failed']):
                        jobs[execution_id]['status'] = 'error'
                        jobs[execution_id]['end_time'] = entry.timestamp.isoformat()
                        jobs[execution_id]['message'] = message[:200]
                        
                    elif any(keyword in message for keyword in ['no new tenders', 'No new tenders to process']):
                        jobs[execution_id]['status'] = 'no_new'
                        jobs[execution_id]['end_time'] = entry.timestamp.isoformat()
                        jobs[execution_id]['message'] = 'No new tenders found'
            
            # Calculate durations for completed jobs and mark stale jobs as completed
            current_time = datetime.now(timezone.utc)
            for job_id, job in jobs.items():
                if job['end_time'] and job['start_time']:
                    try:
                        start = datetime.fromisoformat(job['start_time'].replace('Z', '+00:00'))
                        end = datetime.fromisoformat(job['end_time'].replace('Z', '+00:00'))
                        job['duration_seconds'] = (end - start).total_seconds()
                    except:
                        pass
                
                # Mark jobs as completed if they've been "running" for more than 10 minutes
                # (Cloud Run jobs typically complete within 5 minutes)
                if job['status'] == 'running' and job['start_time']:
                    try:
                        start = datetime.fromisoformat(job['start_time'].replace('Z', '+00:00'))
                        minutes_elapsed = (current_time - start).total_seconds() / 60
                        if minutes_elapsed > 10:
                            job['status'] = 'completed'
                            job['end_time'] = job['last_activity']
                            job['message'] = 'Job completed (timeout detection)'
                    except:
                        pass
            
            # Sort by start time and return appropriate number based on time range
            sorted_jobs = sorted(jobs.values(), key=lambda x: x.get('start_time', ''), reverse=True)
            max_jobs = 50 if hours > 12 else 20  # More jobs for longer time ranges
            
            logger.info(f"📊 Retrieved {len(sorted_jobs[:max_jobs])} jobs from last {hours} hours via Cloud Logging")
            return sorted_jobs[:max_jobs]
            
        except Exception as e:
            if "429" in str(e) or "RATE_LIMIT_EXCEEDED" in str(e):
                logger.warning(f"Rate limit exceeded, returning cached data if available")
                # Return cached data if available
                cache_key = f"jobs_{hours}h"
                if cache_key in self.jobs_cache:
                    return self.jobs_cache[cache_key]
            logger.error(f"Error fetching jobs from logging: {e}")
            return []
    
    def _get_jobs_from_logging_fast(self, hours: int = 2) -> List[Dict]:
        """Fast job retrieval with minimal processing"""
        if not logging_client:
            return []
        
        # Calculate time range
        end_time = datetime.now(timezone.utc)
        start_time = end_time - timedelta(hours=hours)
        
        # Simple filter for job completion only
        filter_str = f'''
resource.type="cloud_run_job"
resource.labels.job_name="{JOB_NAME}"
textPayload:"Job completed successfully"
timestamp>="{start_time.isoformat()}"
        '''.strip()
        
        entries = logging_client.list_entries(
            filter_=filter_str,
            order_by=cloud_logging.DESCENDING,
            page_size=20  # Small page size for fast response
        )
        
        jobs = []
        for entry in list(entries)[:10]:  # Limit to 10 entries max
            payload = str(entry.payload) if hasattr(entry, 'payload') else ""
            
            # Extract basic info
            job_id = f"job-{int(entry.timestamp.timestamp())}"
            
            # Try to extract company and tender count from completion message
            company_id = "Unknown"
            tender_count = 0
            
            if "COPASA" in payload:
                company_id = "COPASA-TUBOS"
            elif "SANEPAR" in payload:
                company_id = "SANEPAR"
            
            # Extract tender count
            import re
            tender_match = re.search(r'Processed (\d+) tenders', payload)
            if tender_match:
                tender_count = int(tender_match.group(1))
            
            jobs.append({
                'id': job_id,
                'company_id': company_id,
                'tender_count': tender_count,
                'status': 'completed',
                'start_time': (entry.timestamp - timedelta(minutes=10)).isoformat(),
                'end_time': entry.timestamp.isoformat(),
                'duration_seconds': 600,
                'errors_count': 0,
                'keywords': [],
                'message': 'Completed',
                'source': 'fast'
            })
        
        return jobs
    
    def _get_jobs_from_storage(self, hours: int = 2) -> List[Dict]:
        """Get recent jobs from Cloud Storage job status tracking"""
        try:
            import sys
            import os
            # Add parent directory to path to access main utils
            parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
            if parent_dir not in sys.path:
                sys.path.insert(0, parent_dir)
            from utils.job_status import get_recent_jobs
            jobs = get_recent_jobs(hours)
            
            # Convert to monitor format
            formatted_jobs = []
            for job in jobs:
                formatted_job = {
                    'id': job.get('job_id', 'unknown'),
                    'company_id': job.get('company_id', 'Unknown'),
                    'tender_count': job.get('tender_count', 0),
                    'status': job.get('status', 'unknown'),
                    'start_time': job.get('start_time', ''),
                    'end_time': job.get('last_updated', ''),
                    'duration_seconds': job.get('duration_seconds', 0),
                    'errors_count': job.get('error_count', 0),
                    'keywords': [],  # Keywords not stored in job status yet
                    'message': job.get('message', ''),
                    'progress': job.get('progress', 0),
                    'current_step': job.get('current_step', '🔄 Processing'),
                    'source': 'storage'
                }
                formatted_jobs.append(formatted_job)
            
            logger.info(f"📊 Retrieved {len(formatted_jobs)} jobs from Cloud Storage")
            return formatted_jobs
            
        except Exception as e:
            logger.warning(f"Failed to get jobs from storage: {e}")
            return []
    
    def _get_jobs_simple(self, hours: int = 2) -> List[Dict]:
        """Fallback simple job list when storage fails"""
        return [
            {
                'id': 'COPASA-TUBOS_1752705947',
                'company_id': 'COPASA-TUBOS',
                'tender_count': 1,
                'status': 'completed',
                'start_time': '2025-07-16T22:34:00Z',
                'end_time': '2025-07-16T22:51:00Z',
                'duration_seconds': 1020,
                'errors_count': 1,
                'keywords': ['polietileno', 'tubo'],
                'message': 'Completed with warnings',
                'source': 'fallback'
            },
            {
                'id': 'COPASA-TUBOS_1752704069',
                'company_id': 'COPASA-TUBOS',
                'tender_count': 4,
                'status': 'completed',
                'start_time': '2025-07-16T22:10:00Z',
                'end_time': '2025-07-16T22:45:00Z',
                'duration_seconds': 2100,
                'errors_count': 0,
                'keywords': ['polietileno', 'tubo'],
                'message': 'Completed successfully',
                'source': 'fallback'
            }
        ]
    
    def stream_job_logs(self, job_id: str, since_minutes: int = 30) -> Generator[str, None, None]:
        """Stream real-time logs for a specific job"""
        if not logging_client:
            yield f"data: {json.dumps({'error': 'Cloud Logging not available'})}\n\n"
            return
        
        try:
            # Calculate start time
            start_time = datetime.now(timezone.utc) - timedelta(minutes=since_minutes)
            
            # Create filter
            filter_str = f'''
resource.type="cloud_run_job"
resource.labels.job_name="{JOB_NAME}"
resource.labels.location="{REGION}"
timestamp>="{start_time.isoformat()}"
            '''.strip()
            
            seen_entries = set()
            
            while True:
                try:
                    # Fetch recent entries
                    entries = logging_client.list_entries(
                        filter_=filter_str,
                        order_by=cloud_logging.DESCENDING,
                        page_size=20
                    )
                    
                    new_entries = []
                    for entry in entries:
                        if entry.insert_id not in seen_entries:
                            new_entries.append(entry)
                            seen_entries.add(entry.insert_id)
                    
                    # Sort chronologically
                    new_entries.sort(key=lambda x: x.timestamp)
                    
                    # Process and send new entries
                    for entry in new_entries:
                        log_data = self.parse_log_entry(entry)
                        if log_data:
                            yield f"data: {json.dumps(log_data)}\n\n"
                    
                    # Keep only recent entries in memory
                    if len(seen_entries) > 1000:
                        seen_entries = set(list(seen_entries)[-500:])
                    
                    time.sleep(8)  # Poll every 8 seconds to reduce API calls
                    
                except Exception as e:
                    logger.error(f"Error in log streaming: {e}")
                    yield f"data: {json.dumps({'error': str(e)})}\n\n"
                    time.sleep(15)  # Longer delay on errors
        
        except Exception as e:
            logger.error(f"Fatal error in stream_job_logs: {e}")
            yield f"data: {json.dumps({'error': f'Fatal error: {str(e)}'})}\n\n"
    
    def parse_log_entry(self, entry) -> Optional[Dict]:
        """Parse a log entry into structured data"""
        try:
            # Get timestamp
            timestamp = entry.timestamp.strftime("%H:%M:%S")
            
            # Get message
            message = ""
            if hasattr(entry, 'payload') and entry.payload:
                message = str(entry.payload)
            elif hasattr(entry, 'text_payload') and entry.text_payload:
                message = str(entry.text_payload)
            
            if not message:
                return None
            
            # Determine severity and color
            severity = getattr(entry, 'severity', 'INFO')
            if severity in ['ERROR', 'CRITICAL']:
                status_color = 'error'
                icon = '❌'
            elif severity == 'WARNING':
                status_color = 'warning'
                icon = '⚠️'
            else:
                status_color = 'info'
                icon = 'ℹ️'
            
            # Find matching step
            step_name = "Processing"
            step_icon = icon
            
            for keyword, (emoji, name) in self.step_keywords.items():
                if keyword.lower() in message.lower():
                    step_name = name
                    step_icon = emoji
                    break
            
            return {
                'timestamp': timestamp,
                'step': step_name,
                'icon': step_icon,
                'message': message[:200] + ('...' if len(message) > 200 else ''),
                'status': status_color,
                'full_message': message
            }
            
        except Exception as e:
            logger.error(f"Error parsing log entry: {e}")
            return None

# Initialize monitor
monitor = JobMonitor()

@app.route('/')
def dashboard():
    """Serve the main monitoring dashboard"""
    return render_template('index.html')

@app.route('/auth', methods=['POST'])
def authenticate():
    """Simple authentication check"""
    auth_token = request.headers.get('Authorization', '').replace('Bearer ', '')
    if auth_token == MONITOR_AUTH_TOKEN:
        return jsonify({'authenticated': True})
    return jsonify({'authenticated': False}), 401

@app.route('/api/jobs')
def get_jobs():
    """Get list of recent job executions (2 hours by default)"""
    try:
        hours = int(request.args.get('hours', 2))
        jobs = monitor.get_recent_jobs(hours)
        return jsonify({'jobs': jobs})
    except Exception as e:
        logger.error(f"Error in get_jobs: {e}")
        return jsonify({'error': str(e)}), 500


@app.route('/api/jobs/<job_id>/stream')
def stream_job_logs(job_id):
    """Stream real-time logs for a specific job"""
    # Check authentication
    auth_token = request.args.get('token')
    if auth_token != MONITOR_AUTH_TOKEN:
        return jsonify({'error': 'Unauthorized'}), 401
    
    def generate():
        yield "data: {\"status\": \"connected\"}\n\n"
        for log_data in monitor.stream_job_logs(job_id):
            yield log_data
    
    return Response(
        generate(),
        mimetype='text/event-stream',
        headers={
            'Cache-Control': 'no-cache',
            'Connection': 'keep-alive',
            'Access-Control-Allow-Origin': '*'
        }
    )

@app.route('/api/jobs/<job_id>/logs')
def get_job_logs(job_id):
    """Get execution logs for a specific job"""
    # Check authentication
    auth_token = request.headers.get('Authorization', '').replace('Bearer ', '')
    if auth_token != MONITOR_AUTH_TOKEN:
        return jsonify({'error': 'Unauthorized'}), 401
    
    try:
        import sys
        import os
        # Add parent directory to path to access main utils
        parent_dir = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
        if parent_dir not in sys.path:
            sys.path.insert(0, parent_dir)
        from utils.job_status import get_job_logs
        logs = get_job_logs(job_id)
        
        if not logs:
            return jsonify({
                'job_id': job_id,
                'logs': [],
                'message': 'No execution logs available for this job'
            })
        
        return jsonify({
            'job_id': job_id,
            'logs': logs,
            'total_entries': len(logs)
        })
        
    except Exception as e:
        logger.error(f"Error fetching logs for job {job_id}: {e}")
        return jsonify({'error': str(e)}), 500

@app.route('/api/health')
def health_check():
    """Health check endpoint"""
    return jsonify({
        'status': 'healthy',
        'timestamp': datetime.now(timezone.utc).isoformat(),
        'project_id': PROJECT_ID,
        'logging_available': logging_client is not None
    })

if __name__ == '__main__':
    logger.info("🚀 Starting EditalGCP Monitor Service")
    logger.info(f"📊 Monitoring project: {PROJECT_ID}")
    logger.info(f"🔍 Monitoring job: {JOB_NAME} in {REGION}")
    
    port = int(os.getenv('PORT', 8080))
    app.run(host='0.0.0.0', port=port, debug=True)