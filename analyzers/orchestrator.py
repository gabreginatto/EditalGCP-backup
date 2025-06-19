#!/usr/bin/env python3
"""
Orchestrator module for EditalAnalyzer.

This module provides the main entry point and workflow coordination for the
refactored EditalAnalyzer system, coordinating between extractor, analyzer,
LLM backend, and merger components.
"""

import os
import asyncio
import logging
import tempfile
import shutil
import json
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional, Union

# Import the modular components
from extractor import DocumentExtractor
from llm_backend import LLMBackend
from analyzer import DocumentAnalyzer
from merger import DataMerger
from models import ProcessoReport

logger = logging.getLogger("EditalAnalyzer.Orchestrator")


class EditalAnalyzer:
    """
    Main orchestrator class for edital analysis.
    
    This class coordinates between the different analyzer components to provide
    the same interface as the original monolithic analyzer.
    """
    
    def __init__(self, project_id: str, location: str = "us-central1", model_id: str = "gemini-1.5-flash-002"):
        """Initialize the analyzer with all its components."""
        self.project_id = project_id
        self.location = location
        self.model_id = model_id
        
        # Initialize components
        self.extractor = DocumentExtractor()
        self.llm_backend = LLMBackend(project_id, location, model_id)
        self.merger = DataMerger()
        self.analyzer = DocumentAnalyzer(self.extractor, self.llm_backend, self.merger)
        
        # State tracking
        self.initialized = False
        
        # Configuration
        self.config = {
            "enable_tabular_extraction": True,
            "enable_parallel_processing": True,
            "max_concurrent_analyses": 2,
            "save_json_data": True,
            "save_markdown_reports": True
        }

    async def initialize(self) -> bool:
        """Initialize the analyzer and all its components."""
        if self.initialized:
            return True
        
        logger.info("Initializing EditalAnalyzer components")
        
        try:
            # Initialize LLM backend
            success = await self.llm_backend.initialize()
            if not success:
                logger.error("Failed to initialize LLM backend")
                return False
            
            self.initialized = True
            logger.info("EditalAnalyzer initialization completed successfully")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize EditalAnalyzer: {e}")
            return False

    async def analyze_file(self, file_path: str, output_dir: str = None, debug: bool = False) -> Dict[str, Any]:
        """
        Main entry point for file analysis.
        
        Args:
            file_path: Path to the file to analyze
            output_dir: Directory to save analysis results (optional)
            debug: Enable debug logging
        
        Returns:
            Dictionary containing analysis results
        """
        if not self.initialized:
            raise RuntimeError("Analyzer not initialized. Call initialize() first.")
        
        logger.info(f"Starting analysis of: {file_path}")
        
        if not os.path.exists(file_path):
            logger.error(f"File not found: {file_path}")
            return {"error": f"File not found: {file_path}"}
        
        try:
            file_ext = Path(file_path).suffix.lower()
            
            if file_ext in ['.zip', '.rar']:
                return await self._analyze_archive(file_path, output_dir, debug)
            elif file_ext == '.pdf':
                return await self._analyze_single_pdf(file_path, output_dir, debug)
            else:
                return await self._analyze_other_document(file_path, output_dir, debug)
                
        except Exception as e:
            logger.error(f"Analysis failed for {file_path}: {e}")
            return {"error": str(e), "file_path": file_path}

    async def _analyze_archive(self, archive_path: str, output_dir: str = None, debug: bool = False) -> Dict[str, Any]:
        """Analyze ZIP or RAR archive containing multiple documents."""
        logger.info(f"Analyzing archive: {archive_path}")
        
        # Create temporary extraction directory
        with tempfile.TemporaryDirectory() as temp_dir:
            try:
                # Extract archive
                file_ext = Path(archive_path).suffix.lower()
                if file_ext == '.zip':
                    pdf_files = await self.extractor._extract_zip(archive_path, temp_dir)
                elif file_ext == '.rar':
                    pdf_files = await self.extractor._extract_rar(archive_path, temp_dir)
                else:
                    return {"error": f"Unsupported archive format: {file_ext}"}
                
                if not pdf_files:
                    logger.warning("No PDF files found in archive")
                    return {"error": "No PDF files found in archive"}
                
                logger.info(f"Found {len(pdf_files)} PDF files in archive")
                
                # Filter administrative documents
                substantive_files, admin_files = self.analyzer._filter_administrative_documents(pdf_files)
                
                if debug:
                    logger.info(f"Substantive files: {len(substantive_files)}")
                    logger.info(f"Administrative files: {len(admin_files)}")
                
                # Analyze substantive documents
                analysis_results = []
                if self.config["enable_parallel_processing"] and len(substantive_files) > 1:
                    analysis_results = await self._analyze_files_parallel(substantive_files, debug)
                else:
                    analysis_results = await self._analyze_files_sequential(substantive_files, debug)
                
                # Filter out failed analyses
                valid_results = [r for r in analysis_results if r and not r.get("error") and not r.get("skipped")]
                
                if not valid_results:
                    logger.warning("No valid analysis results found")
                    return {"error": "No valid documents could be analyzed"}
                
                # Merge all results
                merged_data = self.merger._merge_json_data(valid_results, prioritize_tabular=True)
                
                # Generate reports
                markdown_report = self.merger._generate_structured_markdown(merged_data)
                
                # Consolidate analyses if multiple documents
                consolidated_report = markdown_report
                if len(valid_results) > 1:
                    analysis_texts = [self.analyzer._generate_basic_report(result) for result in valid_results]
                    consolidated_report = await self.merger._consolidate_analyses(analysis_texts, self.llm_backend)
                
                # Save results if output directory specified
                if output_dir:
                    await self._save_analysis_results(
                        output_dir, archive_path, merged_data, 
                        consolidated_report, markdown_report
                    )
                
                # Return comprehensive result
                result = {
                    "success": True,
                    "archive_path": archive_path,
                    "files_processed": len(substantive_files),
                    "files_skipped": len(admin_files),
                    "analysis_data": merged_data,
                    "markdown_report": markdown_report,
                    "consolidated_report": consolidated_report,
                    "structured_report": self.analyzer._create_structured_report(merged_data)
                }
                
                return result
                
            except Exception as e:
                logger.error(f"Archive analysis failed: {e}")
                return {"error": str(e), "archive_path": archive_path}

    async def _analyze_single_pdf(self, pdf_path: str, output_dir: str = None, debug: bool = False) -> Dict[str, Any]:
        """Analyze a single PDF file."""
        logger.info(f"Analyzing single PDF: {pdf_path}")
        
        try:
            # Analyze the PDF
            analysis_result = await self.analyzer._analyze_pdf(
                pdf_path, debug=debug, 
                enable_tabular=self.config["enable_tabular_extraction"]
            )
            
            if analysis_result.get("error"):
                return analysis_result
            
            if analysis_result.get("skipped"):
                logger.info("PDF analysis was skipped")
                return analysis_result
            
            # Generate reports
            markdown_report = self.analyzer._generate_markdown_report(analysis_result)
            
            # Save results if output directory specified
            if output_dir:
                await self._save_analysis_results(
                    output_dir, pdf_path, analysis_result, 
                    markdown_report, markdown_report
                )
            
            result = {
                "success": True,
                "file_path": pdf_path,
                "analysis_data": analysis_result,
                "markdown_report": markdown_report,
                "consolidated_report": markdown_report,
                "structured_report": self.analyzer._create_structured_report(analysis_result)
            }
            
            return result
            
        except Exception as e:
            logger.error(f"Single PDF analysis failed: {e}")
            return {"error": str(e), "file_path": pdf_path}

    async def _analyze_other_document(self, file_path: str, output_dir: str = None, debug: bool = False) -> Dict[str, Any]:
        """Analyze non-PDF documents (DOCX, Excel, etc.)."""
        logger.info(f"Analyzing document: {file_path}")
        
        try:
            file_ext = Path(file_path).suffix.lower()
            
            if file_ext in ['.xlsx', '.xls']:
                # Use tabular extraction for Excel files
                tabular_result = await self.extractor._extract_tabular_data_specialized(file_path)
                if tabular_result and not tabular_result.get("error"):
                    analysis_result = await self.analyzer._convert_tabular_to_analysis_format(tabular_result)
                else:
                    return {"error": "Failed to extract data from Excel file"}
            
            elif file_ext == '.docx':
                # Extract text and analyze
                text = await self.extractor._extract_text(file_path)
                if not text:
                    return {"error": "Failed to extract text from DOCX file"}
                analysis_result = await self.analyzer._analyze_single_document(text)
            
            else:
                return {"error": f"Unsupported file format: {file_ext}"}
            
            # Generate reports
            markdown_report = self.analyzer._generate_markdown_report(analysis_result)
            
            # Save results if output directory specified
            if output_dir:
                await self._save_analysis_results(
                    output_dir, file_path, analysis_result, 
                    markdown_report, markdown_report
                )
            
            result = {
                "success": True,
                "file_path": file_path,
                "analysis_data": analysis_result,
                "markdown_report": markdown_report,
                "consolidated_report": markdown_report,
                "structured_report": self.analyzer._create_structured_report(analysis_result)
            }
            
            return result
            
        except Exception as e:
            logger.error(f"Document analysis failed: {e}")
            return {"error": str(e), "file_path": file_path}

    async def _analyze_files_parallel(self, file_paths: List[str], debug: bool = False) -> List[Dict[str, Any]]:
        """Analyze multiple files in parallel with concurrency control."""
        logger.info(f"Starting parallel analysis of {len(file_paths)} files")
        
        semaphore = asyncio.Semaphore(self.config["max_concurrent_analyses"])
        
        async def analyze_with_semaphore(file_path: str) -> Dict[str, Any]:
            async with semaphore:
                logger.info(f"Starting analysis: {Path(file_path).name}")
                result = await self.analyzer._analyze_pdf(
                    file_path, debug=debug,
                    enable_tabular=self.config["enable_tabular_extraction"]
                )
                logger.info(f"Completed analysis: {Path(file_path).name}")
                return result
        
        # Execute all analyses concurrently
        tasks = [analyze_with_semaphore(file_path) for file_path in file_paths]
        results = await asyncio.gather(*tasks, return_exceptions=True)
        
        # Handle exceptions
        processed_results = []
        for i, result in enumerate(results):
            if isinstance(result, Exception):
                logger.error(f"Analysis failed for {file_paths[i]}: {result}")
                processed_results.append({"error": str(result), "file_path": file_paths[i]})
            else:
                processed_results.append(result)
        
        logger.info(f"Parallel analysis completed: {len(processed_results)} results")
        return processed_results

    async def _analyze_files_sequential(self, file_paths: List[str], debug: bool = False) -> List[Dict[str, Any]]:
        """Analyze multiple files sequentially."""
        logger.info(f"Starting sequential analysis of {len(file_paths)} files")
        
        results = []
        for i, file_path in enumerate(file_paths):
            logger.info(f"Analyzing file {i+1}/{len(file_paths)}: {Path(file_path).name}")
            
            try:
                result = await self.analyzer._analyze_pdf(
                    file_path, debug=debug,
                    enable_tabular=self.config["enable_tabular_extraction"]
                )
                results.append(result)
            except Exception as e:
                logger.error(f"Analysis failed for {file_path}: {e}")
                results.append({"error": str(e), "file_path": file_path})
        
        logger.info(f"Sequential analysis completed: {len(results)} results")
        return results

    async def _save_analysis_results(
        self, 
        output_dir: str, 
        source_path: str, 
        analysis_data: Dict[str, Any],
        consolidated_report: str,
        markdown_report: str
    ):
        """Save analysis results to output directory."""
        if not output_dir:
            return
        
        try:
            os.makedirs(output_dir, exist_ok=True)
            
            # Generate base filename
            source_name = Path(source_path).stem
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            base_name = f"{source_name}_{timestamp}"
            
            # Save JSON data
            if self.config["save_json_data"]:
                json_path = os.path.join(output_dir, f"{base_name}_analysis.json")
                await self._save_json_data(json_path, analysis_data)
            
            # Save markdown reports
            if self.config["save_markdown_reports"]:
                # Consolidated report
                consolidated_path = os.path.join(output_dir, f"{base_name}_consolidated.md")
                await self._save_file_sync(consolidated_path, consolidated_report)
                
                # Detailed markdown
                markdown_path = os.path.join(output_dir, f"{base_name}_detailed.md")
                await self._save_file_sync(markdown_path, markdown_report)
            
            logger.info(f"Analysis results saved to: {output_dir}")
            
        except Exception as e:
            logger.error(f"Failed to save analysis results: {e}")

    async def _save_json_data(self, file_path: str, data: Dict[str, Any]):
        """Save analysis data as JSON."""
        try:
            def save_sync():
                with open(file_path, 'w', encoding='utf-8') as f:
                    json.dump(data, f, ensure_ascii=False, indent=2)
            
            await asyncio.get_event_loop().run_in_executor(None, save_sync)
            logger.info(f"JSON data saved to: {file_path}")
            
        except Exception as e:
            logger.error(f"Failed to save JSON data: {e}")

    def _save_file_sync(self, file_path: str, content: str):
        """Save file content synchronously."""
        try:
            with open(file_path, 'w', encoding='utf-8') as f:
                f.write(content)
            logger.info(f"File saved: {file_path}")
        except Exception as e:
            logger.error(f"Failed to save file {file_path}: {e}")

    async def _save_file_async(self, file_path: str, content: str):
        """Save file content asynchronously."""
        await asyncio.get_event_loop().run_in_executor(
            None, self._save_file_sync, file_path, content
        )

    def configure(self, **kwargs):
        """Update analyzer configuration."""
        for key, value in kwargs.items():
            if key in self.config:
                self.config[key] = value
                logger.info(f"Configuration updated: {key} = {value}")
            else:
                logger.warning(f"Unknown configuration key: {key}")

    def get_config(self) -> Dict[str, Any]:
        """Get current configuration."""
        return self.config.copy()

    def get_component_info(self) -> Dict[str, Any]:
        """Get information about all components."""
        return {
            "orchestrator": {
                "initialized": self.initialized,
                "config": self.config
            },
            "llm_backend": self.llm_backend.get_model_info(),
            "extractor": {
                "supported_extensions": list(self.extractor.supported_extensions)
            },
            "analyzer": {
                "config": self.analyzer.config
            }
        }

    def get_analysis_stats(self, analysis_data: Dict[str, Any]) -> Dict[str, Any]:
        """Get statistics about analysis results."""
        return self.analyzer.get_analysis_stats(analysis_data)

    # Legacy compatibility methods
    async def analyze_pdf(self, pdf_path: str, debug: bool = False) -> Dict[str, Any]:
        """Legacy method for direct PDF analysis."""
        return await self._analyze_single_pdf(pdf_path, debug=debug)

    async def analyze_zip(self, zip_path: str, debug: bool = False) -> Dict[str, Any]:
        """Legacy method for ZIP archive analysis."""
        return await self._analyze_archive(zip_path, debug=debug)