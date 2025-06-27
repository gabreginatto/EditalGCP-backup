#!/usr/bin/env python3
"""
Quick EditalGCP Health & Webhook Test
Fast testing script for immediate feedback
"""

import requests
import time
import json
from datetime import datetime

class QuickTester:
    def __init__(self):
        self.service_url = "https://edital-gcp-yxhwik2rea-uc.a.run.app"
        self.auth_token = "wiftih-Fahcop-qezgo777"
    
    def test_health(self):
        """Quick health check"""
        print("🔍 Testing health endpoint...")
        try:
            start_time = time.time()
            response = requests.get(f"{self.service_url}/health", timeout=10)
            response_time = (time.time() - start_time) * 1000
            
            if response.status_code == 200:
                print(f"✅ Health check passed ({response_time:.1f}ms)")
                print(f"   Response: {response.json()}")
                return True
            else:
                print(f"❌ Health check failed: {response.status_code}")
                print(f"   Response: {response.text}")
                return False
        except Exception as e:
            print(f"❌ Health check error: {e}")
            return False
    
    def test_webhook(self, endpoint="/webhook/copasa-tubos"):
        """Test a specific webhook"""
        print(f"🧪 Testing webhook: {endpoint}")
        
        url = f"{self.service_url}{endpoint}"
        headers = {
            'X-Auth-Token': self.auth_token,
            'Content-Type': 'application/json'
        }
        
        test_data = {
            "test": True,
            "timestamp": datetime.now().isoformat(),
            "source": "quick_test_script"
        }
        
        try:
            start_time = time.time()
            response = requests.post(url, json=test_data, headers=headers, timeout=30)
            response_time = (time.time() - start_time) * 1000
            
            print(f"   Status: {response.status_code}")
            print(f"   Response time: {response_time:.1f}ms")
            
            if response.status_code in [200, 202]:
                print("✅ Webhook test successful")
                try:
                    response_json = response.json()
                    print(f"   Message: {response_json.get('message', 'No message')}")
                except:
                    print(f"   Response: {response.text}")
                return True
            else:
                print("❌ Webhook test failed")
                print(f"   Response: {response.text}")
                return False
                
        except Exception as e:
            print(f"❌ Webhook test error: {e}")
            return False
    
    def run_quick_test(self):
        """Run complete quick test"""
        print("🚀 EditalGCP Quick Test")
        print("="*50)
        
        # Test health
        health_ok = self.test_health()
        print()
        
        # Test a webhook
        webhook_ok = self.test_webhook()
        print()
        
        # Summary
        print("📊 SUMMARY:")
        print(f"   Health: {'✅ OK' if health_ok else '❌ FAILED'}")
        print(f"   Webhook: {'✅ OK' if webhook_ok else '❌ FAILED'}")
        
        if health_ok and webhook_ok:
            print("\n🎉 All tests passed! Container is working properly.")
        else:
            print("\n⚠️ Some tests failed. Check the logs for details.")
        
        return health_ok and webhook_ok

def main():
    tester = QuickTester()
    
    print("⚡ EditalGCP Quick Tester")
    print("="*30)
    print("1. Run quick test (health + webhook)")
    print("2. Test health only")
    print("3. Test specific webhook")
    print("0. Exit")
    print("="*30)
    
    while True:
        try:
            choice = input("\nSelect option: ").strip()
            
            if choice == "1":
                tester.run_quick_test()
            elif choice == "2":
                tester.test_health()
            elif choice == "3":
                endpoint = input("Enter webhook endpoint (e.g., /webhook/copasa-tubos): ").strip()
                if endpoint:
                    tester.test_webhook(endpoint)
                else:
                    print("Invalid endpoint")
            elif choice == "0":
                print("👋 Goodbye!")
                break
            else:
                print("Invalid choice.")
                
        except KeyboardInterrupt:
            print("\n👋 Goodbye!")
            break

if __name__ == "__main__":
    main()