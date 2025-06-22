#!/usr/bin/env python3
"""
Run COMPESA analysis and display the detailed markdown
"""

import os
import sys
import asyncio
from pathlib import Path

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from analyzers.orchestrator import EditalAnalyzer

async def main():
    # Initialize analyzer with project ID
    analyzer = EditalAnalyzer(
        project_id=os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp"),
        location="us-central1",
        model_id="gemini-2.0-flash-001"
    )
    
    await analyzer.initialize()
    
    # ZIP file path
    zip_path = "/tmp/test_compesa_tubo_ngq5jo_k/compesa_acompanhamento/archives/COMPESA_ACOMPANHAMENTO_LC_063_2025_CEL-1.zip"
    
    if not os.path.exists(zip_path):
        # Try the extracted inner ZIP
        zip_path = "/tmp/test_compesa_extract/tubo-LC_063_2025_CEL-1.zip"
        if not os.path.exists(zip_path):
            print(f"ZIP file not found")
            return
    
    print(f"Analyzing: {zip_path}")
    
    # Run analysis
    result = await analyzer.analyze_file(zip_path)
    
    if result:
        print(f"\nAnalysis complete!")
        print(f"Result keys: {list(result.keys())}")
        
        # Check for markdown files
        if 'detailed_file' in result and result['detailed_file']:
            print(f"\n{'='*80}")
            print("DETAILED MARKDOWN CONTENT:")
            print('='*80)
            with open(result['detailed_file'], 'r', encoding='utf-8') as f:
                print(f.read())
            print('='*80)
        elif 'consolidated_file' in result and result['consolidated_file']:
            print(f"\n{'='*80}")
            print("CONSOLIDATED MARKDOWN CONTENT:")
            print('='*80)
            with open(result['consolidated_file'], 'r', encoding='utf-8') as f:
                print(f.read())
            print('='*80)
        else:
            # Try markdown_report or consolidated_report
            if 'markdown_report' in result and result['markdown_report']:
                print(f"\n{'='*80}")
                print("MARKDOWN REPORT CONTENT:")
                print('='*80)
                print(result['markdown_report'])
                print('='*80)
            elif 'consolidated_report' in result and result['consolidated_report']:
                print(f"\n{'='*80}")
                print("CONSOLIDATED REPORT CONTENT:")
                print('='*80)
                print(result['consolidated_report'])
                print('='*80)
            elif 'structured_report' in result and result['structured_report']:
                print(f"\n{'='*80}")
                print("STRUCTURED REPORT:")
                print('='*80)
                report = result['structured_report']
                if hasattr(report, 'to_markdown'):
                    print(report.to_markdown())
                else:
                    print(f"Report type: {type(report)}")
                    print(f"Report content: {report}")
                print('='*80)
            else:
                print("\nNo markdown files or report found in result")
                print(f"Available keys: {list(result.keys())}")
    else:
        print("Analysis returned no result")

if __name__ == "__main__":
    asyncio.run(main())