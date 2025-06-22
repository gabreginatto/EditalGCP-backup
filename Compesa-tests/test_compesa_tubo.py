#!/usr/bin/env python3
"""
Test for COMPESA orchestrator using 'tubo' keyword
This test verifies the complete pipeline for COMPESA tender processing
"""

import os
import json
import logging
import tempfile
import shutil
from datetime import datetime
from typing import Dict, List, Any

# Import the handler
from handlers.dynamic_handler_COMPESA import run_handler

# Configure logging
log_format = '%(asctime)s - %(name)s - %(levelname)s - %(message)s'
logging.basicConfig(
    level=logging.INFO,
    format=log_format,
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler(f'test_compesa_tubo_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log')
    ]
)
logger = logging.getLogger(__name__)


def test_compesa_tubo_keyword():
    """Test COMPESA handler with 'tubo' keyword"""
    logger.info("=" * 80)
    logger.info("Starting COMPESA test with keyword 'tubo'")
    logger.info("=" * 80)
    
    # Create temporary output directory
    output_dir = tempfile.mkdtemp(prefix="test_compesa_tubo_")
    logger.info(f"Created temporary output directory: {output_dir}")
    
    try:
        # Test parameters
        company_id = "COMPESA"
        keywords = ["tubo"]
        notion_database_id = None  # Not needed for basic test
        
        logger.info(f"Test parameters:")
        logger.info(f"  Company ID: {company_id}")
        logger.info(f"  Keywords: {keywords}")
        logger.info(f"  Output directory: {output_dir}")
        
        # Run the handler
        logger.info("Calling run_handler...")
        result = run_handler(
            company_id=company_id,
            output_dir=output_dir,
            keywords=keywords,
            notion_database_id=notion_database_id
        )
        
        # Extract tender list from orchestrator result
        if isinstance(result, dict) and 'new_tenders_processed' in result:
            # COMPESA orchestrator returns a dict with combined results
            tenders = result['new_tenders_processed']
            logger.info(f"Handler completed. Found {len(tenders)} tenders")
            logger.info(f"Success: {result.get('success', False)}")
            
            # Log sub-handler results
            if 'sub_handler_results' in result:
                logger.info("\nSub-handler results:")
                for handler_name, sub_result in result['sub_handler_results'].items():
                    logger.info(f"  {handler_name}:")
                    logger.info(f"    Success: {sub_result.get('success', False)}")
                    logger.info(f"    Tenders processed: {sub_result.get('tenders_processed', 0)}")
                    if sub_result.get('error'):
                        logger.info(f"    Error: {sub_result['error']}")
        else:
            # Fallback for regular handlers that return a list
            tenders = result
            logger.info(f"Handler completed. Found {len(tenders)} tenders")
        
        if tenders:
            logger.info("\nTender Results:")
            for i, tender in enumerate(tenders, 1):
                logger.info(f"\n--- Tender {i} ---")
                # Handle both dict and string formats
                if isinstance(tender, dict):
                    logger.info(f"  ID: {tender.get('tender_id', 'N/A')}")
                    logger.info(f"  Title: {tender.get('title', 'N/A')}")
                    logger.info(f"  URL: {tender.get('source_url', 'N/A')}")
                    logger.info(f"  ZIP Path: {tender.get('downloaded_zip_path', 'N/A')}")
                    
                    # Check if ZIP file exists
                    zip_path = tender.get('downloaded_zip_path')
                    if zip_path and os.path.exists(zip_path):
                        zip_size = os.path.getsize(zip_path)
                        logger.info(f"  ZIP file size: {zip_size:,} bytes")
                    else:
                        logger.warning(f"  ZIP file not found at: {zip_path}")
                else:
                    # If tender is a string (tender_id), log it
                    logger.info(f"  Tender ID: {tender}")
        else:
            logger.warning("No tenders found with keyword 'tubo'")
        
        # Check created directories
        logger.info("\nCreated directories:")
        for root, dirs, files in os.walk(output_dir):
            level = root.replace(output_dir, '').count(os.sep)
            indent = ' ' * 2 * level
            logger.info(f"{indent}{os.path.basename(root)}/")
            subindent = ' ' * 2 * (level + 1)
            for file in files[:5]:  # Show first 5 files only
                logger.info(f"{subindent}{file}")
            if len(files) > 5:
                logger.info(f"{subindent}... and {len(files) - 5} more files")
        
        # Save results summary
        summary_path = os.path.join(output_dir, "test_summary.json")
        summary = {
            "test_date": datetime.now().isoformat(),
            "company_id": company_id,
            "keywords": keywords,
            "total_tenders_found": len(tenders),
            "tenders": tenders
        }
        
        with open(summary_path, 'w', encoding='utf-8') as f:
            json.dump(summary, f, indent=2, ensure_ascii=False)
        logger.info(f"\nTest summary saved to: {summary_path}")
        
        logger.info("\n" + "=" * 80)
        logger.info("TEST COMPLETED SUCCESSFULLY")
        logger.info("=" * 80)
        
        return tenders
        
    except Exception as e:
        logger.error(f"Test failed with error: {str(e)}", exc_info=True)
        raise
    
    finally:
        # Keep the output directory for inspection
        logger.info(f"\nOutput directory preserved at: {output_dir}")
        logger.info("To clean up, run:")
        logger.info(f"  rm -rf {output_dir}")


def main():
    """Main function to run the test"""
    try:
        results = test_compesa_tubo_keyword()
        
        # Print summary to console
        print(f"\n✅ Test completed successfully!")
        print(f"📊 Found {len(results)} tenders with keyword 'tubo'")
        
        if results:
            print("\n📋 First 3 tenders:")
            for i, tender in enumerate(results[:3], 1):
                print(f"\n{i}. {tender.get('title', 'N/A')}")
                print(f"   ID: {tender.get('tender_id', 'N/A')}")
                print(f"   URL: {tender.get('source_url', 'N/A')}")
        
    except Exception as e:
        print(f"\n❌ Test failed: {str(e)}")
        print("Check the log file for detailed error information")
        exit(1)


if __name__ == "__main__":
    main()