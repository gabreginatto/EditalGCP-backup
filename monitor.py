#!/usr/bin/env python3
"""
Cloud Run Pipeline Monitor

A script to trigger Cloud Run webhooks and monitor their execution logs in real-time.
Displays a live, colourised terminal dashboard showing pipeline progress step-by-step.

Requirements:
    - Python ≥ 3.10
    - Packages: google-cloud-logging, requests, rich
    - Service account with roles:
        * roles/run.invoker (invoke webhook)
        * roles/logging.viewer (list log entries)
    - GOOGLE_APPLICATION_CREDENTIALS environment variable set

Usage:
    python monitor.py --webhook-url https://your-service.run.app/webhook/trigger \
                      --auth-token your-token \
                      --json-payload '{"company_id": "COPASA"}'

The script creates only a small monitor_state.json file (≤5kB) for state persistence.
"""

import argparse
import json
import signal
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path
from time import sleep
from typing import Dict, List, Optional, Set

import requests
from google.cloud import logging as cloud_logging
from rich.console import Console
from rich.live import Live
from rich.table import Table

# State file configuration
STATE_FILE = Path("monitor_state.json")
MAX_STATE_SIZE = 5 * 1024  # 5KB limit


class MonitorState:
    """Manages persistent state for monitoring sessions."""
    
    def __init__(self):
        self.request_id: str = ""
        self.last_entry_time: str = ""
        self.seen_insert_ids: Set[str] = set()
        self.page_token: Optional[str] = None
        
    def load(self) -> None:
        """Load state from JSON file if it exists."""
        if STATE_FILE.exists():
            try:
                with open(STATE_FILE) as f:
                    data = json.load(f)
                self.request_id = data.get("request_id", "")
                self.last_entry_time = data.get("last_entry_time", "")
                self.seen_insert_ids = set(data.get("seen_insert_ids", []))
                self.page_token = data.get("page_token")
            except (json.JSONDecodeError, KeyError):
                pass  # Start fresh if corrupted
    
    def save(self) -> None:
        """Save current state to JSON file."""
        # Limit seen_insert_ids to prevent file bloat
        recent_ids = list(self.seen_insert_ids)[-1000:]  # Keep last 1000
        
        data = {
            "request_id": self.request_id,
            "last_entry_time": self.last_entry_time,
            "seen_insert_ids": recent_ids,
            "page_token": self.page_token
        }
        
        with open(STATE_FILE, 'w') as f:
            json.dump(data, f, indent=2)


