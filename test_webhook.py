#!/usr/bin/env python3
"""
Test script for the SANEPAR webhook workflow
"""
import os
import sys
import json
import requests
import time
from dotenv import load_dotenv

# Load environment variables
load_dotenv()

def test_saneago_webhook():
    """Test the complete SANEAGO webhook workflow"""
    
    # Configuration
    BASE_URL = "http://localhost:8080"
    WEBHOOK_URL = f"{BASE_URL}/webhook/trigger-handler"
    AUTH_TOKEN = os.getenv("FLASK_APP_SECURITY_TOKEN")
    
    if not AUTH_TOKEN:
        print("❌ FLASK_APP_SECURITY_TOKEN not found in environment")
        return False
    
    # Test payload for SANEAGO with reagentes keyword
    payload = {
        "company_id": "SANEAGO",
        "keywords": ["reagentes"]
    }
    
    headers = {
        "Content-Type": "application/json",
        "X-Auth-Token": AUTH_TOKEN
    }
    
    print("🚀 Testing SANEAGO webhook workflow with enhanced processo fallback...")
    print(f"📡 URL: {WEBHOOK_URL}")
    print(f"🔑 Auth Token: {AUTH_TOKEN}")
    print(f"📋 Payload: {json.dumps(payload, indent=2)}")
    
    try:
        # Make the webhook request
        print("\n⏳ Sending webhook request...")
        response = requests.post(WEBHOOK_URL, json=payload, headers=headers, timeout=600)
        
        print(f"📊 Response Status: {response.status_code}")
        print(f"📝 Response Headers: {dict(response.headers)}")
        
        if response.status_code == 200:
            result = response.json()
            print("✅ Webhook request successful!")
            print(f"📋 Response: {json.dumps(result, indent=2)}")
            
            # Check if tenders were processed
            processed_tenders = result.get("processed_tenders", [])
            if processed_tenders:
                print(f"\n🎉 Successfully processed {len(processed_tenders)} tenders:")
                for tender in processed_tenders:
                    print(f"  - Tender ID: {tender.get('tender_id')}")
                    print(f"    Notion Page: {tender.get('notion_page_url')}")
                    print(f"    ZIP Link: {tender.get('zip_link')}")
                    print(f"    Markdown Link: {tender.get('markdown_link')}")
            else:
                print("⚠️ No tenders were processed")
                
            return True
        else:
            print(f"❌ Webhook request failed with status {response.status_code}")
            print(f"📝 Response: {response.text}")
            return False
            
    except requests.exceptions.ConnectionError:
        print("❌ Connection error: Is the Flask app running on port 8080?")
        return False
    except requests.exceptions.Timeout:
        print("❌ Request timeout: Webhook processing took too long")
        return False
    except Exception as e:
        print(f"❌ Unexpected error: {e}")
        return False

if __name__ == "__main__":
    success = test_saneago_webhook()
    sys.exit(0 if success else 1)