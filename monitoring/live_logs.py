#!/usr/bin/env python3
"""
Real-time GCP Cloud Run Log Monitor
Continuously streams and displays EditalGCP container logs
"""

import subprocess
import json
import time
import re
from datetime import datetime, timedelta
from typing import Dict, Any
import threading
import queue
import signal
import sys

class LiveLogMonitor:
    def __init__(self):
        self.project_id = "editalgcp"
        self.service_name = "edital-gcp"
        self.region = "us-central1"
        self.log_queue = queue.Queue(maxsize=100)  # Limit queue size
        self.running = False
        self.log_count = 0
        self.max_logs = 1000  # Stop after 1000 logs to prevent infinite streaming
        self.start_time = None
        self.max_duration = 300  # Stop after 5 minutes
        
        # Color codes for different log levels
        self.colors = {
            'INFO': '\033[32m',      # Green
            'WARNING': '\033[33m',   # Yellow
            'ERROR': '\033[31m',     # Red
            'CRITICAL': '\033[35m',  # Magenta
            'DEBUG': '\033[36m',     # Cyan
            'RESET': '\033[0m'       # Reset
        }
        
        # Regex patterns for interesting log events
        self.patterns = {
            'webhook_received': r'Received request on /webhook/(\w+)',
            'webhook_success': r'✅.*Processing started for company (\w+)',
            'webhook_error': r'❌.*Error.*for company (\w+)',
            'lock_acquired': r'🔓 Lock acquired for (\w+)',
            'lock_released': r'🔓 Lock released for (\w+)',
            'background_started': r'🔄 Background processing started for (\w+)',
            'background_completed': r'✅ Background processing completed for (\w+)',
            'tender_processed': r'Processing tender: (\w+)',
            'notion_created': r'Notion entry created',
            'gdrive_uploaded': r'Files uploaded successfully'
        }

    def start_monitoring(self):
        """Start real-time log monitoring with safety limits"""
        self.running = True
        self.start_time = datetime.now()
        self.log_count = 0
        
        print("🚀 Starting real-time EditalGCP log monitoring...")
        print("="*80)
        print(f"📍 Project: {self.project_id}")
        print(f"🏗️ Service: {self.service_name}")
        print(f"🌍 Region: {self.region}")
        print(f"⏰ Max duration: {self.max_duration} seconds")
        print(f"📊 Max logs: {self.max_logs}")
        print(f"🔍 Filtering: WARNING and ERROR logs only")
        print("="*80)
        print("📡 Streaming logs... (Press Ctrl+C to stop)")
        print()
        
        # Start log streaming thread
        log_thread = threading.Thread(target=self._stream_logs, daemon=True)
        log_thread.start()
        
        # Start log processing thread
        processor_thread = threading.Thread(target=self._process_logs, daemon=True)
        processor_thread.start()
        
        try:
            # Keep main thread alive
            while self.running:
                time.sleep(0.1)
        except KeyboardInterrupt:
            print("\n🛑 Stopping log monitoring...")
            self.running = False

    def _stream_logs(self):
        """Stream logs using gcloud logs tail with safety limits"""
        # Only stream ERROR and WARNING logs to reduce volume
        cmd = [
            'gcloud', 'logs', 'tail',
            f'resource.type="cloud_run_revision" AND resource.labels.service_name="{self.service_name}" AND (severity>=WARNING)',
            '--project', self.project_id,
            '--format=json'
        ]
        
        try:
            process = subprocess.Popen(
                cmd,
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                text=True,
                bufsize=1,
                universal_newlines=True
            )
            
            for line in iter(process.stdout.readline, ''):
                if not self.running:
                    break
                
                # Safety check: stop if we've been running too long
                if self.start_time and (datetime.now() - self.start_time).seconds > self.max_duration:
                    print(f"\n⏰ Stopping after {self.max_duration} seconds to prevent excessive resource usage")
                    self.running = False
                    break
                
                # Safety check: stop if we've processed too many logs
                if self.log_count >= self.max_logs:
                    print(f"\n🛑 Stopping after {self.max_logs} logs to prevent excessive resource usage")
                    self.running = False
                    break
                
                line = line.strip()
                if line:
                    try:
                        log_entry = json.loads(line)
                        # Use non-blocking put to prevent queue overflow
                        try:
                            self.log_queue.put_nowait(log_entry)
                            self.log_count += 1
                        except queue.Full:
                            print("\n⚠️ Log queue full, dropping logs...")
                            continue
                    except json.JSONDecodeError:
                        # Handle non-JSON lines
                        continue
                        
        except Exception as e:
            print(f"❌ Error streaming logs: {e}")

    def _process_logs(self):
        """Process and display logs from the queue"""
        while self.running:
            try:
                # Get log entry with timeout
                log_entry = self.log_queue.get(timeout=1)
                self._display_log_entry(log_entry)
            except queue.Empty:
                continue
            except Exception as e:
                print(f"❌ Error processing log: {e}")

    def _display_log_entry(self, log_entry: Dict[str, Any]):
        """Display a single log entry with formatting"""
        try:
            # Extract log details
            text_payload = log_entry.get('textPayload', '')
            severity = log_entry.get('severity', 'INFO')
            timestamp = log_entry.get('timestamp', '')
            
            # Skip empty logs
            if not text_payload.strip():
                return
                
            # Parse timestamp
            try:
                dt = datetime.fromisoformat(timestamp.replace('Z', '+00:00'))
                time_str = dt.strftime('%H:%M:%S')
            except:
                time_str = timestamp[:8] if timestamp else 'Unknown'
            
            # Apply color based on severity
            color = self.colors.get(severity, self.colors['RESET'])
            reset = self.colors['RESET']
            
            # Check for interesting patterns
            event_type = self._identify_event_type(text_payload)
            event_emoji = self._get_event_emoji(event_type, text_payload)
            
            # Format and display
            if event_type:
                print(f"{color}[{time_str}] {event_emoji} {severity.ljust(8)} | {text_payload}{reset}")
            else:
                # Regular log entry
                print(f"{color}[{time_str}] {severity.ljust(8)} | {text_payload}{reset}")
                
        except Exception as e:
            print(f"❌ Error displaying log entry: {e}")

    def _identify_event_type(self, text: str) -> str:
        """Identify the type of event from log text"""
        for event_type, pattern in self.patterns.items():
            if re.search(pattern, text, re.IGNORECASE):
                return event_type
        return None

    def _get_event_emoji(self, event_type: str, text: str) -> str:
        """Get emoji for different event types"""
        emoji_map = {
            'webhook_received': '📨',
            'webhook_success': '✅',
            'webhook_error': '❌',
            'lock_acquired': '🔓',
            'lock_released': '🔒',
            'background_started': '🔄',
            'background_completed': '✅',
            'tender_processed': '📋',
            'notion_created': '📊',
            'gdrive_uploaded': '📁'
        }
        
        # Check for specific keywords for additional context
        if 'health' in text.lower():
            return '💚'
        elif 'error' in text.lower() or '❌' in text:
            return '❌'
        elif 'success' in text.lower() or '✅' in text:
            return '✅'
        elif 'warning' in text.lower():
            return '⚠️'
        elif 'webhook' in text.lower():
            return '🔗'
        
        return emoji_map.get(event_type, '📝')

    def get_recent_logs(self, limit: int = 50):
        """Get recent logs (non-streaming) with safety limits"""
        # Limit the number of logs to prevent excessive data
        safe_limit = min(limit, 100)  # Never more than 100 logs
        
        cmd = [
            'gcloud', 'logs', 'read',
            f'resource.type="cloud_run_revision" AND resource.labels.service_name="{self.service_name}" AND (severity>=WARNING)',
            '--limit', str(safe_limit),
            '--format=json',
            '--project', self.project_id,
            '--freshness=1h'  # Only get logs from last hour
        ]
        
        try:
            result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
            
            if result.returncode == 0 and result.stdout:
                logs = json.loads(result.stdout)
                print(f"📋 Recent {len(logs)} log entries (WARNING/ERROR only):")
                print("="*80)
                
                for log_entry in reversed(logs):  # Show newest first
                    self._display_log_entry(log_entry)
                    
                print("="*80)
                return logs
            else:
                print(f"❌ Failed to get logs: {result.stderr}")
                return []
                
        except Exception as e:
            print(f"❌ Error getting recent logs: {e}")
            return []

def main():
    """Main function"""
    monitor = LiveLogMonitor()
    
    print("🔍 EditalGCP Live Log Monitor")
    print("="*50)
    print("1. Start real-time monitoring")
    print("2. Show recent logs")
    print("0. Exit")
    print("="*50)
    
    while True:
        try:
            choice = input("\nSelect option (1-2, 0 to exit): ").strip()
            
            if choice == "1":
                monitor.start_monitoring()
                break
            elif choice == "2":
                limit = input("Number of recent logs to show (default 50, max 100): ").strip()
                try:
                    limit = int(limit) if limit else 50
                    limit = min(limit, 100)  # Enforce maximum
                except ValueError:
                    limit = 50
                monitor.get_recent_logs(limit)
            elif choice == "0":
                print("👋 Goodbye!")
                break
            else:
                print("Invalid choice. Please try again.")
                
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
            break

if __name__ == "__main__":
    main()