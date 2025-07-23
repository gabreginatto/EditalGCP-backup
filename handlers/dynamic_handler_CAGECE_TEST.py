#!/usr/bin/env python3
"""
Test version of CAGECE handler - just tests browser launch
"""
import sys
import json
import logging
import tempfile
from pathlib import Path
from typing import Dict, Any, List

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[logging.StreamHandler(sys.stdout)]
)
logger = logging.getLogger(__name__)

def run_handler(company_id: str, output_dir: str, keywords: List[str], notion_database_id: str = None) -> Dict[str, Any]:
    """
    Test handler that only tests browser launch and basic navigation
    """
    logger.info("🚀 Starting CAGECE TEST handler...")
    logger.info(f"Company ID: {company_id}")
    logger.info(f"Output dir: {output_dir}")
    logger.info(f"Keywords: {keywords}")
    
    result = {
        "success": False,
        "company_id": company_id,
        "new_tenders_processed": [],
        "error_message": None
    }
    
    try:
        # Test Playwright import
        from playwright.sync_api import sync_playwright
        logger.info("✅ Playwright import successful")
        
        # Test browser launch
        with sync_playwright() as p:
            logger.info("🔄 Launching browser...")
            browser = p.chromium.launch(
                headless=True,
                args=[
                    '--no-sandbox',
                    '--disable-setuid-sandbox',
                    '--disable-dev-shm-usage',
                    '--disable-extensions',
                    '--disable-gpu',
                    '--disable-background-timer-throttling',
                    '--disable-backgrounding-occluded-windows',
                    '--disable-renderer-backgrounding'
                ]
            )
            logger.info("✅ Browser launched successfully")
            
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
                viewport={'width': 1920, 'height': 1080},
                ignore_https_errors=True,
                accept_downloads=True
            )
            logger.info("✅ Browser context created")
            
            page = context.new_page()
            logger.info("✅ Page created")
            
            # Test navigation to CAGECE portal
            logger.info("🔄 Navigating to CAGECE portal...")
            page.goto("https://s2gpr.sefaz.ce.gov.br/licita-web/paginas/licita/PublicacaoList.seam", timeout=30000)
            logger.info("✅ Navigation successful")
            
            # Get page title
            title = page.title()
            logger.info(f"✅ Page title: {title}")
            
            # Check if main form exists
            try:
                main_form = page.locator("#formularioDeCrud")
                if main_form.count() > 0:
                    logger.info("✅ Main form found")
                else:
                    logger.warning("⚠️ Main form not found")
            except Exception as e:
                logger.warning(f"⚠️ Error checking main form: {e}")
            
            browser.close()
            logger.info("✅ Browser closed successfully")
            
        # Success
        result["success"] = True
        result["error_message"] = None
        logger.info("🎉 CAGECE TEST handler completed successfully!")
        
    except Exception as e:
        logger.error(f"❌ CAGECE TEST handler failed: {e}")
        result["success"] = False
        result["error_message"] = str(e)
    
    return result

if __name__ == "__main__":
    # CLI interface for testing
    import argparse
    
    parser = argparse.ArgumentParser(description="CAGECE Test Handler")
    parser.add_argument("--company-id", default="CAGECE-TUBOS", help="Company ID")
    parser.add_argument("--output-dir", default="./test_output", help="Output directory")
    parser.add_argument("--keywords", nargs="*", default=["test"], help="Keywords")
    parser.add_argument("--notion-db-id", help="Notion database ID")
    
    args = parser.parse_args()
    
    result = run_handler(
        company_id=args.company_id,
        output_dir=args.output_dir,
        keywords=args.keywords,
        notion_database_id=args.notion_db_id
    )
    
    print(json.dumps(result, indent=2))
    sys.exit(0 if result["success"] else 1)