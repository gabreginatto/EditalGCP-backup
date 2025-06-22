#!/usr/bin/env python3
"""
Generic Complete Pipeline Test

This script tests the complete pipeline:
1. ZIP file(s) → EditalAnalyzer → Markdown/JSON
2. Analysis outputs → Google Drive upload
3. Drive links → Notion database entry

Supports single or multiple ZIP files for batch testing.
"""

import os
import sys
import asyncio
import logging
from pathlib import Path
from typing import List, Dict, Any
from datetime import datetime
from dotenv import load_dotenv

# Load environment
load_dotenv()

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout),
        logging.FileHandler(f'pipeline_test_{datetime.now().strftime("%Y%m%d_%H%M%S")}.log')
    ]
)
logger = logging.getLogger(__name__)

class PipelineTestResult:
    """Container for pipeline test results."""
    
    def __init__(self, zip_path: str, company: str):
        self.zip_path = zip_path
        self.company = company
        self.zip_name = Path(zip_path).name
        
        # Stage results
        self.analyzer_success = False
        self.analyzer_output_dir = None
        self.analyzer_files = {}
        self.analyzer_error = None
        
        self.drive_success = False
        self.drive_folder = None
        self.drive_links = {}
        self.drive_error = None
        
        self.notion_success = False
        self.notion_url = None
        self.notion_fields = {}
        self.notion_summary = None
        self.notion_error = None
        
        # Timing
        self.start_time = datetime.now()
        self.end_time = None
        self.duration = None
    
    def finish(self):
        """Mark test as finished and calculate duration."""
        self.end_time = datetime.now()
        self.duration = self.end_time - self.start_time
    
    def overall_success(self) -> bool:
        """Check if all stages succeeded."""
        return self.analyzer_success and self.drive_success and self.notion_success

async def run_analyzer_stage(zip_path: str, company: str, output_dir: str) -> Dict[str, Any]:
    """
    Stage 1: Run EditalAnalyzer on ZIP file.
    
    Returns:
        Dict with success status, output files, and any errors
    """
    logger.info(f"🔍 STAGE 1: Running EditalAnalyzer on {Path(zip_path).name}")
    
    try:
        from analyzers.orchestrator import EditalAnalyzer
        
        # Initialize analyzer
        analyzer = EditalAnalyzer(
            project_id=os.getenv("GOOGLE_CLOUD_PROJECT_ID"),
            location=os.getenv("VERTEX_AI_LOCATION", "us-central1"),
            model_id="gemini-2.0-flash-001",
        )
        
        # Initialize the analyzer components
        await analyzer.initialize()
        
        logger.info(f"   📦 Processing ZIP: {zip_path}")
        logger.info(f"   🏢 Company: {company}")
        logger.info(f"   📁 Output dir: {output_dir}")
        
        # Run analysis
        result = await analyzer.analyze_file(zip_path, output_dir)
        
        # Find generated files (look for detailed analysis, not consolidated)
        output_path = Path(output_dir)
        zip_stem = Path(zip_path).stem
        
        # Look for detailed markdown file (not consolidated)
        detailed_md = None
        json_file = None
        
        # Search for the detailed markdown file
        for md_file in output_path.rglob("*_detailed.md"):
            if zip_stem in md_file.name:
                detailed_md = md_file
                break
        
        # Search for the JSON analysis file
        for jf in output_path.rglob("*_analysis.json"):
            if zip_stem in jf.name:
                json_file = jf
                break
        
        files = {
            "markdown": str(detailed_md) if detailed_md else None,
            "json": str(json_file) if json_file else None
        }
        
        # Log results
        if files["markdown"]:
            logger.info(f"   ✅ DETAILED Markdown created: {detailed_md.name} ({detailed_md.stat().st_size} bytes)")
        else:
            logger.warning(f"   ⚠️  Detailed markdown file not found for {zip_stem}")
            # Show what files were actually created
            available_files = list(output_path.rglob("*.md"))
            logger.info(f"   📄 Available markdown files: {[f.name for f in available_files]}")
            
        if files["json"]:
            logger.info(f"   ✅ JSON created: {json_file.name} ({json_file.stat().st_size} bytes)")
        else:
            logger.warning(f"   ⚠️  JSON file not found for {zip_stem}")
            # Show what files were actually created
            available_files = list(output_path.rglob("*.json"))
            logger.info(f"   📊 Available JSON files: {[f.name for f in available_files]}")
        
        return {
            "success": True,
            "files": files,
            "output_dir": output_dir,
            "result": result,
            "error": None
        }
        
    except Exception as e:
        logger.error(f"   ❌ Analyzer failed: {str(e)}")
        return {
            "success": False,
            "files": {},
            "output_dir": output_dir,
            "result": None,
            "error": str(e)
        }

