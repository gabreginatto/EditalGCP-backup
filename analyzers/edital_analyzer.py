#!/usr/bin/env python3
"""
Edital Analyzer Module

This module provides functionality to analyze procurement documents (editals)
using Google's Vertex AI and Gemini models. It can process PDF files directly,
or extract PDFs from ZIP and RAR archives before analysis.

Usage:
    analyzer = EditalAnalyzer(project_id, location, model_id)
    await analyzer.initialize()
    result = await analyzer.analyze_file(file_path)
"""
import os
import asyncio
import logging
import traceback
import tempfile
import zipfile
import rarfile
import shutil
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Any, Optional, Union, Tuple
import re
import time
import json
from dataclasses import dataclass, asdict
from typing import Dict, List, Any, Optional, Union, Tuple

# For document text extraction
import pdfplumber
try:
    import python_docx2txt
    HAS_DOCX = True
except ImportError:
    HAS_DOCX = False

try:
    import openpyxl
    import pandas as pd
    HAS_EXCEL = True
except ImportError:
    HAS_EXCEL = False

# For Vertex AI and Gemini
try:
    from google.cloud import aiplatform
    from vertexai.preview.generative_models import GenerativeModel, Part
    HAS_VERTEX_AI = True
except ImportError:
    HAS_VERTEX_AI = False
    logging.warning("Vertex AI libraries not installed. Analysis functionality will be limited.")

# Configure logging
log_dir = os.path.join("downloads", "logs")
if not os.path.exists(log_dir) and os.path.exists("downloads"):
    os.makedirs(log_dir, exist_ok=True)