class PipelineMonitor:
    """Monitors Cloud Run pipeline execution via Cloud Logging."""
    
    def __init__(self, service_name: str, region: str, timeout: int, poll_interval: int):
        self.service_name = service_name
        self.region = region
        self.timeout = timeout
        self.poll_interval = poll_interval
        self.console = Console()
        self.state = MonitorState()
        self.logging_client = None
        self.pipeline_steps = []
        
        # Step mapping for cleaner display - use case-insensitive keywords
        self.step_keywords = {
            "EditalGCP Job Processor Starting": ("Job", "🚀 Starting"),
            "Starting job processing": ("Job", "🚀 Processing"),
            "Job environment setup complete": ("Setup", "✅ Environment"),
            "Heavy modules imported": ("Modules", "✅ Loaded"),
            "EditalAnalyzer imported": ("Analyzer", "✅ Ready"),
            "Creating temporary job directory": ("Setup", "📁 Creating"),
            "Job directory created": ("Setup", "✅ Ready"),
            "Executing handler": ("Handler", "🔄 Starting"), 
            "Handler completed successfully": ("Handler", "✅ Complete"),
            "Handler output": ("Handler", "📋 Output"),
            "Parsed handler output": ("Handler", "📊 Parsed"),
            "Processing": ("Processing", "🔄 Working"),
            "Analyzing ZIP": ("AI Analysis", "🤖 Analyzing"),
            "Analysis completed": ("AI Analysis", "✅ Complete"),
            "Uploading to Google Drive": ("Drive Upload", "📁 Uploading"),
            "Files uploaded to Google Drive": ("Drive Upload", "✅ Complete"),
            "Creating Notion entry": ("Notion", "📊 Creating"),
            "Notion entry created": ("Notion", "✅ Complete"),
            "Job Results": ("Results", "🎯 Summary"),
            "Job completed successfully": ("Pipeline", "✅ Success"),
            "Cleaning up job directory": ("Cleanup", "🧹 Cleaning"),
            "Cleanup completed": ("Cleanup", "✅ Complete"),
            "job completed for": ("Pipeline", "✅ Complete"),
            "no new tenders": ("Results", "ℹ️ No new tenders"),
            "Container called exit(0)": ("Container", "✅ Exited"),
            "Job Parameters": ("Setup", "📋 Config")
        }
        
        # Setup signal handlers
        signal.signal(signal.SIGINT, self._signal_handler)
        signal.signal(signal.SIGTERM, self._signal_handler)
    
    def _signal_handler(self, signum, frame):
        """Handle graceful shutdown on Ctrl-C."""
        self.console.print("\n[yellow]Shutting down gracefully...[/yellow]")
        self.state.save()
        if self.logging_client:
            self.logging_client.close()
        sys.exit(0)
    
    def trigger_webhook(self, webhook_url: str, auth_token: str, payload: Dict) -> str:
        """Trigger the webhook and return job execution name for monitoring."""
        headers = {
            "Content-Type": "application/json",
            "X-Auth-Token": auth_token
        }
        
        self.console.print(f"[blue]Triggering webhook: {webhook_url}[/blue]")
        
        try:
            response = requests.post(
                webhook_url,
                headers=headers,
                json=payload,
                timeout=30
            )
            response.raise_for_status()
            
            # Extract job execution name from response
            response_data = response.json()
            job_execution_name = response_data.get("job_execution_name")
            
            if job_execution_name:
                self.console.print(f"[green]✅ Webhook triggered successfully[/green]")
                self.console.print(f"[blue]📋 Job execution: {job_execution_name}[/blue]")
                return job_execution_name
            else:
                self.console.print(f"[yellow]⚠️ Webhook triggered but no job execution name returned[/yellow]")
                return "unknown-job"
            
        except requests.RequestException as e:
            self.console.print(f"[red]❌ Failed to trigger webhook: {e}[/red]")
            sys.exit(1)
    
    def create_log_filter(self, request_id: str, start_time: datetime) -> str:
        """Create Cloud Logging filter for this execution."""
        start_iso = start_time.isoformat()  # Keep +00:00 format for Python client
        
        # Cloud Run Jobs have different resource type and labels
        return f'''
resource.type="cloud_run_job"
resource.labels.job_name="{self.service_name}"
resource.labels.location="{self.region}"
timestamp>="{start_iso}"
        '''.strip()
    
    def parse_log_entry(self, entry) -> Optional[tuple]:
        """Parse log entry and extract step information."""
        if not hasattr(entry, 'payload') or not entry.payload:
            return None
        
        # Get timestamp
        timestamp = entry.timestamp.strftime("%H:%M:%S")
        
        # Get log message - check different payload types
        original_message = None
        if isinstance(entry.payload, str):
            # Payload is directly a string (most common for application logs)
            original_message = entry.payload
        elif hasattr(entry.payload, 'message'):
            # Payload is an object with message field
            original_message = str(entry.payload.message)
        elif hasattr(entry, 'text_payload') and entry.text_payload:
            # Fallback to text_payload
            original_message = str(entry.text_payload)
        
        if not original_message:
            return None
        
        # Keep original for display, create lowercase for matching
        message_lower = original_message.lower()
        
        # Determine severity color
        severity = getattr(entry, 'severity', 'INFO')
        if severity in ['ERROR', 'CRITICAL', 'ALERT', 'EMERGENCY']:
            color = "red"
            status = "❌ Error"
        elif severity == 'WARNING':
            color = "yellow"
            status = "⚠️ Warning"
        else:
            color = "dim white"
            status = "info"
        
        # Find matching step - do case-insensitive matching
        step_name = "Other"
        step_status = status
        
        for keyword, (name, stat) in self.step_keywords.items():
            if keyword.lower() in message_lower:
                step_name = name
                step_status = stat if status == "info" else status
                break
        
        return (timestamp, step_name, step_status, color, original_message)
    
    def create_display_table(self) -> Table:
        """Create Rich table for displaying pipeline steps."""
        table = Table(title="🚀 Pipeline Execution Monitor", show_header=True, header_style="bold magenta")
        table.add_column("TIME (HH:MM:SS)", style="cyan", width=15)
        table.add_column("STEP", style="white", width=15)
        table.add_column("STATUS", width=20)
        
        for timestamp, step, status, color, _ in self.pipeline_steps:
            table.add_row(timestamp, step, f"[{color}]{status}[/{color}]")
        
        return table
    
    def monitor_all_recent_jobs(self, start_time: datetime) -> int:
        """Monitor all recent job executions without triggering new ones."""
        # Initialize logging client
        self.logging_client = cloud_logging.Client()
        
        # Create broader filter for all recent jobs
        start_iso = start_time.isoformat()  # Keep +00:00 format for Python client
        log_filter = f'''
resource.type="cloud_run_job"
resource.labels.job_name="{self.service_name}"
resource.labels.location="{self.region}"
timestamp>="{start_iso}"
        '''.strip()
        
        self.console.print(f"[blue]🎧 Listening for all recent job executions...[/blue]")
        self.console.print(f"[dim]Filter: {log_filter}[/dim]\n")
        
        return self._monitor_loop(log_filter, start_time)
        
    def monitor_execution(self, job_execution_name: str, start_time: datetime, since_time: Optional[str] = None) -> int:
        """Monitor the execution and display real-time progress."""
        # Initialize logging client
        self.logging_client = cloud_logging.Client()
        
        # Setup state
        self.state.request_id = job_execution_name
        effective_start = datetime.fromisoformat(since_time.replace('Z', '+00:00')) if since_time else start_time
        
        # Create log filter
        log_filter = self.create_log_filter(job_execution_name, effective_start)
        
        self.console.print(f"[blue]Monitoring logs for job: {job_execution_name}[/blue]")
        self.console.print(f"[dim]Filter: {log_filter}[/dim]\n")
        
        return self._monitor_loop(log_filter, start_time)
        
    def _monitor_loop(self, log_filter: str, start_time: datetime) -> int:
        """Common monitoring loop logic."""
        # Monitoring loop
        end_time = start_time.timestamp() + self.timeout
        
        with Live(self.create_display_table(), refresh_per_second=1, console=self.console) as live:
            while datetime.now().timestamp() < end_time:
                try:
                    # Fetch log entries
                    entries = self.logging_client.list_entries(
                        filter_=log_filter,
                        order_by=cloud_logging.DESCENDING,
                        page_token=self.state.page_token,
                        page_size=100
                    )
                    
                    # Process entries (reverse to chronological order)
                    new_entries = []
                    for entry in entries:
                        if entry.insert_id not in self.state.seen_insert_ids:
                            new_entries.append(entry)
                            self.state.seen_insert_ids.add(entry.insert_id)
                    
                    # Reverse to chronological order
                    new_entries.reverse()
                    
                    # Process new entries
                    for entry in new_entries:
                        parsed = self.parse_log_entry(entry)
                        if parsed:
                            timestamp, step, status, color, message = parsed
                            self.pipeline_steps.append(parsed)
                            
                            # Update state
                            self.state.last_entry_time = entry.timestamp.isoformat()
                            
                            # Check for completion or errors
                            if "finished" in message or "completed" in message:
                                live.update(self.create_display_table())
                                self.console.print(f"\n[green]✅ Pipeline completed successfully![/green]")
                                return 0
                            
                            if entry.severity in ['ERROR', 'CRITICAL', 'ALERT', 'EMERGENCY']:
                                live.update(self.create_display_table())
                                self.console.print(f"\n[red]❌ Error detected: {message}[/red]")
                                return 1
                    
                    # Update display
                    live.update(self.create_display_table())
                    
                    # Save state periodically
                    self.state.save()
                    
                except Exception as e:
                    self.console.print(f"[red]Error fetching logs: {e}[/red]")
                
                # Wait before next poll
                sleep(self.poll_interval)
            
            # Timeout reached
            self.console.print(f"\n[yellow]⏰ Timeout reached ({self.timeout}s)[/yellow]")
            return 2