def run_drive_stage(zip_path: str, md_path: str, json_path: str, company: str) -> Dict[str, Any]:
    """
    Stage 2: Upload files to Google Drive.
    
    Returns:
        Dict with success status, links, and any errors
    """
    logger.info(f"☁️  STAGE 2: Uploading to Google Drive")
    
    try:
        from utils.gdrive_utils import upload_process_outputs
        
        # Extract process ID from filename
        zip_name = Path(zip_path).stem
        import re
        
        # Try different patterns to extract process ID
        patterns = [
            r'_(\d{4,})',  # _12345
            r'-(\d{4,})',  # -12345
            r'([A-Z]+\d+)',  # ABC123
            r'_([A-Z]+-\d+)',  # _LS-12345
        ]
        
        process_id = None
        for pattern in patterns:
            match = re.search(pattern, zip_name)
            if match:
                process_id = match.group(1)
                break
        
        if not process_id:
            process_id = datetime.now().strftime("%Y%m%d_%H%M%S")
        
        logger.info(f"   📦 ZIP: {Path(zip_path).name}")
        logger.info(f"   📄 Markdown: {Path(md_path).name if md_path else 'None'}")
        logger.info(f"   📊 JSON: {Path(json_path).name if json_path else 'None'}")
        logger.info(f"   🏢 Company: {company}")
        logger.info(f"   🔢 Process ID: {process_id}")
        
        # Upload files
        result = upload_process_outputs(
            zip_path=zip_path,
            md_path=md_path,
            json_path=json_path,
            company_name=company,
            process_id=process_id,
            title="PIPELINE_TEST"
        )
        
        # Log results
        logger.info(f"   ✅ Upload successful!")
        logger.info(f"   📂 Folder: {result['folder_name']}")
        logger.info(f"   🔗 ZIP link: {result['zip_link']}")
        logger.info(f"   📄 MD link: {result['md_link']}")
        if result.get('json_link'):
            logger.info(f"   📊 JSON link: {result['json_link']}")
        
        return {
            "success": True,
            "folder": result["folder_name"],
            "links": {
                "zip": result["zip_link"],
                "markdown": result["md_link"],
                "json": result.get("json_link")
            },
            "upload_log": result["upload_log"],
            "error": None
        }
        
    except Exception as e:
        logger.error(f"   ❌ Drive upload failed: {str(e)}")
        return {
            "success": False,
            "folder": None,
            "links": {},
            "upload_log": {},
            "error": str(e)
        }

def run_notion_stage(md_path: str, zip_link: str, md_link: str, company: str) -> Dict[str, Any]:
    """
    Stage 3: Create Notion database entry.
    
    Returns:
        Dict with success status, page info, and any errors
    """
    logger.info(f"🗃️  STAGE 3: Creating Notion database entry")
    
    try:
        from utils.notion_utils import create_notion_entry
        
        logger.info(f"   📄 Analysis file: {Path(md_path).name}")
        logger.info(f"   🔗 ZIP link: {zip_link[:50]}...")
        logger.info(f"   📄 MD link: {md_link[:50]}...")
        logger.info(f"   🏢 Company: {company}")
        
        # Create Notion entry
        result = create_notion_entry(
            md_path=md_path,
            zip_link=zip_link,
            md_link=md_link,
            source_url=f"https://pipeline-test.com/{company.lower()}",
            company_name=company
        )
        
        # Log results
        if result['status'] == 'SUCCESS':
            logger.info(f"   ✅ Notion entry created!")
            logger.info(f"   🌐 Page URL: {result['notion_url']}")
            logger.info(f"   📝 AI Summary: {result['resumo_ai']}")
            logger.info(f"   📋 Extracted fields: {len(result['fields'])} fields")
            
            for field, value in result['fields'].items():
                display_value = str(value)[:50] + "..." if len(str(value)) > 50 else str(value)
                logger.info(f"      • {field}: {display_value}")
        else:
            logger.error(f"   ❌ Notion entry failed: {result['log']}")
        
        return {
            "success": result['status'] == 'SUCCESS',
            "url": result.get('notion_url'),
            "fields": result.get('fields', {}),
            "summary": result.get('resumo_ai', ''),
            "page_id": result.get('page_id'),
            "error": result.get('log') if result['status'] != 'SUCCESS' else None
        }
        
    except Exception as e:
        logger.error(f"   ❌ Notion stage failed: {str(e)}")
        return {
            "success": False,
            "url": None,
            "fields": {},
            "summary": '',
            "page_id": None,
            "error": str(e)
        }

