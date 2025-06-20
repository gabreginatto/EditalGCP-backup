#!/usr/bin/env python3
"""
Simple EditalAnalyzer wrapper that provides the company/tender_id/zip_path interface.

This module wraps the refactored EditalAnalyzer to provide a simpler interface
for tests and handlers that expect company, tender_id, and zip_path parameters.
"""

import os
import asyncio
import logging
import json
import tempfile
import shutil
from pathlib import Path
from typing import Dict, Any, Optional
from datetime import datetime

# Import the refactored orchestrator
from .orchestrator import EditalAnalyzer as RefactoredAnalyzer

logger = logging.getLogger("EditalAnalyzer.Simple")


class EditalAnalyzer:
    """
    Simple wrapper for EditalAnalyzer that accepts company, tender_id, and zip_path.
    
    This class provides a synchronous interface for processing ZIP files with
    procurement documents, extracting information and generating analysis reports.
    """
    
    def __init__(self, company: str, tender_id: str, zip_path: str):
        """
        Initialize the analyzer with company and tender information.
        
        Args:
            company: Company identifier (e.g., 'COPASA', 'SANEPAR')
            tender_id: Tender/procurement ID
            zip_path: Path to the ZIP file to analyze
        """
        self.company = company
        self.tender_id = tender_id
        self.zip_path = zip_path
        
        # Load configuration from environment
        self.project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
        self.location = os.getenv("VERTEX_AI_LOCATION", "us-central1")
        self.model_id = "gemini-2.0-flash-001"
        
        # Output paths
        self.output_dir = None
        self.json_path = None
        self.markdown_path = None
        
        logger.info(f"Initialized EditalAnalyzer for {company} tender {tender_id}")
    
    def process(self) -> Dict[str, Any]:
        """
        Process the ZIP file and extract procurement information.
        
        Returns:
            Dictionary with processing results including:
            - status: 'success' or 'error'
            - json_path: Path to generated JSON file
            - markdown_path: Path to generated markdown file
            - extraction_results: Information about extracted files
            - error: Error message if status is 'error'
        """
        try:
            # Create temporary output directory
            self.output_dir = tempfile.mkdtemp(prefix=f"analyzer_{self.company}_{self.tender_id}_")
            logger.info(f"Created output directory: {self.output_dir}")
            
            # Run async processing in sync context
            result = asyncio.run(self._process_async())
            
            # Add paths to result
            result['json_path'] = self.json_path
            result['markdown_path'] = self.markdown_path
            
            return result
            
        except Exception as e:
            logger.error(f"Error processing ZIP file: {e}", exc_info=True)
            return {
                'status': 'error',
                'error': str(e),
                'json_path': None,
                'markdown_path': None
            }
    
    async def _process_async(self) -> Dict[str, Any]:
        """
        Internal async method to run the refactored analyzer.
        """
        # Initialize the refactored analyzer
        analyzer = RefactoredAnalyzer(
            project_id=self.project_id,
            location=self.location,
            model_id=self.model_id
        )
        
        # Initialize the analyzer
        await analyzer.initialize()
        
        # Analyze the ZIP file
        logger.info(f"Analyzing ZIP file: {self.zip_path}")
        analysis_result = await analyzer.analyze_file(self.zip_path)
        
        # Extract results based on the response format
        extraction_results = {
            'extracted_files_count': 0,
            'processed_files': []
        }
        
        procurement_items = []
        
        if isinstance(analysis_result, dict):
            # Handle the consolidated report format
            if 'consolidated_file' in analysis_result:
                self.markdown_path = analysis_result['consolidated_file']
                
                # Try to extract procurement items from the report
                if 'report' in analysis_result and hasattr(analysis_result['report'], 'lotes'):
                    for lote in analysis_result['report'].lotes:
                        for item in lote.items:
                            procurement_items.append({
                                'item_number': item.item_number,
                                'description': item.description,
                                'quantity': item.quantity,
                                'unit': item.unit,
                                'estimated_value': item.estimated_value,
                                'specifications': item.specifications
                            })
            
            # Update extraction results
            extraction_results['extracted_files_count'] = analysis_result.get('files_processed', 0)
            
            # Try to find processed files info
            if 'files' in analysis_result:
                extraction_results['processed_files'] = list(analysis_result['files'].keys())
        
        # Generate JSON output
        json_output = {
            'company': self.company,
            'tender_id': self.tender_id,
            'analysis_timestamp': datetime.now().isoformat(),
            'procurement_items': procurement_items,
            'extraction_results': extraction_results,
            'markdown_path': self.markdown_path
        }
        
        # Save JSON output
        json_filename = f"{self.company}_{self.tender_id}_analysis.json"
        self.json_path = os.path.join(self.output_dir, json_filename)
        
        with open(self.json_path, 'w', encoding='utf-8') as f:
            json.dump(json_output, f, ensure_ascii=False, indent=2)
        
        logger.info(f"Saved JSON output to: {self.json_path}")
        
        # If markdown wasn't created by the analyzer, create a simple one
        if not self.markdown_path:
            self._create_simple_markdown(json_output)
        
        return {
            'status': 'success',
            'extraction_results': extraction_results,
            'procurement_items_count': len(procurement_items)
        }
    
    def _create_simple_markdown(self, json_data: Dict[str, Any]):
        """
        Create a simple markdown report if the analyzer didn't create one.
        """
        md_content = f"""# Tender Analysis Report

## Metadata
- **Company**: {self.company}
- **Tender ID**: {self.tender_id}
- **Analysis Date**: {json_data['analysis_timestamp']}

## Executive Summary
Analyzed tender documentation for {self.company} procurement process {self.tender_id}.

## Procurement Items
Found {len(json_data['procurement_items'])} items in the tender documentation.

### Items Table
| Item # | Description | Quantity | Unit | Value |
|--------|-------------|----------|------|-------|
"""
        
        for item in json_data['procurement_items']:
            md_content += f"| {item['item_number']} | {item['description'][:50]}... | {item['quantity']} | {item['unit']} | {item.get('estimated_value', 'N/A')} |\n"
        
        md_content += "\n## Key Insights\n- Tender analysis completed successfully\n"
        
        # Save markdown
        md_filename = f"{self.company}_{self.tender_id}_analysis.md"
        self.markdown_path = os.path.join(self.output_dir, md_filename)
        
        with open(self.markdown_path, 'w', encoding='utf-8') as f:
            f.write(md_content)
        
        logger.info(f"Created simple markdown report: {self.markdown_path}")


# For backward compatibility, also export a function-based interface
def analyze_tender(company: str, tender_id: str, zip_path: str) -> Dict[str, Any]:
    """
    Convenience function to analyze a tender ZIP file.
    
    Args:
        company: Company identifier
        tender_id: Tender ID
        zip_path: Path to ZIP file
        
    Returns:
        Analysis results dictionary
    """
    analyzer = EditalAnalyzer(company, tender_id, zip_path)
    return analyzer.process()