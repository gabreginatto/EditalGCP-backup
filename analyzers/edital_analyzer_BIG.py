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
    EditalAnalyzer BIG - Specialized class for analyzing large procurement document collections.
    
    This analyzer is specifically designed for ZIP files > 8MB containing extensive document sets
    with advanced document classification, content similarity detection, and cost optimization.
    
    Key features:
    - Smart document classification and prioritization
    - Content similarity detection to avoid duplicate processing
    - Enhanced JSON parsing with multiple fallback strategies  
    - Document type-specific processing for schedules and budgets
    - Cost optimization through intelligent document filtering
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
            
            # Analyze each PDF
            results = []
            for pdf_file in pdf_files:
                # Move the PDF file to the standard PDF directory
                base_dir = os.path.dirname(os.path.dirname(archive_path))  # Get parent directory of archive's parent
                pdf_dir = os.path.join(base_dir, "pdfs")
                
                # Make sure the PDF directory exists
                os.makedirs(pdf_dir, exist_ok=True)
                
                # Move the file with a unique name to avoid conflicts
                pdf_filename = os.path.basename(pdf_file)
                target_pdf_path = os.path.join(pdf_dir, f"{os.path.splitext(os.path.basename(archive_path))[0]}_{pdf_filename}")
                
                # Handle duplicate filenames
                if os.path.exists(target_pdf_path):
                    base, ext = os.path.splitext(pdf_filename)
                    target_pdf_path = os.path.join(pdf_dir, f"{os.path.splitext(os.path.basename(archive_path))[0]}_{base}_{int(time.time())}{ext}")
                
                # Copy the file instead of moving it to avoid issues with temporary directory cleanup
                shutil.copy2(pdf_file, target_pdf_path)
                logger.info(f"Copied extracted PDF to: {target_pdf_path}")
                
                # Analyze the file in its new location
                result = await self._analyze_pdf(target_pdf_path)
                results.append(result)
            
            # Get count of successful analyses
            successful = sum(1 for r in results if r["success"])
            
            # If multiple files were analyzed successfully, consolidate them
            consolidated_result = None
            if successful > 1:
                logger.info(f"Multiple analyses ({successful}) completed. Consolidating results...")
                consolidated_result = await self._consolidate_analyses(archive_path, results)
            
            # Return consolidated or individual results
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
                    "success": successful > 0,
                    "original_file": archive_path,
                    "file_type": "archive",
                    "extracted_files": len(pdf_files),
                    "successful_analyses": successful,
                    "consolidated": False,
                    "results": results,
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
            
            # Delete individual analysis files
            for file_path in files_to_delete:
                try:
                    os.remove(file_path)
                    logger.info(f"Deleted individual analysis file: {file_path}")
                except Exception as e:
                    logger.warning(f"Failed to delete file {file_path}: {e}")
            
            # PRODUCTION CLEANUP: Delete intermediate JSON files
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
        """Merge multiple JSON data objects, preserving detailed specifications"""
        if not json_data_list:
            return {}
        
        # Start with the first data object
        merged = json_data_list[0].copy() if json_data_list else {}
        
        # Merge specifications, items, and financial requirements from all documents
        merged_specifications = {}
        merged_items = {}
        merged_financial_requirements = []
        merged_lotes = {}
        
        for json_data in json_data_list:
            # Merge technical specifications
            if json_data.get('technical_specifications'):
                merged_specifications.update(json_data['technical_specifications'])
            
            # Merge financial requirements
            if json_data.get('financial_requirements'):
                for req in json_data['financial_requirements']:
                    if req not in merged_financial_requirements:
                        merged_financial_requirements.append(req)
            
            # Merge ALL lotes, preserving detailed specifications
            if json_data.get('lotes'):
                for lote in json_data['lotes']:
                    lote_num = lote.get('lote_number', '1')
                    
                    # Initialize lote if not exists
                    if lote_num not in merged_lotes:
                        merged_lotes[lote_num] = {
                            'lote_number': lote_num,
                            'description': lote.get('description', ''),
                            'total_value': lote.get('total_value'),
                            'items': {}
                        }
                    
                    # Merge items within this lote
                    if lote.get('items'):
                        for item in lote['items']:
                            item_num = item.get('item_number')
                            if item_num:
                                # Keep the item with the most detailed specification
                                existing_item = merged_lotes[lote_num]['items'].get(item_num)
                                item_spec = item.get('specifications') or ''
                                existing_spec = existing_item.get('specifications') or '' if existing_item else ''
                                
                                # Ensure both are strings before length comparison
                                item_spec_len = len(str(item_spec)) if item_spec else 0
                                existing_spec_len = len(str(existing_spec)) if existing_spec else 0
                                
                                if not existing_item or item_spec_len > existing_spec_len:
                                    merged_lotes[lote_num]['items'][item_num] = item
        
        # Update merged data
        merged['technical_specifications'] = merged_specifications
        merged['financial_requirements'] = merged_financial_requirements
        
        # Merge delivery information
        merged_delivery = {}
        for json_data in json_data_list:
            if json_data.get('delivery_info'):
                delivery = json_data['delivery_info']
                if delivery.get('delivery_address') and not merged_delivery.get('delivery_address'):
                    merged_delivery['delivery_address'] = delivery['delivery_address']
                if delivery.get('delivery_schedule'):
                    if 'delivery_schedule' not in merged_delivery:
                        merged_delivery['delivery_schedule'] = []
                    for schedule in delivery['delivery_schedule']:
                        if schedule not in merged_delivery['delivery_schedule']:
                            merged_delivery['delivery_schedule'].append(schedule)
                if delivery.get('total_delivery_time'):
                    merged_delivery['total_delivery_time'] = delivery['total_delivery_time']
        
        if merged_delivery:
            merged['delivery_info'] = merged_delivery
        
        # Convert merged lotes back to list format
        if merged_lotes:
            lotes_list = []
            for lote_num, lote_data in sorted(merged_lotes.items()):
                lote_data['items'] = list(lote_data['items'].values())
                lotes_list.append(lote_data)
            merged['lotes'] = lotes_list
        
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
            
            # Financial requirements for participants (with character limit to prioritize technical specs)
            if merged_data.get('financial_requirements'):
                md_content.append("")
                md_content.append("### 💼 **Requisitos Financeiros para Participação:**")
                
                # Limit financial requirements section to prevent overwhelming output
                financial_text = ""
                for req in merged_data['financial_requirements']:
                    new_line = f"- {req}\n"
                    if len(financial_text + new_line) > 1500:  # Limit to ~1500 characters
                        md_content.append("- [Requisitos financeiros adicionais truncados para priorizar especificações técnicas]")
                        break
                    financial_text += new_line
                    md_content.append(f"- {req}")
            
            # If no financial info found
            if not merged_data.get('estimated_total_value') and not any(financial.values() if financial else []):
                md_content.append("⚠️ **NENHUMA INFORMAÇÃO FINANCEIRA ESPECÍFICA ENCONTRADA**")
                md_content.append("- Os documentos podem conter orçamento sigiloso")
                md_content.append("- Valores podem estar em anexos não disponíveis")
                md_content.append("- Recomenda-se consultar edital completo ou contatar órgão licitante")
            
            md_content.append("")
        
        # CRUCIAL: Detailed specifications table with REAL data from ALL LOTES
        if merged_data.get('lotes'):
            md_content.append("## 🔧 ESPECIFICAÇÕES TÉCNICAS DETALHADAS")
            md_content.append("*Especificações extraídas e preservadas dos documentos originais*")
            md_content.append("")
            
            # Calculate total quantities for summary
            total_items = 0
            total_quantity = 0
            for lote in merged_data['lotes']:
                if lote.get('items'):
                    total_items += len(lote['items'])
                    for item in lote['items']:
                        qty_str = item.get('quantity', '0')
                        try:
                            # Extract numeric part from quantity string
                            qty_num = float(qty_str.replace(',', '.').split()[0]) if qty_str and qty_str != 'N/A' else 0
                            total_quantity += qty_num
                        except:
                            pass
            
            if total_quantity > 0:
                md_content.append(f"### 📊 **RESUMO: {total_items} itens, {total_quantity:,.0f} unidades totais**")
                md_content.append("")
            
            md_content.append("| Lote | Item | Descrição | Quantidade | Cronograma Entrega | Especificação |")
            md_content.append("|------|------|-----------|------------|-------------------|---------------|")
            
            # Process ALL lotes, not just the first one
            for lote in merged_data['lotes']:
                if lote.get('items'):
                    lote_num = lote.get('lote_number', 'N/A')
                    items = lote['items']
                    items_sorted = sorted(items, key=lambda x: int(x.get('item_number', '0')) if x.get('item_number', '').isdigit() else 999)
                    
                    for item in items_sorted:
                        item_num = item.get('item_number', '')
                        description = item.get('description', '')
                        quantity = item.get('quantity', 'N/A')
                        unit = item.get('unit', '')
                        specification = item.get('specifications', 'Não especificado')
                        
                        # Format quantity with unit
                        qty_display = f"{quantity} {unit}" if unit else quantity
                        
                        # Format delivery schedule
                        delivery_schedule = item.get('delivery_schedule', [])
                        if delivery_schedule and isinstance(delivery_schedule, list):
                            schedule_parts = []
                            for schedule in delivery_schedule:
                                if isinstance(schedule, dict):
                                    qty = schedule.get('quantity', '')
                                    days = schedule.get('deadline_days', '')
                                    if qty and days:
                                        schedule_parts.append(f"{qty} em {days}d")
                            schedule_display = "; ".join(schedule_parts) if schedule_parts else "N/A"
                        else:
                            schedule_display = "N/A"
                        
                        # Ensure we show actual specification data
                        if specification and specification != 'Não especificado':
                            # Clean up the specification for table display
                            specification = specification.replace('|', '\\|')  # Escape pipes for markdown
                            if len(specification) > 120:
                                specification = specification[:117] + "..."
                        else:
                            specification = "A definir"
                        
                        # Create concise one-liner for budget PDFs or truncate long descriptions
                        if len(description) > 80:
                            # Check if this is a concise format already (contains qty and days)
                            if " - Qty:" in description and " - Prazo:" in description:
                                # Already concise, keep as is
                                pass
                            else:
                                # Truncate long descriptions
                                description = description[:77] + "..."
                        
                        md_content.append(f"| {lote_num} | {item_num} | {description} | {qty_display} | {schedule_display} | {specification} |")
            
            md_content.append("")
        
        # Additional technical specifications (NON-financial)
        if merged_data.get('technical_specifications'):
            md_content.append("## 📋 ESPECIFICAÇÕES TÉCNICAS ADICIONAIS")
            for key, value in merged_data['technical_specifications'].items():
                # Skip financial requirements that should be in financial section
                if not any(fin_word in key.lower() for fin_word in ['liquidez', 'endividamento', 'financeiro', 'garantia']):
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
        
        # Delivery information
        if merged_data.get('delivery_info'):
            delivery = merged_data['delivery_info']
            if any(delivery.values()):
                md_content.append("## 🚚 INFORMAÇÕES DE ENTREGA")
                
                if delivery.get('delivery_address'):
                    md_content.append(f"- **Local de Entrega:** {delivery['delivery_address']}")
                
                if delivery.get('delivery_schedule'):
                    md_content.append("- **Cronograma de Entrega:**")
                    for schedule in delivery['delivery_schedule']:
                        if isinstance(schedule, dict):
                            qty = schedule.get('quantity', '')
                            days = schedule.get('deadline_days', '')
                            notes = schedule.get('notes', '')
                            line = f"  - **{qty} unidades** em **{days} dias**"
                            if notes:
                                line += f" ({notes})"
                            md_content.append(line)
                
                if delivery.get('total_delivery_time'):
                    md_content.append(f"- **Prazo Total:** {delivery['total_delivery_time']}")
                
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
        md_content.append("*Gerada automaticamente pelo EditalAnalyzer com Gemini 2.0 Flash*")
        
        return '\n'.join(md_content)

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
                    
                # Check if there are nested RAR files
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
    
    async def _analyze_with_gemini(self, text: str) -> str:
        """
        Send text to Gemini model via Vertex AI for analysis.
        
        Args:
            text: Text to analyze
            
        Returns:
            Analysis result as a string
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
            TAREFA: Analisar documento de licitação/processo e extrair informações estruturadas em formato JSON com FOCO ESPECIAL EM VALORES FINANCEIROS E QUANTIDADES.

            INSTRUÇÕES IMPORTANTES:
            1. Procure informações em TODO o documento, incluindo anexos, termos de referência, editais, atas, etc.
            2. Para tabelas de itens, extraia TODOS os dados disponíveis: item, descrição, quantidade, unidade, valor unitário, valor total
            3. Se encontrar múltiplos lotes, organize-os separadamente - EXTRAIA TODOS OS LOTES, não apenas o primeiro!
            4. Para valores monetários, mantenha o formato original (R$ X.XXX,XX)
            5. Para datas, use formato DD/MM/AAAA quando possível
            6. QUANTIDADES: procure intensivamente por quantidades (ex: 500 unidades, 1000 metros, etc.)
            7. LOTES EM PLANILHAS DE ORÇAMENTO: Para PDFs de planilha de orçamento, crie descrições CONCISAS de uma linha por lote
               - Formato: "Lote X: [produto principal] - Qty: [quantidade] - Prazo: [dias] dias"
               - Exemplo: "Lote 1: Meio cultura microbiologia - Qty: 9 UN - Prazo: 30-60 dias"
               - IGNORE endereços de entrega para manter concisão

            ⚠️ ATENÇÃO ESPECIAL PARA VALORES FINANCEIROS E QUANTIDADES:
            - Procure ATENTAMENTE por qualquer valor em R$ (Real) ou US$ (Dólar) em TODO o documento
            - Valores podem aparecer como: R$ 1.000,00 | R$ 1000,00 | 1.000,00 reais | mil reais | US$ 500.00
            - Verifique seções como: orçamento, planilha de custos, valor estimado, preço máximo, dotação orçamentária
            - Identifique se é valor UNITÁRIO, TOTAL, POR LOTE, ou GLOBAL do processo
            - Inclua valores de garantia, seguros, multas se mencionados
            - Se não encontrar valores explícitos, procure por termos como "conforme orçamento anexo", "valor a ser definido", "sigilo orçamentário"
            
            🚚 ATENÇÃO ESPECIAL PARA CRONOGRAMAS DE ENTREGA:
            - Procure intensivamente por cronogramas de entrega, delivery schedules, prazos de entrega
            - Capture TODAS as quantidades e prazos (ex: 200 unidades em 60 dias, 150 em 90 dias)
            - Números de dias, meses, prazos são CRÍTICOS para o processo
            - Procure por tabelas com "Qtde", "Quantidade", "Prazo", "Dias", "Cronograma"
            
            ⚠️ SEPARAÇÃO DE INFORMAÇÕES FINANCEIRAS:
            - financial_details = valores monetários do orçamento (R$, US$, preços)
            - financial_requirements = requisitos financeiros para participantes (liquidez, endividamento, garantias)
            - technical_specifications = especificações técnicas do produto/serviço (não financeiras)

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
              "financial_requirements": [
                "string - requisitos financeiros para participação (liquidez, endividamento, garantias, etc.)"
              ],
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
                      "description": "string - descrição CONCISA em uma linha para planilhas de orçamento (ex: 'Meio cultura XLD - 3 UN - 30 dias')",
                      "quantity": "string - quantidade TOTAL solicitada (ex: 500, 1000)",
                      "unit": "string - unidade (UN, M, KG, etc.)",
                      "estimated_value": "string - valor unitário estimado",
                      "specifications": "string - especificações técnicas resumidas",
                      "delivery_schedule": [
                        {
                          "quantity": "string - quantidade parcial (ex: 200)",
                          "deadline_days": "string - prazo em dias (ex: 60, 90, 120)",
                          "notes": "string - observações sobre a entrega"
                        }
                      ]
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
              "delivery_info": {
                "delivery_address": "string - local de entrega",
                "delivery_schedule": [
                  {
                    "quantity": "string - quantidade",
                    "deadline_days": "string - prazo em dias",
                    "notes": "string - observações"
                  }
                ],
                "total_delivery_time": "string - prazo total máximo"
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
            - Extraia TODOS os itens de tabelas encontradas

            Documento para análise:
            """
            
            # Check if this is a budget PDF that needs chunking for multiple lotes
            is_budget_pdf = ("planilha" in text.lower() and "orçamento" in text.lower()) or \
                           ("lote" in text.lower() and text.lower().count("lote") > 10)
            
            if is_budget_pdf and len(text) > 20000:
                # Use chunking strategy for budget PDFs with multiple lotes
                logger.info(f"Budget PDF detected with {len(text)} characters. Using chunking strategy...")
                return await self._analyze_budget_pdf_chunked(prompt, text)
            
            # Standard processing for other documents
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
                        "max_output_tokens": 8192,  # Maximum for Gemini 2.0 Flash (up to 8193)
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
    
    async def _analyze_budget_pdf_chunked(self, prompt: str, text: str) -> str:
        """
        Analyze budget PDF with chunking strategy to capture all lotes.
        
        Args:
            prompt: Base analysis prompt
            text: Full text from budget PDF
            
        Returns:
            Consolidated analysis result
        """
        try:
            # Create a specialized prompt for budget PDF chunks
            chunk_prompt = """
            TAREFA ESPECIAL: Analisar CHUNK de planilha orçamentária e extrair TODOS os lotes encontrados.
            
            FOCO EXCLUSIVO:
            - Extrair TODOS os lotes mencionados no chunk
            - Para cada lote: número, itens, quantidades, prazos de entrega
            - Manter descrições CONCISAS: "Lote X: [produto] - Qty: [quantidade] - Prazo: [dias]d"
            - IGNORAR endereços de entrega
            
            RETORNE JSON VÁLIDO com esta estrutura:
            {
              "chunk_id": "string - identificador do chunk",
              "lotes": [
                {
                  "lote_number": "string - número do lote",
                  "description": "string - descrição concisa do lote",
                  "items": [
                    {
                      "item_number": "string",
                      "description": "string - descrição concisa em uma linha",
                      "quantity": "string - quantidade",
                      "unit": "string - unidade",
                      "delivery_schedule": [
                        {
                          "quantity": "string - quantidade parcial",
                          "deadline_days": "string - prazo em dias"
                        }
                      ]
                    }
                  ]
                }
              ]
            }
            
            Chunk para análise:
            """
            
            # Split text into chunks that can fit within token limits
            chunks = self._create_budget_chunks(text)
            logger.info(f"Split budget PDF into {len(chunks)} chunks")
            
            all_chunk_results = []
            
            # Process each chunk
            for i, chunk in enumerate(chunks):
                try:
                    logger.info(f"Processing budget chunk {i+1}/{len(chunks)} ({len(chunk)} chars)")
                    
                    # Run analysis on chunk
                    loop = asyncio.get_event_loop()
                    response = await loop.run_in_executor(
                        None,
                        lambda c=chunk, idx=i: self.model.generate_content(
                            chunk_prompt + f"\nCHUNK_{idx+1}:\n" + c,
                            generation_config={
                                "max_output_tokens": 8192,
                                "temperature": 0.1,
                                "top_p": 0.8,
                                "top_k": 20
                            }
                        )
                    )
                    
                    if hasattr(response, 'text'):
                        # Parse chunk result
                        chunk_data = self._parse_json_response(response.text)
                        if chunk_data and chunk_data.get('lotes'):
                            all_chunk_results.append(chunk_data)
                            logger.info(f"Chunk {i+1} extracted {len(chunk_data['lotes'])} lotes")
                        else:
                            logger.warning(f"Chunk {i+1} failed to extract valid lote data")
                    
                except Exception as e:
                    logger.error(f"Error processing chunk {i+1}: {e}")
                    continue
            
            # Consolidate all chunk results
            consolidated_data = self._consolidate_budget_chunks(all_chunk_results)
            
            if consolidated_data:
                logger.info(f"Successfully consolidated {len(consolidated_data.get('lotes', []))} lotes from chunks")
                self._last_parsed_json = consolidated_data
                return self._create_structured_report(consolidated_data)
            else:
                logger.warning("Failed to consolidate chunk data, falling back to truncated analysis")
                # Fallback to standard analysis with truncated text
                return await self._analyze_with_gemini_standard(prompt, text[:50000])
                
        except Exception as e:
            logger.error(f"Error in chunked budget analysis: {e}")
            logger.error(traceback.format_exc())
            return f"Chunked analysis failed: {str(e)}"
    
    def _create_budget_chunks(self, text: str) -> List[str]:
        """Create smart chunks from budget PDF text."""
        chunks = []
        
        # Look for lote boundaries in the text
        lote_pattern = r'(?i)lote\s+(\d+)'
        import re
        lote_matches = list(re.finditer(lote_pattern, text))
        
        if len(lote_matches) > 1:
            # Split by lote boundaries
            logger.info(f"Found {len(lote_matches)} lote markers, splitting by lotes")
            
            chunk_size = 35000  # Conservative chunk size
            current_chunk = ""
            
            for i, match in enumerate(lote_matches):
                # Get text from current lote to next lote (or end)
                start_pos = match.start()
                end_pos = lote_matches[i + 1].start() if i + 1 < len(lote_matches) else len(text)
                lote_text = text[start_pos:end_pos]
                
                # If adding this lote would exceed chunk size, start new chunk
                if current_chunk and len(current_chunk + lote_text) > chunk_size:
                    chunks.append(current_chunk)
                    current_chunk = lote_text
                else:
                    current_chunk += lote_text
            
            # Add final chunk
            if current_chunk:
                chunks.append(current_chunk)
        else:
            # Fallback: split by character count
            logger.info("No clear lote boundaries found, using character-based chunking")
            chunk_size = 35000
            for i in range(0, len(text), chunk_size):
                chunks.append(text[i:i + chunk_size])
        
        return chunks
    
    def _consolidate_budget_chunks(self, chunk_results: List[Dict]) -> Optional[Dict]:
        """Consolidate results from multiple budget chunks."""
        if not chunk_results:
            return None
        
        consolidated = {
            "processo_id": "CONSOLIDATED_BUDGET",
            "organization": "Consolidated from budget chunks",
            "object_description": "Multi-lote procurement from budget analysis",
            "lotes": []
        }
        
        # Merge all lotes from chunks
        seen_lotes = set()
        for chunk_data in chunk_results:
            for lote in chunk_data.get('lotes', []):
                lote_num = lote.get('lote_number')
                if lote_num and lote_num not in seen_lotes:
                    consolidated['lotes'].append(lote)
                    seen_lotes.add(lote_num)
                elif lote_num in seen_lotes:
                    # Merge items from duplicate lotes
                    existing_lote = next((l for l in consolidated['lotes'] if l.get('lote_number') == lote_num), None)
                    if existing_lote and lote.get('items'):
                        existing_lote.setdefault('items', []).extend(lote['items'])
        
        # Sort lotes by number
        try:
            consolidated['lotes'].sort(key=lambda x: int(x.get('lote_number', '0')))
        except:
            pass
        
        return consolidated
    
    async def _analyze_with_gemini_standard(self, prompt: str, text: str) -> str:
        """Standard Gemini analysis (non-chunked)."""
        loop = asyncio.get_event_loop()
        response = await loop.run_in_executor(
            None,
            lambda: self.model.generate_content(
                prompt + text,
                generation_config={
                    "max_output_tokens": 8192,
                    "temperature": 0.1,
                    "top_p": 0.8,
                    "top_k": 20
                }
            )
        )
        
        if hasattr(response, 'text'):
            return response.text
        return str(response)
    
    def _parse_json_response(self, response_text: str) -> Optional[Dict[str, Any]]:
        """
        Parse JSON response from Gemini, handling potential markdown formatting.
        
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
            # Try to extract JSON from within the text
            json_start = response_text.find('{')
            json_end = response_text.rfind('}')
            
            if json_start >= 0 and json_end > json_start:
                try:
                    json_part = response_text[json_start:json_end + 1]
                    parsed_data = json.loads(json_part)
                    logger.info("Successfully extracted and parsed JSON from response")
                    return parsed_data
                except json.JSONDecodeError:
                    logger.warning("Failed to extract valid JSON from response")
            
            return None
        except Exception as e:
            logger.error(f"Unexpected error parsing JSON response: {e}")
            return None
    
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


if __name__ == "__main__":
    import asyncio
    asyncio.run(test_analyzer())