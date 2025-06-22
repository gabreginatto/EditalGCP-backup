#!/usr/bin/env python3
"""
Core analyzer module for EditalAnalyzer.

This module contains the main document analysis logic, including document
classification, processing strategies, and report generation.
"""

import os
import asyncio
import logging
import json
import re
import time
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple
from dataclasses import asdict

from models import ProcessoItem, ProcessoLote, ProcessoReport

logger = logging.getLogger("EditalAnalyzer.Analyzer")


class DocumentAnalyzer:
    """Core document analysis logic and processing strategies."""
    
    def __init__(self, extractor, llm_backend, merger):
        self.extractor = extractor
        self.llm_backend = llm_backend
        self.merger = merger
        
        # Analysis configuration
        self.config = {
            "max_chars_before_chunking": 14000,  # ~3500 tokens for PT-BR
            "chunk_token_limit": 3500,
            "max_pages_preview": 2,
            "admin_doc_threshold": 0.7,
            "similarity_threshold": 0.8
        }

    async def _analyze_pdf(self, pdf_path: str, debug: bool = False, enable_tabular: bool = True) -> Dict[str, Any]:
        """Analyze a single PDF file."""
        logger.info(f"Starting PDF analysis: {pdf_path}")
        
        if not os.path.exists(pdf_path):
            logger.error(f"PDF file not found: {pdf_path}")
            return {"error": f"File not found: {pdf_path}"}
        
        try:
            # Step 1: Document classification
            classification = await self._classify_document_type(pdf_path)
            logger.info(f"Document classification: {classification}")
            
            if debug:
                logger.info(f"Classification result: {classification}")
            
            # Step 2: Check if document is relevant
            if not classification.get("relevante", True):
                logger.info("Document classified as not relevant, skipping analysis")
                return {
                    "skipped": True,
                    "reason": "Document not relevant for tender analysis",
                    "classification": classification
                }
            
            # Step 3: Choose analysis strategy based on document type and size
            text_preview = await self.extractor._extract_text_preview(pdf_path, max_chars=8000)
            
            # Check if document looks administrative
            if self._looks_like_administrative_document(text_preview):
                logger.info("Document appears to be administrative, using simplified analysis")
                return await self._analyze_administrative_document(pdf_path, text_preview)
            
            # Step 4: Try tabular extraction first if enabled
            if enable_tabular:
                tabular_result = await self._try_tabular_extraction(pdf_path)
                if tabular_result and not tabular_result.get("error"):
                    logger.info("Successfully extracted tabular data")
                    return await self._convert_tabular_to_analysis_format(tabular_result)
            
            # Step 5: Full text analysis
            full_text = await self.extractor._extract_text(pdf_path)
            
            if len(full_text) > self.config["max_chars_before_chunking"]:
                logger.info("Document is large, using multi-pass analysis")
                return await self._analyze_large_document_multipass(full_text, pdf_path)
            else:
                logger.info("Document is small enough for single-pass analysis")
                return await self._analyze_single_document(full_text)
            
        except Exception as e:
            logger.error(f"PDF analysis failed: {e}")
            return {"error": str(e)}

    async def _classify_document_type(self, file_path: str) -> Dict[str, Any]:
        """Classify document type and relevance."""
        try:
            # Extract preview for classification
            preview = await self.extractor._extract_text_preview(file_path, max_chars=3000)
            
            if not preview:
                return {
                    "relevante": True,  # Default to relevant if preview fails
                    "confianca": 0.5,
                    "tipo_documento": "desconhecido",
                    "motivo": "Falha na extração de preview"
                }
            
            # Use LLM for classification
            return await self.llm_backend._classify_relevance(preview)
            
        except Exception as e:
            logger.error(f"Document classification failed: {e}")
            return {
                "relevante": True,  # Default to relevant on error
                "confianca": 0.5,
                "tipo_documento": "erro",
                "motivo": f"Erro na classificação: {e}"
            }

    def _classify_document_priority(self, text_preview: str) -> str:
        """Classify document priority based on content."""
        text_lower = text_preview.lower()
        
        # High priority indicators
        high_priority_keywords = [
            'edital', 'licitação', 'pregão', 'concorrência',
            'tomada de preços', 'convite', 'rdc', 'bec'
        ]
        
        # Medium priority indicators  
        medium_priority_keywords = [
            'termo de referência', 'especificação técnica',
            'planilha orçamentária', 'orçamento', 'anexo'
        ]
        
        # Low priority indicators
        low_priority_keywords = [
            'ata', 'resultado', 'comunicado', 'esclarecimento',
            'retificação', 'aditamento'
        ]
        
        # Count matches
        high_matches = sum(1 for keyword in high_priority_keywords if keyword in text_lower)
        medium_matches = sum(1 for keyword in medium_priority_keywords if keyword in text_lower)
        low_matches = sum(1 for keyword in low_priority_keywords if keyword in text_lower)
        
        if high_matches >= 2:
            return "high"
        elif high_matches >= 1 or medium_matches >= 2:
            return "medium"
        elif medium_matches >= 1 or low_matches >= 1:
            return "low"
        else:
            return "unknown"

    def _looks_like_administrative_document(self, text_preview: str) -> bool:
        """Check if document appears to be administrative rather than substantive."""
        if not text_preview:
            return False
        
        text_lower = text_preview.lower()
        
        # Administrative indicators
        admin_indicators = [
            'comunicado', 'aviso', 'esclarecimento', 'retificação',
            'aditamento', 'resultado', 'homologação', 'adjudicação',
            'suspensão', 'cancelamento', 'revogação', 'anulação'
        ]
        
        # Substantive indicators
        substantive_indicators = [
            'objeto:', 'especificação', 'item', 'quantidade', 'valor',
            'planilha', 'orçamento', 'termo de referência'
        ]
        
        admin_count = sum(1 for indicator in admin_indicators if indicator in text_lower)
        substantive_count = sum(1 for indicator in substantive_indicators if indicator in text_lower)
        
        # If more administrative indicators than substantive, likely administrative
        admin_ratio = admin_count / (admin_count + substantive_count + 1)
        
        return admin_ratio > self.config["admin_doc_threshold"]

    def _has_meaningful_items(self, lotes: List[Dict[str, Any]]) -> bool:
        """Check if lotes contain meaningful procurement items rather than form templates."""
        if not lotes:
            return False
        
        meaningful_count = 0
        total_items = 0
        
        for lote in lotes:
            items = lote.get("items", [])
            for item in items:
                total_items += 1
                description = item.get("description", "")
                
                if self._is_meaningful_procurement_item(description):
                    meaningful_count += 1
        
        if total_items == 0:
            return False
        
        # Require at least 30% of items to be meaningful
        meaningful_ratio = meaningful_count / total_items
        logger.info(f"Meaningful items ratio: {meaningful_ratio:.2f} ({meaningful_count}/{total_items})")
        return meaningful_ratio >= 0.3

    def _is_meaningful_procurement_item(self, description: str) -> bool:
        """Check if an item description represents actual procurement content."""
        if not description:
            return False
        
        desc_lower = str(description).lower().strip()
        
        # Form template indicators (same as in extractor)
        template_indicators = {
            'bloco de rascunho', 'caneta esferográfica', 'lápis preto', 'borracha branca',
            'apontador', 'clips para papel', 'grampeador', 'tesoura escolar', 'cola branca',
            'régua', 'envelope', 'papel ofício', 'detergente neutro', 'água sanitária',
            'desinfetante', 'sabão em pó', 'esponja de aço', 'pano de chão', 'saco de lixo',
            'vassoura', 'rodo', 'pá de lixo', 'análise', 'acessórios', 'dados o solicitante',
            'listar os componentes', 'descrição do lote'
        }
        
        # Check if description is a template indicator
        if desc_lower in template_indicators:
            return False
        
        # Check for placeholder patterns
        placeholder_patterns = [
            r'^[01234567890]+$',  # Just numbers
            r'^item \d+$',        # "Item 1", "Item 2", etc.
            r'^[a-z]{1,3}$',      # Single letters
        ]
        
        for pattern in placeholder_patterns:
            if re.match(pattern, desc_lower):
                return False
        
        # Procurement content indicators
        procurement_indicators = [
            'conjunto', 'motobomba', 'bomba', 'equipamento', 'material', 'serviço',
            'manutenção', 'instalação', 'fornecimento', 'aquisição', 'contratação',
            'motor', 'elétrico', 'hidráulico', 'técnico', 'peça', 'componente'
        ]
        
        # Check for procurement indicators
        for indicator in procurement_indicators:
            if indicator in desc_lower:
                return True
        
        # If description is longer than 20 characters and doesn't match templates, likely meaningful
        return len(desc_lower) > 20

    async def _analyze_administrative_document(self, file_path: str, text_preview: str) -> Dict[str, Any]:
        """Simplified analysis for administrative documents."""
        logger.info("Performing simplified analysis for administrative document")
        
        # Extract basic information using regex patterns
        info = {
            "processo_id": None,
            "city": None,
            "organization": None,
            "object_description": "Documento administrativo",
            "document_type": "administrativo",
            "lotes": [],
            "administrative": True
        }
        
        # Look for process number
        processo_match = re.search(r'processo\s*n[º°]?\s*(\d+[\/\-]\d+)', text_preview, re.IGNORECASE)
        if processo_match:
            info["processo_id"] = processo_match.group(1)
        
        # Look for organization
        org_patterns = [
            r'prefeitura\s+municipal\s+de\s+([A-Za-zÀ-ÿ\s]+)',
            r'câmara\s+municipal\s+de\s+([A-Za-zÀ-ÿ\s]+)',
            r'município\s+de\s+([A-Za-zÀ-ÿ\s]+)'
        ]
        
        for pattern in org_patterns:
            match = re.search(pattern, text_preview, re.IGNORECASE)
            if match:
                info["organization"] = match.group(0).strip()
                info["city"] = match.group(1).strip()
                break
        
        return info

    async def _try_tabular_extraction(self, file_path: str) -> Optional[Dict[str, Any]]:
        """Try to extract data using specialized tabular methods."""
        try:
            result = await self.extractor._extract_tabular_data_specialized(file_path)
            
            # Check if extraction was successful
            if result and not result.get("error"):
                lotes = result.get("lotes", [])
                if lotes and self._has_meaningful_items(lotes):
                    logger.info(f"Tabular extraction successful: {len(lotes)} lotes found")
                    return result
            
            return None
            
        except Exception as e:
            logger.warning(f"Tabular extraction failed: {e}")
            return None

    async def _convert_tabular_to_analysis_format(self, tabular_data: Dict[str, Any]) -> Dict[str, Any]:
        """Convert tabular extraction result to standard analysis format."""
        logger.info("Converting tabular data to analysis format")
        
        # Extract basic info from text sample if available
        text_sample = tabular_data.get("texto_amostra", "")
        basic_info = await self.extractor._extract_basic_info_tabular(text_sample)
        
        # Build analysis result
        result = {
            "processo_id": basic_info.get("processo_id"),
            "city": basic_info.get("city"),
            "organization": basic_info.get("organization"),
            "object_description": "Extraído de dados tabulares",
            "opening_date": None,
            "proposal_deadline": None,
            "estimated_total_value": None,
            "lotes": tabular_data.get("lotes", []),
            "tipo_extração": tabular_data.get("tipo_extração", "tabular"),
            "fonte_tabular": True,
            "participation_requirements": [],
            "evaluation_criteria": [],
            "technical_specifications": {},
            "contact_info": {},
            "financial_details": {},
            "documents_analyzed": [tabular_data.get("arquivo", "")]
        }
        
        # Calculate estimated total value from items
        total_value = 0
        item_count = 0
        
        for lote in result["lotes"]:
            for item in lote.get("items", []):
                item_count += 1
                value_str = item.get("estimated_value", "")
                if value_str:
                    # Try to extract numeric value
                    value_match = re.search(r'[\d.,]+', str(value_str).replace(',', '.'))
                    if value_match:
                        try:
                            value = float(value_match.group().replace(',', '.'))
                            total_value += value
                        except ValueError:
                            pass
        
        if total_value > 0:
            result["estimated_total_value"] = f"R$ {total_value:,.2f}".replace(',', 'X').replace('.', ',').replace('X', '.')
        
        result["resumo_tabular"] = {
            "total_lotes": len(result["lotes"]),
            "total_itens": item_count,
            "valor_estimado_calculado": total_value > 0
        }
        
        return result

    async def _convert_tabular_to_json_format(self, tabular_data: Dict[str, Any]) -> Dict[str, Any]:
        """Convert tabular data to JSON format compatible with merger."""
        return await self._convert_tabular_to_analysis_format(tabular_data)

    async def _analyze_large_document_multipass(self, text: str, file_path: str) -> Dict[str, Any]:
        """Analyze large documents using multiple passes."""
        logger.info(f"Starting multi-pass analysis for large document ({len(text)} chars)")
        
        # Pass 1: Basic information extraction from beginning
        text_start = text[:self.config["max_chars_before_chunking"]]
        basic_result = await self.llm_backend.analyze_document(text_start, "default")
        
        # Pass 2: Chunked analysis for items
        chunked_result = await self._run_chunked_analysis(text)
        
        # Merge results
        if chunked_result and chunked_result.get("lotes"):
            basic_result["lotes"] = chunked_result["lotes"]
            
            # Add chunking metadata
            basic_result["analise_multipasse"] = {
                "documento_grande": True,
                "caracteres_totais": len(text),
                "lotes_chunks": len(chunked_result.get("lotes", [])),
                "arquivo": Path(file_path).name
            }
        
        return basic_result

    async def _run_chunked_analysis(self, text: str) -> Dict[str, Any]:
        """Run chunked analysis with continuation support."""
        merged = {"lotes": []}
        chunks = self._smart_split_by_tokens(text, token_limit=self.config["chunk_token_limit"])
        
        logger.info(f"Processing {len(chunks)} chunks for item extraction")
        
        for i, chunk in enumerate(chunks):
            logger.info(f"Processing chunk {i+1}/{len(chunks)}")
            
            try:
                chunk_result = await self.llm_backend.analyze_item_extraction(chunk)
                
                if chunk_result and isinstance(chunk_result, dict):
                    chunk_lotes = chunk_result.get("lotes", [])
                    if chunk_lotes:
                        merged = self.merger._merge_json_data([merged, chunk_result], prioritize_tabular=False)
                        logger.info(f"Chunk {i+1}: Added {len(chunk_lotes)} lotes")
                    
                    # Check if we should continue
                    if not chunk_result.get("continue", False):
                        logger.info(f"Chunk {i+1} signaled completion, stopping")
                        break
            
            except Exception as e:
                logger.error(f"Error processing chunk {i+1}: {e}")
                continue
        
        logger.info(f"Chunked analysis complete: {len(merged.get('lotes', []))} total lotes")
        return merged

    async def _analyze_single_document(self, text: str) -> Dict[str, Any]:
        """Analyze a single document that fits in one LLM call."""
        logger.info("Performing single-pass analysis")
        return await self.llm_backend.analyze_document(text, "default")

    def _filter_administrative_documents(self, file_paths: List[str]) -> Tuple[List[str], List[str]]:
        """Filter out administrative documents from file list."""
        substantive = []
        administrative = []
        
        admin_keywords = [
            'comunicado', 'aviso', 'esclarecimento', 'retificacao',
            'aditamento', 'resultado', 'homologacao'
        ]
        
        for file_path in file_paths:
            filename = Path(file_path).stem.lower()
            
            if any(keyword in filename for keyword in admin_keywords):
                administrative.append(file_path)
            else:
                substantive.append(file_path)
        
        logger.info(f"Filtered documents: {len(substantive)} substantive, {len(administrative)} administrative")
        return substantive, administrative

    def _filter_duplicate_content(self, analyses: List[str]) -> List[str]:
        """Filter out duplicate or very similar content."""
        if len(analyses) <= 1:
            return analyses
        
        unique_analyses = []
        seen_signatures = set()
        
        for analysis in analyses:
            # Create a simple signature based on key phrases
            signature = self._create_content_signature(analysis)
            
            if signature not in seen_signatures:
                unique_analyses.append(analysis)
                seen_signatures.add(signature)
            else:
                logger.info("Filtered out duplicate analysis")
        
        logger.info(f"Duplicate filtering: {len(analyses)} -> {len(unique_analyses)} analyses")
        return unique_analyses

    def _create_content_signature(self, text: str) -> str:
        """Create a signature for content deduplication."""
        # Extract key phrases for signature
        words = re.findall(r'\b\w{4,}\b', text.lower())
        
        # Take first 20 significant words
        significant_words = [w for w in words if len(w) > 4][:20]
        
        return '|'.join(sorted(significant_words))

    def _smart_split_by_tokens(self, text: str, token_limit: int = 3500) -> List[str]:
        """Split text into chunks respecting token limits and logical boundaries."""
        # Estimate characters per token for Portuguese
        chars_per_token = 4
        char_limit = token_limit * chars_per_token
        
        if len(text) <= char_limit:
            return [text]
        
        chunks = []
        current_chunk = ""
        
        # Split by paragraphs first
        paragraphs = text.split('\n\n')
        
        for paragraph in paragraphs:
            # If adding this paragraph would exceed limit
            if len(current_chunk) + len(paragraph) > char_limit:
                if current_chunk:
                    chunks.append(current_chunk.strip())
                    current_chunk = ""
                
                # If single paragraph is too long, split by sentences
                if len(paragraph) > char_limit:
                    sentences = re.split(r'[.!?]+', paragraph)
                    for sentence in sentences:
                        if len(current_chunk) + len(sentence) > char_limit:
                            if current_chunk:
                                chunks.append(current_chunk.strip())
                                current_chunk = sentence + "."
                            else:
                                # If single sentence is still too long, force split
                                if len(sentence) > char_limit:
                                    for i in range(0, len(sentence), char_limit):
                                        chunks.append(sentence[i:i+char_limit])
                                else:
                                    current_chunk = sentence + "."
                        else:
                            current_chunk += sentence + "."
                else:
                    current_chunk = paragraph
            else:
                current_chunk += "\n\n" + paragraph if current_chunk else paragraph
        
        # Add remaining chunk
        if current_chunk.strip():
            chunks.append(current_chunk.strip())
        
        logger.info(f"Split text into {len(chunks)} chunks (limit: {token_limit} tokens)")
        return chunks

    def _create_structured_report(self, data: Dict[str, Any]) -> ProcessoReport:
        """Create structured report from analysis data."""
        return self.merger.create_structured_report(data)

    def _generate_markdown_report(self, data: Dict[str, Any]) -> str:
        """Generate markdown report from analysis data."""
        return self.merger._generate_structured_markdown(data)

    def _generate_basic_report(self, data: Dict[str, Any]) -> str:
        """Generate a basic text report."""
        if not data:
            return "Nenhum dado disponível para gerar relatório."
        
        report = "RELATÓRIO DE ANÁLISE\n"
        report += "=" * 50 + "\n\n"
        
        if data.get("processo_id"):
            report += f"Processo: {data['processo_id']}\n"
        
        if data.get("organization"):
            report += f"Órgão: {data['organization']}\n"
        
        if data.get("city"):
            report += f"Município: {data['city']}\n"
        
        if data.get("object_description"):
            report += f"Objeto: {data['object_description']}\n"
        
        lotes = data.get("lotes", [])
        if lotes:
            report += f"\nLotes encontrados: {len(lotes)}\n"
            total_items = sum(len(lote.get("items", [])) for lote in lotes)
            report += f"Total de itens: {total_items}\n"
        
        return report

    def _safe_item_sort_key(self, item: Dict[str, Any]) -> tuple:
        """Generate safe sort key for items."""
        item_num = item.get("item_number", "")
        
        if isinstance(item_num, (int, float)):
            return (0, int(item_num))
        
        if isinstance(item_num, str):
            numbers = re.findall(r'\d+', item_num)
            if numbers:
                return (0, int(numbers[0]))
            else:
                return (1, item_num.lower())
        
        return (2, str(item_num))

    def get_analysis_stats(self, data: Dict[str, Any]) -> Dict[str, Any]:
        """Get statistics about the analysis result."""
        if not data:
            return {"error": "No data provided"}
        
        lotes = data.get("lotes", [])
        
        stats = {
            "total_lotes": len(lotes),
            "total_items": sum(len(lote.get("items", [])) for lote in lotes),
            "has_values": False,
            "has_basic_info": False,
            "analysis_type": data.get("tipo_extração", "unknown"),
            "is_tabular": data.get("fonte_tabular", False),
            "is_multipass": bool(data.get("analise_multipasse")),
            "is_administrative": data.get("administrative", False)
        }
        
        # Check for values
        for lote in lotes:
            if lote.get("total_value"):
                stats["has_values"] = True
                break
            for item in lote.get("items", []):
                if item.get("estimated_value"):
                    stats["has_values"] = True
                    break
            if stats["has_values"]:
                break
        
        # Check for basic info
        basic_fields = ["processo_id", "city", "organization", "object_description"]
        stats["has_basic_info"] = any(data.get(field) for field in basic_fields)
        
        return stats