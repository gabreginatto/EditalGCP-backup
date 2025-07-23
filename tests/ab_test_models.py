#!/usr/bin/env python3
"""
A/B Testing Framework for Gemini Model Comparison
EditalGCP - Compare Gemini 2.0 Flash vs 2.5 Flash-Lite

Usage:
    python ab_test_models.py --webhook compesa-tubos
    python ab_test_models.py --webhook sanepar-medidores
    python ab_test_models.py --webhook copasa-default
"""

import os
import sys
import asyncio
import argparse
import logging
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

# Add project root to path
sys.path.append(os.path.dirname(os.path.abspath(__file__)))

from config.app_config import get_company_config, SUPPORTED_COMPANIES
from handlers import COMPANY_HANDLER_MAP
from analyzers.llm_backend import LLMBackend

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("ABTest")

class ModelComparisonTester:
    """A/B Testing framework for comparing Gemini models"""
    
    def __init__(self, webhook_id: str):
        self.webhook_id = webhook_id
        self.company_id, self.keyword_type = self._parse_webhook_id(webhook_id)
        self.test_dir = Path(f"./ab_test_results/{webhook_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        self.test_dir.mkdir(parents=True, exist_ok=True)
        
        # Model configurations
        self.models = {
            "gemini_2_0_flash": "gemini-2.0-flash-001",
            "gemini_2_5_flash_lite": "gemini-2.5-flash-lite-preview-06-17"  # Correct preview ID
        }
        
        logger.info(f"Initialized A/B test for webhook: {webhook_id}")
        logger.info(f"Company: {self.company_id}, Keyword Type: {self.keyword_type}")
        logger.info(f"Test results will be saved to: {self.test_dir}")
    
    def _parse_webhook_id(self, webhook_id: str) -> Tuple[str, str]:
        """Parse webhook ID to extract company and keyword type"""
        parts = webhook_id.upper().split('-')
        
        if len(parts) == 1:
            # Single company (e.g., "copasa")
            company_id = parts[0]
            keyword_type = "DEFAULT"
        elif len(parts) >= 2:
            # Company with specific type (e.g., "compesa-tubos", "sanepar-medidores")
            company_id = parts[0]
            keyword_type = parts[1].upper()
        else:
            raise ValueError(f"Invalid webhook ID format: {webhook_id}")
        
        # Validate company exists
        if company_id not in SUPPORTED_COMPANIES:
            raise ValueError(f"Unknown company: {company_id}. Available: {SUPPORTED_COMPANIES}")
        
        # Validate keyword type (extracted from config)
        KEYWORD_TYPES = {
            "TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
            "MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
            "POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
            "DEFAULT": ["edital", "licitacao"]
        }
        
        if keyword_type not in KEYWORD_TYPES:
            available = list(KEYWORD_TYPES.keys())
            raise ValueError(f"Unknown keyword type: {keyword_type}. Available: {available}")
        
        return company_id, keyword_type
    
    async def test_model_availability(self) -> Dict[str, bool]:
        """Test which models are available in Vertex AI"""
        logger.info("Testing model availability...")
        availability = {}
        
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
        location = os.getenv("VERTEX_AI_LOCATION", "us-central1")
        
        for model_name, model_id in self.models.items():
            try:
                logger.info(f"Testing {model_name} ({model_id})...")
                backend = LLMBackend(project_id, location, model_id)
                
                if await backend.initialize():
                    # Test with a simple prompt
                    test_result = await backend._analyze_with_gemini(
                        "Say 'test successful' if you can process this.", 
                        "default"
                    )
                    availability[model_name] = "test successful" in test_result.lower()
                    logger.info(f"✅ {model_name} is available")
                else:
                    availability[model_name] = False
                    logger.warning(f"❌ {model_name} failed to initialize")
                    
            except Exception as e:
                availability[model_name] = False
                logger.error(f"❌ {model_name} error: {e}")
        
        return availability
    
    async def run_handler_for_2_tenders(self) -> List[str]:
        """Run the handler and get exactly 2 tenders' ZIP files"""
        logger.info(f"Running handler for company: {self.company_id}")
        
        # Map company-keyword to handler function
        handler_key = f"{self.company_id}-{self.keyword_type}"
        if handler_key not in COMPANY_HANDLER_MAP:
            raise ValueError(f"No handler found for: {handler_key}. Available: {list(COMPANY_HANDLER_MAP.keys())}")
        
        handler_module_name = COMPANY_HANDLER_MAP[handler_key]
        
        # Import the handler module and get the run_handler function
        import importlib
        handler_module = importlib.import_module(handler_module_name)
        handler_func = handler_module.run_handler
        
        # Get keywords for this type
        KEYWORD_TYPES = {
            "TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
            "MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
            "POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
            "DEFAULT": ["edital", "licitacao"]
        }
        keywords = KEYWORD_TYPES[self.keyword_type]
        
        # Create output directory for handler
        handler_output_dir = self.test_dir / "handler_output"
        handler_output_dir.mkdir(exist_ok=True)
        
        # Get company config using the new function-based approach
        company_config = get_company_config(self.company_id)
        notion_db_id = company_config.get("notion_database_id")
        
        try:
            # Run handler - this should download and process tenders
            logger.info(f"Calling handler with keywords: {keywords}")
            results = await asyncio.to_thread(
                handler_func,
                self.company_id,
                str(handler_output_dir),
                keywords,
                notion_db_id
            )
            
            # Find ZIP files in the handler output directory (may be in subdirectories)
            zip_files = list(handler_output_dir.glob("**/archives/*.zip"))
            
            if len(zip_files) == 0:
                # Also check downloads directory as fallback
                zip_files = list(handler_output_dir.glob("**/downloads/*.zip"))
            
            if len(zip_files) == 0:
                # Check any ZIP files in the entire output tree
                zip_files = list(handler_output_dir.glob("**/*.zip"))
            
            if len(zip_files) == 0:
                raise FileNotFoundError("No ZIP files found in archives directory")
            
            # Take only the first 2 ZIP files
            selected_zips = zip_files[:2]
            logger.info(f"Found {len(zip_files)} ZIP files, selected first 2:")
            
            for i, zip_file in enumerate(selected_zips):
                size_mb = zip_file.stat().st_size / (1024 * 1024)
                logger.info(f"  {i+1}. {zip_file.name} ({size_mb:.2f} MB)")
            
            return [str(zip_file) for zip_file in selected_zips]
            
        except Exception as e:
            logger.error(f"Handler execution failed: {e}")
            raise
    
    async def analyze_with_model(self, zip_path: str, model_name: str, model_id: str) -> Dict[str, Any]:
        """Analyze a ZIP file with a specific model"""
        logger.info(f"Analyzing {Path(zip_path).name} with {model_name}")
        
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
        location = os.getenv("VERTEX_AI_LOCATION", "us-central1")
        
        try:
            # Import the analyzer
            from analyzers import analyze_zip
            
            # Temporarily modify the model ID in the analyzer
            original_model = None
            analyzer_file = Path("analyzers/__init__.py")
            
            # Read current content
            with open(analyzer_file, 'r') as f:
                content = f.read()
            
            # Replace model ID
            modified_content = content.replace(
                'model_id = "gemini-2.0-flash-001"',
                f'model_id = "{model_id}"'
            )
            
            # Write temporary modified version
            with open(analyzer_file, 'w') as f:
                f.write(modified_content)
            
            try:
                # Run analysis
                start_time = datetime.now()
                result_md_path = analyze_zip(zip_path, self.company_id)
                end_time = datetime.now()
                
                analysis_time = (end_time - start_time).total_seconds()
                
                # Read the generated markdown
                with open(result_md_path, 'r', encoding='utf-8') as f:
                    analysis_content = f.read()
                
                return {
                    "model_name": model_name,
                    "model_id": model_id,
                    "zip_file": Path(zip_path).name,
                    "analysis_time_seconds": analysis_time,
                    "result_md_path": result_md_path,
                    "analysis_content": analysis_content,
                    "analysis_length_chars": len(analysis_content),
                    "success": True
                }
                
            finally:
                # Restore original content
                with open(analyzer_file, 'w') as f:
                    f.write(content)
            
        except Exception as e:
            logger.error(f"Analysis failed for {model_name}: {e}")
            return {
                "model_name": model_name,
                "model_id": model_id,
                "zip_file": Path(zip_path).name,
                "error": str(e),
                "success": False
            }
    
    def generate_comparison_files(self, results: List[Dict[str, Any]]) -> None:
        """Generate markdown files for human comparison"""
        logger.info("Generating comparison markdown files...")
        
        # Group results by ZIP file
        zip_files = {}
        for result in results:
            if result["success"]:
                zip_name = result["zip_file"]
                if zip_name not in zip_files:
                    zip_files[zip_name] = {}
                zip_files[zip_name][result["model_name"]] = result
        
        # Generate individual analysis files
        for zip_name, models in zip_files.items():
            for model_name, result in models.items():
                # Create individual analysis file
                filename = f"{zip_name.replace('.zip', '')}_{model_name}.md"
                filepath = self.test_dir / filename
                
                with open(filepath, 'w', encoding='utf-8') as f:
                    f.write(f"# Analysis: {zip_name}\n")
                    f.write(f"**Model:** {result['model_name']} ({result['model_id']})\n")
                    f.write(f"**Analysis Time:** {result['analysis_time_seconds']:.2f} seconds\n")
                    f.write(f"**Content Length:** {result['analysis_length_chars']:,} characters\n")
                    f.write(f"**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
                    f.write("---\n\n")
                    f.write(result['analysis_content'])
                
                logger.info(f"Generated: {filename}")
        
        # Generate comparison summary
        self.generate_summary_report(results, zip_files)
    
    def generate_summary_report(self, results: List[Dict[str, Any]], zip_files: Dict[str, Dict[str, Dict]]) -> None:
        """Generate a summary comparison report"""
        summary_path = self.test_dir / "comparison_summary.md"
        
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(f"# Model Comparison Summary\n\n")
            f.write(f"**Test Configuration:**\n")
            f.write(f"- Webhook ID: `{self.webhook_id}`\n")
            f.write(f"- Company: `{self.company_id}`\n")
            f.write(f"- Keyword Type: `{self.keyword_type}`\n")
            KEYWORD_TYPES = {
                "TUBOS": ["polietileno", "tubo", "PEAD", "conexões", "tubulação"],
                "MEDIDORES": ["medidor", "hidrômetro", "hidrometro"],
                "POLIMEROS": ["polímero", "\\bPAM\\b", "acrilamida"],
                "DEFAULT": ["edital", "licitacao"]
            }
            f.write(f"- Keywords: `{KEYWORD_TYPES[self.keyword_type]}`\n")
            f.write(f"- Test Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            f.write(f"## Performance Summary\n\n")
            f.write(f"| ZIP File | Model | Analysis Time | Content Length | Status |\n")
            f.write(f"|----------|-------|---------------|----------------|--------|\n")
            
            for result in results:
                if result["success"]:
                    f.write(f"| {result['zip_file']} | {result['model_name']} | "
                           f"{result['analysis_time_seconds']:.2f}s | "
                           f"{result['analysis_length_chars']:,} chars | ✅ Success |\n")
                else:
                    f.write(f"| {result['zip_file']} | {result['model_name']} | "
                           f"N/A | N/A | ❌ Failed |\n")
            
            f.write(f"\n## Analysis Files Generated\n\n")
            
            for zip_name, models in zip_files.items():
                f.write(f"### {zip_name}\n")
                for model_name in models:
                    filename = f"{zip_name.replace('.zip', '')}_{model_name}.md"
                    f.write(f"- **{model_name}**: `{filename}`\n")
                f.write(f"\n")
            
            f.write(f"## Evaluation Guidelines\n\n")
            f.write(f"For each pair of analysis files, compare:\n\n")
            f.write(f"1. **Accuracy**: How well did each model extract procurement details?\n")
            f.write(f"2. **Completeness**: Did one model miss important information?\n")
            f.write(f"3. **Structure**: How well-organized is the output?\n")
            f.write(f"4. **Speed**: Note the analysis time differences\n")
            f.write(f"5. **Cost Implications**: Consider the length/detail trade-offs\n\n")
            f.write(f"**Recommendation**: Choose the model that provides the best balance of accuracy, speed, and cost for your use case.\n")
        
        logger.info(f"Generated summary report: comparison_summary.md")

async def main():
    parser = argparse.ArgumentParser(description='A/B Test Gemini models for EditalGCP')
    parser.add_argument('--webhook', required=True, 
                       help='Webhook ID (e.g., compesa-tubos, sanepar-medidores, copasa-default)')
    
    args = parser.parse_args()
    
    try:
        # Initialize tester
        tester = ModelComparisonTester(args.webhook)
        
        # Test model availability
        logger.info("=== STEP 1: Testing Model Availability ===")
        availability = await tester.test_model_availability()
        
        available_models = {name: model_id for name, model_id in tester.models.items() 
                           if availability.get(name, False)}
        
        if not available_models:
            logger.error("No models are available! Check your Vertex AI configuration.")
            return
        
        logger.info(f"Available models: {list(available_models.keys())}")
        
        # Run handler to get ZIP files
        logger.info("=== STEP 2: Running Handler to Get ZIP Files ===")
        zip_files = await tester.run_handler_for_2_tenders()
        
        # Analyze each ZIP with each available model
        logger.info("=== STEP 3: Analyzing ZIP Files with Each Model ===")
        results = []
        
        for zip_path in zip_files:
            for model_name, model_id in available_models.items():
                result = await tester.analyze_with_model(zip_path, model_name, model_id)
                results.append(result)
        
        # Generate comparison files
        logger.info("=== STEP 4: Generating Comparison Files ===")
        tester.generate_comparison_files(results)
        
        # Final summary
        logger.info("=== A/B TEST COMPLETED ===")
        logger.info(f"Results saved to: {tester.test_dir}")
        logger.info(f"Total ZIP files analyzed: {len(zip_files)}")
        logger.info(f"Total analyses performed: {len([r for r in results if r['success']])}")
        logger.info("Review the generated markdown files for comparison!")
        
    except Exception as e:
        logger.error(f"A/B test failed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())