async def test_single_zip(zip_path: str, company: str, output_base_dir: str) -> PipelineTestResult:
    """Test complete pipeline for a single ZIP file."""
    
    result = PipelineTestResult(zip_path, company)
    
    logger.info(f"🚀 Starting pipeline test for {result.zip_name}")
    logger.info(f"   Company: {company}")
    logger.info(f"   ZIP path: {zip_path}")
    
    # Create output directory for this test
    zip_stem = Path(zip_path).stem
    output_dir = Path(output_base_dir) / f"{company}_{zip_stem}_{datetime.now().strftime('%H%M%S')}"
    output_dir.mkdir(parents=True, exist_ok=True)
    
    try:
        # Stage 1: Analyzer
        analyzer_result = await run_analyzer_stage(zip_path, company, str(output_dir))
        result.analyzer_success = analyzer_result["success"]
        result.analyzer_output_dir = str(output_dir)
        result.analyzer_files = analyzer_result["files"]
        result.analyzer_error = analyzer_result["error"]
        
        if not result.analyzer_success:
            logger.error(f"❌ Pipeline stopped: Analyzer failed for {result.zip_name}")
            return result
        
        # Stage 2: Google Drive
        drive_result = run_drive_stage(
            zip_path,
            analyzer_result["files"]["markdown"],
            analyzer_result["files"]["json"],
            company
        )
        result.drive_success = drive_result["success"]
        result.drive_folder = drive_result["folder"]
        result.drive_links = drive_result["links"]
        result.drive_error = drive_result["error"]
        
        if not result.drive_success:
            logger.error(f"❌ Pipeline stopped: Drive upload failed for {result.zip_name}")
            return result
        
        # Stage 3: Notion
        notion_result = run_notion_stage(
            analyzer_result["files"]["markdown"],
            drive_result["links"]["zip"],
            drive_result["links"]["markdown"],
            company
        )
        result.notion_success = notion_result["success"]
        result.notion_url = notion_result["url"]
        result.notion_fields = notion_result["fields"]
        result.notion_summary = notion_result["summary"]
        result.notion_error = notion_result["error"]
        
        return result
        
    finally:
        result.finish()

async def test_multiple_zips(zip_paths: List[str], company: str, output_base_dir: str) -> List[PipelineTestResult]:
    """Test pipeline for multiple ZIP files (batch processing)."""
    
    logger.info(f"📦 Starting batch pipeline test")
    logger.info(f"   Company: {company}")
    logger.info(f"   ZIP files: {len(zip_paths)}")
    
    results = []
    
    for i, zip_path in enumerate(zip_paths, 1):
        logger.info(f"\n{'='*60}")
        logger.info(f"🔄 Processing {i}/{len(zip_paths)}: {Path(zip_path).name}")
        logger.info(f"{'='*60}")
        
        result = await test_single_zip(zip_path, company, output_base_dir)
        results.append(result)
        
        # Log individual result
        if result.overall_success():
            logger.info(f"✅ {result.zip_name}: Complete pipeline SUCCESS")
        else:
            logger.warning(f"⚠️  {result.zip_name}: Pipeline had issues")
        
        logger.info(f"   Duration: {result.duration}")
    
    return results