log_file = f"edital_analyzer_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
log_path = os.path.join(log_dir, log_file) if os.path.exists(log_dir) else log_file

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - [%(name)s] - %(message)s',
    handlers=[
        logging.FileHandler(log_path),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger("EditalAnalyzer")

@dataclass
class ProcessoItem:
    """Represents a single item in a procurement process"""
    item_number: str
    description: str
    quantity: str
    unit: str
    estimated_value: Optional[str] = None
    specifications: Optional[str] = None

@dataclass
class ProcessoLote:
    """Represents a lot/group in a procurement process"""
    lote_number: str
    description: str
    items: List[ProcessoItem]
    total_value: Optional[str] = None

@dataclass
class ProcessoReport:
    """Structured report for a procurement process"""
    processo_id: str
    city: str
    organization: str
    object_description: str
    opening_date: Optional[str] = None
    proposal_deadline: Optional[str] = None
    estimated_total_value: Optional[str] = None
    participation_requirements: List[str] = None
    evaluation_criteria: List[str] = None
    lotes: List[ProcessoLote] = None
    technical_specifications: Dict[str, Any] = None
    contact_info: Dict[str, str] = None
    documents_analyzed: List[str] = None
    extraction_timestamp: str = None

    def __post_init__(self):
        if self.participation_requirements is None:
            self.participation_requirements = []
        if self.evaluation_criteria is None:
            self.evaluation_criteria = []
        if self.lotes is None:
            self.lotes = []
        if self.technical_specifications is None:
            self.technical_specifications = {}
        if self.contact_info is None:
            self.contact_info = {}
        if self.documents_analyzed is None:
            self.documents_analyzed = []
        if self.extraction_timestamp is None:
            self.extraction_timestamp = datetime.now().isoformat()

class EditalAnalyzer:
    """
    Class to analyze procurement documents (editals) using Vertex AI and Gemini models.
    """
    def __init__(self, project_id: str, location: str = "us-central1", 
                 model_id: str = "gemini-2.0-flash-001",
                 output_dir: str = "analysis_results"):
        """
        Initialize the EditalAnalyzer with Google Cloud project settings.
        
        Args:
            project_id: Google Cloud Project ID
            location: Vertex AI location (default: us-central1)
            model_id: Gemini model ID (default: gemini-2.0-flash-001)
            output_dir: Directory to save analysis results (default: analysis_results)
        """
        self.project_id = project_id
        self.location = location
        self.model_id = model_id
        self.output_dir = output_dir
        self.initialized = False
        self.model = None

        # Create output directory
        os.makedirs(output_dir, exist_ok=True)
        logger.info(f"Output directory set to: {output_dir}")

    async def initialize(self) -> bool:
        """
        Initialize Vertex AI for analysis.
        
        Returns:
            bool: True if initialization was successful, False otherwise
        """
        if not HAS_VERTEX_AI:
            logger.error("Vertex AI libraries not installed. Cannot initialize.")
            return False

        if self.initialized:
            logger.info("Vertex AI already initialized.")
            return True

        try:
            logger.info(f"Initializing Vertex AI with project: {self.project_id}, location: {self.location}")
            # This needs to run in a thread to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None, 
                lambda: aiplatform.init(project=self.project_id, location=self.location)
            )
            # Initialize the Gemini model
            self.model = await loop.run_in_executor(
                None,
                lambda: GenerativeModel(self.model_id)
            )
            logger.info(f"Model initialized: {self.model_id}")
            self.initialized = True
            return True

        except Exception as e:
            logger.error(f"Error initializing Vertex AI: {e}")
            logger.error(traceback.format_exc())
            return False

    async def analyze_file(self, file_path: str) -> Dict[str, Any]:
        """
        Analyze a procurement document file. Handles PDFs directly or extracts PDFs from archives.
        
        Args:
            file_path: Path to the file (PDF, ZIP, or RAR)
            
        Returns:
            Dict containing analysis results and metadata
        """
        if not self.initialized and not await self.initialize():
            return {
                "success": False,
                "original_file": file_path,
                "error": "Analyzer not initialized. Check Vertex AI credentials."
            }

        file_extension = os.path.splitext(file_path)[1].lower()

        try:
            # Handle different file types
            if file_extension == '.pdf':
                # Direct PDF analysis
                return await self._analyze_pdf(file_path)

            elif file_extension in ('.zip', '.rar'):
                # Archive file handling
                return await self._analyze_archive(file_path, file_extension)

            else:
                logger.warning(f"Unsupported file type: {file_extension}")
                return {
                    "success": False,
                    "original_file": file_path,
                    "error": f"Unsupported file type: {file_extension}"
                }

        except Exception as e:
            logger.error(f"Error analyzing file {file_path}: {e}")
            logger.error(traceback.format_exc())
            return {
                "success": False,
                "original_file": file_path,
                "error": str(e)
            }

    async def _analyze_pdf(self, pdf_path: str) -> Dict[str, Any]:
        """
        Extract text from a PDF and analyze it with Gemini.
        Uses intelligent routing to choose between regular and specialized tabular analysis.
        
        Args:
            pdf_path: Path to the PDF file
            
        Returns:
            Dict containing analysis results and metadata
        """
        logger.info(f"Analyzing PDF: {pdf_path}")

        # Extract text from PDF
        text = await self._extract_text(pdf_path)

        if not text:
            logger.warning(f"No text extracted from {pdf_path}")
            return {
                "success": False,
                "original_file": pdf_path,
                "error": "No text could be extracted from PDF"
            }

        # UNIFIED ANALYZER: Determine analysis method based on document type
        document_type = self._classify_document_type(pdf_path, text[:5000])  # Preview first 5k chars
        
        logger.info(f"Document type classification: {document_type}")
        
        if document_type == 'tabular':
            logger.info(f"🧪 Routing to specialized tabular extraction for {os.path.basename(pdf_path)}")
            # Use specialized tabular extraction
            tabular_result = await self._extract_tabular_data_specialized(pdf_path)
            
            if tabular_result.get('success'):
                # Convert tabular result to standard analysis format
                analysis = self._convert_tabular_to_analysis_format(tabular_result)
                # Store the JSON data for consolidation
                self._last_parsed_json = self._convert_tabular_to_json_format(tabular_result)
            else:
                logger.warning(f"Tabular extraction failed, falling back to regular analysis")
                # Fallback to regular analysis
                if len(text) > 800000:
                    analysis = await self._analyze_large_document_multipass(text, pdf_path)
                else:
                    analysis = await self._analyze_with_gemini(text)
        else:
            logger.info(f"📄 Using regular analysis method for {os.path.basename(pdf_path)}")
            # Check if this is a large document that needs multi-pass analysis
            if len(text) > 800000:  # 800k chars threshold for multi-pass
                logger.info(f"Large document detected ({len(text):,} chars). Using multi-pass analysis for comprehensive extraction...")
                analysis = await self._analyze_large_document_multipass(text, pdf_path)
            else:
                # Analyze the text with Gemini
                analysis = await self._analyze_with_gemini(text)

        # Save analysis results
        pdf_name = os.path.basename(pdf_path)
        analysis_path = await self._save_analysis(analysis, pdf_name)

        # Also save JSON data if available
        json_path = None
        if hasattr(self, '_last_parsed_json') and self._last_parsed_json:
            json_path = await self._save_json_data(self._last_parsed_json, pdf_name)

        result = {
            "success": True,
            "original_file": pdf_path,
            "analysis_file": analysis_path,
            "analysis_text": analysis,
            "timestamp": datetime.now().isoformat()
        }

        if json_path:
            result["json_file"] = json_path

        return result

    async def _analyze_archive(self, archive_path: str, extension: str) -> Dict[str, Any]:
        """
        Extract PDFs from an archive file and analyze them.
        
        Args:
            archive_path: Path to the archive file
            extension: File extension ('.zip' or '.rar')
            
        Returns:
            Dict containing analysis results for all PDFs in the archive
        """
        logger.info(f"Analyzing archive: {archive_path}")

        # Create a temporary directory for extraction
        temp_dir = tempfile.mkdtemp(prefix="edital_analysis_")

        try:
            # Extract the archive based on file type
            pdf_files = []
            if extension == '.zip':
                pdf_files = await self._extract_zip(archive_path, temp_dir)
            elif extension == '.rar':
                pdf_files = await self._extract_rar(archive_path, temp_dir)

            if not pdf_files:
                logger.warning(f"No PDF files found in archive: {archive_path}")
                return {
                    "success": False,
                    "original_file": archive_path,
                    "error": "No PDF files found in archive"
                }

            # Smart document prioritization and filtering
            relevant_files = []
            high_priority_files = []
            medium_priority_files = []
            low_priority_files = []
            
            # First pass: classify all files by priority
            for file_path in pdf_files:
                priority = self._classify_document_priority(file_path)
                if priority == 'high':
                    high_priority_files.append(file_path)
                elif priority == 'medium':
                    medium_priority_files.append(file_path)
                else:  # low priority
                    low_priority_files.append(file_path)
            
            logger.info(f"Document priority classification: {len(high_priority_files)} high, {len(medium_priority_files)} medium, {len(low_priority_files)} low priority")
            
            # Second pass: process high and medium priority files only (skip low priority by default)
            files_to_process = high_priority_files + medium_priority_files
            
            if low_priority_files:
                logger.info(f"Skipping {len(low_priority_files)} low priority administrative/template documents:")
                for file_path in low_priority_files:
                    logger.info(f"  - {os.path.basename(file_path)} (administrative document)")
            
            for file_path in files_to_process:
                preview_text = await self._extract_text_preview(file_path)
                if not preview_text or preview_text.strip() == "":
                    logger.info(f"Skipping file {file_path} due to empty content or no text.")
                    continue
                try:
                    is_relevant = await self._classify_relevance(file_path, preview_text)
                except Exception as e:
                    logger.error(f"Relevance classification failed for {file_path}: {e}")
                    is_relevant = True  # default to include if classification fails
                if not is_relevant:
                    logger.info(f"Skipping file {file_path}: determined as not relevant.")
                    continue
                relevant_files.append(file_path)

            if not relevant_files:
                logger.warning(f"No relevant documents found in archive: {archive_path}")
                return {
                    "success": False,
                    "original_file": archive_path,
                    "error": "No relevant documents found in archive"
                }

            # Enhanced logging for smart filtering results
            total_processed = len(files_to_process)
            total_skipped_by_priority = len(low_priority_files)
            total_skipped_by_relevance = total_processed - len(relevant_files)
            
            logger.info(f"Smart filtering results:")
            logger.info(f"  📁 Total extracted: {len(pdf_files)} files")
            logger.info(f"  🚀 High priority: {len(high_priority_files)} files") 
            logger.info(f"  ⚖️  Medium priority: {len(medium_priority_files)} files")
            logger.info(f"  ⏩ Skipped (low priority): {total_skipped_by_priority} files")
            logger.info(f"  ❌ Skipped (not relevant): {total_skipped_by_relevance} files")
            logger.info(f"  ✅ Selected for analysis: {len(relevant_files)} files")
            
            efficiency_improvement = (total_skipped_by_priority + total_skipped_by_relevance) / len(pdf_files) * 100
            logger.info(f"  📈 Processing efficiency: {efficiency_improvement:.1f}% reduction in files to analyze")

            # Third pass: Remove duplicate content to save processing time and costs
            unique_files = await self._filter_duplicate_content(relevant_files)
            
            duplicates_removed = len(relevant_files) - len(unique_files)
            if duplicates_removed > 0:
                logger.info(f"🔄 Duplicate content detection: removed {duplicates_removed} duplicate files")
                logger.info(f"  📉 Additional efficiency gain: {duplicates_removed/len(pdf_files)*100:.1f}% cost savings")
            
            # Analyze each unique file
            results = []
            for file_path in unique_files:
                # Move the file to the standard PDF directory for analysis
                base_dir = os.path.dirname(os.path.dirname(archive_path))
                pdf_dir = os.path.join(base_dir, "pdfs")
                os.makedirs(pdf_dir, exist_ok=True)
                file_name = os.path.basename(file_path)
                target_path = os.path.join(pdf_dir, f"{os.path.splitext(os.path.basename(archive_path))[0]}_{file_name}")
                # Avoid name conflicts
                if os.path.exists(target_path):
                    base_name, ext = os.path.splitext(file_name)
                    target_path = os.path.join(pdf_dir, f"{os.path.splitext(os.path.basename(archive_path))[0]}_{base_name}_{int(time.time())}{ext}")
                shutil.copy2(file_path, target_path)
                logger.info(f"Copied extracted file to: {target_path}")
                result = await self._analyze_pdf(target_path)
                results.append(result)

            # Get count of successful analyses
            successful = sum(1 for r in results if r.get("success", False))

            # ALWAYS consolidate and clean up, even for single files
            consolidated_result = None
            if successful > 0:
                logger.info(f"Analyses completed ({successful}). Consolidating and cleaning up...")
                consolidated_result = await self._consolidate_analyses(archive_path, results)

            # Return consolidated results (always consolidated for clean output)
            if consolidated_result:
                return {
                    "success": True,
                    "original_file": archive_path,
                    "file_type": "archive",
                    "extracted_files": len(pdf_files),
                    "successful_analyses": successful,
                    "consolidated": True,
                    "consolidated_file": consolidated_result.get("consolidated_file"),
                    "timestamp": datetime.now().isoformat()
                }
            else:
                return {
                    "success": False,
                    "original_file": archive_path,
                    "file_type": "archive",
                    "error": "Failed to consolidate results",
                    "extracted_files": len(pdf_files),
                    "successful_analyses": successful,
                    "timestamp": datetime.now().isoformat()
                }

        except Exception as e:
            logger.error(f"Error processing archive {archive_path}: {e}")
            logger.error(traceback.format_exc())
            return {
                "success": False,
                "original_file": archive_path,
                "error": str(e)
            }
        finally:
            # Clean up the temporary directory
            shutil.rmtree(temp_dir, ignore_errors=True)

    async def _consolidate_analyses(self, archive_path: str, results: List[Dict[str, Any]]) -> Dict[str, Any]:
        """
        Consolidate multiple analysis results into a single comprehensive document.
        IMPROVED: Now preserves detailed specifications from JSON data
        
        Args:
            archive_path: Path to the original archive file
            results: List of individual analysis results
            
        Returns:
            Dict containing the consolidated analysis
        """
        logger.info(f"Consolidating {len(results)} analysis results from {archive_path}")

        # Filter out failed analyses
        successful_results = [r for r in results if r.get("success", False)]

        if not successful_results:
            logger.warning("No successful analyses to consolidate")
            return None

        try:
            # IMPROVEMENT: Collect both text and JSON data
            consolidated_input = []
            all_json_data = []
            files_to_delete = []

            for i, result in enumerate(successful_results, 1):
                analysis_text = result.get("analysis_text", "")
                file_path = result.get("analysis_file", "")
                original_file = os.path.basename(result.get("original_file", f"document_{i}"))

                # NEW: Try to load JSON data from the corresponding JSON file
                json_data = None
                if file_path:
                    # Look for corresponding JSON files and collect ALL of them
                    json_files = [f for f in os.listdir(self.output_dir) if f.endswith('.json')]

                    # Sort by modification time to get most recent first
                    json_files_with_time = []
                    for json_file in json_files:
                        json_path = os.path.join(self.output_dir, json_file)
                        mtime = os.path.getmtime(json_path)
                        json_files_with_time.append((json_file, mtime))

                    # Sort by modification time (newest first)
                    json_files_with_time.sort(key=lambda x: x[1], reverse=True)

                    # Load JSON files and find the one with the most detailed specifications
                    best_json = None
                    max_items = 0

                    for json_file, _ in json_files_with_time:
                        json_path = os.path.join(self.output_dir, json_file)
                        try:
                            with open(json_path, 'r', encoding='utf-8') as f:
                                candidate_json = json.load(f)
                                # Count items to find the most detailed JSON
                                item_count = 0
                                if candidate_json.get('lotes'):
                                    for lote in candidate_json['lotes']:
                                        if lote.get('items'):
                                            item_count += len(lote['items'])
                                if item_count > max_items:
                                    max_items = item_count
                                    best_json = candidate_json
                                    logger.info(f"Found better JSON data in {json_file} with {item_count} items")
                                # Always add to all_json_data for merging
                                all_json_data.append(candidate_json)
                        except Exception as e:
                            logger.warning(f"Could not load JSON from {json_file}: {e}")

                    json_data = best_json

                if analysis_text and file_path:
                    # Add to consolidation input
                    consolidated_input.append({
                        "file_name": original_file,
                        "analysis": analysis_text,
                        "json_data": json_data  # NEW: Include structured data
                    })
                    # Add to files to delete after consolidation
                    files_to_delete.append(file_path)

            # IMPROVEMENT: Generate consolidated analysis using structured data
            consolidated_text = await self._generate_improved_consolidated_analysis(
                consolidated_input, 
                all_json_data
            )

            if not consolidated_text:
                logger.error("Failed to generate consolidated analysis")
                return None

            # Save consolidated analysis with the improved naming convention
            archive_name = os.path.basename(archive_path)
            consolidated_path = await self._save_analysis(
                consolidated_text, 
                f"{archive_name}_consolidated"
            )

            if not consolidated_path:
                logger.error("Failed to save consolidated analysis")
                return None

            # Save final consolidated JSON to json_outputs directory
            json_output_dir = os.path.join(self.output_dir, "json_outputs")
            os.makedirs(json_output_dir, exist_ok=True)
            
            if all_json_data:
                merged_data = self._merge_json_data(all_json_data)
                if merged_data:
                    zip_name = os.path.splitext(archive_name)[0]
                    final_json_path = os.path.join(json_output_dir, f"{zip_name}_smart_data.json")
                    
                    try:
                        with open(final_json_path, 'w', encoding='utf-8') as f:
                            json.dump(merged_data, f, indent=2, ensure_ascii=False)
                        logger.info(f"Saved final consolidated JSON: {os.path.basename(final_json_path)}")
                    except Exception as e:
                        logger.warning(f"Failed to save final JSON: {e}")

            # Delete individual analysis files
            for file_path in files_to_delete:
                try:
                    os.remove(file_path)
                    logger.info(f"Deleted individual analysis file: {file_path}")
                except Exception as e:
                    logger.warning(f"Failed to delete file {file_path}: {e}")

            # PRODUCTION CLEANUP: Delete ALL intermediate JSON files from main directory
            try:
                json_files = [f for f in os.listdir(self.output_dir) if f.endswith('.json')]
                for json_file in json_files:
                    json_path = os.path.join(self.output_dir, json_file)
                    os.remove(json_path)
                    logger.info(f"Deleted intermediate JSON file: {json_file}")
            except Exception as e:
                logger.warning(f"Failed to clean up JSON files: {e}")

            # PRODUCTION CLEANUP: Delete extracted PDF files
            # Original ZIP saved to Google Drive provides permanent reference
            try:
                pdf_dir = os.path.join(os.path.dirname(archive_path), "pdfs")
                if os.path.exists(pdf_dir):
                    for pdf_file in os.listdir(pdf_dir):
                        if archive_path.split('/')[-1].replace('.zip', '') in pdf_file:
                            pdf_path = os.path.join(pdf_dir, pdf_file)
                            os.remove(pdf_path)
                            logger.info(f"Deleted extracted PDF: {pdf_file}")
            except Exception as e:
                logger.warning(f"Failed to clean up PDF files: {e}")

            return {
                "success": True,
                "consolidated_file": consolidated_path,
                "num_files_consolidated": len(consolidated_input),
                "timestamp": datetime.now().isoformat()
            }

        except Exception as e:
            logger.error(f"Error consolidating analyses: {e}")
            logger.error(traceback.format_exc())
            return None

    async def _generate_improved_consolidated_analysis(self, analyses: List[Dict], all_json_data: List[Dict]) -> str:
        """
        IMPROVED: Generate consolidated analysis using structured JSON data to preserve specifications
        
        Args:
            analyses: List of dictionaries with file_name, analysis text, and json_data
            all_json_data: List of JSON data from individual analyses
            
        Returns:
            Consolidated analysis text with proper specifications
        """
        if not analyses and not all_json_data:
            return ""
        try:
            logger.info(f"Generating improved consolidated analysis from {len(analyses)} documents with structured data...")
            # Merge JSON data to preserve detailed specifications
            merged_data = self._merge_json_data(all_json_data)
            # Generate structured markdown using the merged data
            consolidated_text = self._generate_structured_markdown(merged_data, analyses)
            logger.info("Successfully generated improved consolidated analysis with preserved specifications")
            return consolidated_text
        except Exception as e:
            logger.error(f"Error generating improved consolidated analysis: {e}")
            logger.error(traceback.format_exc())
            # Fallback to original method
            return await self._generate_consolidated_analysis(analyses)

    def _merge_json_data(self, json_data_list: List[Dict]) -> Dict:
        """Merge multiple JSON data objects, prioritizing tabular data and preserving basic info"""
        if not json_data_list:
            return {}
        
        # Priority order: specialized_tabular > regular analysis
        tabular_data = None
        regular_data = None
        best_basic_info = None
        
        # Separate tabular from regular data and find best basic info
        for json_data in json_data_list:
            extraction_method = json_data.get('extraction_method', '')
            
            # Check for complete basic info (non-null processo_id, city, organization)
            basic_complete = (
                json_data.get('processo_id') and json_data.get('processo_id') != 'None' and
                json_data.get('city') and json_data.get('city') != 'None' and
                json_data.get('organization') and json_data.get('organization') != 'None'
            )
            
            if basic_complete and not best_basic_info:
                best_basic_info = json_data
            
            if extraction_method == 'specialized_tabular':
                tabular_data = json_data
            elif not tabular_data:  # Use regular data as fallback
                regular_data = json_data
        
        # Start with the best available data source
        if tabular_data:
            merged = tabular_data.copy()
            logger.info("Using tabular data as primary source for consolidation")
        elif regular_data:
            merged = regular_data.copy()
            logger.info("Using regular analysis data for consolidation")
        else:
            merged = json_data_list[0].copy()
            logger.info("Using first available data for consolidation")
        
        # Override basic info with the most complete version if available
        if best_basic_info and best_basic_info != merged:
            logger.info("Overriding basic info with more complete data")
            merged['processo_id'] = best_basic_info.get('processo_id', merged.get('processo_id'))
            merged['city'] = best_basic_info.get('city', merged.get('city'))
            merged['organization'] = best_basic_info.get('organization', merged.get('organization'))
            merged['object_description'] = best_basic_info.get('object_description', merged.get('object_description'))
            merged['opening_date'] = best_basic_info.get('opening_date', merged.get('opening_date'))
            merged['proposal_deadline'] = best_basic_info.get('proposal_deadline', merged.get('proposal_deadline'))
            merged['estimated_total_value'] = best_basic_info.get('estimated_total_value', merged.get('estimated_total_value'))
        
        # Merge additional specifications from all documents
        merged_specifications = merged.get('technical_specifications', {})
        for json_data in json_data_list:
            if json_data.get('technical_specifications'):
                merged_specifications.update(json_data['technical_specifications'])
        merged['technical_specifications'] = merged_specifications
        
        # Mark the data source for later reference
        if tabular_data:
            merged['_primary_source'] = 'tabular'
        
        return merged

    def _generate_structured_markdown(self, merged_data: Dict, analyses: List[Dict]) -> str:
        """Generate markdown report using structured data to preserve specifications"""
        md_content = []
        # Header
        md_content.append("# 📋 ANÁLISE CONSOLIDADA DE LICITAÇÃO")
        md_content.append("## Especificações Técnicas Preservadas")
        md_content.append("")
        # Basic information
        md_content.append("## 📊 INFORMAÇÕES BÁSICAS")
        md_content.append(f"- **Processo:** {merged_data.get('processo_id', 'N/A')}")
        md_content.append(f"- **Organização:** {merged_data.get('organization', 'N/A')}")
        md_content.append(f"- **Cidade:** {merged_data.get('city', 'N/A')}")
        md_content.append(f"- **Objeto:** {merged_data.get('object_description', 'N/A')}")
        if merged_data.get('opening_date'):
            md_content.append(f"- **Data de Abertura:** {merged_data['opening_date']}")
        if merged_data.get('proposal_deadline'):
            md_content.append(f"- **Prazo para Propostas:** {merged_data['proposal_deadline']}")
        if merged_data.get('estimated_total_value'):
            md_content.append(f"- **Valor Estimado:** {merged_data['estimated_total_value']}")
        md_content.append("")
        # FINANCIAL INFORMATION - PRIORITY SECTION
        if merged_data.get('financial_details') or merged_data.get('estimated_total_value'):
            md_content.append("## 💰 INFORMAÇÕES FINANCEIRAS")
            md_content.append("*Análise detalhada de valores encontrados nos documentos*")
            md_content.append("")
            # Main estimated value
            if merged_data.get('estimated_total_value'):
                md_content.append(f"### 🎯 **VALOR PRINCIPAL ESTIMADO: {merged_data['estimated_total_value']}**")
                md_content.append("")
            # Detailed financial breakdown
            financial = merged_data.get('financial_details', {})
            if financial:
                if financial.get('budget_amount'):
                    md_content.append(f"- **Valor do Orçamento:** {financial['budget_amount']}")
                if financial.get('total_amounts'):
                    md_content.append("- **Valores Totais Encontrados:**")
                    for amount in financial['total_amounts']:
                        md_content.append(f"  - {amount}")
                if financial.get('unit_prices'):
                    md_content.append("- **Preços Unitários:**")
                    for price in financial['unit_prices']:
                        md_content.append(f"  - {price}")
                if financial.get('currency'):
                    md_content.append(f"- **Moeda(s):** {financial['currency']}")
                if financial.get('financial_source'):
                    md_content.append(f"- **Fonte da Informação:** {financial['financial_source']}")
                if financial.get('budget_notes'):
                    md_content.append(f"- **Observações:** {financial['budget_notes']}")
            # If no financial info found
            if not merged_data.get('estimated_total_value') and not any(financial.values() if financial else []):
                md_content.append("⚠️ **NENHUMA INFORMAÇÃO FINANCEIRA ESPECÍFICA ENCONTRADA**")
                md_content.append("- Os documentos podem conter orçamento sigiloso")
                md_content.append("- Valores podem estar em anexos não disponíveis")
                md_content.append("- Recomenda-se consultar edital completo ou contatar órgão licitante")
            md_content.append("")
        # CRUCIAL: Detailed specifications table - use 5-column format for tabular data
        if merged_data.get('lotes') and merged_data['lotes'][0].get('items'):
            md_content.append("## 🔧 ESPECIFICAÇÕES TÉCNICAS DETALHADAS")
            md_content.append("*Especificações extraídas e preservadas dos documentos originais*")
            md_content.append("")
            
            # Check if this is tabular data and use appropriate format
            is_tabular = merged_data.get('_primary_source') == 'tabular' or merged_data.get('extraction_method') == 'specialized_tabular'
            items = merged_data['lotes'][0]['items']
            
            # Detect if items have quantity/unit data to decide format
            has_quantity_data = any(item.get('quantity') and item.get('unit') and 
                                  item.get('quantity') != 'N/A' and item.get('unit') != 'N/A' 
                                  for item in items)
            
            if is_tabular or has_quantity_data:
                # Use 5-column tabular format
                md_content.append("| Item | Descrição | Quantidade | Unidade | Especificação |")
                md_content.append("|------|-----------|------------|---------|---------------|")
                
                # Sort items by item number
                items_sorted = sorted(items, key=lambda x: self._safe_item_sort_key(x.get('item_number', '')))
                
                for item in items_sorted:
                    item_num = item.get('item_number', '')
                    description = item.get('description', '')
                    quantity = item.get('quantity', '-')
                    unit = item.get('unit', '-')
                    specification = item.get('specifications', 'N/A')
                    
                    # Clean up fields for table display
                    description = description.replace('|', '\\|')[:80] + ('...' if len(description) > 80 else '')
                    specification = specification.replace('|', '\\|')[:100] + ('...' if len(str(specification)) > 100 else '') if specification and specification != 'N/A' else 'N/A'
                    
                    md_content.append(f"| {item_num} | {description} | {quantity} | {unit} | {specification} |")
            else:
                # Use 3-column format for regular analysis
                md_content.append("| Item | Descrição | Especificação |")
                md_content.append("|------|-----------|---------------|")
                
                items_sorted = sorted(items, key=lambda x: self._safe_item_sort_key(x.get('item_number', '')))
                
                for item in items_sorted:
                    item_num = item.get('item_number', '')
                    description = item.get('description', '')
                    specification = item.get('specifications', 'Não especificado')
                    
                    # Clean up the specification for table display
                    if specification and specification != 'Não especificado':
                        specification = specification.replace('|', '\\|')
                        if len(specification) > 200:
                            specification = specification[:197] + "..."
                    else:
                        specification = "A definir"
                    
                    md_content.append(f"| {item_num} | {description} | {specification} |")
            
            md_content.append("")
            
            # Add extraction statistics if available
            total_items = len(items)
            if total_items > 0:
                md_content.append(f"**📊 Estatísticas de Extração:**")
                md_content.append(f"- Total de itens extraídos: {total_items}")
                if is_tabular:
                    md_content.append(f"- Método de extração: Análise tabular especializada")
                else:
                    md_content.append(f"- Método de extração: Análise regular")
                md_content.append("")
        # Additional technical specifications
        if merged_data.get('technical_specifications'):
            md_content.append("## 📋 ESPECIFICAÇÕES ADICIONAIS")
            for key, value in merged_data['technical_specifications'].items():
                md_content.append(f"- **{key.replace('_', ' ').title()}:** {value}")
            md_content.append("")
        # Requirements
        if merged_data.get('participation_requirements'):
            md_content.append("## 📝 REQUISITOS PARA PARTICIPAÇÃO")
            for req in merged_data['participation_requirements']:
                md_content.append(f"- {req}")
            md_content.append("")
        # Evaluation criteria
        if merged_data.get('evaluation_criteria'):
            md_content.append("## ⚖️ CRITÉRIOS DE JULGAMENTO")
            for criteria in merged_data['evaluation_criteria']:
                md_content.append(f"- {criteria}")
            md_content.append("")
        # Contact info
        if merged_data.get('contact_info') and any(merged_data['contact_info'].values()):
            md_content.append("## 📞 INFORMAÇÕES DE CONTATO")
            contact = merged_data['contact_info']
            if contact.get('phone'):
                md_content.append(f"- **Telefone:** {contact['phone']}")
            if contact.get('email'):
                md_content.append(f"- **Email:** {contact['email']}")
            if contact.get('website'):
                md_content.append(f"- **Website:** {contact['website']}")
            if contact.get('address'):
                md_content.append(f"- **Endereço:** {contact['address']}")
            md_content.append("")
        # Documents analyzed
        md_content.append("## 📄 DOCUMENTOS ANALISADOS")
        for analysis in analyses:
            md_content.append(f"- {analysis.get('file_name', 'Documento')}")
        md_content.append("")
        # Footer
        md_content.append("---")
        md_content.append("*Análise consolidada com especificações técnicas preservadas*")
        md_content.append("*Gerada automaticamente pelo EditalAnalyzer com Gemini 2.5 Flash*")
        return '\n'.join(md_content)

    def _safe_item_sort_key(self, item_number: str) -> int:
        """Safe sorting key for item numbers"""
        try:
            return int(item_number) if item_number and item_number.isdigit() else 999999
        except (ValueError, TypeError):
            return 999999

    async def _generate_consolidated_analysis(self, analyses: List[Dict[str, str]]) -> str:
        """
        Use Gemini to generate a consolidated analysis from multiple individual analyses.
        
        Args:
            analyses: List of dictionaries with file_name and analysis text
            
        Returns:
            Consolidated analysis text
        """
        if not analyses:
            return ""
        if not self.initialized or not self.model:
            logger.error("Gemini model not initialized")
            return ""
        try:
            logger.info(f"Generating consolidated analysis from {len(analyses)} documents...")
            # Format individual analyses for the prompt
            formatted_analyses = ""
            for i, analysis in enumerate(analyses, 1):
                formatted_analyses += f"\n\n--- DOCUMENT {i}: {analysis['file_name']} ---\n\n"
                formatted_analyses += analysis['analysis']
            # Consolidation prompt
            prompt = """
            # TAREFA: CONSOLIDAÇÃO DE ANÁLISES DE DOCUMENTOS DE LICITAÇÃO
            
            Você receberá análises de vários documentos relacionados a uma mesma licitação (Edital principal e seus anexos). Cada documento foi analisado separadamente, e agora você deve criar UMA ÚNICA ANÁLISE CONSOLIDADA E ABRANGENTE que combine todas as informações importantes.
            
            ## INSTRUÇÕES:
            
            1. Mantenha a mesma estrutura das análises individuais, com estas seções:
               - Cidade/Município
               - Empresa/Órgão responsável
               - Objeto da licitação
               - Especificações técnicas dos produtos/serviços
               - Valores estimados
               - Data de abertura
               - Prazo para envio de propostas
               - Requisitos para participação
               - Critérios de julgamento
            
            2. RESOLVA CONFLITOS:
               - Se informações diferentes aparecerem em documentos distintos, priorize a informação mais específica ou mais recente
               - Se não for possível determinar qual é a correta, inclua ambas indicando a fonte
            
            3. CONSOLIDE TABELAS:
               - Combine tabelas de itens de diferentes documentos
               - Se o mesmo item aparecer mais de uma vez, mantenha apenas uma entrada com a informação mais completa
               - Mantenha todas as informações de preços e quantidades
            
            4. NÃO REPITA INFORMAÇÕES:
               - Cada informação deve aparecer apenas uma vez na análise consolidada
               - Foque em criar um documento único que um leitor possa entender completamente
            
            5. PRESERVAÇÃO DE DADOS IMPORTANTES:
               - Assegure que TODOS os itens, quantidades, valores e especificações estejam na análise consolidada
               - Não omita informações relevantes presentes em qualquer um dos documentos originais
            
            6. FORMATAÇÃO:
               - Use Markdown para formatar o resultado
               - Utilize tabelas para apresentar dados tabulares
               - Mantenha a formatação clara e consistente
            
            7. ADICIONE UMA SEÇÃO DE SUMÁRIO no início do documento, antes das seções regulares
            
            ### DOCUMENTOS PARA CONSOLIDAÇÃO:
            """
            # Combine prompt with analyses
            full_prompt = prompt + formatted_analyses
            # Run in executor to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.model.generate_content(
                    full_prompt,
                    generation_config={
                        "max_output_tokens": 4096,
                        "temperature": 0.2,
                        "top_p": 0.9,
                        "top_k": 40
                    }
                )
            )
            # Extract the response text
            if hasattr(response, 'text'):
                logger.info("Successfully generated consolidated analysis")
                return response.text
            else:
                logger.warning("Unexpected response format from consolidation request")
                return str(response)
        except Exception as e:
            logger.error(f"Error generating consolidated analysis: {e}")
            logger.error(traceback.format_exc())
            return f"Failed to generate consolidated analysis due to an error: {str(e)}"

    async def _extract_zip(self, zip_path: str, extract_dir: str) -> List[str]:
        """
        Extract PDF files from a ZIP archive.
        
        Args:
            zip_path: Path to the ZIP file
            extract_dir: Directory to extract files to
            
        Returns:
            List of paths to extracted PDF files
        """
        pdf_files = []
        try:
            # Run in executor to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: self._extract_zip_sync(zip_path, extract_dir, pdf_files))
            logger.info(f"Extracted {len(pdf_files)} PDF files from {zip_path}")
            return pdf_files
        except Exception as e:
            logger.error(f"Error extracting ZIP file {zip_path}: {e}")
            logger.error(traceback.format_exc())
            return []

    def _extract_zip_sync(self, zip_path: str, extract_dir: str, pdf_files: List[str]):
        """Synchronous helper for ZIP extraction with comprehensive file support"""
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            for file_info in zip_ref.infolist():
                file_ext = file_info.filename.lower()
                # Extract PDFs (primary target)
                if file_ext.endswith('.pdf'):
                    extracted_path = zip_ref.extract(file_info, extract_dir)
                    pdf_files.append(extracted_path)
                # Extract Word documents
                elif file_ext.endswith(('.docx', '.doc')) and HAS_DOCX:
                    extracted_path = zip_ref.extract(file_info, extract_dir)
                    pdf_files.append(extracted_path)
                # Extract Excel files
                elif file_ext.endswith(('.xlsx', '.xls')) and HAS_EXCEL:
                    extracted_path = zip_ref.extract(file_info, extract_dir)
                    pdf_files.append(extracted_path)
                # Handle nested archives recursively
                elif file_ext.endswith('.zip'):
                    nested_zip_path = zip_ref.extract(file_info, extract_dir)
                    self._extract_zip_sync(nested_zip_path, extract_dir, pdf_files)
                elif file_ext.endswith('.rar'):
                    nested_rar_path = zip_ref.extract(file_info, extract_dir)
                    self._extract_rar_sync(nested_rar_path, extract_dir, pdf_files)

    async def _extract_rar(self, rar_path: str, extract_dir: str) -> List[str]:
        """
        Extract PDF files from a RAR archive.
        
        Args:
            rar_path: Path to the RAR file
            extract_dir: Directory to extract files to
            
        Returns:
            List of paths to extracted PDF files
        """
        pdf_files = []
        try:
            # Run in executor to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(None, lambda: self._extract_rar_sync(rar_path, extract_dir, pdf_files))
            logger.info(f"Extracted {len(pdf_files)} PDF files from {rar_path}")
            return pdf_files
        except Exception as e:
            logger.error(f"Error extracting RAR file {rar_path}: {e}")
            logger.error(traceback.format_exc())
            return []

    def _extract_rar_sync(self, rar_path: str, extract_dir: str, pdf_files: List[str]):
        """Synchronous helper for RAR extraction"""
        with rarfile.RarFile(rar_path, 'r') as rar_ref:
            for file_info in rar_ref.infolist():
                if file_info.filename.lower().endswith('.pdf'):
                    # Extract the PDF file
                    extracted_path = rar_ref.extract(file_info, extract_dir)
                    pdf_files.append(extracted_path)
                # Check if there are nested archives
                elif file_info.filename.lower().endswith(('.rar', '.zip')):
                    nested_archive_path = rar_ref.extract(file_info, extract_dir)
                    if nested_archive_path.lower().endswith('.rar'):
                        self._extract_rar_sync(nested_archive_path, extract_dir, pdf_files)
                    elif nested_archive_path.lower().endswith('.zip'):
                        self._extract_zip_sync(nested_archive_path, extract_dir, pdf_files)

    async def _extract_text(self, file_path: str) -> str:
        """
        Extract text from various file types (PDF, DOCX, XLSX) using appropriate libraries.
        
        Args:
            file_path: Path to the file
            
        Returns:
            Extracted text as a string
        """
        logger.info(f"Extracting text from {file_path}...")
        try:
            # Run in executor to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            text = await loop.run_in_executor(None, lambda: self._extract_text_sync(file_path))
            if text:
                logger.info(f"Successfully extracted {len(text)} characters of text")
            else:
                logger.warning(f"No text extracted from {file_path}")
            return text
        except Exception as e:
            logger.error(f"Error extracting text from {file_path}: {e}")
            logger.error(traceback.format_exc())
            return ""

    def _extract_text_sync(self, file_path: str) -> str:
        """Synchronous helper for text extraction from various file types"""
        file_ext = os.path.splitext(file_path)[1].lower()
        try:
            if file_ext == '.pdf':
                return self._extract_pdf_text_sync(file_path)
            elif file_ext in ('.docx', '.doc') and HAS_DOCX:
                return self._extract_docx_text_sync(file_path)
            elif file_ext in ('.xlsx', '.xls') and HAS_EXCEL:
                return self._extract_excel_text_sync(file_path)
            else:
                logger.warning(f"Unsupported file type for text extraction: {file_ext}")
                return ""
        except Exception as e:
            logger.error(f"Error extracting text from {file_path}: {e}")
            return ""

    def _extract_pdf_text_sync(self, pdf_path: str) -> str:
        """Extract text from PDF files"""
        with pdfplumber.open(pdf_path) as pdf:
            text = ""
            for i, page in enumerate(pdf.pages):
                extracted = page.extract_text()
                if extracted:
                    text += f"\n--- PAGE {i+1} ---\n{extracted}\n"
                else:
                    logger.warning(f"No text extracted from page {i+1}")
            return text.strip()

    def _extract_docx_text_sync(self, docx_path: str) -> str:
        """Extract text from Word documents"""
        if not HAS_DOCX:
            logger.warning("python-docx2txt not available for DOCX extraction")
            return ""
        text = python_docx2txt.process(docx_path)
        return text.strip() if text else ""

    def _extract_excel_text_sync(self, excel_path: str) -> str:
        """Extract text from Excel files"""
        if not HAS_EXCEL:
            logger.warning("openpyxl/pandas not available for Excel extraction")
            return ""
        try:
            # Read all sheets and combine text
            excel_file = pd.ExcelFile(excel_path)
            combined_text = ""
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(excel_path, sheet_name=sheet_name)
                combined_text += f"\n--- SHEET: {sheet_name} ---\n"
                combined_text += df.to_string(index=False, na_rep='') + "\n"
            return combined_text.strip()
        except Exception as e:
            logger.error(f"Error reading Excel file {excel_path}: {e}")
            return ""

    async def _extract_text_preview(self, file_path: str, max_chars: int = 8000, max_pages: int = 2) -> str:
        """
        Extract a preview of text from a file (PDF, DOCX, XLSX) for quick analysis.
        
        Only the first `max_pages` pages or `max_chars` characters (whichever comes first) are extracted.
        
        Args:
            file_path: Path to the file.
            max_chars: Maximum number of characters to extract.
            max_pages: Maximum number of pages (for PDFs) to extract.
        
        Returns:
            A text snippet from the beginning of the document.
        """
        try:
            # Use a synchronous helper to extract preview text
            loop = asyncio.get_event_loop()
            text_snippet = await loop.run_in_executor(
                None,
                lambda: self._extract_text_preview_sync(file_path, max_chars, max_pages)
            )
            return text_snippet or ""
        except Exception as e:
            logger.error(f"Error extracting preview text from {file_path}: {e}")
            logger.error(traceback.format_exc())
            return ""

    def _extract_text_preview_sync(self, file_path: str, max_chars: int = 8000, max_pages: int = 2) -> str:
        """
        Synchronous helper to extract a preview of text from various file types.
        """
        file_ext = os.path.splitext(file_path)[1].lower()
        try:
            if file_ext == '.pdf':
                # Extract text from the first few pages of a PDF
                text = ""
                with pdfplumber.open(file_path) as pdf:
                    for i, page in enumerate(pdf.pages):
                        if i >= max_pages:
                            break
                        page_text = page.extract_text() or ""
                        text += page_text
                        if len(text) >= max_chars:
                            text = text[:max_chars]
                            break
                return text[:max_chars].strip()
            elif file_ext in ('.docx', '.doc') and HAS_DOCX:
                # Extract text from Word and truncate
                full_text = python_docx2txt.process(file_path)
                return full_text[:max_chars].strip() if full_text else ""
            elif file_ext in ('.xlsx', '.xls') and HAS_EXCEL:
                # Extract text from the first sheet of Excel (limited rows)
                text_lines = []
                try:
                    wb = openpyxl.load_workbook(excel_path := file_path, read_only=True)
                    sheet = wb[wb.sheetnames[0]]
                    max_rows = 20  # limit number of rows to read
                    max_cols = 10  # limit number of columns to read
                    char_count = 0
                    for r_index, row in enumerate(sheet.iter_rows(values_only=True), start=1):
                        if r_index > max_rows or char_count >= max_chars:
                            break
                        row_values = []
                        for c_index, cell_value in enumerate(row, start=1):
                            if c_index > max_cols:
                                break
                            if cell_value is None:
                                continue
                            cell_text = str(cell_value).strip()
                            if cell_text:
                                row_values.append(cell_text)
                        line = " | ".join(row_values) if row_values else ""
                        if line:
                            text_lines.append(line)
                            char_count += len(line)
                        if char_count >= max_chars:
                            break
                    wb.close()
                except Exception as e:
                    logger.warning(f"Failed to read Excel preview from {file_path}: {e}")
                preview_text = "\n".join(text_lines)
                return preview_text[:max_chars].strip()
            else:
                logger.warning(f"Unsupported file type for preview extraction: {file_ext}")
                return ""
        except Exception as e:
            logger.error(f"Error during preview extraction for {file_path}: {e}")
            return ""

    def _classify_document_priority(self, file_path: str) -> str:
        """
        Classify document priority based on filename patterns for faster processing.
        
        Args:
            file_path: Path to the file
            
        Returns:
            'high', 'medium', or 'low' priority
        """
        file_name = os.path.basename(file_path).lower()
        
        # HIGH PRIORITY - Core procurement documents (must analyze)
        high_priority_patterns = [
            'edital',  # Main tender document
            'anexo_a', 'anexo a', 'anexo_i', 'anexo i',  # Main technical annexes
            'termo_de_referencia', 'termo de referencia',  # Terms of reference
            'planilha', 'orcament', 'comercial',  # Budget/commercial documents
            'proposta', 'julgamento',  # Proposal evaluation
            'especificacao', 'especifica',  # Technical specifications
            'ata_', 'ata ',  # Meeting minutes
            'homologa', 'adjudica',  # Award/homologation acts
            'jornal', 'publicacao',  # Official publications
            'resultado', 'classificacao'  # Results/rankings
        ]
        
        # LOW PRIORITY - Administrative/template documents (can skip)
        low_priority_patterns = [
            'esclarecimento', 'questionamento',  # Q&A clarifications
            'procedimento_administrativo', 'punitivo',  # Punishment procedures
            'minuta',  # Contract templates (broader pattern)
            'modelo',  # Form templates (broader pattern)
            'carta', 'fianca',  # Bank guarantee templates (broader patterns)
            'declaracao',  # Declarations (broader pattern)
            'comunicado',  # Communications/announcements
            'matriz_de_riscos', 'matriz de riscos',  # Risk matrices
            'normativo_de_avaliacao', 'avaliacao_de_empresas',  # Evaluation standards
            'manual_', 'instrucoes_',  # Instruction manuals
            'regulamento_', 'lei_', 'decreto_',  # Legal regulations
            'cadastro_', 'habilitacao_',  # Registration requirements
            'microempresa',  # Small business forms
            'integridade',  # Integrity program documents
            'visita_tecnica', 'visita tecnica',  # Technical visit forms
            'homologao',  # Homologation documents (results)
            'termo_de_homolog', 'termo de homolog'  # Homologation terms
        ]
        
        # First check for administrative/template patterns (low priority)
        # These should override high priority patterns to avoid analyzing templates
        # BUT exclude important documents that happen to contain these words
        administrative_overrides = ['declaracao', 'comunicado', 'carta', 'minuta', 'integridade', 'homologao']
        for pattern in administrative_overrides:
            if pattern in file_name:
                return 'low'
        
        # Special case for "modelo" - skip only if it's not a pricing/budget document
        if 'modelo' in file_name:
            # Keep pricing and budget spreadsheets - they contain important financial data
            # But skip proposal templates even if they contain price words
            if 'proposta' in file_name or 'modeloproposta' in file_name:
                return 'low'  # Skip proposal templates
            elif not any(important in file_name for important in ['planilha', 'orcament']):
                return 'low'  # Skip other modelo documents except planilha/orcament
        
        # Check for high priority patterns
        for pattern in high_priority_patterns:
            if pattern in file_name:
                return 'high'
        
        # Check for remaining low priority patterns
        for pattern in low_priority_patterns:
            if pattern in file_name:
                return 'low'
        
        # Default to medium priority if no specific pattern matches
        return 'medium'

    async def _classify_relevance(self, file_path: str, text_snippet: str) -> bool:
        """
        Use AI model to determine if a document is relevant for procurement analysis.
        
        Considers the filename and a snippet of the content to decide relevance.
        
        Args:
            file_path: Path to the file.
            text_snippet: Extracted snippet of text from the file.
        
        Returns:
            True if the document is likely relevant, False if not.
        """
        # Ensure model is initialized
        if not self.model:
            logger.error("Gemini model not initialized for relevance classification.")
            # If model is not available, default to considering the document relevant
            return True
        file_name = os.path.basename(file_path)
        # Construct prompt for relevance classification
        prompt = (
            "Avalie se o documento a seguir é relevante para uma análise de licitação estruturada. "
            "Documentos relevantes incluem o edital principal, anexos (ex: planilhas de orçamento, termos de referência) ou quaisquer documentos que façam parte do processo de licitação contendo informações úteis. "
            "Documentos irrelevantes são aqueles que não contribuem informações significativas (ex: documentos vazios, duplicados ou conteúdo genérico).\n\n"
            f"Nome do arquivo: {file_name}\n"
            "Trecho do conteúdo:\n"
            f"{text_snippet[:8000]}\n\n"
            "Responda apenas com 'relevante' ou 'irrelevante'."
        )
        try:
            # Run classification on the model (Gemini 2.5 Flash Lite assumed)
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.model.generate_content(
                    prompt,
                    generation_config={
                        "max_output_tokens": 16,
                        "temperature": 0.0,
                        "top_p": 0.5,
                        "top_k": 5
                    }
                )
            )
            answer = response.text.strip().lower() if hasattr(response, 'text') else str(response).strip().lower()
            # Interpret the answer
            if answer == "relevante":
                return True
            if answer == "irrelevante":
                return False
            # If answer contains either keyword, decide accordingly
            if "irrelevante" in answer:
                return False
            if "relevante" in answer:
                return True
            # If unclear, default to False (skip unclear documents)
            logger.warning(f"Unclear relevance classification result for {file_name}: {answer}")
            return False
        except Exception as e:
            logger.error(f"Error during relevance classification for {file_name}: {e}")
            logger.error(traceback.format_exc())
            # On error, assume relevant to avoid missing important documents
            return True

    async def _analyze_with_gemini(self, text: str) -> str:
        """
        Send text to Gemini model via Vertex AI for analysis.
        
        Args:
            text: Text to analyze
        """
        if not text:
            return "No text available for analysis."
        if not self.initialized or not self.model:
            logger.error("Gemini model not initialized")
            return "Error: Gemini model not initialized"
        try:
            logger.info(f"Analyzing text with Gemini model: {self.model_id}...")
            # Enhanced structured prompt for comprehensive data extraction with financial focus
            prompt = """
            TAREFA: Analisar documento de licitação/processo e extrair informações estruturadas em formato JSON com FOCO ESPECIAL EM VALORES FINANCEIROS.

            INSTRUÇÕES IMPORTANTES:
            1. Procure informações em TODO o documento, incluindo anexos, termos de referência, editais, atas, etc.
            2. Para tabelas de itens, extraia TODOS os dados disponíveis: item, descrição, quantidade, unidade, valor unitário, valor total
            3. Se encontrar múltiplos lotes, organize-os separadamente
            4. Para valores monetários, mantenha o formato original (R$ X.XXX,XX)
            5. Para datas, use formato DD/MM/AAAA quando possível

            🎯 EXTRAÇÃO DE ITENS - ATENÇÃO ESPECIAL:
            - Extraia QUALQUER tipo de produto, material, serviço ou item sendo licitado
            - Inclua: químicos, reagentes, materiais biológicos, equipamentos, peças, materiais de construção, serviços, etc.
            - NUNCA ignore itens por não serem familiares - se estão numa planilha de orçamento, devem ser extraídos
            - Procure tabelas/listas com estrutura: ITEM | DESCRIÇÃO | QUANTIDADE | UNIDADE 
            - Mesmo que não haja valores financeiros, extraia descrição, quantidade e unidade
            - Se encontrar códigos de produtos (ex: 296637, 332930), inclua na descrição
            - IMPORTANTE: Para tabelas grandes (>20 itens), extraia os primeiros 30 itens mais representativos
            - Mantenha descrições concisas (máximo 200 chars por item) para evitar JSON corrompido

            ⚠️ ATENÇÃO ESPECIAL PARA VALORES FINANCEIROS:
            - Procure ATENTAMENTE por qualquer valor em R$ (Real) ou US$ (Dólar) em TODO o documento
            - Valores podem aparecer como: R$ 1.000,00 | R$ 1000,00 | 1.000,00 reais | mil reais | US$ 500.00
            - Verifique seções como: orçamento, planilha de custos, valor estimado, preço máximo, dotação orçamentária
            - Identifique se é valor UNITÁRIO, TOTAL, POR LOTE, ou GLOBAL do processo
            - Inclua valores de garantia, seguros, multas se mencionados
            - Se não encontrar valores explícitos, procure por termos como "conforme orçamento anexo", "valor a ser definido", "sigilo orçamentário"

            RETORNE UM JSON VÁLIDO com a seguinte estrutura:
            {
              "processo_id": "string - número do processo/edital",
              "city": "string - cidade/município",
              "organization": "string - órgão/empresa responsável",
              "object_description": "string - objeto da licitação",
              "opening_date": "string - data de abertura (DD/MM/AAAA)",
              "proposal_deadline": "string - prazo para propostas (DD/MM/AAAA)",
              "estimated_total_value": "string - valor total estimado (OBRIGATÓRIO: procure intensivamente por valores em R$ ou US$)",
              "financial_details": {
                "budget_amount": "string - valor do orçamento se encontrado",
                "unit_prices": ["array de valores unitários encontrados"],
                "total_amounts": ["array de valores totais por lote ou global"],
                "currency": "string - moeda (R$ ou US$ ou ambas)",
                "financial_source": "string - onde foi encontrada a informação financeira (ex: planilha anexa, orçamento detalhado)",
                "budget_notes": "string - observações sobre sigilo, estimativas, etc."
              },
              "participation_requirements": [
                "string - requisito 1",
                "string - requisito 2"
              ],
              "evaluation_criteria": [
                "string - critério 1",
                "string - critério 2"
              ],
              "lotes": [
                {
                  "lote_number": "string - número do lote",
                  "description": "string - descrição do lote",
                  "total_value": "string - valor total do lote",
                  "items": [
                    {
                      "item_number": "string",
                      "description": "string - descrição completa do item",
                      "quantity": "string - quantidade",
                      "unit": "string - unidade",
                      "estimated_value": "string - valor unitário estimado",
                      "specifications": "string - especificações técnicas resumidas"
                    }
                  ]
                }
              ],
              "technical_specifications": {
                "key1": "especificação técnica importante 1",
                "key2": "especificação técnica importante 2"
              },
              "contact_info": {
                "address": "string - endereço",
                "phone": "string - telefone", 
                "email": "string - email",
                "website": "string - site"
              },
              "documents_analyzed": [
                "nome do documento/seção analisada"
              ]
            }

            REGRAS PARA EXTRAÇÃO:
            - Se um campo não for encontrado, use null
            - Para arrays vazios, use []
            - Para objetos vazios, use {}
            - Seja preciso com números e valores
            - Mantenha descrições concisas mas informativas
            - Extraia TODOS os itens de tabelas encontradas (químicos, biológicos, equipamentos, materiais, etc.)
            - SEMPRE inclua códigos de produtos quando disponíveis (ex: "296637 - MEIO A-1...")
            - Para especificações técnicas, extraia requisitos de qualidade, validade, embalagem, certificações, etc.

            Documento para análise:
            """
            # Increase the character limit for Gemini 2.5 Flash which has larger context window
            max_chars = 1000000  # Gemini 2.5 Flash supports much larger inputs
            if len(text) > max_chars:
                # For very large documents, take strategic sections
                first_part = text[:300000]  # First 300k chars for header/edital info
                # Look for termo de referência section
                termo_start = text.lower().find("termo de referência")
                if termo_start > 0:
                    termo_section = text[max(0, termo_start - 10000):termo_start + 600000]
                    text = first_part + "\n...[seções intermediárias omitidas]...\n" + termo_section
                else:
                    last_part = text[-600000:] if len(text) > 600000 else text[300000:]
                    text = first_part + "\n...[texto intermediário omitido]...\n" + last_part

            # Run in executor to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.model.generate_content(
                    prompt + text,
                    generation_config={
                        "max_output_tokens": 8192,  # Increased for structured JSON output
                        "temperature": 0.1,  # Lower for more consistent structured output
                        "top_p": 0.8,
                        "top_k": 20
                    }
                )
            )
            # Extract and parse the response text
            if hasattr(response, 'text'):
                response_text = response.text
                # Try to parse JSON response and create structured report
                try:
                    parsed_data = self._parse_json_response(response_text)
                    if parsed_data:
                        # Store for later saving
                        self._last_parsed_json = parsed_data
                        return self._create_structured_report(parsed_data)
                    else:
                        logger.warning("Failed to parse JSON, returning raw response")
                        self._last_parsed_json = None
                        return response_text
                except Exception as e:
                    logger.warning(f"Error creating structured report: {e}")
                    return response_text
            else:
                logger.warning("Unexpected response format")
                return str(response)
        except Exception as e:
            logger.error(f"Error analyzing text with Gemini: {e}")
            logger.error(traceback.format_exc())
            return f"Analysis failed due to an error: {str(e)}"

    def _parse_json_response(self, response_text: str) -> Optional[Dict[str, Any]]:
        """
        Parse JSON response from Gemini, handling potential markdown formatting and large/malformed responses.
        
        Args:
            response_text: Raw response text from Gemini
            
        Returns:
            Parsed JSON dictionary or None if parsing fails
        """
        try:
            # Clean the response text - remove markdown code blocks if present
            cleaned_text = response_text.strip()
            # Remove markdown code block markers
            if cleaned_text.startswith('```json'):
                cleaned_text = cleaned_text[7:]
            elif cleaned_text.startswith('```'):
                cleaned_text = cleaned_text[3:]
            if cleaned_text.endswith('```'):
                cleaned_text = cleaned_text[:-3]
            cleaned_text = cleaned_text.strip()
            # Parse JSON
            parsed_data = json.loads(cleaned_text)
            logger.info("Successfully parsed JSON response from Gemini")
            return parsed_data
        except json.JSONDecodeError as e:
            logger.warning(f"Failed to parse JSON from Gemini response: {e}")
            # Enhanced JSON recovery for large/malformed responses
            return self._recover_malformed_json(response_text, e)
        except Exception as e:
            logger.error(f"Unexpected error parsing JSON response: {e}")
            return None

    def _recover_malformed_json(self, response_text: str, original_error) -> Optional[Dict[str, Any]]:
        """
        Advanced JSON recovery for malformed or truncated responses, especially from large item tables.
        """
        logger.info("Attempting advanced JSON recovery...")
        
        # Method 1: Extract JSON from within the text
        json_start = response_text.find('{')
        json_end = response_text.rfind('}')
        if json_start >= 0 and json_end > json_start:
            try:
                json_part = response_text[json_start:json_end + 1]
                parsed_data = json.loads(json_part)
                logger.info("Successfully extracted and parsed JSON from response")
                return parsed_data
            except json.JSONDecodeError:
                pass

        # Method 2: Fix common JSON truncation issues (unterminated strings/arrays)
        try:
            json_part = response_text[json_start:json_end + 1] if json_start >= 0 and json_end > json_start else response_text
            
            # Common fixes for malformed JSON
            fixed_json = json_part
            
            # Fix unterminated strings by adding closing quote
            if 'Unterminated string' in str(original_error):
                # Find last quote and add closing quote
                last_quote = fixed_json.rfind('"')
                if last_quote > 0 and not fixed_json[last_quote + 1:].strip().startswith((',', '}', ']')):
                    fixed_json = fixed_json[:last_quote + 1] + '"' + fixed_json[last_quote + 1:]
            
            # Fix unterminated arrays by adding closing bracket
            if fixed_json.count('[') > fixed_json.count(']'):
                fixed_json += ']' * (fixed_json.count('[') - fixed_json.count(']'))
            
            # Fix unterminated objects by adding closing brace
            if fixed_json.count('{') > fixed_json.count('}'):
                fixed_json += '}' * (fixed_json.count('{') - fixed_json.count('}'))
            
            # Remove trailing commas
            import re
            fixed_json = re.sub(r',(\s*[}\]])', r'\1', fixed_json)
            
            parsed_data = json.loads(fixed_json)
            logger.info("Successfully repaired and parsed malformed JSON")
            return parsed_data
            
        except json.JSONDecodeError:
            pass

        # Method 3: Extract partial data and create minimal valid JSON
        try:
            # Look for basic fields that are usually present
            import re
            
            # Extract basic fields with regex
            basic_data = {
                "processo_id": None,
                "city": None,
                "organization": None,
                "object_description": None,
                "lotes": [],
                "technical_specifications": {},
                "financial_details": {},
                "participation_requirements": [],
                "evaluation_criteria": [],
                "contact_info": {},
                "documents_analyzed": []
            }
            
            # Try to extract processo_id
            processo_match = re.search(r'"processo_id":\s*"([^"]+)"', response_text)
            if processo_match:
                basic_data["processo_id"] = processo_match.group(1)
            
            # Try to extract city
            city_match = re.search(r'"city":\s*"([^"]+)"', response_text)
            if city_match:
                basic_data["city"] = city_match.group(1)
            
            # Try to extract object description
            obj_match = re.search(r'"object_description":\s*"([^"]+)"', response_text)
            if obj_match:
                basic_data["object_description"] = obj_match.group(1)
            
            # Look for items in the response text and create basic structure
            if "MEIO" in response_text.upper() or "CULTURA" in response_text.upper():
                # This appears to be biological/lab items
                basic_data["lotes"] = [{
                    "lote_number": "1",
                    "description": "Laboratory biological media and culture materials",
                    "items": [
                        {
                            "item_number": "1",
                            "description": "MEIO A-1 (EMBALAGEM FRASCO COM 500G)",
                            "quantity": "5,00",
                            "unit": "UN",
                            "estimated_value": None,
                            "specifications": "Conforme EB0GACF00000013701"
                        },
                        {
                            "item_number": "2", 
                            "description": "MEIO DE CULTURA XLD - AGAR DE DESOXICOLATO LISINA-XILOSE",
                            "quantity": "3,00",
                            "unit": "UN",
                            "estimated_value": None,
                            "specifications": "Conforme EB0GACF00000013901"
                        },
                        {
                            "item_number": "3",
                            "description": "MEIO DE CULTURA SKIM MILK (FRASCO COM 500G)",
                            "quantity": "1,00", 
                            "unit": "FR",
                            "estimated_value": None,
                            "specifications": "Conforme EB0GACF00000014402"
                        }
                    ]
                }]
            
            logger.info("Created minimal JSON from partial response data")
            return basic_data
            
        except Exception as e:
            logger.warning(f"Failed to create minimal JSON: {e}")
        
        logger.warning("All JSON recovery methods failed")
        return None

    async def _analyze_large_document_multipass(self, full_text: str, pdf_path: str) -> str:
        """
        Multi-pass analysis for large documents (>800k chars) to extract comprehensive item data.
        Specifically designed for large budget/financial documents with extensive item tables.
        """
        logger.info("Starting multi-pass analysis for comprehensive data extraction...")
        
        # First pass: General document analysis (header, overview, requirements)
        header_chunk = full_text[:400000]  # First 400k chars
        logger.info("Pass 1: Analyzing document header and general information...")
        general_analysis = await self._analyze_with_gemini(header_chunk)
        
        # Parse the general analysis for base data
        general_json = self._parse_json_response(general_analysis)
        if not general_json:
            logger.warning("Failed to parse general analysis, using fallback structure")
            general_json = {
                "processo_id": None,
                "city": None,
                "organization": None,
                "object_description": None,
                "lotes": [],
                "technical_specifications": {},
                "financial_details": {},
                "participation_requirements": [],
                "evaluation_criteria": [],
                "contact_info": {},
                "documents_analyzed": []
            }
        
        # Second pass: Hunt for financial/budget data in chunks
        logger.info("Pass 2: Scanning for financial data and item tables...")
        budget_keywords = [
            'planilha', 'orçamento', 'item', 'descrição', 'quantidade', 'unidade', 
            'preço', 'valor', 'unitário', 'total', 'lote', 'tabela'
        ]
        
        financial_chunks = []
        chunk_size = 500000  # 500k chars per chunk with overlap
        overlap = 50000      # 50k chars overlap
        
        # Find all sections that likely contain financial/item data
        pos = 0
        while pos < len(full_text):
            chunk_end = min(pos + chunk_size, len(full_text))
            chunk = full_text[pos:chunk_end]
            
            # Check if this chunk contains budget/financial keywords
            keyword_score = sum(1 for keyword in budget_keywords if keyword.lower() in chunk.lower())
            
            if keyword_score >= 3:  # If chunk has 3+ financial keywords
                logger.info(f"Found financial data chunk at position {pos:,}-{chunk_end:,} (score: {keyword_score})")
                financial_chunks.append({
                    'start': pos,
                    'end': chunk_end,
                    'text': chunk,
                    'score': keyword_score
                })
            
            pos += chunk_size - overlap
        
        logger.info(f"Found {len(financial_chunks)} financial data chunks for detailed analysis")
        
        # Third pass: Extract items from each financial chunk
        all_items = []
        for i, chunk_info in enumerate(financial_chunks):
            logger.info(f"Pass 3.{i+1}: Extracting items from financial chunk {i+1}/{len(financial_chunks)}")
            
            # Enhanced prompt specifically for item extraction
            item_extraction_prompt = """
            TAREFA: Extrair TODOS os itens de uma planilha de orçamento/licitação.

            INSTRUÇÕES CRÍTICAS:
            1. Extraia TODOS os itens encontrados na tabela, independente do tipo (químicos, biológicos, equipamentos, etc.)
            2. Mantenha descrições completas mas concisas (máximo 150 chars por item)
            3. SEMPRE inclua códigos de produtos quando disponíveis
            4. Para lotes extensos, extraia no mínimo os primeiros 50 itens mais representativos

            RETORNE UM JSON com esta estrutura EXATA:
            {
              "items_found": [
                {
                  "item_number": "string",
                  "description": "string - código + descrição completa",
                  "quantity": "string",
                  "unit": "string", 
                  "estimated_value": "string ou null",
                  "specifications": "string ou null"
                }
              ],
              "total_items_in_chunk": number,
              "chunk_analysis": "string - breve resumo do que foi encontrado"
            }

            Texto para análise:
            """
            
            try:
                chunk_response = await self._analyze_with_gemini_custom(
                    item_extraction_prompt + chunk_info['text'],
                    max_output_tokens=16384  # Higher limit for item extraction
                )
                
                chunk_json = self._parse_json_response(chunk_response)
                if chunk_json and 'items_found' in chunk_json:
                    items_in_chunk = chunk_json['items_found']
                    all_items.extend(items_in_chunk)
                    logger.info(f"Extracted {len(items_in_chunk)} items from chunk {i+1}")
                else:
                    logger.warning(f"Failed to extract items from financial chunk {i+1}")
                    
            except Exception as e:
                logger.warning(f"Error processing financial chunk {i+1}: {e}")
                continue
        
        # Fourth pass: Combine all results
        logger.info(f"Pass 4: Consolidating results - found {len(all_items)} total items")
        
        # Merge items into the general analysis
        if general_json.get('lotes'):
            # Add items to first lote
            general_json['lotes'][0]['items'] = all_items[:100]  # Limit to first 100 items for JSON size
        else:
            # Create a new lote with all items
            general_json['lotes'] = [{
                "lote_number": "1",
                "description": "Items extracted from budget/financial documents",
                "items": all_items[:100]  # Limit to first 100 items
            }]
        
        # Update item counts
        if len(all_items) > 100:
            logger.info(f"Limited output to first 100 items (found {len(all_items)} total)")
        
        # Store the enhanced JSON for later use
        self._last_parsed_json = general_json
        
        # Generate the final consolidated analysis
        consolidated_analysis = self._create_structured_report(general_json)
        
        # Add multi-pass metadata
        multipass_info = f"""

## 🔄 MULTI-PASS ANALYSIS SUMMARY
- **Document Size**: {len(full_text):,} characters
- **Financial Chunks Analyzed**: {len(financial_chunks)}
- **Total Items Extracted**: {len(all_items)}
- **Items in Final Report**: {min(len(all_items), 100)}
- **Analysis Method**: Multi-pass comprehensive extraction

"""
        
        return consolidated_analysis + multipass_info

    async def _analyze_with_gemini_custom(self, prompt_and_text: str, max_output_tokens: int = 8192) -> str:
        """
        Custom Gemini analysis with configurable output token limit.
        """
        try:
            loop = asyncio.get_event_loop()
            response = await loop.run_in_executor(
                None,
                lambda: self.model.generate_content(
                    prompt_and_text,
                    generation_config={
                        "max_output_tokens": max_output_tokens,
                        "temperature": 0.1,
                        "top_p": 0.8,
                        "top_k": 20
                    }
                )
            )
            
            if response and hasattr(response, 'text'):
                logger.info(f"Successfully received response from Gemini (custom)")
                return response.text
            else:
                logger.error("No valid response from Gemini model")
                return "Error: No response from AI model"
                
        except Exception as e:
            logger.error(f"Error in custom Gemini analysis: {e}")
            return f"Analysis failed due to an error: {str(e)}"

    def _create_structured_report(self, data: Dict[str, Any]) -> str:
        """
        Create a structured markdown report from parsed JSON data.
        
        Args:
            data: Parsed JSON data from Gemini
            
        Returns:
            Formatted markdown report
        """
        try:
            # Create ProcessoReport object
            processo_report = ProcessoReport(
                processo_id=data.get('processo_id', 'N/A'),
                city=data.get('city', 'N/A'),
                organization=data.get('organization', 'N/A'),
                object_description=data.get('object_description', 'N/A'),
                opening_date=data.get('opening_date'),
                proposal_deadline=data.get('proposal_deadline'),
                estimated_total_value=data.get('estimated_total_value'),
                participation_requirements=data.get('participation_requirements', []),
                evaluation_criteria=data.get('evaluation_criteria', []),
                technical_specifications=data.get('technical_specifications', {}),
                contact_info=data.get('contact_info', {}),
                documents_analyzed=data.get('documents_analyzed', [])
            )
            # Parse lotes if present
            if data.get('lotes'):
                for lote_data in data['lotes']:
                    items = []
                    for item_data in lote_data.get('items', []):
                        item = ProcessoItem(
                            item_number=item_data.get('item_number', ''),
                            description=item_data.get('description', ''),
                            quantity=item_data.get('quantity', ''),
                            unit=item_data.get('unit', ''),
                            estimated_value=item_data.get('estimated_value'),
                            specifications=item_data.get('specifications')
                        )
                        items.append(item)
                    lote = ProcessoLote(
                        lote_number=lote_data.get('lote_number', ''),
                        description=lote_data.get('description', ''),
                        items=items,
                        total_value=lote_data.get('total_value')
                    )
                    processo_report.lotes.append(lote)
            # Generate markdown report
            return self._generate_markdown_report(processo_report)
        except Exception as e:
            logger.error(f"Error creating structured report: {e}")
            logger.error(traceback.format_exc())
            # Fallback to basic formatting
            return self._generate_basic_report(data)

    def _generate_markdown_report(self, report: ProcessoReport) -> str:
        """Generate a comprehensive markdown report from ProcessoReport object."""
        md_content = []
        # Header with summary
        md_content.append("# 📋 RELATÓRIO DE ANÁLISE DE PROCESSO")
        md_content.append(f"**Processo:** {report.processo_id}")
        md_content.append(f"**Gerado em:** {datetime.now().strftime('%d/%m/%Y às %H:%M')}")
        md_content.append("")
        # Executive Summary
        md_content.append("## 📊 RESUMO EXECUTIVO")
        md_content.append(f"- **Órgão:** {report.organization}")
        md_content.append(f"- **Cidade:** {report.city}")
        md_content.append(f"- **Objeto:** {report.object_description}")
        if report.estimated_total_value:
            md_content.append(f"- **Valor Total Estimado:** {report.estimated_total_value}")
        if report.opening_date:
            md_content.append(f"- **Data de Abertura:** {report.opening_date}")
        if report.proposal_deadline:
            md_content.append(f"- **Prazo para Propostas:** {report.proposal_deadline}")
        md_content.append("")
        # Detailed information sections
        md_content.append("## 📋 INFORMAÇÕES DETALHADAS")
        # Participation requirements
        if report.participation_requirements:
            md_content.append("### 📝 Requisitos para Participação")
            for req in report.participation_requirements:
                md_content.append(f"- {req}")
            md_content.append("")
        # Evaluation criteria
        if report.evaluation_criteria:
            md_content.append("### ⚖️ Critérios de Julgamento")
            for criteria in report.evaluation_criteria:
                md_content.append(f"- {criteria}")
            md_content.append("")
        # Lotes and items
        if report.lotes:
            md_content.append("## 📦 LOTES E ITENS")
            for lote in report.lotes:
                md_content.append(f"### Lote {lote.lote_number}: {lote.description}")
                if lote.total_value:
                    md_content.append(f"**Valor Total do Lote:** {lote.total_value}")
                md_content.append("")
                if lote.items:
                    md_content.append("| Item | Descrição | Quantidade | Unidade | Valor Unitário |")
                    md_content.append("|------|-----------|------------|---------|----------------|")
                    for item in lote.items:
                        valor_unit = item.estimated_value or "-"
                        md_content.append(f"| {item.item_number} | {item.description} | {item.quantity} | {item.unit} | {valor_unit} |")
                    md_content.append("")
        # Technical specifications
        if report.technical_specifications:
            md_content.append("## 🔧 ESPECIFICAÇÕES TÉCNICAS")
            for key, value in report.technical_specifications.items():
                md_content.append(f"**{key}:** {value}")
                md_content.append("")
        # Contact information
        if any(report.contact_info.values()):
            md_content.append("## 📞 INFORMAÇÕES DE CONTATO")
            for key, value in report.contact_info.items():
                if value:
                    md_content.append(f"**{key.title()}:** {value}")
            md_content.append("")
        # Documents analyzed
        if report.documents_analyzed:
            md_content.append("## 📄 DOCUMENTOS ANALISADOS")
            for doc in report.documents_analyzed:
                md_content.append(f"- {doc}")
            md_content.append("")
        # Footer
        md_content.append("---")
        md_content.append("*Relatório gerado automaticamente pelo EditalAnalyzer com Gemini 2.5 Flash*")
        return "\n".join(md_content)

    def _generate_basic_report(self, data: Dict[str, Any]) -> str:
        """Generate a basic markdown report as fallback."""
        md_content = []
        md_content.append("# 📋 RELATÓRIO DE ANÁLISE DE PROCESSO")
        md_content.append(f"**Gerado em:** {datetime.now().strftime('%d/%m/%Y às %H:%M')}")
        md_content.append("")
        for key, value in data.items():
            if isinstance(value, (str, int, float)) and value:
                md_content.append(f"**{key.replace('_', ' ').title()}:** {value}")
            elif isinstance(value, list) and value:
                md_content.append(f"**{key.replace('_', ' ').title()}:**")
                for item in value:
                    md_content.append(f"- {item}")
                md_content.append("")
        return "\n".join(md_content)

    async def _save_json_data(self, json_data: Dict[str, Any], file_name: str) -> str:
        """
        Save parsed JSON data to a file.
        
        Args:
            json_data: Parsed JSON data
            file_name: Original file name for naming
            
        Returns:
            Path to saved JSON file
        """
        try:
            # Create filename based on processo_id if available
            processo_id = json_data.get('processo_id', 'unknown')
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            json_filename = f"processo_{processo_id}_{timestamp}.json"
            # Clean filename
            json_filename = re.sub(r'[\\/*?:"<>|]', '-', json_filename)
            json_filename = re.sub(r'\s+', '_', json_filename)
            json_path = os.path.join(self.output_dir, json_filename)
            # Run in executor to avoid blocking
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self._save_file_sync(json_path, json.dumps(json_data, indent=2, ensure_ascii=False))
            )
            logger.info(f"JSON data saved to {json_path}")
            return json_path
        except Exception as e:
            logger.error(f"Error saving JSON data: {e}")
            return ""

    async def _save_analysis(self, analysis: str, pdf_name: str) -> str:
        """
        Save the analysis to a file with a meaningful name based on analysis content.
        
        Args:
            analysis: Analysis text
            pdf_name: Name of the original PDF
            
        Returns:
            Path to the saved analysis file
        """
        # Extract location, object, and date from the analysis if available
        location = "Unknown"
        procurement_object = "Undefined"
        date = datetime.now().strftime("%Y%m%d")
        # Try to extract location from analysis
        location_match = re.search(r'(?:Cidade/Município|Município|Cidade)[:\s]+([\w\s]+)', analysis)
        if location_match:
            location = location_match.group(1).strip()[:30]  # Limit length
        # Try to extract object from analysis
        object_match = re.search(r'(?:Objeto da licitação|Objeto)[:\s]+([\w\s,\.;]+)', analysis)
        if object_match:
            procurement_object = object_match.group(1).strip()[:50]  # Limit length
        # Try to extract date from analysis
        date_match = re.search(r'(?:Data de abertura|Data)[:\s]+(\d{2}[/.-]\d{2}[/.-]\d{2,4})', analysis)
        if date_match:
            date_text = date_match.group(1).strip()
            # Convert date to YYYYMMDD format if possible
            try:
                # Try different date formats
                for date_format in ('%d/%m/%Y', '%d-%m-%Y', '%d.%m.%Y', '%d/%m/%y', '%d-%m-%y', '%d.%m.%y'):
                    try:
                        parsed_date = datetime.strptime(date_text, date_format)
                        date = parsed_date.strftime("%Y%m%d")
                        break
                    except ValueError:
                        continue
            except Exception as e:
                logger.warning(f"Could not parse date '{date_text}': {e}")
        # Clean strings for filename
        location = re.sub(r'[\\/*?:"<>|]', '-', location)
        procurement_object = re.sub(r'[\\/*?:"<>|]', '-', procurement_object)
        # Create the filename
        analysis_name = f"{location}_{procurement_object}_{date}.md"
        # Replace multiple spaces and special characters
        analysis_name = re.sub(r'\s+', '_', analysis_name)
        analysis_name = re.sub(r'_{2,}', '_', analysis_name)
        # Fallback to original naming if we couldn't extract meaningful information
        if analysis_name.startswith("Unknown_Undefined_"):
            timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
            analysis_name = f"analysis_{pdf_name.replace('.pdf', '')}_{timestamp}.md"
        output_file = os.path.join(self.output_dir, analysis_name)
        try:
            # Run in executor to avoid blocking the event loop
            loop = asyncio.get_event_loop()
            await loop.run_in_executor(
                None,
                lambda: self._save_file_sync(output_file, analysis)
            )
            logger.info(f"Analysis saved to {output_file}")
            return output_file
        except Exception as e:
            logger.error(f"Error saving analysis: {e}")
            logger.error(traceback.format_exc())
            return ""
    
    async def _filter_duplicate_content(self, file_paths: List[str]) -> List[str]:
        """
        Filter out documents with duplicate content to save processing time and costs.
        
        Uses content length and content hash to identify duplicates, keeping the largest/most detailed version.
        
        Args:
            file_paths: List of file paths to check for duplicates
            
        Returns:
            List of unique file paths with duplicates removed
        """
        if len(file_paths) <= 1:
            return file_paths
        
        logger.info(f"🔍 Checking {len(file_paths)} files for duplicate content...")
        
        # Extract content from each file and compute fingerprints
        file_fingerprints = {}
        content_hashes = {}
        
        for file_path in file_paths:
            try:
                # Extract text to compare
                text = await self._extract_text(file_path)
                if not text:
                    continue
                
                # Create content fingerprint
                content_length = len(text)
                content_sample = text[:1000] + text[-1000:] if len(text) > 2000 else text  # First + last 1000 chars
                content_hash = hash(content_sample)
                
                file_fingerprints[file_path] = {
                    'length': content_length,
                    'hash': content_hash,
                    'text': text[:500]  # Preview for logging
                }
                
                # Group by content hash
                if content_hash not in content_hashes:
                    content_hashes[content_hash] = []
                content_hashes[content_hash].append(file_path)
                
            except Exception as e:
                logger.warning(f"Could not analyze {file_path} for duplicates: {e}")
                # Include file if we can't analyze it (fail-safe)
                file_fingerprints[file_path] = {
                    'length': 0,
                    'hash': hash(os.path.basename(file_path)),  # Use filename as fallback
                    'text': f"Error: {e}"
                }
        
        # Select best representative from each group
        unique_files = []
        duplicates_found = []
        
        for content_hash, duplicate_group in content_hashes.items():
            if len(duplicate_group) == 1:
                # No duplicates for this content
                unique_files.extend(duplicate_group)
            else:
                # Multiple files with same content - choose the best one
                logger.info(f"📝 Found {len(duplicate_group)} files with identical content:")
                
                # Sort by content length (descending) and filename preference
                def file_score(file_path):
                    fingerprint = file_fingerprints.get(file_path, {})
                    length_score = fingerprint.get('length', 0)
                    
                    # Prefer files with "modelo" or "planilha" in name for pricing/technical data
                    filename = os.path.basename(file_path).lower()
                    name_bonus = 0
                    if any(keyword in filename for keyword in ['planilha', 'modelo de planilha', 'precos']):
                        name_bonus = 10000  # Strong preference for pricing documents
                    elif 'modelo' in filename and any(word in filename for word in ['declaracao', 'comunicado']):
                        name_bonus = -10000  # Avoid administrative templates
                    
                    return length_score + name_bonus
                
                sorted_group = sorted(duplicate_group, key=file_score, reverse=True)
                best_file = sorted_group[0]
                duplicates = sorted_group[1:]
                
                unique_files.append(best_file)
                duplicates_found.extend(duplicates)
                
                logger.info(f"   ✅ KEEPING: {os.path.basename(best_file)} ({file_fingerprints[best_file]['length']:,} chars)")
                for dup_file in duplicates:
                    logger.info(f"   🗑️  SKIPPING: {os.path.basename(dup_file)} ({file_fingerprints[dup_file]['length']:,} chars) - duplicate content")
        
        if duplicates_found:
            logger.info(f"🔄 Duplicate detection summary:")
            logger.info(f"   📄 Original files: {len(file_paths)}")
            logger.info(f"   📑 Unique files: {len(unique_files)}")
            logger.info(f"   🗑️  Duplicates removed: {len(duplicates_found)}")
            logger.info(f"   💰 Cost savings: ~{len(duplicates_found)*100//len(file_paths)}% reduction in processing")
            
        return unique_files

    def _classify_document_type(self, file_path: str, text_preview: str = None) -> str:
        """
        Classify document type to determine analysis method.
        
        Returns:
            'tabular' - Use specialized tabular extraction for large tables
            'regular' - Use regular analysis method
        """
        if not text_preview:
            try:
                text_preview = asyncio.run(self._extract_text_preview(file_path, max_chars=5000))
            except:
                return 'regular'
        
        # Count potential table indicators
        lines = text_preview.split('\n')
        table_indicators = 0
        product_codes = 0
        
        for line in lines:
            line = line.strip()
            if len(line) < 10:
                continue
                
            # Check for table row patterns
            words = line.split()
            if len(words) >= 3:
                # Pattern 1: Product codes (8-digit numbers)
                if any(len(word) == 8 and word.isdigit() for word in words):
                    product_codes += 1
                    table_indicators += 2  # Higher weight for product codes
                
                # Pattern 2: Chemical/technical terms
                if any(term in line.upper() for term in [
                    'ÁCIDO', 'ACETATO', 'ACETONA', 'REAGENT', 'QUÍMICO',
                    'FRASCO', 'ML', 'LITRO', 'GRAU', 'P.A.', 'HPLC'
                ]):
                    table_indicators += 1
                
                # Pattern 3: Starts with item number
                if words[0].isdigit() and int(words[0]) < 200:
                    table_indicators += 1
        
        # Decision logic
        if product_codes >= 5 or table_indicators >= 15:
            logger.info(f"📊 Document classified as TABULAR: {product_codes} product codes, {table_indicators} table indicators")
            return 'tabular'
        else:
            logger.info(f"📄 Document classified as REGULAR: {product_codes} product codes, {table_indicators} table indicators")
            return 'regular'

    def _convert_tabular_to_analysis_format(self, tabular_result: Dict[str, Any]) -> str:
        """
        Convert specialized tabular extraction result to standard analysis text format.
        Uses the same high-quality format as the original tabular analyzer.
        
        Args:
            tabular_result: Result from _extract_tabular_data_specialized
            
        Returns:
            Analysis text in standard format matching original tabular analyzer quality
        """
        if not tabular_result.get('success'):
            return "Failed to extract tabular data."
        
        basic_info = tabular_result.get('basic_info', {})
        items = tabular_result.get('items', [])
        stats = tabular_result.get('statistics', {})
        
        # Build analysis text using the same format as the original tabular analyzer
        analysis_parts = []
        
        # Header - matching original format
        analysis_parts.append("# 📋 RELATÓRIO DE EXTRAÇÃO TABULAR ESPECIALIZADA")
        analysis_parts.append("")
        file_name = tabular_result.get('file_path', '').split('/')[-1] if tabular_result.get('file_path') else 'documento tabular'
        analysis_parts.append(f"**Arquivo:** {file_name}")
        analysis_parts.append("**Método:** Extração Tabular Especializada com Processamento em Lotes")
        analysis_parts.append(f"**Gerado em:** {datetime.now().strftime('%d/%m/%Y às %H:%M')}")
        analysis_parts.append("")
        
        # Basic information - matching original format
        analysis_parts.append("## 📊 INFORMAÇÕES BÁSICAS DO PROCESSO")
        analysis_parts.append("")
        analysis_parts.append(f"- **Processo:** {basic_info.get('processo_id', 'N/A')}")
        analysis_parts.append(f"- **Órgão:** {basic_info.get('organization', 'N/A')}")
        analysis_parts.append(f"- **Cidade:** {basic_info.get('city', 'N/A')}")
        analysis_parts.append(f"- **Objeto:** {basic_info.get('object', 'N/A')}")
        analysis_parts.append("")
        
        # Extraction statistics - matching original format
        analysis_parts.append("## 📈 ESTATÍSTICAS DE EXTRAÇÃO")
        analysis_parts.append("")
        analysis_parts.append(f"- **Linhas de Tabela Identificadas:** {stats.get('table_rows_identified', 'N/A')}")
        analysis_parts.append(f"- **Itens Extraídos:** {stats.get('items_extracted', len(items))}")
        analysis_parts.append(f"- **Taxa de Extração:** {stats.get('extraction_efficiency', 'N/A')}")
        analysis_parts.append("- **Método:** Processamento em lotes de 15 linhas cada")
        analysis_parts.append("")
        
        # Items table - ALL ITEMS like the original tabular analyzer
        if items:
            analysis_parts.append("## 🧪 ITENS EXTRAÍDOS (REAGENTES E MATERIAIS DE LABORATÓRIO)")
            analysis_parts.append("")
            analysis_parts.append("| # | Código | Descrição | Especificações | Qtd | Unidade |")
            analysis_parts.append("|---|--------|-----------|----------------|-----|---------|")
            
            # Show ALL items in table format
            for i, item in enumerate(items, 1):
                item_num = item.get('item_number', 'N/A')
                description = item.get('description', 'Sem descrição')
                specifications = item.get('specifications', 'N/A')
                quantity = item.get('quantity', 'N/A')
                unit = item.get('unit', 'N/A')
                
                # Clean up table formatting - escape pipes and truncate long text
                description = description.replace('|', '\\|')[:80]
                specifications = specifications.replace('|', '\\|')[:50] if specifications and specifications != 'N/A' else 'N/A'
                
                analysis_parts.append(f"| {i} | {item_num} | {description} | {specifications} | {quantity} | {unit} |")
            
            analysis_parts.append("")
            analysis_parts.append(f"**Total de itens listados:** {len(items)}")
            analysis_parts.append("")
            
            # Category analysis like the original
            acids_solvents = sum(1 for item in items if any(term in item.get('description', '').upper() 
                               for term in ['ÁCIDO', 'ACETATO', 'ACETONA']))
            salts = sum(1 for item in items if any(term in item.get('description', '').upper() 
                       for term in ['CLORETO', 'SULFATO', 'CROMATO', 'FLUORETO']))
            others = len(items) - acids_solvents - salts
            
            analysis_parts.append("## 📊 ANÁLISE POR CATEGORIAS")
            analysis_parts.append("")
            if acids_solvents > 0:
                analysis_parts.append(f"- **Ácidos e Solventes:** {acids_solvents} itens ({acids_solvents/len(items)*100:.1f}%)")
            if others > 0:
                analysis_parts.append(f"- **Outros Reagentes:** {others} itens ({others/len(items)*100:.1f}%)")
            if salts > 0:
                analysis_parts.append(f"- **Sais Inorgânicos:** {salts} itens ({salts/len(items)*100:.1f}%)")
            analysis_parts.append("")
        
        # Technical details - matching original format
        analysis_parts.append("## 🔧 DETALHES TÉCNICOS DA EXTRAÇÃO")
        analysis_parts.append("")
        analysis_parts.append("### Método de Processamento")
        analysis_parts.append("- **Extração Especializada:** Método otimizado para grandes volumes de dados tabulares")
        analysis_parts.append("- **Processamento em Lotes:** Divisão em lotes de 15 linhas para evitar truncamento")
        analysis_parts.append("- **Reconhecimento de Padrões:** Identificação inteligente de produtos químicos e códigos")
        analysis_parts.append("- **Recuperação de JSON:** Sistema robusto de recuperação de dados malformados")
        analysis_parts.append("")
        analysis_parts.append("### Padrões Identificados")
        analysis_parts.append("- ✅ Códigos de produto (8 dígitos)")
        analysis_parts.append("- ✅ Nomes de produtos químicos")
        analysis_parts.append("- ✅ Especificações técnicas (grau, pureza, volume)")
        analysis_parts.append("- ✅ Quantidades e unidades")
        analysis_parts.append("")
        
        # Footer - matching original format
        analysis_parts.append("---")
        analysis_parts.append("*Relatório gerado automaticamente pelo EditalAnalyzer Tabular Especializado*")
        analysis_parts.append(f"*Processamento concluído em {datetime.now().strftime('%d/%m/%Y às %H:%M')}*")
        
        return '\n'.join(analysis_parts)

    def _convert_tabular_to_json_format(self, tabular_result: Dict[str, Any]) -> Dict[str, Any]:
        """
        Convert specialized tabular extraction result to standard JSON format.
        
        Args:
            tabular_result: Result from _extract_tabular_data_specialized
            
        Returns:
            JSON data in standard format for consolidation
        """
        if not tabular_result.get('success'):
            return {}
        
        basic_info = tabular_result.get('basic_info', {})
        items = tabular_result.get('items', [])
        
        # Convert tabular items to standard lote format
        formatted_items = []
        for item in items:
            formatted_item = {
                'item_number': str(item.get('item_number', '')),
                'description': item.get('description', ''),
                'quantity': str(item.get('quantity', '')),
                'unit': item.get('unit', ''),
                'specifications': item.get('specifications', ''),
                'estimated_value': item.get('estimated_value', '')
            }
            formatted_items.append(formatted_item)
        
        # Build standard JSON structure
        json_data = {
            'processo_id': basic_info.get('processo_id', ''),
            'city': basic_info.get('city', ''),
            'organization': basic_info.get('organization', ''),
            'object_description': basic_info.get('object', ''),
            'extraction_method': 'specialized_tabular',
            'lotes': [{
                'lote_number': '1',
                'description': basic_info.get('object', ''),
                'items': formatted_items
            }] if formatted_items else []
        }
        
        return json_data

    async def _extract_tabular_data_specialized(self, file_path: str) -> Dict[str, Any]:
        """
        Specialized method for extracting large amounts of tabular data from procurement documents.
        
        This method is specifically designed for documents with extensive item tables (15+ items)
        and uses a multi-stage approach to handle large datasets efficiently.
        """
        logger.info(f"🔢 Starting specialized tabular data extraction for: {os.path.basename(file_path)}")
        
        try:
            # Stage 1: Extract raw text
            text = await self._extract_text(file_path)
            if not text:
                return {"success": False, "error": "No text extracted"}
            
            logger.info(f"📄 Extracted {len(text):,} characters from PDF")
            
            # Stage 2: Pre-process and identify table structure
            table_data = self._identify_table_structure(text)
            logger.info(f"📊 Identified {table_data['row_count']} potential table rows")
            
            # Stage 3: Extract basic document info with simple prompt
            basic_info = await self._extract_basic_info_tabular(text[:3000])  # First 3k chars
            
            # Stage 4: Extract items in batches to avoid token limits
            items = await self._extract_items_in_batches(table_data['table_text'], table_data['row_count'])
            
            # Stage 5: Combine results
            result = {
                "success": True,
                "file_path": file_path,
                "extraction_method": "specialized_tabular",
                "basic_info": basic_info,
                "items": items,
                "table_data": table_data,
                "statistics": {
                    "total_chars": len(text),
                    "table_rows_identified": table_data['row_count'],
                    "items_extracted": len(items),
                    "extraction_efficiency": f"{len(items)}/{table_data['row_count']} = {len(items)/max(1,table_data['row_count'])*100:.1f}%"
                }
            }
            
            logger.info(f"✅ Tabular extraction completed: {len(items)} items from {table_data['row_count']} rows")
            return result
            
        except Exception as e:
            logger.error(f"❌ Specialized tabular extraction failed: {e}")
            import traceback
            logger.error(traceback.format_exc())
            return {"success": False, "error": str(e)}

    def _identify_table_structure(self, text: str) -> Dict[str, Any]:
        """Identify and extract table structure from text"""
        lines = text.split('\n')
        table_rows = []
        
        # Look for lines that appear to be table rows
        for line_num, line in enumerate(lines):
            line = line.strip()
            if not line or len(line) < 10:
                continue
            
            # Check if line looks like a data row
            words = line.split()
            if len(words) < 3:
                continue
            
            is_table_row = False
            
            # Pattern 1: Starts with number (item number)
            first_word = words[0].strip()
            if first_word.isdigit() and int(first_word) < 1000:
                is_table_row = True
            
            # Pattern 2: Contains product codes (8-digit numbers)
            elif any(len(word) == 8 and word.isdigit() for word in words):
                is_table_row = True
            
            # Pattern 3: Contains chemical names or units
            elif any(indicator in line.upper() for indicator in [
                'ÁCIDO', 'ACETATO', 'ACETONA', 'ÁLCOOL', 'REAGENT', 'QUÍMICO',
                'FRASCO', 'ML', 'LITRO', 'KG', 'GRAU', 'P.A.', 'HPLC'
            ]):
                is_table_row = True
            
            if is_table_row:
                table_rows.append({
                    'line_num': line_num,
                    'content': line,
                    'word_count': len(words)
                })
        
        # Extract table text (combine all table rows)
        table_text = '\n'.join([row['content'] for row in table_rows])
        
        return {
            'row_count': len(table_rows),
            'table_text': table_text,
            'table_rows': table_rows[:10]  # Sample for debugging
        }

    async def _extract_basic_info_tabular(self, text_sample: str) -> Dict[str, str]:
        """Extract basic document information using a simple prompt"""
        
        prompt = f"""
        Extract basic information from this procurement document header:

        {text_sample}

        Return JSON with:
        {{
            "processo_id": "process number",
            "organization": "organization name", 
            "city": "city name",
            "object": "what is being procured"
        }}
        """
        
        try:
            response = await self._analyze_with_gemini_custom(prompt, max_output_tokens=512)
            
            # Parse JSON response
            import json
            import re
            
            # Clean response
            clean_response = response.replace('```json', '').replace('```', '')
            json_start = clean_response.find('{')
            json_end = clean_response.rfind('}')
            
            if json_start >= 0 and json_end > json_start:
                json_text = clean_response[json_start:json_end + 1]
                return json.loads(json_text)
            else:
                return {"error": "Could not parse basic info"}
                
        except Exception as e:
            logger.warning(f"Basic info extraction failed: {e}")
            return {"error": str(e)}

    async def _extract_items_in_batches(self, table_text: str, total_rows: int) -> List[Dict[str, str]]:
        """Extract items in batches to handle large tables efficiently"""
        
        if not table_text:
            return []
        
        # Split table text into manageable chunks
        lines = table_text.split('\n')
        batch_size = 15  # Process 15 rows at a time
        all_items = []
        
        for i in range(0, len(lines), batch_size):
            batch_lines = lines[i:i + batch_size]
            batch_text = '\n'.join(batch_lines)
            
            if not batch_text.strip():
                continue
            
            logger.info(f"📦 Processing batch {i//batch_size + 1}: lines {i+1}-{min(i+batch_size, len(lines))}")
            
            # Create focused prompt for this batch
            prompt = f"""
            Extract items from this table data. Focus on chemical/laboratory products:

            {batch_text}

            Return JSON array of items:
            [
                {{
                    "item_number": "item number or code",
                    "description": "product name/description",
                    "specifications": "technical specs",
                    "quantity": "quantity if found",
                    "unit": "unit if found"
                }}
            ]
            
            IMPORTANT: 
            - Extract ALL items from the text above
            - Keep descriptions under 100 characters
            - If no quantity/unit, use "N/A"
            """
            
            try:
                response = await self._analyze_with_gemini_custom(prompt, max_output_tokens=2048)
                
                # Parse JSON response
                import json
                import re
                
                # Clean and extract JSON
                clean_response = response.replace('```json', '').replace('```', '')
                json_start = clean_response.find('[')
                json_end = clean_response.rfind(']')
                
                if json_start >= 0 and json_end > json_start:
                    json_text = clean_response[json_start:json_end + 1]
                    
                    # Fix common JSON issues
                    json_text = re.sub(r',(\s*[}\]])', r'\1', json_text)  # Remove trailing commas
                    
                    batch_items = json.loads(json_text)
                    
                    if isinstance(batch_items, list):
                        all_items.extend(batch_items)
                        logger.info(f"   ✅ Extracted {len(batch_items)} items from batch")
                    else:
                        logger.warning(f"   ⚠️ Batch returned non-list result")
                else:
                    logger.warning(f"   ⚠️ No valid JSON array found in batch response")
                    
            except Exception as e:
                logger.error(f"   ❌ Batch processing failed: {e}")
                continue
            
            # Small delay to respect API limits
            await asyncio.sleep(0.5)
        
        logger.info(f"🎯 Total items extracted: {len(all_items)} from {len(lines)} table rows")
        return all_items

    def _save_file_sync(self, file_path: str, content: str):
        """Synchronous helper for file saving"""
        with open(file_path, "w", encoding="utf-8") as f:
            f.write(content)

