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
from dataclasses import dataclass, asdict
from collections import deque, defaultdict

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.FileHandler('monitoring/monitor.log'),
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
        
        # Activity tracking
        self.webhook_activity: deque = deque(maxlen=1000)
        self.performance_metrics: deque = deque(maxlen=100)
        self.error_log: deque = deque(maxlen=500)
        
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

    def start_monitoring(self):
        """Start all monitoring threads"""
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
        
        # Keep main thread alive
        try:
            while self.monitoring_active:
                time.sleep(1)
        except KeyboardInterrupt:
            logger.info("🛑 Monitoring stopped by user")
            self.monitoring_active = False

    def _health_check_loop(self):
        """Continuously check health endpoint"""
        while self.monitoring_active:
            try:
                start_time = time.time()
                response = requests.get(f"{self.service_url}/health", timeout=10)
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
            
            time.sleep(30)  # Check every 30 seconds

    def _log_monitoring_loop(self):
        """Monitor Cloud Run logs"""
        while self.monitoring_active:
            try:
                # Get recent logs from Cloud Run
                cmd = [
                    'gcloud', 'logs', 'read',
                    f'resource.type="cloud_run_revision" AND resource.labels.service_name="{self.service_name}"',
                    '--limit=50',
                    '--format=json',
                    '--project', self.project_id
                ]
                
                result = subprocess.run(cmd, capture_output=True, text=True, timeout=30)
                
                if result.returncode == 0 and result.stdout:
                    logs = json.loads(result.stdout)
                    self._process_logs(logs)
                else:
                    logger.debug(f"No new logs or gcloud error: {result.stderr}")
                    
            except Exception as e:
                logger.error(f"❌ Log monitoring error: {e}")
            
            time.sleep(60)  # Check logs every minute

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
            
            time.sleep(120)  # Collect metrics every 2 minutes

    def _stats_reporter_loop(self):
        """Report statistics periodically"""
        while self.monitoring_active:
            try:
                self._print_stats_summary()
            except Exception as e:
                logger.error(f"❌ Stats reporting error: {e}")
            
            time.sleep(300)  # Report every 5 minutes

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
            response = requests.post(url, json=test_data, headers=headers, timeout=30)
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
        """Export monitoring data to JSON"""
        if not filename:
            filename = f"monitoring/edital_gcp_monitoring_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        data = {
            'export_timestamp': datetime.now(timezone.utc).isoformat(),
            'service_url': self.service_url,
            'statistics': {
                **self.stats,
                'companies_active': list(self.stats['companies_active'])
            },
            'webhook_activity': [asdict(a) for a in self.webhook_activity],
            'performance_metrics': [asdict(m) for m in self.performance_metrics],
            'recent_errors': list(self.error_log)
        }
        
        os.makedirs(os.path.dirname(filename), exist_ok=True)
        with open(filename, 'w') as f:
            json.dump(data, f, indent=2)
        
        logger.info(f"📁 Monitoring data exported to: {filename}")
        return filename

def main():
    """Main monitoring function"""
    # Create monitoring directory
    os.makedirs('monitoring', exist_ok=True)
    
    monitor = EditalGCPMonitor()
    
    print("🚀 EditalGCP Container Monitor")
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
                monitor.start_monitoring()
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

if __name__ == "__main__":
    main()