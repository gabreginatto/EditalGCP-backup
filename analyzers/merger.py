#!/usr/bin/env python3
"""
Data merger module for EditalAnalyzer.

This module handles merging and consolidation of analysis results from multiple
documents and sources, including intelligent data prioritization and conflict resolution.
"""

import logging
import json
import re
from typing import Dict, List, Any, Optional
from dataclasses import asdict
from models import ProcessoItem, ProcessoLote, ProcessoReport

logger = logging.getLogger("EditalAnalyzer.Merger")


class DataMerger:
    """Handles merging and consolidation of analysis data."""
    
    def __init__(self):
        pass

    def _safe_lote_sort_key(self, lote: Dict[str, Any]) -> tuple:
        """Generate safe sort key for lotes."""
        lote_num = lote.get("lote_number", "")
        
        # Handle different lote number formats
        if isinstance(lote_num, (int, float)):
            return (0, int(lote_num))
        
        if isinstance(lote_num, str):
            # Extract numbers from string
            numbers = re.findall(r'\d+', lote_num)
            if numbers:
                return (0, int(numbers[0]))
            else:
                # For non-numeric lote numbers, sort alphabetically
                return (1, lote_num.lower())
        
        # Fallback for other types
        return (2, str(lote_num))

    def _merge_json_data(self, data_list: List[Dict[str, Any]], prioritize_tabular: bool = True) -> Dict[str, Any]:
        """
        Merge multiple JSON analysis results into a single comprehensive result.
        
        Args:
            data_list: List of analysis results to merge
            prioritize_tabular: Whether to prioritize results from tabular extraction
        """
        if not data_list:
            return {}
        
        if len(data_list) == 1:
            return data_list[0]
        
        logger.info(f"Merging {len(data_list)} analysis results")
        
        # Start with the first valid result as base
        merged = {}
        for data in data_list:
            if data and isinstance(data, dict) and not data.get("error"):
                merged = data.copy()
                break
        
        if not merged:
            logger.warning("No valid data found to merge")
            return {"error": "No valid analysis data found"}
        
        # Merge basic fields (prefer non-empty values)
        basic_fields = [
            "processo_id", "city", "organization", "object_description",
            "opening_date", "proposal_deadline", "estimated_total_value"
        ]
        
        for field in basic_fields:
            for data in data_list:
                if isinstance(data, dict) and data.get(field):
                    if not merged.get(field) or len(str(data[field])) > len(str(merged.get(field, ""))):
                        merged[field] = data[field]
        
        # Merge lotes with preservation of all unique lotes
        all_lotes = []
        seen_lotes = set()
        
        for data in data_list:
            if not isinstance(data, dict):
                continue
                
            data_lotes = data.get("lotes", [])
            if not isinstance(data_lotes, list):
                continue
            
            # Check if this is tabular data
            is_tabular = data.get("tipo_extração") in ["excel_nativo", "pdf_camelot", "pdf_pdfplumber"]
            
            for lote in data_lotes:
                if not isinstance(lote, dict):
                    continue
                
                lote_id = lote.get("lote_number", "")
                
                # Create a unique identifier for this lote
                unique_key = f"{lote_id}_{len(lote.get('items', []))}"
                
                if unique_key not in seen_lotes:
                    # Add priority flag for tabular data
                    if is_tabular and prioritize_tabular:
                        lote = lote.copy()
                        lote["_source_priority"] = "tabular"
                    
                    all_lotes.append(lote)
                    seen_lotes.add(unique_key)
                    logger.info(f"Added lote {lote_id} with {len(lote.get('items', []))} items")
                elif is_tabular and prioritize_tabular:
                    # Replace existing lote if this one is from tabular source
                    for i, existing_lote in enumerate(all_lotes):
                        if existing_lote.get("lote_number") == lote_id:
                            all_lotes[i] = lote.copy()
                            all_lotes[i]["_source_priority"] = "tabular"
                            logger.info(f"Replaced lote {lote_id} with tabular version")
                            break
        
        # Sort lotes by number
        try:
            all_lotes.sort(key=self._safe_lote_sort_key)
        except Exception as e:
            logger.warning(f"Failed to sort lotes: {e}")
        
        merged["lotes"] = all_lotes
        
        # Merge other complex fields
        self._merge_complex_fields(merged, data_list)
        
        # Add merge metadata
        merged["_merge_info"] = {
            "sources_merged": len(data_list),
            "total_lotes": len(all_lotes),
            "total_items": sum(len(lote.get("items", [])) for lote in all_lotes),
            "tabular_prioritized": prioritize_tabular
        }
        
        logger.info(f"Merge completed: {len(all_lotes)} lotes, "
                   f"{merged['_merge_info']['total_items']} items")
        
        return merged

    def _merge_complex_fields(self, merged: Dict[str, Any], data_list: List[Dict[str, Any]]):
        """Merge complex fields like arrays and objects."""
        
        # Merge participation_requirements
        all_requirements = []
        for data in data_list:
            if isinstance(data, dict) and isinstance(data.get("participation_requirements"), list):
                for req in data["participation_requirements"]:
                    if req and req not in all_requirements:
                        all_requirements.append(req)
        merged["participation_requirements"] = all_requirements
        
        # Merge evaluation_criteria
        all_criteria = []
        for data in data_list:
            if isinstance(data, dict) and isinstance(data.get("evaluation_criteria"), list):
                for criteria in data["evaluation_criteria"]:
                    if criteria and criteria not in all_criteria:
                        all_criteria.append(criteria)
        merged["evaluation_criteria"] = all_criteria
        
        # Merge technical_specifications
        all_specs = {}
        for data in data_list:
            if isinstance(data, dict) and isinstance(data.get("technical_specifications"), dict):
                all_specs.update(data["technical_specifications"])
        merged["technical_specifications"] = all_specs
        
        # Merge contact_info (prefer most complete)
        best_contact = {}
        for data in data_list:
            if isinstance(data, dict) and isinstance(data.get("contact_info"), dict):
                contact = data["contact_info"]
                if len(contact) > len(best_contact):
                    best_contact = contact
        merged["contact_info"] = best_contact
        
        # Merge financial_details
        all_financial = {}
        for data in data_list:
            if isinstance(data, dict) and isinstance(data.get("financial_details"), dict):
                all_financial.update(data["financial_details"])
        merged["financial_details"] = all_financial
        
        # Merge documents_analyzed
        all_docs = []
        for data in data_list:
            if isinstance(data, dict) and isinstance(data.get("documents_analyzed"), list):
                for doc in data["documents_analyzed"]:
                    if doc and doc not in all_docs:
                        all_docs.append(doc)
        merged["documents_analyzed"] = all_docs

    async def _consolidate_analyses(self, analyses: List[str], llm_backend) -> str:
        """
        Consolidate multiple document analyses into a single comprehensive report.
        
        Args:
            analyses: List of markdown analysis results
            llm_backend: LLM backend instance for consolidation
        """
        if not analyses:
            return "Nenhuma análise encontrada para consolidação."
        
        if len(analyses) == 1:
            return analyses[0]
        
        logger.info(f"Consolidating {len(analyses)} analyses")
        
        # Prepare documents text for consolidation
        documents_text = ""
        for i, analysis in enumerate(analyses, 1):
            documents_text += f"\n## DOCUMENTO {i}:\n{analysis}\n"
        
        try:
            # Use LLM backend for consolidation
            consolidated = await llm_backend.consolidate_analyses(documents_text)
            logger.info("Successfully consolidated analyses using LLM")
            return consolidated
            
        except Exception as e:
            logger.error(f"LLM consolidation failed: {e}")
            # Fallback to simple concatenation
            return self._generate_improved_consolidated_analysis(analyses)

    def _generate_improved_consolidated_analysis(self, analyses: List[str]) -> str:
        """Generate improved consolidated analysis without LLM."""
        logger.info("Generating consolidated analysis using rule-based approach")
        
        # Extract key information from all analyses
        all_info = {
            "processo_ids": set(),
            "cities": set(),
            "organizations": set(),
            "objects": set(),
            "dates": set(),
            "values": set(),
            "requirements": set(),
            "criteria": set()
        }
        
        for analysis in analyses:
            self._extract_info_from_analysis(analysis, all_info)
        
        # Build consolidated report
        consolidated = "# ANÁLISE CONSOLIDADA DE LICITAÇÃO\n\n"
        
        # Add summary section
        consolidated += "## SUMÁRIO\n\n"
        consolidated += f"Esta análise consolida informações de {len(analyses)} documentos relacionados à mesma licitação.\n\n"
        
        # Basic information
        if all_info["processo_ids"]:
            consolidated += f"**Processo:** {', '.join(all_info['processo_ids'])}\n\n"
        
        if all_info["cities"]:
            consolidated += f"**Município:** {', '.join(all_info['cities'])}\n\n"
        
        if all_info["organizations"]:
            consolidated += f"**Órgão:** {', '.join(all_info['organizations'])}\n\n"
        
        if all_info["objects"]:
            consolidated += "**Objeto:**\n"
            for obj in all_info["objects"]:
                consolidated += f"- {obj}\n"
            consolidated += "\n"
        
        # Dates and values
        if all_info["dates"]:
            consolidated += "**Datas Importantes:**\n"
            for date in all_info["dates"]:
                consolidated += f"- {date}\n"
            consolidated += "\n"
        
        if all_info["values"]:
            consolidated += "**Valores:**\n"
            for value in all_info["values"]:
                consolidated += f"- {value}\n"
            consolidated += "\n"
        
        # Requirements and criteria
        if all_info["requirements"]:
            consolidated += "**Requisitos para Participação:**\n"
            for req in all_info["requirements"]:
                consolidated += f"- {req}\n"
            consolidated += "\n"
        
        if all_info["criteria"]:
            consolidated += "**Critérios de Julgamento:**\n"
            for criteria in all_info["criteria"]:
                consolidated += f"- {criteria}\n"
            consolidated += "\n"
        
        # Add original analyses as appendix
        consolidated += "## ANÁLISES INDIVIDUAIS\n\n"
        for i, analysis in enumerate(analyses, 1):
            consolidated += f"### Documento {i}\n\n"
            consolidated += analysis + "\n\n---\n\n"
        
        return consolidated

    def _extract_info_from_analysis(self, analysis: str, all_info: Dict[str, set]):
        """Extract key information from a single analysis."""
        lines = analysis.split('\n')
        
        for line in lines:
            line = line.strip()
            
            # Extract processo IDs
            if 'processo' in line.lower() and any(char.isdigit() for char in line):
                processo_match = re.search(r'(\d+/\d+|\d+)', line)
                if processo_match:
                    all_info["processo_ids"].add(processo_match.group(1))
            
            # Extract cities
            if any(keyword in line.lower() for keyword in ['município', 'cidade', 'prefeitura']):
                # Simple extraction - could be improved
                words = line.split()
                for word in words:
                    if len(word) > 3 and word[0].isupper():
                        all_info["cities"].add(word)
            
            # Extract values
            if 'R$' in line or 'real' in line.lower():
                all_info["values"].add(line)
            
            # Extract dates
            date_pattern = r'\d{1,2}[\/\-\.]\d{1,2}[\/\-\.]\d{2,4}'
            if re.search(date_pattern, line):
                all_info["dates"].add(line)

    def _generate_consolidated_analysis(self, analyses: List[str]) -> str:
        """Legacy method for consolidated analysis generation."""
        return self._generate_improved_consolidated_analysis(analyses)

    def _generate_structured_markdown(self, data: Dict[str, Any]) -> str:
        """Generate structured markdown report from merged data."""
        if not data:
            return "## Erro: Nenhum dado disponível para gerar relatório\n"
        
        markdown = "# ANÁLISE DE EDITAL DE LICITAÇÃO\n\n"
        
        # Basic information section
        markdown += "## INFORMAÇÕES BÁSICAS\n\n"
        
        if data.get("processo_id"):
            markdown += f"**Processo:** {data['processo_id']}\n\n"
        
        if data.get("city"):
            markdown += f"**Município:** {data['city']}\n\n"
        
        if data.get("organization"):
            markdown += f"**Órgão:** {data['organization']}\n\n"
        
        if data.get("object_description"):
            markdown += f"**Objeto:** {data['object_description']}\n\n"
        
        # Dates and deadlines
        markdown += "## CRONOGRAMA\n\n"
        
        if data.get("opening_date"):
            markdown += f"**Data de Abertura:** {data['opening_date']}\n\n"
        
        if data.get("proposal_deadline"):
            markdown += f"**Prazo para Propostas:** {data['proposal_deadline']}\n\n"
        
        # Financial information
        if data.get("estimated_total_value") or data.get("financial_details"):
            markdown += "## INFORMAÇÕES FINANCEIRAS\n\n"
            
            if data.get("estimated_total_value"):
                markdown += f"**Valor Total Estimado:** {data['estimated_total_value']}\n\n"
            
            financial = data.get("financial_details", {})
            if financial:
                for key, value in financial.items():
                    if value:
                        key_formatted = key.replace("_", " ").title()
                        markdown += f"**{key_formatted}:** {value}\n\n"
        
        # Lotes and items
        lotes = data.get("lotes", [])
        if lotes:
            markdown += "## LOTES E ITENS\n\n"
            
            total_items = sum(len(lote.get("items", [])) for lote in lotes)
            markdown += f"**Total de Lotes:** {len(lotes)}\n"
            markdown += f"**Total de Itens:** {total_items}\n\n"
            
            for lote in lotes:
                lote_num = lote.get("lote_number", "N/A")
                lote_desc = lote.get("description", "")
                lote_value = lote.get("total_value")
                
                markdown += f"### Lote {lote_num}\n"
                if lote_desc:
                    markdown += f"**Descrição:** {lote_desc}\n"
                if lote_value:
                    markdown += f"**Valor:** {lote_value}\n"
                
                items = lote.get("items", [])
                if items:
                    markdown += f"**Itens ({len(items)}):**\n\n"
                    markdown += "| Item | Descrição | Quantidade | Unidade | Valor |\n"
                    markdown += "|------|-----------|------------|---------|-------|\n"
                    
                    for item in items[:50]:  # Limit to first 50 items
                        item_num = self._escape_markdown(str(item.get("item_number", "")))
                        desc = self._escape_markdown(str(item.get("description", ""))[:100])
                        qty = self._escape_markdown(str(item.get("quantity", "")))
                        unit = self._escape_markdown(str(item.get("unit", "")))
                        value = self._escape_markdown(str(item.get("estimated_value", "")))
                        
                        markdown += f"| {item_num} | {desc} | {qty} | {unit} | {value} |\n"
                    
                    if len(items) > 50:
                        markdown += f"\n*... e mais {len(items) - 50} itens*\n"
                
                markdown += "\n"
        
        # Requirements
        requirements = data.get("participation_requirements", [])
        if requirements:
            markdown += "## REQUISITOS PARA PARTICIPAÇÃO\n\n"
            for req in requirements:
                markdown += f"- {req}\n"
            markdown += "\n"
        
        # Evaluation criteria
        criteria = data.get("evaluation_criteria", [])
        if criteria:
            markdown += "## CRITÉRIOS DE JULGAMENTO\n\n"
            for criterion in criteria:
                markdown += f"- {criterion}\n"
            markdown += "\n"
        
        # Technical specifications
        specs = data.get("technical_specifications", {})
        if specs:
            markdown += "## ESPECIFICAÇÕES TÉCNICAS\n\n"
            for key, value in specs.items():
                if value:
                    key_formatted = key.replace("_", " ").title()
                    markdown += f"**{key_formatted}:** {value}\n\n"
        
        # Contact information
        contact = data.get("contact_info", {})
        if contact:
            markdown += "## INFORMAÇÕES DE CONTATO\n\n"
            for key, value in contact.items():
                if value:
                    key_formatted = key.replace("_", " ").title()
                    markdown += f"**{key_formatted}:** {value}\n\n"
        
        # Documents analyzed
        docs = data.get("documents_analyzed", [])
        if docs:
            markdown += "## DOCUMENTOS ANALISADOS\n\n"
            for doc in docs:
                markdown += f"- {doc}\n"
            markdown += "\n"
        
        # Merge information
        merge_info = data.get("_merge_info", {})
        if merge_info:
            markdown += "## INFORMAÇÕES DA ANÁLISE\n\n"
            markdown += f"**Fontes Consolidadas:** {merge_info.get('sources_merged', 1)}\n"
            markdown += f"**Total de Lotes:** {merge_info.get('total_lotes', 0)}\n"
            markdown += f"**Total de Itens:** {merge_info.get('total_items', 0)}\n"
            if merge_info.get('tabular_prioritized'):
                markdown += "**Priorização:** Dados tabulares priorizados\n"
        
        return markdown

    def _escape_markdown(self, text: str) -> str:
        """Escape markdown special characters in text."""
        if not isinstance(text, str):
            text = str(text)
        
        # Escape pipe characters for table formatting
        text = text.replace("|", "\\|")
        
        # Remove problematic characters
        text = re.sub(r'[\r\n\t]', ' ', text)
        
        # Limit length and clean up
        text = text.strip()[:200]
        
        return text

    def create_structured_report(self, data: Dict[str, Any]) -> ProcessoReport:
        """Create a structured ProcessoReport from analysis data."""
        try:
            # Extract lotes
            lotes_data = data.get("lotes", [])
            lotes = []
            
            for lote_data in lotes_data:
                items_data = lote_data.get("items", [])
                items = []
                
                for item_data in items_data:
                    item = ProcessoItem(
                        item_number=str(item_data.get("item_number", "")),
                        description=str(item_data.get("description", "")),
                        quantity=str(item_data.get("quantity", "")),
                        unit=str(item_data.get("unit", "")),
                        estimated_value=item_data.get("estimated_value"),
                        specifications=item_data.get("specifications")
                    )
                    items.append(item)
                
                lote = ProcessoLote(
                    lote_number=str(lote_data.get("lote_number", "")),
                    description=str(lote_data.get("description", "")),
                    items=items,
                    total_value=lote_data.get("total_value")
                )
                lotes.append(lote)
            
            # Create report
            report = ProcessoReport(
                processo_id=str(data.get("processo_id", "")),
                city=str(data.get("city", "")),
                organization=str(data.get("organization", "")),
                object_description=str(data.get("object_description", "")),
                opening_date=data.get("opening_date"),
                proposal_deadline=data.get("proposal_deadline"),
                estimated_total_value=data.get("estimated_total_value"),
                lotes=lotes
            )
            
            return report
            
        except Exception as e:
            logger.error(f"Failed to create structured report: {e}")
            # Return empty report
            return ProcessoReport(
                processo_id="ERRO",
                city="",
                organization="",
                object_description="Erro ao processar dados",
                lotes=[]
            )