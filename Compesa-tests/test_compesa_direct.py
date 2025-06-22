#!/usr/bin/env python3
"""
Direct test of COMPESA ZIP file analysis
"""

import os
import sys
import asyncio
import logging
from pathlib import Path
from datetime import datetime

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

# Import test pipeline components
from test_complete_pipeline import run_analyzer_stage

async def test_compesa_direct():
    """Run analyzer directly on COMPESA ZIP"""
    
    # ZIP file path
    zip_path = "/tmp/test_compesa_tubo_ngq5jo_k/compesa_acompanhamento/archives/COMPESA_ACOMPANHAMENTO_LC_063_2025_CEL-1.zip"
    
    if not os.path.exists(zip_path):
        logger.error(f"ZIP file not found: {zip_path}")
        return None
        
    # Create output directory
    output_dir = f"compesa_test_output_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    Path(output_dir).mkdir(exist_ok=True)
    
    logger.info(f"🚀 Starting COMPESA analysis")
    logger.info(f"📦 ZIP file: {zip_path}")
    logger.info(f"📁 Output directory: {output_dir}")
    
    # Run analyzer
    result = await run_analyzer_stage(
        zip_path=zip_path,
        company="COMPESA",
        output_dir=output_dir
    )
    
    if result['analyzer_success']:
        logger.info("✅ Analysis completed successfully!")
        
        # Display generated files
        logger.info("\n📄 Generated files:")
        for file_type, file_info in result['analyzer_files'].items():
            if file_info:
                logger.info(f"  - {file_type}: {file_info['name']} ({file_info['size']:,} bytes)")
        
        # Read and display the detailed markdown
        if 'detailed_md' in result['analyzer_files'] and result['analyzer_files']['detailed_md']:
            md_path = os.path.join(output_dir, result['analyzer_files']['detailed_md']['name'])
            if os.path.exists(md_path):
                logger.info(f"\n📄 Reading detailed markdown: {md_path}")
                with open(md_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                print("\n" + "="*80)
                print("DETAILED MARKDOWN CONTENT:")
                print("="*80)
                print(content)
                print("="*80)
        
        # Also check for consolidated markdown
        if 'consolidated_md' in result['analyzer_files'] and result['analyzer_files']['consolidated_md']:
            md_path = os.path.join(output_dir, result['analyzer_files']['consolidated_md']['name'])
            if os.path.exists(md_path):
                logger.info(f"\n📄 Reading consolidated markdown: {md_path}")
                with open(md_path, 'r', encoding='utf-8') as f:
                    content = f.read()
                print("\n" + "="*80)
                print("CONSOLIDATED MARKDOWN CONTENT:")
                print("="*80)
                print(content)
                print("="*80)
    else:
        logger.error(f"❌ Analysis failed: {result.get('analyzer_error', 'Unknown error')}")
    
    return result

def main():
    """Main function"""
    result = asyncio.run(test_compesa_direct())
    
    if result and result['analyzer_success']:
        logger.info("\n✅ Test completed successfully!")
    else:
        logger.error("\n❌ Test failed!")
        sys.exit(1)

if __name__ == "__main__":
    main()