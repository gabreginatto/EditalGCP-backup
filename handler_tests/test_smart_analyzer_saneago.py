#!/usr/bin/env python3
"""
Test script for EditalAnalyzer Smart - SANEAGO ZIP File Analysis
1. Runs SANEAGO handler to download ZIP files with 'reagentes' keyword
2. Tests the smart analyzer with downloaded SANEAGO ZIP files
"""
import os
import sys
import asyncio
import logging
import json
import subprocess
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Add analyzers directory to path
sys.path.append('/Users/gabrielreginatto/Desktop/Code/EditalGCP/analyzers')

# Import the enhanced smart analyzer with multi-pass analysis
from edital_analyzer import EditalAnalyzer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/saneago/test_smart_analyzer_saneago.log')
    ]
)
logger = logging.getLogger(__name__)

class SmartAnalyzerTesterSANEAGO:
    def __init__(self):
        """Initialize the tester with SANEAGO-specific configuration."""
        # Load environment variables
        load_dotenv('/Users/gabrielreginatto/Desktop/Code/EditalGCP/.env')
        
        self.project_id = os.getenv('GOOGLE_CLOUD_PROJECT_ID')
        self.location = os.getenv('VERTEX_AI_LOCATION', 'us-central1')
        self.model_id = 'gemini-2.0-flash-001'
        self.company_name = 'SANEAGO'
        self.test_keywords = ['reagentes']  # SANEAGO specific keywords
        
        # Set up Google credentials
        credentials_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        if credentials_path:
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = credentials_path
        
        # Test directories - SANEAGO specific
        self.zip_dir = '/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/saneago/zip_files'
        self.output_dir = '/Users/gabrielreginatto/Desktop/Code/EditalGCP/handler_tests/saneago/output'
        self.json_output_dir = os.path.join(self.output_dir, 'json_outputs')
        
        # Create output directories
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.json_output_dir, exist_ok=True)
        
        logger.info(f"Initialized {self.company_name} tester with project: {self.project_id}")
        logger.info(f"Keywords: {', '.join(self.test_keywords)}")
        logger.info(f"Output directory: {self.output_dir}")
    
    def get_zip_files(self):
        """Get list of ZIP files to test."""
        zip_files = []
        if os.path.exists(self.zip_dir):
            for file in os.listdir(self.zip_dir):
                if file.endswith('.zip'):
                    zip_files.append(os.path.join(self.zip_dir, file))
        
        zip_files.sort()  # Sort for consistent processing order
        logger.info(f"Found {len(zip_files)} ZIP files to test")
        for zip_file in zip_files:
            logger.info(f"  - {os.path.basename(zip_file)}")
        
        return zip_files
    
    async def test_single_zip(self, zip_path: str, analyzer: EditalAnalyzer):
        """
        Test a single ZIP file with the smart analyzer.
        
        Args:
            zip_path: Path to the ZIP file
            analyzer: Initialized analyzer instance
            
        Returns:
            Dict with test results
        """
        zip_name = os.path.basename(zip_path)
        logger.info(f"\n{'='*60}")
        logger.info(f"🧪 Testing {self.company_name} ZIP: {zip_name}")
        logger.info(f"📁 Size: {os.path.getsize(zip_path) / (1024*1024):.1f} MB")
        logger.info(f"🔍 Keywords: {', '.join(self.test_keywords)}")
        logger.info(f"{'='*60}")
        
        start_time = datetime.now()
        
        try:
            # Analyze the ZIP file
            result = await analyzer.analyze_file(zip_path)
            
            end_time = datetime.now()
            processing_time = (end_time - start_time).total_seconds()
            
            # Extract results
            success = result.get('success', False)
            analysis_text = result.get('analysis_text', '')
            
            # Save markdown analysis
            md_filename = f"{self.company_name}_{os.path.splitext(zip_name)[0]}_smart_analysis.md"
            md_path = os.path.join(self.output_dir, md_filename)
            
            if analysis_text:
                with open(md_path, 'w', encoding='utf-8') as f:
                    f.write(f"# 📊 {self.company_name} SMART ANALYZER TEST RESULTS\n\n")
                    f.write(f"**Company:** {self.company_name}\n")
                    f.write(f"**Keywords:** {', '.join(self.test_keywords)}\n")
                    f.write(f"**ZIP File:** {zip_name}\n")
                    f.write(f"**Processing Time:** {processing_time:.2f} seconds\n")
                    f.write(f"**Success:** {success}\n")
                    f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                    f.write("---\n\n")
                    f.write(analysis_text)
                
                logger.info(f"✅ Saved markdown analysis: {md_filename}")
            
            # Save JSON data if available
            json_data = None
            if hasattr(analyzer, '_last_parsed_json') and analyzer._last_parsed_json:
                json_data = analyzer._last_parsed_json
                json_filename = f"{self.company_name}_{os.path.splitext(zip_name)[0]}_smart_data.json"
                json_path = os.path.join(self.json_output_dir, json_filename)
                
                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(json_data, f, indent=2, ensure_ascii=False)
                
                logger.info(f"✅ Saved JSON data: {json_filename}")
            
            # Check for keyword matches in analysis
            keyword_matches = []
            if analysis_text:
                for keyword in self.test_keywords:
                    if keyword.lower() in analysis_text.lower():
                        keyword_matches.append(keyword)
            
            # Log statistics
            if success:
                logger.info(f"✅ Analysis completed successfully in {processing_time:.2f}s")
                
                if keyword_matches:
                    logger.info(f"🎯 Keyword matches found: {', '.join(keyword_matches)}")
                else:
                    logger.info(f"⚠️  No keyword matches found for: {', '.join(self.test_keywords)}")
                
                # Try to extract some stats from the result
                if 'extracted_files' in result:
                    logger.info(f"📁 Extracted files: {result['extracted_files']}")
                if 'successful_analyses' in result:
                    logger.info(f"📊 Successful analyses: {result['successful_analyses']}")
                
                # Extract lote count from JSON if available
                if json_data and json_data.get('lotes'):
                    total_items = sum(len(lote.get('items', [])) for lote in json_data['lotes'])
                    logger.info(f"📦 Lotes found: {len(json_data['lotes'])}")
                    logger.info(f"📋 Total items: {total_items}")
                    
                    if json_data.get('estimated_total_value'):
                        logger.info(f"💰 Estimated value: {json_data['estimated_total_value']}")
            else:
                logger.error(f"❌ Analysis failed: {result.get('error', 'Unknown error')}")
            
            return {
                'company': self.company_name,
                'keywords': self.test_keywords,
                'keyword_matches': keyword_matches,
                'zip_name': zip_name,
                'success': success,
                'processing_time': processing_time,
                'file_size_mb': os.path.getsize(zip_path) / (1024*1024),
                'md_file': md_path if analysis_text else None,
                'json_file': json_path if json_data else None,
                'extracted_files': result.get('extracted_files', 0),
                'successful_analyses': result.get('successful_analyses', 0),
                'lotes_count': len(json_data.get('lotes', [])) if json_data else 0,
                'total_items': sum(len(lote.get('items', [])) for lote in json_data.get('lotes', [])) if json_data else 0,
                'error': result.get('error') if not success else None
            }
            
        except Exception as e:
            end_time = datetime.now()
            processing_time = (end_time - start_time).total_seconds()
            
            logger.error(f"❌ Exception during analysis: {str(e)}")
            logger.error(f"⏱️  Failed after {processing_time:.2f}s")
            
            return {
                'company': self.company_name,
                'keywords': self.test_keywords,
                'keyword_matches': [],
                'zip_name': zip_name,
                'success': False,
                'processing_time': processing_time,
                'file_size_mb': os.path.getsize(zip_path) / (1024*1024),
                'error': str(e),
                'extracted_files': 0,
                'successful_analyses': 0,
                'lotes_count': 0,
                'total_items': 0
            }
    
    def run_handler_download(self):
        """Run SANEAGO handler to download ZIP files with reagentes keyword."""
        logger.info("🚀 Step 1: Running SANEAGO handler to download ZIP files")
        logger.info(f"🔍 Searching for keyword: {', '.join(self.test_keywords)}")
        
        # Prepare handler command
        handler_command = [
            'python', '-m', 'handlers',
            '--company-id', 'SANEAGO',
            '--output-dir', self.zip_dir,
            '--keywords'] + self.test_keywords
        
        logger.info(f"📡 Running handler: {' '.join(handler_command)}")
        
        try:
            # Run the handler
            result = subprocess.run(
                handler_command,
                cwd='/Users/gabrielreginatto/Desktop/Code/EditalGCP',
                capture_output=True,
                text=True,
                timeout=300  # 5 minute timeout
            )
            
            if result.returncode == 0:
                logger.info("✅ Handler completed successfully")
                logger.info(f"📤 Handler output: {result.stdout.strip()}")
                
                # Parse JSON output if available
                try:
                    # Look for JSON in output
                    output_lines = result.stdout.strip().split('\n')
                    for line in reversed(output_lines):
                        line = line.strip()
                        if line.startswith('{') and line.endswith('}'):
                            handler_result = json.loads(line)
                            if handler_result.get('new_tenders_processed'):
                                tenders = handler_result['new_tenders_processed']
                                logger.info(f"🎯 Downloaded {len(tenders)} ZIP files:")
                                for tender in tenders:
                                    logger.info(f"   - {tender.get('title', 'Unknown')}")
                            break
                except json.JSONDecodeError:
                    logger.warning("⚠️ Could not parse handler JSON output")
                
            else:
                logger.error(f"❌ Handler failed with return code: {result.returncode}")
                logger.error(f"📤 Stderr: {result.stderr.strip()}")
                return False
                
        except subprocess.TimeoutExpired:
            logger.error("❌ Handler timed out after 5 minutes")
            return False
        except Exception as e:
            logger.error(f"❌ Handler execution failed: {e}")
            return False
            
        return True

    async def run_all_tests(self):
        """Test SANEAGO with enhanced analyzer using existing ZIP file."""
        logger.info(f"🚀 Starting {self.company_name} Complete Testing Suite")
        logger.info(f"📂 ZIP files directory: {self.zip_dir}")
        logger.info(f"📄 Output directory: {self.output_dir}")
        logger.info(f"🔍 Target keywords: {', '.join(self.test_keywords)}")
        
        # Check for existing ZIP files first
        zip_files = self.get_zip_files()
        
        if not zip_files:
            logger.info("⚠️ No existing ZIP files found, attempting to run handler...")
            # Step 1: Run handler to download ZIP files
            if not self.run_handler_download():
                logger.error("❌ Handler download failed, cannot proceed with analysis")
                return
            
            # Step 2: Move downloaded files to correct location
            archives_dir = os.path.join(self.zip_dir, 'archives')
            if os.path.exists(archives_dir):
                for file in os.listdir(archives_dir):
                    if file.endswith('.zip'):
                        src = os.path.join(archives_dir, file)
                        dst = os.path.join(self.zip_dir, file)
                        if os.path.exists(src):
                            os.rename(src, dst)
                            logger.info(f"📦 Moved {file} to analysis directory")
            
            # Step 3: Get downloaded ZIP files
            zip_files = self.get_zip_files()
        else:
            logger.info(f"✅ Found {len(zip_files)} existing ZIP files, proceeding with analysis")
        
        if not zip_files:
            logger.error("❌ No ZIP files found after handler execution!")
            logger.info("⚠️ Handler may not have found any matching tenders")
            return
        
        logger.info(f"\n🔬 Step 3: Analyzing {len(zip_files)} downloaded ZIP files")
        
        # Initialize analyzer
        logger.info("🔧 Initializing Smart Analyzer...")
        analyzer = EditalAnalyzer(
            project_id=self.project_id,
            location=self.location,
            model_id=self.model_id,
            output_dir=self.output_dir
        )
        
        if not await analyzer.initialize():
            logger.error("❌ Failed to initialize analyzer!")
            return
        
        logger.info("✅ Analyzer initialized successfully")
        
        # Run tests
        all_results = []
        total_start_time = datetime.now()
        
        for i, zip_path in enumerate(zip_files, 1):
            logger.info(f"\n🧪 Analysis {i}/{len(zip_files)}")
            result = await self.test_single_zip(zip_path, analyzer)
            all_results.append(result)
        
        total_end_time = datetime.now()
        total_time = (total_end_time - total_start_time).total_seconds()
        
        # Generate summary report
        await self.generate_summary_report(all_results, total_time)
        
        logger.info(f"\n🎉 Complete {self.company_name} test suite finished in {total_time:.2f}s")
        logger.info(f"📦 Handler downloaded {len(zip_files)} files")
        
        # Summary of results
        successful_analyses = sum(1 for r in all_results if r['success'])
        keyword_matches = sum(1 for r in all_results if r['success'] and r['keyword_matches'])
        
        logger.info(f"📊 Analysis success rate: {successful_analyses}/{len(zip_files)}")
        logger.info(f"🎯 Keyword '{', '.join(self.test_keywords)}' found in: {keyword_matches}/{successful_analyses} analyses")
        
        return all_results
    
    async def generate_summary_report(self, results, total_time):
        """Generate a summary report of all test results."""
        logger.info(f"📊 Generating {self.company_name} summary report...")
        
        summary_path = os.path.join(self.output_dir, f'{self.company_name}_SMART_ANALYZER_SUMMARY.md')
        
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(f"# 📊 {self.company_name} SMART ANALYZER TEST SUMMARY\n\n")
            f.write(f"**Company:** {self.company_name}\n")
            f.write(f"**Target Keywords:** {', '.join(self.test_keywords)}\n")
            f.write(f"**Test Date:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"**Total Files Tested:** {len(results)}\n")
            f.write(f"**Total Processing Time:** {total_time:.2f} seconds\n")
            f.write(f"**Average Time per File:** {total_time/len(results):.2f} seconds\n\n")
            
            # Success statistics
            successful = sum(1 for r in results if r['success'])
            f.write(f"**Success Rate:** {successful}/{len(results)} ({successful/len(results)*100:.1f}%)\n\n")
            
            # Keyword match statistics
            keyword_results = [r for r in results if r['success'] and r['keyword_matches']]
            f.write(f"**Keyword Match Rate:** {len(keyword_results)}/{successful if successful > 0 else 1} successful analyses ({len(keyword_results)/(successful if successful > 0 else 1)*100:.1f}%)\n\n")
            
            # Table of results
            f.write("## 📋 DETAILED RESULTS\n\n")
            f.write("| ZIP File | Success | Time (s) | Size (MB) | Files | Analyses | Lotes | Items | Keywords Found | Error |\n")
            f.write("|----------|---------|----------|-----------|--------|----------|-------|-------|----------------|-------|\n")
            
            for result in results:
                status = "✅" if result['success'] else "❌"
                keywords_found = ', '.join(result['keyword_matches']) if result['keyword_matches'] else 'None'
                error = result.get('error', '')[:50] + "..." if result.get('error') and len(result.get('error', '')) > 50 else result.get('error', '')
                
                f.write(f"| {result['zip_name']} | {status} | {result['processing_time']:.1f} | "
                       f"{result['file_size_mb']:.1f} | {result['extracted_files']} | "
                       f"{result['successful_analyses']} | {result['lotes_count']} | "
                       f"{result['total_items']} | {keywords_found} | {error} |\n")
            
            f.write("\n## 📈 PERFORMANCE ANALYSIS\n\n")
            
            if successful > 0:
                successful_results = [r for r in results if r['success']]
                avg_time = sum(r['processing_time'] for r in successful_results) / len(successful_results)
                total_files = sum(r['extracted_files'] for r in successful_results)
                total_lotes = sum(r['lotes_count'] for r in successful_results)
                total_items = sum(r['total_items'] for r in successful_results)
                
                f.write(f"- **Average Processing Time:** {avg_time:.2f} seconds\n")
                f.write(f"- **Total Files Extracted:** {total_files}\n")
                f.write(f"- **Total Lotes Found:** {total_lotes}\n")
                f.write(f"- **Total Items Analyzed:** {total_items}\n")
                f.write(f"- **Files per Second:** {total_files/sum(r['processing_time'] for r in successful_results):.2f}\n")
            
            # Keyword analysis
            if keyword_results:
                f.write(f"\n## 🎯 KEYWORD ANALYSIS\n\n")
                f.write(f"Files with '{', '.join(self.test_keywords)}' keywords found:\n")
                for result in keyword_results:
                    f.write(f"- **{result['zip_name']}**: {', '.join(result['keyword_matches'])}\n")
            
            # Failed analyses
            failed_results = [r for r in results if not r['success']]
            if failed_results:
                f.write("\n## ❌ FAILED ANALYSES\n\n")
                for result in failed_results:
                    f.write(f"### {result['zip_name']}\n")
                    f.write(f"**Error:** {result.get('error', 'Unknown error')}\n")
                    f.write(f"**Processing Time:** {result['processing_time']:.2f} seconds\n\n")
            
            f.write("\n## 📁 OUTPUT FILES\n\n")
            f.write("### Markdown Analysis Files\n")
            for result in results:
                if result.get('md_file'):
                    f.write(f"- `{os.path.basename(result['md_file'])}`\n")
            
            f.write("\n### JSON Data Files\n")
            for result in results:
                if result.get('json_file'):
                    f.write(f"- `{os.path.basename(result['json_file'])}`\n")
            
            f.write(f"\n---\n*Generated by {self.company_name} Smart Analyzer Tester - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n")
        
        logger.info(f"✅ Summary report saved: {summary_path}")

async def main():
    """Main function to run the SANEAGO tests."""
    tester = SmartAnalyzerTesterSANEAGO()
    
    try:
        results = await tester.run_all_tests()
        
        if results:
            successful = sum(1 for r in results if r['success'])
            keyword_matches = sum(1 for r in results if r['success'] and r['keyword_matches'])
            logger.info(f"\n🎯 FINAL SANEAGO RESULTS:")
            logger.info(f"   ✅ Successful: {successful}/{len(results)}")
            logger.info(f"   🎯 Keyword matches: {keyword_matches}/{successful}")
            logger.info(f"   ⏱️  Total time: {sum(r['processing_time'] for r in results):.2f}s")
            logger.info(f"   📊 Total lotes: {sum(r['lotes_count'] for r in results)}")
            logger.info(f"   📋 Total items: {sum(r['total_items'] for r in results)}")
        
    except Exception as e:
        logger.error(f"❌ SANEAGO test execution failed: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())

if __name__ == "__main__":
    asyncio.run(main())