#!/usr/bin/env python3
"""
Minimal CAGECE Handler Test - Isolates the exact failure point
"""

import sys
import os
import logging
import json
from pathlib import Path

# Configure immediate logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

def test_basic_environment():
    """Test basic Python environment"""
    try:
        logger.info("🔧 TEST 1: Basic environment")
        logger.info(f"   Python version: {sys.version}")
        logger.info(f"   Platform: {sys.platform}")
        logger.info(f"   Working directory: {os.getcwd()}")
        logger.info(f"   Script location: {__file__}")
        logger.info("✅ TEST 1: Basic environment - PASSED")
        return True
    except Exception as e:
        logger.error(f"❌ TEST 1: Basic environment - FAILED: {e}")
        return False

def test_imports():
    """Test critical imports"""
    try:
        logger.info("🔧 TEST 2: Critical imports")
        
        # Test basic imports
        import json
        import os
        import sys
        logger.info("   ✓ Basic imports")
        
        # Test pathlib
        from pathlib import Path
        logger.info("   ✓ pathlib")
        
        # Test datetime
        from datetime import datetime
        logger.info("   ✓ datetime")
        
        # Test typing
        from typing import Dict, List, Optional
        logger.info("   ✓ typing")
        
        logger.info("✅ TEST 2: Critical imports - PASSED")
        return True
    except Exception as e:
        logger.error(f"❌ TEST 2: Critical imports - FAILED: {e}")
        return False

def test_playwright_import():
    """Test Playwright import specifically"""
    try:
        logger.info("🔧 TEST 3: Playwright import")
        from playwright.sync_api import sync_playwright, expect, TimeoutError as PlaywrightTimeoutError
        logger.info("   ✓ Playwright imported successfully")
        logger.info("✅ TEST 3: Playwright import - PASSED")
        return True
    except ImportError as e:
        logger.error(f"❌ TEST 3: Playwright import - FAILED: {e}")
        return False
    except Exception as e:
        logger.error(f"❌ TEST 3: Playwright import - UNEXPECTED ERROR: {e}")
        return False

def test_playwright_browser():
    """Test Playwright browser launch"""
    try:
        logger.info("🔧 TEST 4: Playwright browser launch")
        from playwright.sync_api import sync_playwright
        
        with sync_playwright() as p:
            logger.info("   ✓ Playwright context created")
            
            browser = p.chromium.launch(
                headless=True,
                args=[
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-extensions',
                    '--disable-gpu'
                ]
            )
            logger.info("   ✓ Browser launched successfully")
            
            context = browser.new_context()
            logger.info("   ✓ Browser context created")
            
            page = context.new_page()
            logger.info("   ✓ Page created")
            
            browser.close()
            logger.info("   ✓ Browser closed")
            
        logger.info("✅ TEST 4: Playwright browser launch - PASSED")
        return True
    except Exception as e:
        logger.error(f"❌ TEST 4: Playwright browser launch - FAILED: {e}")
        import traceback
        logger.error(f"   Full traceback: {traceback.format_exc()}")
        return False

def test_utils_imports():
    """Test local utils imports"""
    try:
        logger.info("🔧 TEST 5: Local utils imports")
        
        # Test state utils
        from utils.state_utils import StateManager
        logger.info("   ✓ StateManager imported")
        
        logger.info("✅ TEST 5: Local utils imports - PASSED")
        return True
    except Exception as e:
        logger.error(f"❌ TEST 5: Local utils imports - FAILED: {e}")
        import traceback
        logger.error(f"   Full traceback: {traceback.format_exc()}")
        return False

def run_all_tests():
    """Run all tests and report results"""
    logger.info("🚀 Starting CAGECE Handler Minimal Test Suite")
    
    tests = [
        ("Basic Environment", test_basic_environment),
        ("Critical Imports", test_imports),
        ("Playwright Import", test_playwright_import),
        ("Playwright Browser", test_playwright_browser),
        ("Utils Imports", test_utils_imports)
    ]
    
    results = {}
    for test_name, test_func in tests:
        logger.info(f"\n" + "="*50)
        logger.info(f"Running: {test_name}")
        logger.info("="*50)
        
        results[test_name] = test_func()
        
        if not results[test_name]:
            logger.error(f"🛑 STOPPING - {test_name} failed")
            break
    
    # Report final results
    logger.info("\n" + "="*50)
    logger.info("📊 FINAL TEST RESULTS")
    logger.info("="*50)
    
    for test_name, passed in results.items():
        status = "✅ PASSED" if passed else "❌ FAILED"
        logger.info(f"{test_name}: {status}")
    
    all_passed = all(results.values())
    final_status = "✅ ALL TESTS PASSED" if all_passed else "❌ SOME TESTS FAILED"
    logger.info(f"\nOverall: {final_status}")
    
    return results

def run_handler(company_id: str, output_dir: str, keywords: list, notion_database_id: str = None, headless_mode: bool = None):
    """
    Handler interface for testing - matches the expected signature
    """
    logger.info(f"🔧 TEST HANDLER CALLED:")
    logger.info(f"   Company ID: {company_id}")
    logger.info(f"   Output Dir: {output_dir}")
    logger.info(f"   Keywords: {keywords}")
    logger.info(f"   Notion DB ID: {notion_database_id}")
    logger.info(f"   Headless Mode: {headless_mode}")
    
    # Run all our tests
    results = run_all_tests()
    
    # Return handler result format
    return {
        "success": all(results.values()),
        "company_id": company_id,
        "new_tenders_processed": [],
        "error_message": None if all(results.values()) else "Some tests failed - check logs"
    }

if __name__ == "__main__":
    results = run_all_tests()
    
    # Exit with error code if any test failed
    if not all(results.values()):
        sys.exit(1)