def parse_json_payload(payload_arg: str) -> Dict:
    """Parse JSON payload from file path or inline string."""
    if Path(payload_arg).exists():
        with open(payload_arg) as f:
            return json.load(f)
    else:
        return json.loads(payload_arg)


def main():
    parser = argparse.ArgumentParser(
        description="Monitor Cloud Run pipeline execution in real-time",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
  %(prog)s --webhook-url https://service.run.app/webhook --auth-token abc123
  %(prog)s --webhook-url https://service.run.app/webhook --auth-token abc123 \\
           --json-payload '{"company_id": "COPASA"}'
  %(prog)s --webhook-url https://service.run.app/webhook --auth-token abc123 \\
           --json-payload payload.json --timeout 1800

Required IAM roles:
  - roles/run.invoker (invoke webhook)
  - roles/logging.viewer (list log entries)
        """
    )
    
    parser.add_argument("--webhook-url", required=False, help="Cloud Run webhook URL")
    parser.add_argument("--auth-token", required=False, help="Authentication token for X-Auth-Token header")
    parser.add_argument("--json-payload", default="{}", help="JSON payload (file path or inline JSON)")
    parser.add_argument("--listen-only", action="store_true", help="Only monitor existing jobs, don't trigger new webhooks")
    parser.add_argument("--service-name", default="edital-gcp-processor", help="Cloud Run job name")
    parser.add_argument("--region", default="us-central1", help="Cloud Run region")
    parser.add_argument("--timeout", type=int, default=1200, help="Timeout in seconds")
    parser.add_argument("--poll-interval", type=int, default=2, help="Polling interval in seconds")
    parser.add_argument("--since", help="Start time override (RFC3339 format)")
    
    args = parser.parse_args()
    
    try:
        # Initialize monitor
        monitor = PipelineMonitor(args.service_name, args.region, args.timeout, args.poll_interval)
        
        # Load previous state
        monitor.state.load()
        
        if args.listen_only:
            # Listen-only mode: monitor all recent jobs
            start_time = datetime.now(timezone.utc)
            exit_code = monitor.monitor_all_recent_jobs(start_time)
        else:
            # Normal mode: trigger webhook and monitor
            if not args.webhook_url or not args.auth_token:
                console = Console()
                console.print("[red]Error: --webhook-url and --auth-token are required unless using --listen-only[/red]")
                sys.exit(1)
            
            # Parse payload
            payload = parse_json_payload(args.json_payload)
            
            # Trigger webhook
            start_time = datetime.now(timezone.utc)
            job_execution_name = monitor.trigger_webhook(args.webhook_url, args.auth_token, payload)
            
            # Monitor execution
            exit_code = monitor.monitor_execution(job_execution_name, start_time, args.since)
        
        # Cleanup
        monitor.state.save()
        if monitor.logging_client:
            monitor.logging_client.close()
        
        sys.exit(exit_code)
        
    except KeyboardInterrupt:
        print("\n[yellow]Interrupted by user[/yellow]")
        sys.exit(0)
    except Exception as e:
        console = Console()
        console.print(f"[red]Fatal error: {e}[/red]")
        sys.exit(1)


if __name__ == "__main__":
    main()