def print_summary(results: List[PipelineTestResult]):
    """Print comprehensive test summary."""
    
    print(f"\n{'='*80}")
    print(f"📊 PIPELINE TEST SUMMARY")
    print(f"{'='*80}")
    
    total_files = len(results)
    successful_files = sum(1 for r in results if r.overall_success())
    
    print(f"📈 Overall Results:")
    print(f"   • Total files tested: {total_files}")
    print(f"   • Fully successful: {successful_files}")
    print(f"   • Had issues: {total_files - successful_files}")
    print(f"   • Success rate: {(successful_files/total_files*100):.1f}%")
    
    # Stage breakdown
    analyzer_success = sum(1 for r in results if r.analyzer_success)
    drive_success = sum(1 for r in results if r.drive_success)
    notion_success = sum(1 for r in results if r.notion_success)
    
    print(f"\n📋 Stage Results:")
    print(f"   • Analyzer: {analyzer_success}/{total_files} ({(analyzer_success/total_files*100):.1f}%)")
    print(f"   • Drive Upload: {drive_success}/{total_files} ({(drive_success/total_files*100):.1f}%)")
    print(f"   • Notion Entry: {notion_success}/{total_files} ({(notion_success/total_files*100):.1f}%)")
    
    # Individual results
    print(f"\n📄 Individual Results:")
    for i, result in enumerate(results, 1):
        status = "✅" if result.overall_success() else "❌"
        print(f"   {i:2d}. {status} {result.zip_name}")
        print(f"       Duration: {result.duration}")
        
        if result.notion_url:
            print(f"       Notion: {result.notion_url}")
        
        if not result.overall_success():
            if result.analyzer_error:
                print(f"       Analyzer Error: {result.analyzer_error}")
            if result.drive_error:
                print(f"       Drive Error: {result.drive_error}")
            if result.notion_error:
                print(f"       Notion Error: {result.notion_error}")
    
    print(f"\n🎯 Test completed at {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}")

def validate_company_configuration(company: str) -> Dict[str, str]:
    """
    Validate and get company-specific configuration from .env file.
    
    Args:
        company: Company name (e.g., "COPASA", "SANEAGO")
        
    Returns:
        Dict with drive_folder_id and notion_database_id
        
    Raises:
        ValueError: If company configuration is missing
    """
    # Get company-specific configuration
    drive_env_var = f"{company.upper()}_GDRIVE_FOLDER_ID"
    notion_env_var = f"{company.upper()}_NOTION_DB_ID"
    
    drive_folder_id = os.getenv(drive_env_var)
    notion_database_id = os.getenv(notion_env_var)
    
    print(f"🔍 Company Configuration Check for {company}:")
    print(f"   📁 Drive folder ({drive_env_var}): {drive_folder_id}")
    print(f"   🗃️  Notion database ({notion_env_var}): {notion_database_id}")
    
    # Validate configuration exists
    missing_config = []
    if not drive_folder_id:
        missing_config.append(drive_env_var)
    if not notion_database_id:
        missing_config.append(notion_env_var)
    
    if missing_config:
        raise ValueError(f"Missing company configuration in .env file: {missing_config}")
    
    return {
        "drive_folder_id": drive_folder_id,
        "notion_database_id": notion_database_id,
        "drive_env_var": drive_env_var,
        "notion_env_var": notion_env_var
    }