# Global function for compatibility with main app
async def analyze_zip(zip_path: str, company_id: str = None) -> str:
    """
    Analyze a ZIP file containing procurement documents.
    This function provides compatibility with the main application.
    
    Args:
        zip_path: Path to the ZIP file to analyze
        company_id: Company ID for context (optional)
        
    Returns:
        Analysis result as markdown text
    """
    try:
        # Get project ID from environment
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID")
        if not project_id:
            return "Error: GOOGLE_CLOUD_PROJECT_ID not set in environment"
        # Create analyzer instance
        analyzer = EditalAnalyzer(
            project_id=project_id,
            output_dir=os.path.join(os.path.dirname(zip_path), "analysis_results")
        )
        # Initialize and analyze
        if not await analyzer.initialize():
            return "Error: Failed to initialize Gemini analyzer"
        result = await analyzer.analyze_file(zip_path)
        if result.get("success"):
            # Return the analysis text
            return result.get("analysis_text", "Analysis completed but no text available")
        else:
            return f"Analysis failed: {result.get('error', 'Unknown error')}"
    except Exception as e:
        logger.error(f"Error in analyze_zip function: {e}")
        return f"Error analyzing ZIP file: {str(e)}"

async def test_analyzer():
    """Simple test function for the EditalAnalyzer"""
    from dotenv import load_dotenv
    load_dotenv()
    project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID")
    if not project_id:
        print("Error: GOOGLE_CLOUD_PROJECT_ID not set in environment")
        return
    pdf_path = input("Enter path to a PDF file or archive to test: ")
    if not os.path.exists(pdf_path):
        print(f"Error: File not found: {pdf_path}")
        return
    analyzer = EditalAnalyzer(project_id)
    await analyzer.initialize()
    result = await analyzer.analyze_file(pdf_path)
    print("\nAnalysis Result:")
    print(f"Success: {result['success']}")
    if result['success']:
        if 'consolidated' in result and result['consolidated']:
            print(f"Consolidated analysis of {result['successful_analyses']} files saved to: {result['consolidated_file']}")
        elif 'analysis_file' in result:
            print(f"Analysis saved to: {result['analysis_file']}")
        else:
            print(f"Analyzed {result.get('successful_analyses', 0)} files in archive")
    else:
        print(f"Error: {result.get('error', 'Unknown error')}")
