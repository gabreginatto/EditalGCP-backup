#!/usr/bin/env python3
"""
COMPESA Orchestrator Handler

This handler coordinates the execution of both COMPESA sub-handlers:
1. COMPESA_acompanhamento - Handles the "ACOMPANHAMENTO" tab
2. COMPESA_aviso - Handles the "AVISO" tab

It runs both handlers sequentially and combines their results.
"""

import os
import sys
import json
import logging
from typing import Dict, List, Optional, Any

# Import the sub-handlers
from . import dynamic_handler_COMPESA_acompanhamento
from . import dynamic_handler_COMPESA_aviso

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


def run_handler(company_id: str, output_dir: str, keywords: List[str], 
                notion_database_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Run both COMPESA handlers sequentially and combine results.
    
    Args:
        company_id: Company identifier (should be "COMPESA")
        output_dir: Directory to save downloaded files
        keywords: List of keywords to search for
        notion_database_id: Optional Notion database ID
        
    Returns:
        Combined result dictionary with all processed tenders from both handlers
    """
    logger.info(f"Starting COMPESA orchestrator handler")
    logger.info(f"Output directory: {output_dir}")
    logger.info(f"Keywords: {keywords}")
    
    # Initialize combined result
    combined_result = {
        "success": True,
        "company_id": company_id,
        "new_tenders_processed": [],
        "error_message": None,
        "sub_handler_results": {}
    }
    
    # List of sub-handlers to execute
    sub_handlers = [
        {
            "name": "COMPESA_AVISO",
            "module": dynamic_handler_COMPESA_aviso,
            "description": "AVISO tab handler"
        },
        {
            "name": "COMPESA_ACOMPANHAMENTO", 
            "module": dynamic_handler_COMPESA_acompanhamento,
            "description": "ACOMPANHAMENTO tab handler"
        }
    ]
    
    # Execute each sub-handler
    for handler_info in sub_handlers:
        handler_name = handler_info["name"]
        handler_module = handler_info["module"]
        
        logger.info(f"\n{'='*60}")
        logger.info(f"Executing {handler_name} ({handler_info['description']})")
        logger.info(f"{'='*60}")
        
        try:
            # Create sub-directory for this handler
            handler_output_dir = os.path.join(output_dir, handler_name.lower())
            os.makedirs(handler_output_dir, exist_ok=True)
            
            # Run the sub-handler
            result = handler_module.run_handler(
                company_id=handler_name,
                output_dir=handler_output_dir,
                keywords=keywords,
                notion_database_id=notion_database_id
            )
            
            # Store sub-handler result
            combined_result["sub_handler_results"][handler_name] = {
                "success": result.get("success", False),
                "tenders_processed": len(result.get("new_tenders_processed", [])),
                "error": result.get("error_message")
            }
            
            # Add processed tenders to combined list
            if result.get("success", False) and result.get("new_tenders_processed"):
                combined_result["new_tenders_processed"].extend(
                    result["new_tenders_processed"]
                )
                logger.info(f"{handler_name} processed {len(result['new_tenders_processed'])} tenders")
            else:
                logger.warning(f"{handler_name} completed with no new tenders or failed")
                if result.get("error_message"):
                    logger.error(f"{handler_name} error: {result['error_message']}")
                    
        except Exception as e:
            logger.error(f"Error executing {handler_name}: {str(e)}", exc_info=True)
            combined_result["sub_handler_results"][handler_name] = {
                "success": False,
                "tenders_processed": 0,
                "error": str(e)
            }
            # Continue with next handler even if one fails
    
    # Determine overall success (at least one handler should succeed)
    successful_handlers = sum(
        1 for r in combined_result["sub_handler_results"].values() 
        if r["success"]
    )
    
    if successful_handlers == 0:
        combined_result["success"] = False
        combined_result["error_message"] = "All sub-handlers failed"
    elif successful_handlers < len(sub_handlers):
        # Partial success
        failed_handlers = [
            name for name, result in combined_result["sub_handler_results"].items()
            if not result["success"]
        ]
        combined_result["error_message"] = f"Partial success: {failed_handlers} failed"
    
    # Summary logging
    logger.info(f"\n{'='*60}")
    logger.info(f"COMPESA Orchestrator Summary:")
    logger.info(f"{'='*60}")
    logger.info(f"Total tenders processed: {len(combined_result['new_tenders_processed'])}")
    for handler_name, result in combined_result["sub_handler_results"].items():
        status = "✅" if result["success"] else "❌"
        logger.info(f"{status} {handler_name}: {result['tenders_processed']} tenders")
        if result["error"]:
            logger.info(f"   Error: {result['error']}")
    
    return combined_result


if __name__ == "__main__":
    # Test execution
    import argparse
    
    parser = argparse.ArgumentParser(description="COMPESA Orchestrator Handler")
    parser.add_argument("--output-dir", default="./test_output", help="Output directory")
    parser.add_argument("--keywords", nargs="+", default=["tubo", "polietileno"], help="Search keywords")
    
    args = parser.parse_args()
    
    result = run_handler(
        company_id="COMPESA",
        output_dir=args.output_dir,
        keywords=args.keywords
    )
    
    print(json.dumps(result, indent=2))