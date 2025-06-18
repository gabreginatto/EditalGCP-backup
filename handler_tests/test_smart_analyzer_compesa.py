#!/usr/bin/env python3
"""
Test script for EditalAnalyzer Smart - COMPESA ZIP File Analysis
Tests the smart analyzer with 6 COMPESA ZIP files and saves results for comparison.
"""
import os
import sys
import asyncio
import logging
import json
from pathlib import Path
from datetime import datetime
from dotenv import load_dotenv

# Add analyzers directory to path
sys.path.append('/Users/gabrielreginatto/Desktop/Code/EditalGCP/analyzers')

# Import the smart analyzer
from edital_analyzer_smarter import EditalAnalyzer

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(),
        logging.FileHandler('/Users/gabrielreginatto/Desktop/Code/EditalGCP/compesa_analysis_debug/test_smart_analyzer.log')
    ]
)
logger = logging.getLogger(__name__)

class SmartAnalyzerTester:
    def __init__(self):
        """Initialize the tester with environment variables."""
        # Load environment variables
        load_dotenv('/Users/gabrielreginatto/Desktop/Code/EditalGCP/.env')
        
        self.project_id = os.getenv('GOOGLE_CLOUD_PROJECT_ID')
        self.location = os.getenv('VERTEX_AI_LOCATION', 'us-central1')
        self.model_id = 'gemini-2.0-flash-001'  # Using latest model as in the smart analyzer
        
        # Set up Google credentials
        credentials_path = os.getenv('GOOGLE_APPLICATION_CREDENTIALS')
        if credentials_path:
            os.environ['GOOGLE_APPLICATION_CREDENTIALS'] = credentials_path
        
        # Test directories
        self.zip_dir = '/Users/gabrielreginatto/Desktop/Code/EditalGCP/compesa_analysis_debug/zip_files'
        self.output_dir = '/Users/gabrielreginatto/Desktop/Code/EditalGCP/compesa_analysis_debug/MD files'
        self.json_output_dir = os.path.join(self.output_dir, 'json_outputs')
        
        # Create output directories
        os.makedirs(self.output_dir, exist_ok=True)
        os.makedirs(self.json_output_dir, exist_ok=True)
        
        logger.info(f"Initialized tester with project: {self.project_id}")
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
        logger.info(f"🧪 Testing ZIP: {zip_name}")
        logger.info(f"📁 Size: {os.path.getsize(zip_path) / (1024*1024):.1f} MB")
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
            md_filename = f"{os.path.splitext(zip_name)[0]}_smart_analysis.md"
            md_path = os.path.join(self.output_dir, md_filename)
            
            if analysis_text:
                with open(md_path, 'w', encoding='utf-8') as f:
                    f.write(f"# 📊 SMART ANALYZER TEST RESULTS\n\n")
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
                json_filename = f"{os.path.splitext(zip_name)[0]}_smart_data.json"
                json_path = os.path.join(self.json_output_dir, json_filename)
                
                with open(json_path, 'w', encoding='utf-8') as f:
                    json.dump(json_data, f, indent=2, ensure_ascii=False)
                
                logger.info(f"✅ Saved JSON data: {json_filename}")
            
            # Log statistics
            if success:
                logger.info(f"✅ Analysis completed successfully in {processing_time:.2f}s")
                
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
    
    async def run_all_tests(self):
        """Run tests on all ZIP files."""
        logger.info("🚀 Starting Smart Analyzer Testing Suite")
        logger.info(f"📂 ZIP files directory: {self.zip_dir}")
        logger.info(f"📄 Output directory: {self.output_dir}")
        
        # Get ZIP files
        zip_files = self.get_zip_files()
        
        if not zip_files:
            logger.error("❌ No ZIP files found to test!")
            return
        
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
            logger.info(f"\n🧪 Test {i}/{len(zip_files)}")
            result = await self.test_single_zip(zip_path, analyzer)
            all_results.append(result)
        
        total_end_time = datetime.now()
        total_time = (total_end_time - total_start_time).total_seconds()
        
        # Generate summary report
        await self.generate_summary_report(all_results, total_time)
        
        logger.info(f"\n🎉 All tests completed in {total_time:.2f}s")
        return all_results
    
    async def generate_summary_report(self, results, total_time):
        """Generate a summary report of all test results."""
        logger.info("📊 Generating summary report...")
        
        summary_path = os.path.join(self.output_dir, 'SMART_ANALYZER_SUMMARY.md')
        
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write("# 📊 SMART ANALYZER TEST SUMMARY\n\n")
            f.write(f"**Test Date:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"**Total Files Tested:** {len(results)}\n")
            f.write(f"**Total Processing Time:** {total_time:.2f} seconds\n")
            f.write(f"**Average Time per File:** {total_time/len(results):.2f} seconds\n\n")
            
            # Success statistics
            successful = sum(1 for r in results if r['success'])
            f.write(f"**Success Rate:** {successful}/{len(results)} ({successful/len(results)*100:.1f}%)\n\n")
            
            # Table of results
            f.write("## 📋 DETAILED RESULTS\n\n")
            f.write("| ZIP File | Success | Time (s) | Size (MB) | Files | Analyses | Lotes | Items | Error |\n")
            f.write("|----------|---------|----------|-----------|--------|----------|-------|-------|---------|\n")
            
            for result in results:
                status = "✅" if result['success'] else "❌"
                error = result.get('error', '')[:50] + "..." if result.get('error') and len(result.get('error', '')) > 50 else result.get('error', '')
                
                f.write(f"| {result['zip_name']} | {status} | {result['processing_time']:.1f} | "
                       f"{result['file_size_mb']:.1f} | {result['extracted_files']} | "
                       f"{result['successful_analyses']} | {result['lotes_count']} | "
                       f"{result['total_items']} | {error} |\n")
            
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
            
            f.write(f"\n---\n*Generated by Smart Analyzer Tester - {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}*\n")
        
        logger.info(f"✅ Summary report saved: {summary_path}")

async def main():
    """Main function to run the tests."""
    tester = SmartAnalyzerTester()
    
    try:
        results = await tester.run_all_tests()
        
        if results:
            successful = sum(1 for r in results if r['success'])
            logger.info(f"\n🎯 FINAL RESULTS:")
            logger.info(f"   ✅ Successful: {successful}/{len(results)}")
            logger.info(f"   ⏱️  Total time: {sum(r['processing_time'] for r in results):.2f}s")
            logger.info(f"   📊 Total lotes: {sum(r['lotes_count'] for r in results)}")
            logger.info(f"   📋 Total items: {sum(r['total_items'] for r in results)}")
        
    except Exception as e:
        logger.error(f"❌ Test execution failed: {str(e)}")
        import traceback
        logger.error(traceback.format_exc())

if __name__ == "__main__":
    asyncio.run(main())