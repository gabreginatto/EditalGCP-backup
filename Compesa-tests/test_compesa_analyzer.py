#!/usr/bin/env python3
"""
Test EditalAnalyzer with COMPESA ZIP file
"""

import os
import sys
import asyncio
import logging
from pathlib import Path
from datetime import datetime

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyzers.edital_analyzer_simple import EditalAnalyzer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

def test_compesa_zip(zip_path: str):
    """Test EditalAnalyzer with a COMPESA ZIP file."""
    logger.info(f"Testing EditalAnalyzer with: {zip_path}")
    
    # Create output directory
    output_dir = f"compesa_analyzer_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    Path(output_dir).mkdir(exist_ok=True)
    
    # Extract tender ID from filename
    filename = Path(zip_path).stem
    tender_id = filename.replace("COMPESA_ACOMPANHAMENTO_", "")
    
    # Initialize analyzer
    analyzer = EditalAnalyzer(
        company="COMPESA",
        tender_id=tender_id,
        zip_path=zip_path
    )
    
    try:
        # Analyze the ZIP file
        logger.info(f"Starting analysis...")
        result = analyzer.process()
        
        logger.info(f"Analysis completed!")
        logger.info(f"Output directory: {output_dir}")
        
        # List generated files
        files = list(Path(output_dir).glob("*"))
        logger.info(f"\nGenerated {len(files)} files:")
        for file in sorted(files):
            size = file.stat().st_size
            logger.info(f"  - {file.name} ({size:,} bytes)")
        
        # Show analysis summary
        if result and "licitacao_info" in result:
            info = result["licitacao_info"]
            logger.info(f"\n📋 Analysis Summary:")
            logger.info(f"  Número: {info.get('numero', 'N/A')}")
            logger.info(f"  Órgão: {info.get('orgao', 'N/A')}")
            logger.info(f"  Objeto: {info.get('objeto', 'N/A')[:100]}...")
            logger.info(f"  Modalidade: {info.get('modalidade', 'N/A')}")
            logger.info(f"  Valor estimado: {info.get('valor_estimado', 'N/A')}")
            
            if "lotes" in result:
                logger.info(f"  Lotes: {len(result['lotes'])}")
                total_items = sum(len(lote.get("itens", [])) for lote in result["lotes"])
                logger.info(f"  Total de itens: {total_items}")
        
        # Read and display the markdown file if it exists
        if result and "markdown_path" in result and result["markdown_path"]:
            logger.info(f"\n📄 Reading markdown file: {result['markdown_path']}")
            try:
                with open(result["markdown_path"], 'r', encoding='utf-8') as f:
                    markdown_content = f.read()
                logger.info("\n" + "="*80)
                logger.info("MARKDOWN CONTENT:")
                logger.info("="*80)
                print(markdown_content)
                logger.info("="*80)
            except Exception as e:
                logger.error(f"Failed to read markdown file: {e}")
        
        return result
        
    except Exception as e:
        logger.error(f"Analysis failed: {str(e)}", exc_info=True)
        raise

def main():
    """Main function."""
    # ZIP file path from command line or default
    if len(sys.argv) > 1:
        zip_path = sys.argv[1]
    else:
        # Default to the first COMPESA ZIP from our test
        zip_path = "/tmp/test_compesa_tubo_ngq5jo_k/compesa_acompanhamento/archives/COMPESA_ACOMPANHAMENTO_LC_063_2025_CEL-1.zip"
    
    if not os.path.exists(zip_path):
        logger.error(f"ZIP file not found: {zip_path}")
        sys.exit(1)
    
    logger.info(f"🚀 Starting COMPESA EditalAnalyzer test")
    logger.info(f"📦 ZIP file: {zip_path}")
    
    # Run the test (EditalAnalyzer.analyze is synchronous)
    test_compesa_zip(zip_path)
    
    logger.info(f"\n✅ Test completed successfully!")

if __name__ == "__main__":
    main()