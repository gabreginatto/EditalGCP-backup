#!/usr/bin/env python3
"""
EditalAnalyzer BIG - Specialized analyzer for large ZIP files with many documents.

This analyzer extends the base EditalAnalyzer to efficiently handle large archives
by using a "gold mine" strategy - identifying and analyzing only the most valuable
document rather than processing every file.

Key differences from base analyzer:
- Smart document discovery based on filename patterns and content preview
- Cost optimization by analyzing only 1 high-value document per archive
- Enhanced for large procurement document collections (>8MB archives)
"""

import os
import re
import logging
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import dataclass

# Import the base analyzer
try:
    from .edital_analyzer import EditalAnalyzer
except ImportError:
    # Fallback for direct execution
    from edital_analyzer import EditalAnalyzer

# Configure logging
logger = logging.getLogger(__name__)

@dataclass
class DocumentCandidate:
    """Represents a candidate document for gold mine analysis."""
    file_path: str
    filename: str
    confidence_score: float
    content_preview: str = ""
    file_size: int = 0

class EditalAnalyzerBIG(EditalAnalyzer):
    """
    Specialized analyzer for large ZIP archives containing many procurement documents.
    
    Uses a smart "gold mine" strategy to identify and analyze only the most valuable
    document rather than processing every file in the archive.
    """
    
    def __init__(self, project_id: str, location: str = "us-central1", 
                 model_id: str = "gemini-2.0-flash-001", output_dir: str = "./analysis_results"):
        """Initialize the BIG analyzer with base functionality."""
        super().__init__(project_id, location, model_id, output_dir)
        
        # Gold mine discovery configuration
        self.confidence_keywords = {
            'high': [
                'edital', 'licitacao', 'licitação', 'pregao', 'pregão', 'termo_referencia',
                'termo_de_referencia', 'planilha', 'orcamento', 'orçamento', 'anexo',
                'especificacao', 'especificação', 'proposta', 'minuta'
            ],
            'medium': [
                'contrato', 'memorial', 'descritivo', 'tecnico', 'técnico', 'cronograma',
                'projeto', 'basico', 'básico'
            ],
            'low': [
                'lei', 'decreto', 'portaria', 'instrucao', 'instrução', 'aviso', 'publicacao',
                'publicação', 'extrato', 'ata', 'resultado'
            ]
        }
    
    async def _analyze_archive(self, archive_path: str, extension: str) -> Dict[str, Any]:
        """
        Override base archive analysis to use gold mine strategy for large archives.
        
        For large archives (>8MB), uses gold mine discovery to analyze only the most
        valuable document. For smaller archives, falls back to base implementation.
        """
        # Check archive size
        archive_size = os.path.getsize(archive_path)
        size_mb = archive_size / (1024 * 1024)
        
        logger.info(f"📦 Analyzing archive: {archive_path} ({size_mb:.1f} MB)")
        
        # Use gold mine strategy for large archives
        if size_mb > 8.0:
            logger.info(f"🔍 Large archive detected ({size_mb:.1f} MB) - using gold mine strategy")
            return await self._analyze_large_archive_with_gold_mine(archive_path, extension)
        else:
            logger.info(f"📄 Small archive ({size_mb:.1f} MB) - using standard analysis")
            return await super()._analyze_archive(archive_path, extension)
    
    async def _analyze_large_archive_with_gold_mine(self, archive_path: str, extension: str) -> Dict[str, Any]:
        """
        Analyze large archive using gold mine strategy.
        
        Steps:
        1. Extract archive contents
        2. Discover gold mine document (highest confidence)
        3. Analyze only the gold mine document
        4. Clean up extracted files
        """
        try:
            # Create temporary directory for extraction
            import tempfile
            temp_dir = tempfile.mkdtemp(prefix="edital_big_")
            
            # Extract archive
            if extension.lower() == '.zip':
                extracted_files = await self._extract_zip(archive_path, temp_dir)
            elif extension.lower() == '.rar':
                extracted_files = await self._extract_rar(archive_path, temp_dir)
            else:
                raise ValueError(f"Unsupported archive format: {extension}")
            
            if not extracted_files:
                return {
                    "success": False,
                    "error": "No files extracted from archive",
                    "original_file": archive_path
                }
            
            # Discover gold mine document
            gold_mine_doc = await self._discover_gold_mine_document(extracted_files)
            
            if not gold_mine_doc:
                return {
                    "success": False,
                    "error": "No suitable gold mine document found",
                    "original_file": archive_path,
                    "extracted_files": len(extracted_files)
                }
            
            logger.info(f"🏆 Gold mine document identified: {gold_mine_doc.filename} (confidence: {gold_mine_doc.confidence_score:.2f})")
            
            # Analyze the gold mine document
            result = await self._analyze_gold_mine_document(gold_mine_doc, archive_path)
            
            # Add metadata about the gold mine strategy
            result.update({
                "analysis_strategy": "gold_mine",
                "archive_size_mb": round(os.path.getsize(archive_path) / (1024 * 1024), 1),
                "total_documents": len(extracted_files),
                "gold_mine_document": gold_mine_doc.filename,
                "gold_mine_confidence": round(gold_mine_doc.confidence_score, 2)
            })
            
            return result
            
        except Exception as e:
            logger.error(f"Error in gold mine analysis: {e}")
            return {
                "success": False,
                "error": f"Gold mine analysis failed: {str(e)}",
                "original_file": archive_path
            }
        finally:
            # Clean up temporary directory
            try:
                if 'temp_dir' in locals():
                    import shutil
                    shutil.rmtree(temp_dir, ignore_errors=True)
                    logger.debug(f"Cleaned up temporary directory: {temp_dir}")
            except Exception as e:
                logger.warning(f"Could not clean up temporary directory: {e}")
    
    async def _discover_gold_mine_document(self, file_paths: List[str]) -> Optional[DocumentCandidate]:
        """
        Discover the gold mine document from extracted files.
        
        Uses filename analysis and content preview to identify the most valuable
        document for analysis.
        """
        candidates = []
        
        # Filter for PDF files only
        pdf_files = [f for f in file_paths if f.lower().endswith('.pdf')]
        
        if not pdf_files:
            logger.warning("No PDF files found in archive")
            return None
        
        logger.info(f"🔍 Evaluating {len(pdf_files)} PDF candidates for gold mine analysis")
        
        for pdf_path in pdf_files:
            try:
                filename = os.path.basename(pdf_path).lower()
                file_size = os.path.getsize(pdf_path)
                
                # Calculate confidence score based on filename
                confidence = self._calculate_filename_confidence(filename)
                
                # Get content preview for high confidence files
                content_preview = ""
                if confidence > 0.3:  # Only preview promising files
                    content_preview = await self._get_content_preview(pdf_path)
                    # Boost confidence if content contains procurement indicators
                    if self._has_procurement_indicators(content_preview):
                        confidence += 0.2
                
                candidate = DocumentCandidate(
                    file_path=pdf_path,
                    filename=os.path.basename(pdf_path),
                    confidence_score=confidence,
                    content_preview=content_preview,
                    file_size=file_size
                )
                
                candidates.append(candidate)
                logger.debug(f"Candidate: {candidate.filename} (confidence: {confidence:.2f})")
                
            except Exception as e:
                logger.warning(f"Error evaluating candidate {pdf_path}: {e}")
                continue
        
        if not candidates:
            return None
        
        # Sort by confidence score and return the best candidate
        candidates.sort(key=lambda x: x.confidence_score, reverse=True)
        best_candidate = candidates[0]
        
        logger.info(f"🏆 Best candidate: {best_candidate.filename} (confidence: {best_candidate.confidence_score:.2f})")
        
        return best_candidate
    
    def _calculate_filename_confidence(self, filename: str) -> float:
        """Calculate confidence score based on filename patterns."""
        confidence = 0.0
        
        # High confidence keywords
        for keyword in self.confidence_keywords['high']:
            if keyword in filename:
                confidence += 0.3
        
        # Medium confidence keywords  
        for keyword in self.confidence_keywords['medium']:
            if keyword in filename:
                confidence += 0.2
        
        # Low confidence keywords (reduce score)
        for keyword in self.confidence_keywords['low']:
            if keyword in filename:
                confidence -= 0.1
        
        # Boost for files with numbers (likely item lists)
        if re.search(r'\d+', filename):
            confidence += 0.1
        
        # Boost for files with "anexo" or "planilha"
        if any(word in filename for word in ['anexo', 'planilha']):
            confidence += 0.2
        
        return max(0.0, min(1.0, confidence))  # Clamp between 0 and 1
    
    async def _get_content_preview(self, pdf_path: str, max_pages: int = 3) -> str:
        """Get a quick content preview from the first few pages of a PDF."""
        try:
            import pdfplumber
            
            preview_text = ""
            with pdfplumber.open(pdf_path) as pdf:
                pages_to_check = min(max_pages, len(pdf.pages))
                
                for i in range(pages_to_check):
                    page = pdf.pages[i]
                    page_text = page.extract_text() or ""
                    preview_text += page_text + "\n"
                    
                    # Stop early if we have enough content
                    if len(preview_text) > 2000:
                        break
            
            return preview_text[:2000]  # Limit preview size
            
        except Exception as e:
            logger.warning(f"Error getting content preview from {pdf_path}: {e}")
            return ""
    
    def _has_procurement_indicators(self, content: str) -> bool:
        """Check if content contains strong indicators of procurement documents."""
        if not content:
            return False
        
        content_lower = content.lower()
        
        # Strong procurement indicators
        indicators = [
            'objeto:', 'lote', 'item', 'quantidade', 'unidade', 'preço', 'valor',
            'especificação', 'entrega', 'prazo', 'proposta', 'licitação', 'pregão'
        ]
        
        indicator_count = sum(1 for indicator in indicators if indicator in content_lower)
        
        return indicator_count >= 3  # Require at least 3 indicators
    
    async def _analyze_gold_mine_document(self, gold_mine: DocumentCandidate, archive_path: str) -> Dict[str, Any]:
        """
        Analyze the identified gold mine document.
        
        Uses the base analyzer's PDF analysis but with enhanced context about
        being part of a large document collection.
        """
        try:
            logger.info(f"📊 Analyzing gold mine document: {gold_mine.filename}")
            
            # Use base analyzer's PDF analysis method
            result = await self._analyze_pdf(gold_mine.file_path)
            
            # Enhanced the result with gold mine context
            if result.get("success"):
                result.update({
                    "gold_mine_analysis": True,
                    "source_archive": os.path.basename(archive_path),
                    "gold_mine_confidence": gold_mine.confidence_score,
                    "analysis_method": "focused_gold_mine"
                })
                
                # Update the analysis file name to reflect it came from an archive
                if "analysis_file" in result:
                    base_name = os.path.splitext(os.path.basename(archive_path))[0]
                    new_name = f"{base_name}_gold_mine_analysis.md"
                    old_path = result["analysis_file"]
                    new_path = os.path.join(os.path.dirname(old_path), new_name)
                    
                    try:
                        os.rename(old_path, new_path)
                        result["analysis_file"] = new_path
                        logger.info(f"Renamed analysis file to: {new_name}")
                    except Exception as e:
                        logger.warning(f"Could not rename analysis file: {e}")
            
            return result
            
        except Exception as e:
            logger.error(f"Error analyzing gold mine document: {e}")
            return {
                "success": False,
                "error": f"Gold mine document analysis failed: {str(e)}",
                "original_file": gold_mine.file_path
            }

# Export the class
__all__ = ['EditalAnalyzerBIG']