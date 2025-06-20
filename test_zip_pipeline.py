#!/usr/bin/env python3
"""
End-to-end ZIP-file test for the refactored EditalAnalyzer using COPASA samples.

Usage
-----
$ python test_zip_pipeline_copasa.py
"""

import os
import asyncio
import json
from pathlib import Path
from datetime import datetime

# Import the refactored analyzer
from analyzers.orchestrator import EditalAnalyzer


# Test ZIP files
TEST_ZIPS = [
    # '/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/copasa/zip_files/COPASA_ANEXOS_ONLY_CONJUNTOS_MOTOBOMBAS_0520250090.zip',
    # '/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/copasa/zip_files/COPASA_ANEXOS_ONLY_CONJUNTOS_MOTOBOMBAS_0520250092.zip',
    # '/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/sanepar/zip_files/SANEPAR_25_AQUIS_DE_SAIS_E_REAGENTES_1.zip',
    # '/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/sanepar/zip_files/SANEPAR_25_AQUIS_DE_SAIS_E_REAGENTES_3.zip',
    '/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/saneago/zip_files/Saneago_17170-2022.zip',
]


async def run_analyzer_on_zip(zip_path: Path, output_base_dir: str = "test_results"):
    """
    Initialize the analyzer and process the given ZIP file.
    """
    if not zip_path.exists():
        print(f"❌ ZIP file not found: {zip_path}")
        return None
    
    print(f"\n{'='*80}")
    print(f"Processing: {zip_path.name}")
    print(f"{'='*80}")
    
    # Create output directory for this test
    timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    output_dir = f"{output_base_dir}/{zip_path.stem}_{timestamp}"
    os.makedirs(output_dir, exist_ok=True)
    
    # Load environment variables
    from dotenv import load_dotenv
    load_dotenv()
    
    # Initialize analyzer with real credentials
    analyzer = EditalAnalyzer(
        project_id=os.getenv("GOOGLE_CLOUD_PROJECT_ID"),
        location=os.getenv("VERTEX_AI_LOCATION", "us-central1"),
        model_id="gemini-2.0-flash-001",
    )
    
    try:
        # Initialize
        print("Initializing analyzer...")
        await analyzer.initialize()
        
        # Process the ZIP
        print(f"Processing ZIP file...")
        result = await analyzer.analyze_file(
            str(zip_path),
            output_dir=output_dir,
            debug=True,
        )
        
        return result, output_dir
        
    except Exception as e:
        print(f"❌ Error processing {zip_path.name}: {str(e)}")
        import traceback
        traceback.print_exc()
        return None, output_dir


def verify_outputs(result: dict, output_dir: str):
    """Verify that analyzer generated expected outputs."""
    
    print("\n📋 Checking outputs...")
    
    # Check JSON output
    json_files = list(Path(output_dir).glob("**/*.json"))
    if json_files:
        print(f"\n✓ Found {len(json_files)} JSON file(s):")
        for json_file in json_files:
            print(f"  - {json_file.name}")
    
    # Check Markdown output
    md_files = list(Path(output_dir).glob("**/*.md"))
    if md_files:
        print(f"\n✓ Found {len(md_files)} Markdown report(s):")
        for md_file in md_files:
            print(f"  - {md_file.name}")


async def main():
    """Run tests on all configured ZIP files."""
    
    print("🧪 Testing Refactored EditalAnalyzer with COPASA ZIP files")
    print(f"Timestamp: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")
    
    results = []
    
    for zip_path in TEST_ZIPS:
        if not zip_path:  # Skip empty entries
            continue
            
        zip_file = Path(zip_path)
        result_data, output_dir = await run_analyzer_on_zip(zip_file)
        
        if result_data:
            results.append({
                'zip_file': zip_file.name,
                'success': result_data.get('success', False),
                'files_processed': result_data.get('files_processed', 0),
                'output_dir': output_dir,
                'has_markdown': bool(result_data.get('markdown_path') or result_data.get('consolidated_report')),
                'has_json': bool(result_data.get('json_path') or result_data.get('structured_data'))
            })
            
            # Verify outputs
            verify_outputs(result_data, output_dir)
        else:
            results.append({
                'zip_file': zip_file.name if zip_file else 'Unknown',
                'success': False,
                'error': 'Processing failed',
                'output_dir': output_dir
            })
    
    # Summary
    print(f"\n{'='*80}")
    print("📊 TEST SUMMARY")
    print(f"{'='*80}")
    
    for r in results:
        status = "✅" if r['success'] else "❌"
        print(f"\n{status} {r['zip_file']}")
        if r['success']:
            print(f"   Files processed: {r['files_processed']}")
            print(f"   Has Markdown: {'Yes' if r['has_markdown'] else 'No'}")
            print(f"   Has JSON: {'Yes' if r['has_json'] else 'No'}")
        print(f"   Output: {r['output_dir']}")
    
    print(f"\n{'='*80}")
    print("✨ Test completed!")


if __name__ == "__main__":
    asyncio.run(main())