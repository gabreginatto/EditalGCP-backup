#!/usr/bin/env python3
"""
Ultimate Test - Full Pipeline Test for EditalGCP
Tests the complete workflow: Handler → Analyzer → Google Drive → Notion
"""
import os
import sys
import json
import logging
import argparse
import subprocess
import traceback
from datetime import datetime
from pathlib import Path
from typing import List, Dict, Any, Optional
from dotenv import load_dotenv

# Add project root to path
project_root = Path(__file__).parent
sys.path.insert(0, str(project_root))

# Import project modules
from handlers import COMPANY_HANDLER_MAP
from analyzers import analyze_zip
from utils.gdrive_utils import initialize_gdrive_service, upload_process_outputs, GDriveError
from utils.notion_utils import initialize_notion_client, create_notion_entry, NotionAPIError
from utils.common_utils import create_temp_run_dir, cleanup_temp_dir, CommonUtilsError
from config.app_config import get_company_config, SUPPORTED_COMPANIES


class UltimateTest:
    """Orchestrates the complete EditalGCP pipeline test"""
    
    def __init__(self, company_id: str, keywords: List[str], base_output_dir: str = None):
        """
        Initialize the ultimate test
        
        Args:
            company_id: Company identifier (e.g., 'COPASA', 'SANEAGO')
            keywords: List of keywords for tender search
            base_output_dir: Base directory for test outputs
        """
        self.company_id = company_id.upper()
        self.keywords = keywords
        self.base_output_dir = base_output_dir or "/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests"
        
        # Create company-specific test directory
        self.test_dir = Path(self.base_output_dir) / self.company_id.lower()
        self.test_dir.mkdir(parents=True, exist_ok=True)
        
        # Setup logging
        self.setup_logging()
        
        # Load environment variables
        load_dotenv()
        
        # Validate company
        if self.company_id not in SUPPORTED_COMPANIES:
            raise ValueError(f"Unsupported company: {self.company_id}. Supported: {SUPPORTED_COMPANIES}")
        
        # Get company configuration
        self.company_config = get_company_config(self.company_id)
        self.logger.info(f"Initialized test for {self.company_id} with keywords: {keywords}")
    
    def setup_logging(self):
        """Setup comprehensive logging"""
        log_file = self.test_dir / f"ultimate_test_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
        
        # Create formatter
        formatter = logging.Formatter(
            '%(asctime)s - %(name)s - %(levelname)s - %(message)s',
            datefmt='%Y-%m-%d %H:%M:%S'
        )
        
        # File handler
        file_handler = logging.FileHandler(log_file)
        file_handler.setFormatter(formatter)
        
        # Console handler
        console_handler = logging.StreamHandler()
        console_handler.setFormatter(formatter)
        
        # Setup logger
        self.logger = logging.getLogger('UltimateTest')
        self.logger.setLevel(logging.INFO)
        self.logger.addHandler(file_handler)
        self.logger.addHandler(console_handler)
    
    def run_handler(self) -> List[Dict[str, Any]]:
        """
        Execute the company-specific handler
        
        Returns:
            List of tender dictionaries with downloaded files
        """
        self.logger.info(f"🚀 Starting handler execution for {self.company_id}")
        
        # Create handler output directory
        handler_output = self.test_dir / "handler_output"
        handler_output.mkdir(exist_ok=True)
        
        # Get Notion database ID from environment
        notion_db_id = os.getenv(f"{self.company_id}_NOTION_DB_ID")
        if not notion_db_id:
            self.logger.warning(f"No Notion database ID found for {self.company_id}")
        
        try:
            # Check if handler exists
            if self.company_id not in COMPANY_HANDLER_MAP:
                raise ValueError(f"No handler found for {self.company_id}")
            
            # Build command to run handler via dispatcher
            cmd = [
                sys.executable, "-m", "handlers",
                "--company-id", self.company_id,
                "--output-dir", str(handler_output),
                "--keywords"
            ] + self.keywords
            
            if notion_db_id:
                cmd.extend(["--notion-db-id", notion_db_id])
            
            self.logger.info(f"Running command: {' '.join(cmd)}")
            
            # Execute handler
            result = subprocess.run(
                cmd,
                capture_output=True,
                text=True,
                check=True
            )
            
            self.logger.info(f"Handler stdout:\n{result.stdout}")
            if result.stderr:
                self.logger.warning(f"Handler stderr:\n{result.stderr}")
            
            # Parse handler results - look for JSON in the output
            output_lines = result.stdout.strip().split('\n')
            json_output = None
            
            # The handler prints JSON to stdout - find the JSON line
            for line in reversed(output_lines):  # Check from end as JSON is printed last
                line = line.strip()
                if line.startswith('{') and line.endswith('}'):
                    try:
                        json_output = json.loads(line)
                        break
                    except json.JSONDecodeError:
                        continue
            
            if not json_output:
                self.logger.error("No JSON output found from handler")
                return []
            
            # Extract tender results from JSON
            if not json_output.get('success'):
                self.logger.error(f"Handler failed: {json_output.get('error_message')}")
                return []
            
            tender_results = json_output.get('new_tenders_processed', [])
            
            self.logger.info(f"✅ Handler completed. Found {len(tender_results)} tenders")
            
            # Copy downloaded files to test directory
            for tender in tender_results:
                if 'downloaded_zip_path' in tender:
                    # Handle relative paths from handler
                    zip_path = tender['downloaded_zip_path']
                    if not os.path.isabs(zip_path):
                        # Make it absolute by joining with handler output dir
                        zip_path = os.path.join(str(handler_output), zip_path)
                    
                    if os.path.exists(zip_path):
                        # Copy to test directory
                        import shutil
                        dest_path = self.test_dir / Path(zip_path).name
                        shutil.copy2(zip_path, dest_path)
                        tender['test_zip_path'] = str(dest_path)
                        tender['original_zip_path'] = zip_path
                        self.logger.info(f"Copied ZIP to: {dest_path}")
                    else:
                        self.logger.warning(f"ZIP file not found: {zip_path}")
            
            return tender_results
            
        except subprocess.CalledProcessError as e:
            self.logger.error(f"Handler execution failed: {e}")
            self.logger.error(f"stdout: {e.stdout}")
            self.logger.error(f"stderr: {e.stderr}")
            raise
        except Exception as e:
            self.logger.error(f"Handler error: {e}")
            self.logger.error(traceback.format_exc())
            raise
    
    def analyze_tenders(self, tender_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Run analyzer on downloaded tender files
        
        Args:
            tender_results: List of tender dictionaries from handler
            
        Returns:
            Updated tender results with analysis paths
        """
        self.logger.info(f"🔍 Starting analysis for {len(tender_results)} tenders")
        self.logger.info(f"📊 Analysis will process tenders sequentially due to resource constraints")
        
        analysis_output = self.test_dir / "analysis_output"
        analysis_output.mkdir(exist_ok=True)
        
        for i, tender in enumerate(tender_results):
            tender_id = tender.get('tender_id', 'unknown')
            self.logger.info(f"\n{'='*60}")
            self.logger.info(f"📋 ANALYZING TENDER {i+1}/{len(tender_results)}: {tender_id}")
            self.logger.info(f"{'='*60}")
            
            try:
                zip_path = tender.get('test_zip_path') or tender.get('downloaded_zip_path')
                if not zip_path or not os.path.exists(zip_path):
                    self.logger.warning(f"❌ No ZIP file found for tender {tender_id}")
                    continue
                
                # Log ZIP file details
                zip_size_mb = os.path.getsize(zip_path) / (1024 * 1024)
                self.logger.info(f"📦 ZIP File: {os.path.basename(zip_path)} ({zip_size_mb:.2f} MB)")
                self.logger.info(f"📁 Full Path: {zip_path}")
                
                # Start analysis with timing
                import time
                start_time = time.time()
                self.logger.info(f"🚀 Starting Vertex AI analysis...")
                self.logger.info(f"⏰ Analysis started at: {datetime.now().strftime('%H:%M:%S')}")
                
                # Run analyzer
                analysis_result = analyze_zip(zip_path, self.company_id)
                
                end_time = time.time()
                analysis_duration = end_time - start_time
                self.logger.info(f"⏱️  Analysis completed in {analysis_duration:.1f} seconds")
                
                self.logger.info(f"🔍 Analyzer returned: {type(analysis_result)}")
                if isinstance(analysis_result, str):
                    self.logger.info(f"📄 Result path: {analysis_result}")
                    self.logger.info(f"✅ File exists: {os.path.exists(analysis_result)}")
                
                if analysis_result and isinstance(analysis_result, str) and os.path.exists(analysis_result):
                    # Copy analysis to test directory
                    import shutil
                    analysis_filename = f"{tender_id.replace('/', '_')}_analysis.md"
                    dest_analysis = analysis_output / analysis_filename
                    
                    # Log file size and content preview
                    original_size = os.path.getsize(analysis_result) / 1024
                    self.logger.info(f"📄 Analysis file size: {original_size:.1f} KB")
                    
                    shutil.copy2(analysis_result, dest_analysis)
                    tender['analysis_path'] = str(dest_analysis)
                    tender['original_analysis_path'] = analysis_result
                    tender['analysis_duration'] = analysis_duration
                    
                    # Preview the analysis content
                    try:
                        with open(analysis_result, 'r', encoding='utf-8') as f:
                            content_preview = f.read(500)  # First 500 chars
                        self.logger.info(f"📖 Analysis preview: {content_preview[:200]}...")
                    except Exception as e:
                        self.logger.warning(f"Could not preview analysis content: {e}")
                    
                    self.logger.info(f"✅ Analysis saved to: {dest_analysis}")
                    
                elif analysis_result and isinstance(analysis_result, dict) and 'markdown_path' in analysis_result:
                    # Handle dict format with markdown_path
                    analysis_filename = f"{tender_id.replace('/', '_')}_analysis.md"
                    dest_analysis = analysis_output / analysis_filename
                    
                    if os.path.exists(analysis_result['markdown_path']):
                        import shutil
                        shutil.copy2(analysis_result['markdown_path'], dest_analysis)
                        tender['analysis_path'] = str(dest_analysis)
                        tender['analysis_result'] = analysis_result
                        tender['analysis_duration'] = analysis_duration
                        self.logger.info(f"✅ Analysis saved to: {dest_analysis}")
                    else:
                        self.logger.warning(f"❌ Analysis file not found: {analysis_result['markdown_path']}")
                else:
                    self.logger.warning(f"❌ No valid analysis result for tender {tender_id}")
                    self.logger.warning(f"   Result type: {type(analysis_result)}")
                    self.logger.warning(f"   Result value: {str(analysis_result)[:200]}")
                    
            except Exception as e:
                end_time = time.time()
                analysis_duration = end_time - start_time if 'start_time' in locals() else 0
                self.logger.error(f"❌ Analysis failed for tender {tender_id} after {analysis_duration:.1f}s")
                self.logger.error(f"   Error: {str(e)}")
                self.logger.error(f"   Traceback: {traceback.format_exc()}")
                tender['analysis_error'] = str(e)
                tender['analysis_duration'] = analysis_duration
        
        # Summary
        successful = len([t for t in tender_results if 'analysis_path' in t])
        failed = len([t for t in tender_results if 'analysis_error' in t])
        total_time = sum([t.get('analysis_duration', 0) for t in tender_results])
        
        self.logger.info(f"\n📊 ANALYSIS SUMMARY:")
        self.logger.info(f"   ✅ Successful: {successful}/{len(tender_results)}")
        self.logger.info(f"   ❌ Failed: {failed}/{len(tender_results)}")
        self.logger.info(f"   ⏱️  Total time: {total_time:.1f} seconds")
        self.logger.info(f"   📈 Average time: {total_time/len(tender_results):.1f} seconds per tender")
        
        return tender_results
    
    def upload_to_gdrive(self, tender_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Upload tender files to Google Drive
        
        Args:
            tender_results: List of tender dictionaries with analysis
            
        Returns:
            Updated tender results with Drive links
        """
        self.logger.info("☁️ Starting Google Drive upload")
        
        try:
            # Get company folder ID
            folder_id = os.getenv(f"{self.company_id}_GDRIVE_FOLDER_ID")
            if not folder_id:
                self.logger.warning(f"No Google Drive folder ID for {self.company_id}, using parent folder")
                folder_id = os.getenv('GDRIVE_PARENT_FOLDER_ID')
            
            for tender in tender_results:
                try:
                    zip_path = tender.get('test_zip_path') or tender.get('downloaded_zip_path')
                    analysis_path = tender.get('analysis_path')
                    
                    if not zip_path:
                        self.logger.warning(f"No ZIP path for tender {tender.get('tender_id')}")
                        continue
                    
                    tender_id = tender.get('tender_id')
                    self.logger.info(f"☁️ Uploading tender {tender_id} to Google Drive")
                    
                    # Extract title from tender for folder naming
                    title = tender.get('title', 'ANALYSIS')
                    if len(title) > 30:
                        title = title[:30]
                    
                    self.logger.info(f"📁 Creating Drive folder for: {title}")
                    self.logger.info(f"📦 ZIP: {os.path.basename(zip_path)}")
                    self.logger.info(f"📄 Analysis: {os.path.basename(analysis_path) if analysis_path else 'None'}")
                    
                    # Only upload if we have both ZIP and analysis
                    if not analysis_path or not os.path.exists(analysis_path):
                        self.logger.warning(f"No analysis markdown for tender {tender.get('tender_id')}, skipping Drive upload")
                        continue
                    
                    # Upload files using the upload_process_outputs function
                    gdrive_result = upload_process_outputs(
                        zip_path=zip_path,
                        md_path=analysis_path,
                        json_path=None,  # No JSON path in our test
                        company_name=self.company_id,
                        process_id=tender.get('tender_id', 'unknown'),
                        title=title,
                        parent_folder_id=folder_id
                    )
                    
                    # Update tender with Drive links
                    tender['gdrive_result'] = gdrive_result
                    tender['gdrive_zip_link'] = gdrive_result.get('zip_link')
                    tender['gdrive_analysis_link'] = gdrive_result.get('md_link')
                    tender['gdrive_folder_id'] = gdrive_result.get('folder_id')
                    tender['gdrive_folder_name'] = gdrive_result.get('folder_name')
                    
                    self.logger.info(f"✅ Uploaded to Drive folder: {gdrive_result.get('folder_name')}")
                    self.logger.info(f"   ZIP Link: {gdrive_result.get('zip_link')}")
                    self.logger.info(f"   Analysis Link: {gdrive_result.get('md_link')}")
                    
                except Exception as e:
                    self.logger.error(f"Drive upload failed for tender {tender.get('tender_id')}: {e}")
                    tender['gdrive_error'] = str(e)
            
        except Exception as e:
            self.logger.error(f"Google Drive setup failed: {e}")
            self.logger.error(traceback.format_exc())
            raise
        
        return tender_results
    
    def create_notion_entries(self, tender_results: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """
        Create Notion entries for analyzed tenders
        
        Args:
            tender_results: List of tender dictionaries with analysis and Drive links
            
        Returns:
            Updated tender results with Notion URLs
        """
        self.logger.info("📝 Creating Notion entries")
        
        # Get Notion database ID
        notion_db_id = os.getenv(f"{self.company_id}_NOTION_DB_ID")
        if not notion_db_id:
            self.logger.warning(f"No Notion database ID for {self.company_id}, skipping Notion creation")
            return tender_results
        
        for tender in tender_results:
            try:
                # Skip if no analysis
                if 'analysis_path' not in tender:
                    self.logger.warning(f"No analysis for tender {tender.get('tender_id')}, skipping Notion")
                    continue
                
                tender_id = tender.get('tender_id')
                self.logger.info(f"📝 Creating Notion entry for {tender_id}")
                self.logger.info(f"🗄️  Database: {notion_db_id}")
                self.logger.info(f"📄 Analysis: {tender.get('analysis_path', 'None')}")
                self.logger.info(f"🔗 Drive ZIP: {tender.get('gdrive_zip_link', 'None')}")
                self.logger.info(f"🔗 Drive Analysis: {tender.get('gdrive_analysis_link', 'None')}")
                
                # Create Notion entry using the utility function
                notion_result = create_notion_entry(
                    md_path=tender['analysis_path'],
                    zip_link=tender.get('gdrive_zip_link', ''),
                    md_link=tender.get('gdrive_analysis_link', ''),
                    source_url=tender.get('source_url', ''),
                    company_name=self.company_id,
                    database_id=notion_db_id
                )
                
                tender['notion_url'] = notion_result.get('notion_url')
                tender['notion_page_id'] = notion_result.get('page_id')
                tender['notion_fields'] = notion_result.get('fields')
                tender['notion_resumo_ai'] = notion_result.get('resumo_ai')
                
                if notion_result.get('status') == 'SUCCESS':
                    self.logger.info(f"✅ Created Notion page: {notion_result.get('notion_url')}")
                else:
                    self.logger.warning(f"⚠️ Notion creation had issues: {notion_result.get('log')}")
                
            except Exception as e:
                self.logger.error(f"Notion creation failed for tender {tender.get('tender_id')}: {e}")
                tender['notion_error'] = str(e)
        
        return tender_results
    
    def save_results(self, tender_results: List[Dict[str, Any]]):
        """Save final results to JSON file"""
        results_file = self.test_dir / f"test_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
        
        with open(results_file, 'w', encoding='utf-8') as f:
            json.dump(tender_results, f, indent=2, ensure_ascii=False)
        
        self.logger.info(f"📄 Results saved to: {results_file}")
    
    def generate_summary(self, tender_results: List[Dict[str, Any]]):
        """Generate a summary of the test results"""
        summary_file = self.test_dir / f"test_summary_{datetime.now().strftime('%Y%m%d_%H%M%S')}.md"
        
        with open(summary_file, 'w', encoding='utf-8') as f:
            f.write(f"# Ultimate Test Summary - {self.company_id}\n\n")
            f.write(f"**Date:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"**Keywords:** {', '.join(self.keywords)}\n")
            f.write(f"**Total Tenders:** {len(tender_results)}\n\n")
            
            f.write("## Results\n\n")
            
            for i, tender in enumerate(tender_results, 1):
                f.write(f"### {i}. {tender.get('tender_id', 'Unknown')}\n")
                f.write(f"- **Title:** {tender.get('title', 'N/A')}\n")
                f.write(f"- **Source:** {tender.get('source_url', 'N/A')}\n")
                f.write(f"- **ZIP Downloaded:** {'✅' if tender.get('test_zip_path') else '❌'}\n")
                f.write(f"- **Analysis Complete:** {'✅' if tender.get('analysis_path') else '❌'}\n")
                f.write(f"- **Drive Upload:** {'✅' if tender.get('gdrive_zip_link') else '❌'}\n")
                f.write(f"- **Notion Entry:** {'✅' if tender.get('notion_url') else '❌'}\n")
                
                if tender.get('notion_url'):
                    f.write(f"- **Notion Page:** {tender['notion_url']}\n")
                
                # Add any errors
                for error_key in ['analysis_error', 'gdrive_error', 'notion_error']:
                    if error_key in tender:
                        f.write(f"- **{error_key.replace('_', ' ').title()}:** {tender[error_key]}\n")
                
                f.write("\n")
        
        self.logger.info(f"📊 Summary saved to: {summary_file}")
        
        # Print summary to console
        with open(summary_file, 'r') as f:
            print("\n" + "="*80)
            print(f.read())
            print("="*80 + "\n")
    
    def run(self):
        """Execute the complete test pipeline"""
        self.logger.info("="*80)
        self.logger.info(f"🎯 STARTING ULTIMATE TEST FOR {self.company_id}")
        self.logger.info(f"Keywords: {self.keywords}")
        self.logger.info(f"Output Directory: {self.test_dir}")
        self.logger.info("="*80)
        
        try:
            # Step 1: Run Handler
            self.logger.info("\n📥 STEP 1: Running Handler")
            tender_results = self.run_handler()
            
            if not tender_results:
                self.logger.warning("No tenders found by handler. Exiting.")
                return
            
            # Step 2: Analyze Tenders
            self.logger.info(f"\n🔍 STEP 2: Analyzing {len(tender_results)} Tenders")
            tender_results = self.analyze_tenders(tender_results)
            
            # Step 3: Upload to Google Drive
            self.logger.info("\n☁️ STEP 3: Uploading to Google Drive")
            tender_results = self.upload_to_gdrive(tender_results)
            
            # Step 4: Create Notion Entries
            self.logger.info("\n📝 STEP 4: Creating Notion Entries")
            tender_results = self.create_notion_entries(tender_results)
            
            # Save results and generate summary
            self.save_results(tender_results)
            self.generate_summary(tender_results)
            
            self.logger.info("\n✅ ULTIMATE TEST COMPLETED SUCCESSFULLY!")
            
        except Exception as e:
            self.logger.error(f"\n❌ ULTIMATE TEST FAILED: {e}")
            self.logger.error(traceback.format_exc())
            raise


def main():
    """Main entry point for the ultimate test"""
    parser = argparse.ArgumentParser(
        description="Ultimate Test - Run complete EditalGCP pipeline for a company"
    )
    parser.add_argument(
        "--company-id",
        required=True,
        choices=SUPPORTED_COMPANIES,
        help="Company ID to test"
    )
    parser.add_argument(
        "--keywords",
        nargs="+",
        required=True,
        help="Keywords to search for"
    )
    parser.add_argument(
        "--output-dir",
        help="Base output directory (default: handler_tests)"
    )
    
    args = parser.parse_args()
    
    # Create and run test
    test = UltimateTest(
        company_id=args.company_id,
        keywords=args.keywords,
        base_output_dir=args.output_dir
    )
    
    test.run()


if __name__ == "__main__":
    main()