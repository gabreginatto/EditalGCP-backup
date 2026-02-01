#!/usr/bin/env python3
"""
Test script for all handlers - grabs first available tender from each company.
This is for TESTING ONLY - does not modify handler code.

Usage:
    python test_all_handlers.py
    python test_all_handlers.py --company COPASA
    python test_all_handlers.py --parallel
"""

import argparse
import asyncio
import json
import os
import shutil
import sys
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any

# Add project root to path
sys.path.insert(0, str(Path(__file__).parent))

# Very common keywords that will match almost any tender
# Using Portuguese words common in all procurement documents
TEST_KEYWORDS = [
    "aquisição",
    "contratação",
    "serviço",
    "fornecimento",
    "registro",
    "prestação",
    "execução",
    "material",
    "obra",
]

# All available handlers
HANDLERS = {
    "COPASA": "handlers.dynamic_handler_copasa",
    "CESAN": "handlers.dynamic_handler_CESAN",
    "CAGECE": "handlers.dynamic_handler_CAGECE",
    "SANEAGO": "handlers.dynamic_handler_SANEAGO",
    "SANEPAR": "handlers.dynamic_handler_SANEPAR",
    "COMPESA_ACOMP": "handlers.dynamic_handler_compesa_acompanhamento",
    "COMPESA_AVISO": "handlers.dynamic_handler_compesa_aviso",
}


def run_single_handler(company_id: str, output_base: str) -> Dict[str, Any]:
    """Run a single handler and return results."""
    import importlib

    output_dir = os.path.join(output_base, company_id)

    # Clean previous test data
    if os.path.exists(output_dir):
        shutil.rmtree(output_dir)
    os.makedirs(output_dir, exist_ok=True)

    result = {
        "company_id": company_id,
        "success": False,
        "tenders_found": 0,
        "files_downloaded": [],
        "error": None,
        "duration_seconds": 0,
    }

    start_time = datetime.now()

    try:
        # Import handler module
        module_name = HANDLERS.get(company_id)
        if not module_name:
            result["error"] = f"Unknown company: {company_id}"
            return result

        handler_module = importlib.import_module(module_name)

        if not hasattr(handler_module, 'run_handler'):
            result["error"] = f"Handler {module_name} missing run_handler function"
            return result

        print(f"\n{'='*60}")
        print(f"Testing {company_id}")
        print(f"{'='*60}")

        # Run handler with common keywords to get first match
        handler_result = handler_module.run_handler(
            company_id=company_id,
            output_dir=output_dir,
            keywords=TEST_KEYWORDS,
            notion_database_id=None
        )

        # Parse result
        if isinstance(handler_result, dict):
            tenders = handler_result.get('new_tenders_processed', [])
            result["success"] = handler_result.get('success', False)
            result["error"] = handler_result.get('error_message')
        elif isinstance(handler_result, list):
            tenders = handler_result
            result["success"] = True
        else:
            tenders = []
            result["success"] = False
            result["error"] = f"Unexpected result type: {type(handler_result)}"

        result["tenders_found"] = len(tenders)

        # Check for downloaded files
        archives_dir = Path(output_dir) / "archives"
        if archives_dir.exists():
            result["files_downloaded"] = [f.name for f in archives_dir.iterdir() if f.is_file()]

    except Exception as e:
        result["error"] = str(e)
        import traceback
        print(f"Error testing {company_id}: {e}")
        traceback.print_exc()

    finally:
        result["duration_seconds"] = (datetime.now() - start_time).total_seconds()

    return result


def print_results(results: List[Dict[str, Any]]):
    """Print formatted test results."""
    print("\n" + "="*80)
    print("TEST RESULTS SUMMARY")
    print("="*80)

    # Table header
    print(f"\n{'Company':<20} {'Status':<10} {'Tenders':<10} {'Files':<10} {'Duration':<10}")
    print("-"*70)

    success_count = 0
    total_tenders = 0
    total_files = 0

    for r in results:
        status = "✅ PASS" if r["success"] and (r["tenders_found"] > 0 or r["error"] is None) else "❌ FAIL"
        if r["success"] and r["tenders_found"] == 0 and r["error"] is None:
            status = "⚠️ EMPTY"  # Success but no tenders found

        files_count = len(r["files_downloaded"])
        duration = f"{r['duration_seconds']:.1f}s"

        print(f"{r['company_id']:<20} {status:<10} {r['tenders_found']:<10} {files_count:<10} {duration:<10}")

        if r["success"]:
            success_count += 1
        total_tenders += r["tenders_found"]
        total_files += files_count

    print("-"*70)
    print(f"{'TOTAL':<20} {success_count}/{len(results):<9} {total_tenders:<10} {total_files:<10}")

    # Print errors
    errors = [r for r in results if r["error"]]
    if errors:
        print("\n" + "="*80)
        print("ERRORS")
        print("="*80)
        for r in errors:
            print(f"\n{r['company_id']}:")
            print(f"  {r['error']}")

    # Print downloaded files
    files = [r for r in results if r["files_downloaded"]]
    if files:
        print("\n" + "="*80)
        print("DOWNLOADED FILES")
        print("="*80)
        for r in files:
            print(f"\n{r['company_id']}:")
            for f in r["files_downloaded"][:5]:  # Show max 5 files
                print(f"  - {f}")
            if len(r["files_downloaded"]) > 5:
                print(f"  ... and {len(r['files_downloaded']) - 5} more")


def main():
    parser = argparse.ArgumentParser(description="Test all tender handlers")
    parser.add_argument("--company", help="Test only specific company (e.g., COPASA)")
    parser.add_argument("--parallel", action="store_true", help="Run handlers in parallel (not recommended)")
    parser.add_argument("--output-dir", default="./test_all_handlers_output", help="Output directory")

    args = parser.parse_args()

    # Determine which handlers to test
    if args.company:
        if args.company.upper() not in HANDLERS:
            print(f"Unknown company: {args.company}")
            print(f"Available: {', '.join(HANDLERS.keys())}")
            sys.exit(1)
        companies = [args.company.upper()]
    else:
        companies = list(HANDLERS.keys())

    print(f"Testing {len(companies)} handler(s): {', '.join(companies)}")
    print(f"Using test keywords: {TEST_KEYWORDS[:3]}...")
    print(f"Output directory: {args.output_dir}")

    # Run tests
    results = []
    for company in companies:
        result = run_single_handler(company, args.output_dir)
        results.append(result)

        # Print immediate result
        status = "✅" if result["success"] else "❌"
        print(f"\n{status} {company}: {result['tenders_found']} tenders, {len(result['files_downloaded'])} files")
        if result["error"]:
            print(f"   Error: {result['error'][:100]}")

    # Print summary
    print_results(results)

    # Save results to JSON
    results_file = Path(args.output_dir) / "test_results.json"
    with open(results_file, 'w') as f:
        json.dump(results, f, indent=2, default=str)
    print(f"\nResults saved to: {results_file}")


if __name__ == "__main__":
    main()
