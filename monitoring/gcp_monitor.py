#!/usr/bin/env python3
"""
GCP Cloud Run Container Monitoring Script
Monitors EditalGCP container performance, logs, and webhook activity
"""

import time
import json
import requests
import logging
import threading
from datetime import datetime, timezone
from typing import Dict, List, Optional
import subprocess
import os
import argparse
import sys
from dataclasses import dataclass, asdict
from collections import deque, defaultdict
from logging.handlers import RotatingFileHandler

# Configure logging with rotation to prevent massive files
os.makedirs('monitoring/logs', exist_ok=True)
rotating_handler = RotatingFileHandler(
    'monitoring/logs/monitor.log', 
    maxBytes=10*1024*1024,  # 10MB max file size
    backupCount=3,  # Keep 3 backup files
    encoding='utf-8'
)

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        rotating_handler,
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

@dataclass
class WebhookActivity:
    timestamp: str
    company_id: str
    endpoint: str
    status_code: int
    response_time_ms: float
    success: bool
    message: str

@dataclass
class ContainerMetrics:
    timestamp: str
    cpu_utilization: float
    memory_utilization: float
    request_count: int
    error_count: int
    active_instances: int
    cold_starts: int

class EditalGCPMonitor:
    def __init__(self):
        self.service_url = "https://edital-gcp-yxhwik2rea-uc.a.run.app"
        self.auth_token = "wiftih-Fahcop-qezgo777"
        self.project_id = "editalgcp"
        self.service_name = "edital-gcp"
        self.region = "us-central1"
        
        # Activity tracking with reduced limits to prevent memory issues
        self.webhook_activity: deque = deque(maxlen=50)  # Reduced from 1000
        self.performance_metrics: deque = deque(maxlen=20)  # Reduced from 100
        self.error_log: deque = deque(maxlen=20)  # Reduced from 500
        
        # Statistics
        self.stats = {
            'total_requests': 0,
            'successful_requests': 0,
            'failed_requests': 0,
            'companies_active': set(),
            'avg_response_time': 0.0,
            'last_activity': None
        }
        
        # Company endpoints for testing
        self.test_endpoints = [
            '/webhook/copasa-tubos',
            '/webhook/copasa-medidores',
            '/webhook/copasa-polimeros',
            '/webhook/sanepar-tubos',
            '/webhook/sanepar-medidores',
            '/webhook/sanepar-polimeros',
            '/webhook/saneago-tubos',
            '/webhook/saneago-medidores',
            '/webhook/saneago-polimeros',
            '/webhook/compesa-tubos',
            '/webhook/compesa-medidores',
            '/webhook/compesa-polimeros',
            '/webhook/cagece-tubos',
            '/webhook/cagece-medidores',
            '/webhook/cagece-polimeros',
            '/webhook/cesan-tubos',
            '/webhook/cesan-medidores',
            '/webhook/cesan-polimeros'
        ]
        
        self.monitoring_active = False

    def start_monitoring(self, duration_minutes: Optional[int] = None):
        """Start all monitoring threads with optional duration limit"""
        self.monitoring_active = True
        logger.info("🚀 Starting EditalGCP monitoring...")
        
        # Start monitoring threads
        threads = [
            threading.Thread(target=self._health_check_loop, daemon=True, name="HealthCheck"),
            threading.Thread(target=self._log_monitoring_loop, daemon=True, name="LogMonitor"),
            threading.Thread(target=self._metrics_collection_loop, daemon=True, name="MetricsCollector"),
            threading.Thread(target=self._stats_reporter_loop, daemon=True, name="StatsReporter")
        ]
        
        for thread in threads:
            thread.start()
            logger.info(f"✅ Started {thread.name} thread")
        
        # Keep main thread alive with optional timeout
        start_time = time.time()
        try:
            while self.monitoring_active:
                if duration_minutes and (time.time() - start_time) >= (duration_minutes * 60):
                    logger.info(f"🕐 Monitoring duration limit reached ({duration_minutes} minutes)")
                    break
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("🛑 Monitoring stopped by user")
        finally:
            self.monitoring_active = False

    def _health_check_loop(self):
        """Continuously check health endpoint"""
        while self.monitoring_active:
            try:
                start_time = time.time()
                response = requests.get(f"{self.service_url}/health", timeout=30)
                response_time = (time.time() - start_time) * 1000
                
                activity = WebhookActivity(
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    company_id="HEALTH_CHECK",
                    endpoint="/health",
                    status_code=response.status_code,
                    response_time_ms=response_time,
                    success=response.status_code == 200,
                    message=response.text[:100] if response.text else ""
                )
                
                self.webhook_activity.append(activity)
                self._update_stats(activity)
                
                if response.status_code != 200:
                    logger.error(f"❌ Health check failed: {response.status_code} - {response.text}")
                else:
                    logger.debug(f"✅ Health check OK ({response_time:.1f}ms)")
                    
            except Exception as e:
                logger.error(f"❌ Health check error: {e}")
                error_activity = WebhookActivity(
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    company_id="HEALTH_CHECK",
                    endpoint="/health",
                    status_code=0,
                    response_time_ms=0,
                    success=False,
                    message=str(e)
                )
                self.webhook_activity.append(error_activity)
                self._update_stats(error_activity)
            
            time.sleep(120)  # Check every 2 minutes (reduced frequency)

    def _log_monitoring_loop(self):
        """Monitor Cloud Run logs"""
        while self.monitoring_active:
            try:
                # Get recent logs from Cloud Run
                # Only fetch ERROR and WARNING logs to reduce data volume
                cmd = [
                    'gcloud', 'logs', 'read',
                    f'resource.type="cloud_run_revision" AND resource.labels.service_name="{self.service_name}" AND (severity=ERROR OR severity=WARNING OR severity=CRITICAL)',
                    '--limit=10',  # Reduced from 50
                    '--format=json',
                    '--project', self.project_id,
                    '--freshness=5m'  # Only get logs from last 5 minutes
                ]
                
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=60)
                
                if result.returncode == 0 and result.stdout:
                    logs = json.loads(result.stdout)
                    self._process_logs(logs)
                else:
                    logger.debug(f"No new logs or gcloud error: {result.stderr}")
                    
            except Exception as e:
                logger.error(f"❌ Log monitoring error: {e}")
            
            time.sleep(300)  # Check logs every 5 minutes (reduced frequency)

    def _process_logs(self, logs: List[Dict]):
        """Process and analyze logs"""
        webhook_logs = []
        error_logs = []
        
        for log_entry in logs:
            try:
                log_text = log_entry.get('textPayload', '')
                severity = log_entry.get('severity', 'INFO')
                timestamp = log_entry.get('timestamp', '')
                
                # Look for webhook activity
                if 'webhook' in log_text.lower() and 'received request' in log_text.lower():
                    webhook_logs.append({
                        'timestamp': timestamp,
                        'message': log_text,
                        'severity': severity
                    })
                
                # Look for errors
                if severity in ['ERROR', 'CRITICAL', 'WARNING']:
                    error_logs.append({
                        'timestamp': timestamp,
                        'message': log_text,
                        'severity': severity
                    })
                    self.error_log.append(f"[{timestamp}] {severity}: {log_text}")
                    
            except Exception as e:
                logger.debug(f"Error processing log entry: {e}")
        
        if webhook_logs:
            logger.info(f"📊 Found {len(webhook_logs)} webhook activities in logs")
        
        if error_logs:
            logger.warning(f"⚠️ Found {len(error_logs)} error/warning logs")

    def _metrics_collection_loop(self):
        """Collect performance metrics from Cloud Monitoring"""
        while self.monitoring_active:
            try:
                # This would require Cloud Monitoring API setup
                # For now, we'll simulate metrics collection
                metrics = ContainerMetrics(
                    timestamp=datetime.now(timezone.utc).isoformat(),
                    cpu_utilization=0.0,  # Would get from monitoring API
                    memory_utilization=0.0,  # Would get from monitoring API
                    request_count=len(self.webhook_activity),
                    error_count=len(self.error_log),
                    active_instances=1,  # Would get from Cloud Run API
                    cold_starts=0  # Would get from monitoring API
                )
                
                self.performance_metrics.append(metrics)
                logger.debug(f"📈 Collected metrics: {metrics.request_count} requests, {metrics.error_count} errors")
                
            except Exception as e:
                logger.error(f"❌ Metrics collection error: {e}")
            
            time.sleep(600)  # Collect metrics every 10 minutes (reduced frequency)

    def _stats_reporter_loop(self):
        """Report statistics periodically"""
        while self.monitoring_active:
            try:
                self._print_stats_summary()
            except Exception as e:
                logger.error(f"❌ Stats reporting error: {e}")
            
            time.sleep(900)  # Report every 15 minutes (reduced frequency)

    def _update_stats(self, activity: WebhookActivity):
        """Update running statistics"""
        self.stats['total_requests'] += 1
        
        if activity.success:
            self.stats['successful_requests'] += 1
        else:
            self.stats['failed_requests'] += 1
        
        if activity.company_id != "HEALTH_CHECK":
            company = activity.company_id.split('-')[0] if '-' in activity.company_id else activity.company_id
            self.stats['companies_active'].add(company)
        
        # Update average response time
        total_response_time = sum(a.response_time_ms for a in list(self.webhook_activity)[-100:])
        self.stats['avg_response_time'] = total_response_time / min(len(self.webhook_activity), 100)
        
        self.stats['last_activity'] = activity.timestamp

    def _print_stats_summary(self):
        """Print comprehensive stats summary"""
        print("\n" + "="*80)
        print(f"📊 EDITAL GCP MONITORING DASHBOARD - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
        print("="*80)
        
        # Service status
        recent_activities = list(self.webhook_activity)[-10:]
        recent_health = [a for a in recent_activities if a.company_id == "HEALTH_CHECK"]
        service_status = "🟢 HEALTHY" if recent_health and recent_health[-1].success else "🔴 UNHEALTHY"
        
        print(f"🎯 Service URL: {self.service_url}")
        print(f"📍 Status: {service_status}")
        print(f"⏰ Last Activity: {self.stats['last_activity'] or 'None'}")
        print()
        
        # Request statistics
        print("📈 REQUEST STATISTICS:")
        print(f"   Total Requests: {self.stats['total_requests']}")
        print(f"   Successful: {self.stats['successful_requests']} ({self.stats['successful_requests']/max(1,self.stats['total_requests'])*100:.1f}%)")
        print(f"   Failed: {self.stats['failed_requests']} ({self.stats['failed_requests']/max(1,self.stats['total_requests'])*100:.1f}%)")
        print(f"   Avg Response Time: {self.stats['avg_response_time']:.1f}ms")
        print()
        
        # Company activity
        print("🏢 COMPANY ACTIVITY:")
        if self.stats['companies_active']:
            for company in sorted(self.stats['companies_active']):
                company_activities = [a for a in recent_activities if a.company_id.startswith(company)]
                if company_activities:
                    latest = company_activities[-1]
                    status = "✅" if latest.success else "❌"
                    print(f"   {company}: {status} ({len(company_activities)} recent)")
        else:
            print("   No company webhook activity detected")
        print()
        
        # Recent webhook activity
        print("🔄 RECENT WEBHOOK ACTIVITY:")
        for activity in list(self.webhook_activity)[-5:]:
            status_emoji = "✅" if activity.success else "❌"
            print(f"   {status_emoji} {activity.timestamp[:19]} | {activity.company_id} | {activity.endpoint} | {activity.response_time_ms:.1f}ms")
        print()
        
        # Recent errors
        if self.error_log:
            print("⚠️ RECENT ERRORS:")
            for error in list(self.error_log)[-3:]:
                print(f"   {error}")
            print()
        
        print("="*80)

    def test_webhook(self, endpoint: str, company_data: Dict = None):
        """Test a specific webhook endpoint"""
        url = f"{self.service_url}{endpoint}"
        headers = {'X-Auth-Token': self.auth_token, 'Content-Type': 'application/json'}
        
        test_data = company_data or {
            "test": True,
            "timestamp": datetime.now(timezone.utc).isoformat(),
            "source": "monitoring_script"
        }
        
        try:
            logger.info(f"🧪 Testing webhook: {endpoint}")
            start_time = time.time()
            response = requests.post(url, json=test_data, headers=headers, timeout=60)
            response_time = (time.time() - start_time) * 1000
            
            activity = WebhookActivity(
                timestamp=datetime.now(timezone.utc).isoformat(),
                company_id=endpoint.split('/')[-1].upper(),
                endpoint=endpoint,
                status_code=response.status_code,
                response_time_ms=response_time,
                success=response.status_code in [200, 202],
                message=response.text[:200] if response.text else ""
            )
            
            self.webhook_activity.append(activity)
            self._update_stats(activity)
            
            if activity.success:
                logger.info(f"✅ Webhook test successful: {endpoint} ({response_time:.1f}ms)")
            else:
                logger.error(f"❌ Webhook test failed: {endpoint} - {response.status_code}: {response.text}")
            
            return activity
            
        except Exception as e:
            logger.error(f"❌ Webhook test error for {endpoint}: {e}")
            error_activity = WebhookActivity(
                timestamp=datetime.now(timezone.utc).isoformat(),
                company_id=endpoint.split('/')[-1].upper(),
                endpoint=endpoint,
                status_code=0,
                response_time_ms=0,
                success=False,
                message=str(e)
            )
            self.webhook_activity.append(error_activity)
            self._update_stats(error_activity)
            return error_activity

    def test_all_webhooks(self):
        """Test all webhook endpoints"""
        logger.info("🧪 Testing all webhook endpoints...")
        results = []
        
        for endpoint in self.test_endpoints:
            result = self.test_webhook(endpoint)
            results.append(result)
            time.sleep(2)  # Small delay between tests
        
        successful = sum(1 for r in results if r.success)
        logger.info(f"🎯 Webhook testing complete: {successful}/{len(results)} successful")
        
        return results

    def export_data(self, filename: str = None):
        """Export monitoring data to JSON with size limits"""
        if not filename:
            filename = f"monitoring/exports/edital_gcp_monitoring_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        # Clean up old export files to prevent disk space issues
        export_dir = os.path.dirname(filename)
        os.makedirs(export_dir, exist_ok=True)
        self._cleanup_old_exports(export_dir)
        
        # Only export recent data to keep file size manageable
        data = {
            'export_timestamp': datetime.now(timezone.utc).isoformat(),
            'service_url': self.service_url,
            'statistics': {
                **self.stats,
                'companies_active': list(self.stats['companies_active'])
            },
            'webhook_activity': [asdict(a) for a in list(self.webhook_activity)[-20:]],  # Only last 20
            'performance_metrics': [asdict(m) for m in list(self.performance_metrics)[-10:]],  # Only last 10
            'recent_errors': list(self.error_log)[-10:]  # Only last 10
        }
        
        with open(filename, 'w') as f:
            json.dump(data, f, indent=2)
        
        # Check file size and warn if too large
        file_size = os.path.getsize(filename) / (1024 * 1024)  # Size in MB
        if file_size > 5:  # Warn if larger than 5MB
            logger.warning(f"⚠️ Export file is large: {file_size:.1f}MB")
        
        logger.info(f"📁 Monitoring data exported to: {filename} ({file_size:.2f}MB)")
        return filename
    
    def _cleanup_old_exports(self, export_dir: str):
        """Remove old export files to prevent disk space issues"""
        try:
            files = [f for f in os.listdir(export_dir) if f.startswith('edital_gcp_monitoring_') and f.endswith('.json')]
            files.sort(key=lambda x: os.path.getctime(os.path.join(export_dir, x)), reverse=True)
            
            # Keep only the 5 most recent files
            for old_file in files[5:]:
                old_path = os.path.join(export_dir, old_file)
                os.remove(old_path)
                logger.info(f"🗑️ Removed old export: {old_file}")
        except Exception as e:
            logger.debug(f"Error cleaning up exports: {e}")

def parse_arguments():
    """Parse command line arguments"""
    parser = argparse.ArgumentParser(description='EditalGCP Container Monitor')
    parser.add_argument('--action', choices=['monitor', 'test-all', 'test-webhook', 'export', 'stats'], 
                       default='stats', help='Action to perform')
    parser.add_argument('--duration', type=int, help='Monitoring duration in minutes (for monitor action)')
    parser.add_argument('--webhook', type=str, help='Specific webhook endpoint to test')
    parser.add_argument('--output', type=str, help='Output file for export')
    parser.add_argument('--interactive', action='store_true', help='Run in interactive mode')
    return parser.parse_args()

def main():
    """Main monitoring function with non-interactive support"""
    # Create monitoring directory
    os.makedirs('monitoring', exist_ok=True)
    
    args = parse_arguments()
    monitor = EditalGCPMonitor()
    
    # Non-interactive mode based on arguments
    if not args.interactive:
        try:
            if args.action == 'monitor':
                logger.info(f"Starting monitoring for {args.duration or 'unlimited'} minutes")
                monitor.start_monitoring(args.duration)
                
            elif args.action == 'test-all':
                logger.info("Testing all webhook endpoints")
                results = monitor.test_all_webhooks()
                successful = sum(1 for r in results if r.success)
                print(f"✅ Webhook testing complete: {successful}/{len(results)} successful")
                
            elif args.action == 'test-webhook':
                if args.webhook:
                    logger.info(f"Testing webhook: {args.webhook}")
                    result = monitor.test_webhook(args.webhook)
                    status = "✅ SUCCESS" if result.success else "❌ FAILED"
                    print(f"{status}: {args.webhook} ({result.response_time_ms:.1f}ms)")
                else:
                    print("Error: --webhook parameter required for test-webhook action")
                    sys.exit(1)
                    
            elif args.action == 'export':
                logger.info("Exporting monitoring data")
                filename = monitor.export_data(args.output)
                print(f"📁 Data exported to: {filename}")
                
            elif args.action == 'stats':
                logger.info("Showing current statistics")
                monitor._print_stats_summary()
                
        except Exception as e:
            logger.error(f"Error executing action '{args.action}': {e}")
            sys.exit(1)
        return
    
    # Interactive mode (original functionality)
    print("🚀 EditalGCP Container Monitor - Interactive Mode")
    print("="*50)
    print("Commands:")
    print("  1. Start continuous monitoring")
    print("  2. Test all webhooks")
    print("  3. Test specific webhook")
    print("  4. Export monitoring data")
    print("  5. Show current stats")
    print("  0. Exit")
    print("="*50)
    
    while True:
        try:
            choice = input("\nEnter command (1-5, 0 to exit): ").strip()
            
            if choice == "1":
                duration_input = input("Enter monitoring duration in minutes (or press Enter for unlimited): ").strip()
                duration = int(duration_input) if duration_input.isdigit() else None
                monitor.start_monitoring(duration)
                break
            elif choice == "2":
                monitor.test_all_webhooks()
            elif choice == "3":
                print("\nAvailable endpoints:")
                for i, endpoint in enumerate(monitor.test_endpoints, 1):
                    print(f"  {i}. {endpoint}")
                try:
                    idx = int(input("Select endpoint number: ")) - 1
                    if 0 <= idx < len(monitor.test_endpoints):
                        monitor.test_webhook(monitor.test_endpoints[idx])
                    else:
                        print("Invalid selection")
                except ValueError:
                    print("Invalid input")
            elif choice == "4":
                filename = monitor.export_data()
                print(f"Data exported to: {filename}")
            elif choice == "5":
                monitor._print_stats_summary()
            elif choice == "0":
                print("👋 Goodbye!")
                break
            else:
                print("Invalid choice. Please try again.")
                
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
            break
        except Exception as e:
            logger.error(f"Error in main loop: {e}")
            # Prevent infinite loops in case of persistent errors
            time.sleep(5)

if __name__ == "__main__":
    main()