def main():
    """Main function with user interaction."""
    
    print("🧪 Complete Pipeline Test - Company-Aware Configuration")
    print("=" * 60)
    
    # Get company name
    print("\n🏢 Enter company name (e.g., SANEAGO, COPASA, SANEPAR):")
    company = input("Company: ").strip().upper()
    
    if not company:
        print("❌ Company name is required!")
        return
    
    # Validate company configuration
    try:
        config = validate_company_configuration(company)
        print(f"✅ Company configuration validated!")
    except ValueError as e:
        print(f"❌ Configuration error: {e}")
        print(f"\n💡 Available companies in .env:")
        # Show available companies
        available_companies = set()
        for key in os.environ.keys():
            if key.endswith('_GDRIVE_FOLDER_ID'):
                company_name = key.replace('_GDRIVE_FOLDER_ID', '')
                available_companies.add(company_name)
        
        for available in sorted(available_companies):
            drive_id = os.getenv(f"{available}_GDRIVE_FOLDER_ID")
            notion_id = os.getenv(f"{available}_NOTION_DB_ID")
            status = "✅" if (drive_id and notion_id) else "⚠️ "
            print(f"   {status} {available}")
        return
    
    # Get ZIP file paths
    print(f"\n📦 Enter ZIP file path(s) for {company}:")
    print("   • For single file: paste the full path")
    print("   • For multiple files: paste paths separated by commas")
    print("   • Example: /path/to/file1.zip,/path/to/file2.zip")
    
    zip_input = input("ZIP path(s): ").strip()
    
    if not zip_input:
        print("❌ At least one ZIP path is required!")
        return
    
    # Parse ZIP paths
    zip_paths = [path.strip() for path in zip_input.split(',')]
    
    # Validate ZIP files exist
    valid_paths = []
    for zip_path in zip_paths:
        if not os.path.exists(zip_path):
            print(f"⚠️  File not found: {zip_path}")
        elif not zip_path.lower().endswith('.zip'):
            print(f"⚠️  Not a ZIP file: {zip_path}")
        else:
            valid_paths.append(zip_path)
            print(f"✅ Found: {Path(zip_path).name}")
    
    if not valid_paths:
        print("❌ No valid ZIP files found!")
        return
    
    # Create output directory
    output_base_dir = f"pipeline_test_results_{company}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    Path(output_base_dir).mkdir(exist_ok=True)
    
    print(f"\n🚀 Starting pipeline test...")
    print(f"   Company: {company}")
    print(f"   Files: {len(valid_paths)}")
    print(f"   Output: {output_base_dir}")
    print(f"   Drive folder: {config['drive_folder_id']}")
    print(f"   Notion database: {config['notion_database_id']}")
    
    # Run the test
    try:
        if len(valid_paths) == 1:
            results = [asyncio.run(test_single_zip(valid_paths[0], company, output_base_dir))]
        else:
            results = asyncio.run(test_multiple_zips(valid_paths, company, output_base_dir))
        
        # Print summary with configuration info
        print_summary(results)
        
        # Print configuration summary
        print(f"\n🔧 Configuration Used:")
        print(f"   📁 {config['drive_env_var']}: {config['drive_folder_id']}")
        print(f"   🗃️  {config['notion_env_var']}: {config['notion_database_id']}")
        
    except KeyboardInterrupt:
        print("\n❌ Test interrupted by user")
    except Exception as e:
        print(f"\n❌ Test failed: {str(e)}")
        import traceback
        traceback.print_exc()

if __name__ == "__main__":
    # Check if running with command line arguments
    if len(sys.argv) > 1:
        # Direct execution mode for testing
        # Test configuration for batch processing
        test_configs = [
            {
                "company": "SANEPAR",
                "zip_paths": [
                    "/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/sanepar/zip_files/SANEPAR_25_AQUIS_DE_SAIS_E_REAGENTES_1.zip",
                    "/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/sanepar/zip_files/SANEPAR_25_AQUIS_DE_SAIS_E_REAGENTES_2.zip"
                ]
            },
            {
                "company": "SANEAGO", 
                "zip_paths": [
                    "/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/saneago/zip_files/Saneago_17170-2022.zip"
                ]
            }
        ]
        
        # Multi-company batch test: Mix SANEPAR and SANEAGO files
        # Note: This will test SANEPAR first, then we'll run SANEAGO separately
        # since each test needs company-specific configuration
        
        # Test 1: SANEPAR batch (2 files)
        company = "SANEPAR"
        zip_paths = [
            "/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/sanepar/zip_files/SANEPAR_25_AQUIS_DE_SAIS_E_REAGENTES_1.zip",
            "/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/sanepar/zip_files/SANEPAR_25_AQUIS_DE_SAIS_E_REAGENTES_2.zip"
        ]
        
        # Validate files exist
        valid_paths = []
        for zip_path in zip_paths:
            if os.path.exists(zip_path):
                valid_paths.append(zip_path)
                print(f"✅ Found: {Path(zip_path).name}")
            else:
                print(f"❌ Not found: {zip_path}")
        
        if valid_paths:
            # Validate company configuration
            try:
                config = validate_company_configuration(company)
                print(f"✅ Company configuration validated!")
                
                # Create output directory
                output_base_dir = f"pipeline_test_results_{company}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
                Path(output_base_dir).mkdir(exist_ok=True)
                
                print(f"\n🚀 Starting batch test with {len(valid_paths)} files...")
                
                # Run the test
                results = asyncio.run(test_multiple_zips(valid_paths, company, output_base_dir))
                print_summary(results)
                
            except Exception as e:
                print(f"❌ Test failed: {str(e)}")
                import traceback
                traceback.print_exc()
    else:
        main()