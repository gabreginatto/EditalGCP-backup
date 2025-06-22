#!/usr/bin/env python3
"""
Text and table extraction module for EditalAnalyzer.

This module handles all document text extraction, including PDFs, Excel files,
DOCX files, and archive extraction (ZIP/RAR). It also provides specialized
tabular data extraction capabilities.
"""

import os
import asyncio
import logging
import tempfile
import zipfile
import rarfile
import shutil
import unicodedata
from pathlib import Path
from typing import Dict, List, Any, Optional, Union, Tuple
import re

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

try:
    import camelot
    HAS_CAMELOT = True
except ImportError:
    HAS_CAMELOT = False

logger = logging.getLogger("EditalAnalyzer.Extractor")


class DocumentExtractor:
    """Handles extraction of text and tabular data from various document formats."""
    
    def __init__(self):
        self.supported_extensions = {'.pdf', '.docx', '.xlsx', '.xls', '.zip', '.rar'}
        
        # Form template indicators for filtering
        self.form_template_indicators = {
            'bloco de rascunho', 'caneta esferográfica', 'lápis preto', 'borracha branca',
            'apontador', 'clips para papel', 'grampeador', 'tesoura escolar', 'cola branca',
            'régua', 'envelope', 'papel ofício', 'detergente neutro', 'água sanitária',
            'desinfetante', 'sabão em pó', 'esponja de aço', 'pano de chão', 'saco de lixo',
            'vassoura', 'rodo', 'pá de lixo', 'materiais de expediente', 'materiais de limpeza',
            'análise', 'acessórios', 'dados o solicitante', 'listar os componentes',
            'item description', 'quantity', 'unit', 'value', 'descrição do lote',
            'água mineral natural', 'álcool em gel', 'borracha branca', 'caneta azul',
            'caneta hidrográfica', 'cesto de lixo', 'balde plástico', 'bateria 9v',
            'bobina de papel higiênico', 'arquivo de aço', 'aquisição de materiais'
        }
    
    def _clean_extracted_text(self, text: str) -> str:
        """Clean and normalize extracted text from PDFs."""
        if not text:
            return ""
        
        try:
            # Normalize Unicode characters (Brazilian Portuguese special chars)
            text = unicodedata.normalize('NFC', text)
            
            # Remove null bytes and control characters
            text = re.sub(r'[\x00-\x08\x0B\x0C\x0E-\x1F\x7F]', '', text)
            
            # Fix common PDF extraction issues
            text = text.replace('\ufffd', '')  # Remove replacement characters
            text = re.sub(r'\s+', ' ', text)   # Normalize whitespace
            
            # Remove garbled text patterns
            text = re.sub(r'\(\d+\)', '', text)  # Remove (123) patterns  
            text = re.sub(r'\(cid:\d+\)', '', text)  # Remove (cid:123) patterns
            text = re.sub(r'[^\w\s\-.,;:()áéíóúâêîôûãõçÁÉÍÓÚÂÊÎÔÛÃÕÇ/&%$@#+°ª]', ' ', text)
            
            # Clean up multiple spaces
            text = re.sub(r'\s+', ' ', text)
            
            return text.strip()
            
        except Exception as e:
            logger.warning(f"Error cleaning text: {e}")
            return text
    
    def _handle_encoding_errors(self, text: str) -> str:
        """Handle encoding errors in extracted text."""
        if not text:
            return ""
            
        try:
            # Attempt to encode/decode to catch issues
            text.encode('utf-8').decode('utf-8')
            return text
        except UnicodeError:
            logger.warning("Unicode encoding error detected, applying fallback")
            # Fallback: remove problematic characters
            return text.encode('utf-8', errors='ignore').decode('utf-8')
    
    def _is_form_template(self, table: List[List[str]]) -> bool:
        """Detect if table is an empty form template."""
        if not table or len(table) < 2:
            return True
        
        # Check if table contains only form template indicators
        all_text = ' '.join([' '.join(row) for row in table]).lower()
        
        # Count form template indicators
        template_matches = sum(1 for indicator in self.form_template_indicators 
                             if indicator in all_text)
        
        # Check if most content is form template
        total_words = len(all_text.split())
        if total_words < 10:  # Very short table
            return True
            
        # If more than 30% of words are template indicators, consider it a form
        template_ratio = template_matches / max(total_words / 10, 1)
        return template_ratio > 0.3
    
    def _is_placeholder_content(self, text: str) -> bool:
        """Identify placeholder text in table cells."""
        if not text or pd.isna(text):
            return True
            
        text_lower = str(text).lower().strip()
        
        # Common placeholder patterns
        placeholder_patterns = [
            r'^[01234567890]+$',  # Just numbers
            r'^item \d+$',        # "Item 1", "Item 2", etc.
            r'^[a-z]{1,3}$',      # Single letters like "a", "b", "01"
            r'descrição',
            r'quantidade',
            r'unidade',
            r'valor',
            r'análise',
            r'acessórios'
        ]
        
        # Check if text matches placeholder patterns
        for pattern in placeholder_patterns:
            if re.match(pattern, text_lower):
                return True
        
        # Check if text is in form template indicators
        return text_lower in self.form_template_indicators
    
    def _extract_preview_text(self, file_path: str, max_chars: int = 3000) -> str:
        """Extract a quick preview of text for classification purposes."""
        if not os.path.exists(file_path):
            return ""
        
        try:
            file_ext = Path(file_path).suffix.lower()
            if file_ext == '.pdf':
                return self._extract_pdf_preview(file_path, max_chars)
            elif file_ext in ['.xlsx', '.xls']:
                return self._extract_excel_preview(file_path, max_chars)
            elif file_ext == '.docx':
                return self._extract_docx_preview(file_path, max_chars)
            else:
                return ""
        except Exception as e:
            logger.warning(f"Failed to extract preview from {file_path}: {e}")
            return ""
    
    def _extract_pdf_preview(self, pdf_path: str, max_chars: int) -> str:
        """Extract preview text from PDF."""
        try:
            with pdfplumber.open(pdf_path) as pdf:
                text = ""
                for page in pdf.pages[:2]:  # First 2 pages only
                    page_text = page.extract_text() or ""
                    page_text = self._clean_extracted_text(page_text)
                    page_text = self._handle_encoding_errors(page_text)
                    text += page_text + "\n"
                    if len(text) >= max_chars:
                        break
                return text[:max_chars]
        except Exception as e:
            logger.warning(f"Failed to extract PDF preview: {e}")
            return ""
    
    def _extract_excel_preview(self, excel_path: str, max_chars: int) -> str:
        """Extract preview text from Excel file."""
        if not HAS_EXCEL:
            return ""
        
        try:
            # Read first sheet only for preview
            df = pd.read_excel(excel_path, nrows=10)
            text = df.to_string()
            return text[:max_chars]
        except Exception as e:
            logger.warning(f"Failed to extract Excel preview: {e}")
            return ""
    
    def _extract_docx_preview(self, docx_path: str, max_chars: int) -> str:
        """Extract preview text from DOCX file."""
        if not HAS_DOCX:
            return ""
        
        try:
            text = python_docx2txt.process(docx_path)
            return text[:max_chars] if text else ""
        except Exception as e:
            logger.warning(f"Failed to extract DOCX preview: {e}")
            return ""

    async def _extract_zip(self, zip_path: str, extract_dir: str) -> List[str]:
        """Extract ZIP archive and return list of extracted document files."""
        logger.info(f"Extracting ZIP archive: {zip_path}")
        doc_files = []
        
        def extract_sync():
            nonlocal doc_files
            self._extract_zip_sync(zip_path, extract_dir, doc_files)
        
        await asyncio.get_event_loop().run_in_executor(None, extract_sync)
        logger.info(f"Extracted {len(doc_files)} document files from ZIP")
        return doc_files

    def _extract_zip_sync(self, zip_path: str, extract_dir: str, doc_files: List[str]):
        """Synchronous ZIP extraction with support for nested archives."""
        try:
            with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                # First, extract all files
                for file_info in zip_ref.infolist():
                    if not file_info.is_dir():
                        # Extract file
                        zip_ref.extract(file_info, extract_dir)
                        extracted_path = os.path.join(extract_dir, file_info.filename)
                        
                        file_lower = file_info.filename.lower()
                        
                        # Check if it's a document file
                        if file_lower.endswith('.pdf'):
                            doc_files.append(extracted_path)
                            logger.info(f"Extracted PDF: {file_info.filename}")
                        elif file_lower.endswith(('.xlsx', '.xls')):
                            doc_files.append(extracted_path)
                            logger.info(f"Extracted Excel: {file_info.filename}")
                        elif file_lower.endswith('.docx'):
                            doc_files.append(extracted_path)
                            logger.info(f"Extracted DOCX: {file_info.filename}")
                        
                        # Check if it's a nested ZIP file
                        elif file_lower.endswith('.zip'):
                            logger.info(f"Found nested ZIP: {file_info.filename}")
                            # Create subdirectory for nested extraction
                            nested_dir = os.path.join(extract_dir, f"{Path(file_info.filename).stem}_extracted")
                            os.makedirs(nested_dir, exist_ok=True)
                            # Recursively extract nested ZIP
                            self._extract_zip_sync(extracted_path, nested_dir, doc_files)
                            
        except Exception as e:
            logger.error(f"Failed to extract ZIP {zip_path}: {e}")

    async def _extract_rar(self, rar_path: str, extract_dir: str) -> List[str]:
        """Extract RAR archive and return list of extracted document files."""
        logger.info(f"Extracting RAR archive: {rar_path}")
        doc_files = []
        
        def extract_sync():
            nonlocal doc_files  
            self._extract_rar_sync(rar_path, extract_dir, doc_files)
        
        await asyncio.get_event_loop().run_in_executor(None, extract_sync)
        logger.info(f"Extracted {len(doc_files)} document files from RAR")
        return doc_files

    def _extract_rar_sync(self, rar_path: str, extract_dir: str, doc_files: List[str]):
        """Synchronous RAR extraction with support for nested archives."""
        try:
            with rarfile.RarFile(rar_path, 'r') as rar_ref:
                for file_info in rar_ref.infolist():
                    if not file_info.is_dir():
                        rar_ref.extract(file_info, extract_dir)
                        extracted_path = os.path.join(extract_dir, file_info.filename)
                        
                        file_lower = file_info.filename.lower()
                        
                        # Check if it's a document file
                        if file_lower.endswith('.pdf'):
                            doc_files.append(extracted_path)
                            logger.info(f"Extracted PDF: {file_info.filename}")
                        elif file_lower.endswith(('.xlsx', '.xls')):
                            doc_files.append(extracted_path)
                            logger.info(f"Extracted Excel: {file_info.filename}")
                        elif file_lower.endswith('.docx'):
                            doc_files.append(extracted_path)
                            logger.info(f"Extracted DOCX: {file_info.filename}")
                        
                        # Check for nested archives
                        elif file_lower.endswith('.zip'):
                            logger.info(f"Found nested ZIP in RAR: {file_info.filename}")
                            nested_dir = os.path.join(extract_dir, f"{Path(file_info.filename).stem}_extracted")
                            os.makedirs(nested_dir, exist_ok=True)
                            self._extract_zip_sync(extracted_path, nested_dir, doc_files)
                            
                        elif file_lower.endswith('.rar'):
                            logger.info(f"Found nested RAR: {file_info.filename}")
                            nested_dir = os.path.join(extract_dir, f"{Path(file_info.filename).stem}_extracted")
                            os.makedirs(nested_dir, exist_ok=True)
                            self._extract_rar_sync(extracted_path, nested_dir, doc_files)
                            
        except Exception as e:
            logger.error(f"Failed to extract RAR {rar_path}: {e}")

    async def _extract_text(self, file_path: str) -> str:
        """Extract full text from document asynchronously."""
        logger.info(f"Extracting text from: {file_path}")
        
        def extract_sync():
            return self._extract_text_sync(file_path)
        
        text = await asyncio.get_event_loop().run_in_executor(None, extract_sync)
        logger.info(f"Extracted {len(text)} characters from {file_path}")
        return text

    def _extract_text_sync(self, file_path: str) -> str:
        """Synchronous text extraction."""
        if not os.path.exists(file_path):
            logger.warning(f"File not found: {file_path}")
            return ""
        
        file_ext = Path(file_path).suffix.lower()
        
        if file_ext == '.pdf':
            return self._extract_pdf_text_sync(file_path)
        elif file_ext == '.docx':
            return self._extract_docx_text_sync(file_path)
        elif file_ext in ['.xlsx', '.xls']:
            return self._extract_excel_text_sync(file_path)
        else:
            logger.warning(f"Unsupported file type: {file_ext}")
            return ""

    def _extract_pdf_text_sync(self, pdf_path: str) -> str:
        """Extract text from PDF file."""
        try:
            with pdfplumber.open(pdf_path) as pdf:
                text = ""
                for page in pdf.pages:
                    page_text = page.extract_text()
                    if page_text:
                        page_text = self._clean_extracted_text(page_text)
                        page_text = self._handle_encoding_errors(page_text)
                        text += page_text + "\n"
                return text
        except Exception as e:
            logger.error(f"Failed to extract PDF text: {e}")
            return ""

    def _extract_docx_text_sync(self, docx_path: str) -> str:
        """Extract text from DOCX file."""
        if not HAS_DOCX:
            logger.warning("python-docx2txt not available")
            return ""
        
        try:
            return python_docx2txt.process(docx_path) or ""
        except Exception as e:
            logger.error(f"Failed to extract DOCX text: {e}")
            return ""

    def _extract_excel_text_sync(self, excel_path: str) -> str:
        """Extract text from Excel file."""
        if not HAS_EXCEL:
            logger.warning("pandas/openpyxl not available")
            return ""
        
        try:
            # Read all sheets and combine text
            excel_file = pd.ExcelFile(excel_path)
            text = f"Arquivo Excel: {Path(excel_path).name}\n\n"
            
            for sheet_name in excel_file.sheet_names:
                df = pd.read_excel(excel_path, sheet_name=sheet_name)
                text += f"Planilha: {sheet_name}\n"
                text += df.to_string(index=False) + "\n\n"
            
            return text
        except Exception as e:
            logger.error(f"Failed to extract Excel text: {e}")
            return ""

    async def _extract_text_preview(self, file_path: str, max_chars: int = 8000, max_pages: int = 2) -> str:
        """Extract text preview for classification."""
        logger.info(f"Extracting preview from: {file_path}")
        
        def extract_sync():
            return self._extract_text_preview_sync(file_path, max_chars, max_pages)
        
        text = await asyncio.get_event_loop().run_in_executor(None, extract_sync)
        logger.info(f"Extracted preview: {len(text)} characters")
        return text

    def _extract_text_preview_sync(self, file_path: str, max_chars: int = 8000, max_pages: int = 2) -> str:
        """Synchronous text preview extraction."""
        if not os.path.exists(file_path):
            return ""
        
        file_ext = Path(file_path).suffix.lower()
        
        try:
            if file_ext == '.pdf':
                with pdfplumber.open(file_path) as pdf:
                    text = ""
                    for i, page in enumerate(pdf.pages):
                        if i >= max_pages:
                            break
                        page_text = page.extract_text()
                        if page_text:
                            page_text = self._clean_extracted_text(page_text)
                            page_text = self._handle_encoding_errors(page_text)
                            text += page_text + "\n"
                        if len(text) >= max_chars:
                            break
                    return text[:max_chars]
            
            elif file_ext in ['.xlsx', '.xls'] and HAS_EXCEL:
                df = pd.read_excel(file_path, nrows=20)  # First 20 rows only
                return df.to_string()[:max_chars]
            
            elif file_ext == '.docx' and HAS_DOCX:
                text = python_docx2txt.process(file_path) or ""
                return text[:max_chars]
            
            return ""
        
        except Exception as e:
            logger.warning(f"Failed to extract preview: {e}")
            return ""

    async def _extract_tabular_data_specialized(self, file_path: str) -> Dict[str, Any]:
        """Extract tabular data using specialized methods for each file type."""
        logger.info(f"Starting specialized tabular extraction for: {file_path}")
        
        file_ext = Path(file_path).suffix.lower()
        
        try:
            if file_ext in ['.xlsx', '.xls']:
                return await self._extract_excel_native(file_path)
            elif file_ext == '.pdf':
                return await self._extract_pdf_tabular_enhanced(file_path)
            else:
                logger.warning(f"Tabular extraction not supported for {file_ext}")
                return await self._extract_tabular_fallback(file_path)
                
        except Exception as e:
            logger.error(f"Specialized tabular extraction failed: {e}")
            return await self._extract_tabular_fallback(file_path)

    async def _extract_excel_native(self, file_path: str) -> Dict[str, Any]:
        """Extract data from Excel files using native pandas/openpyxl."""
        if not HAS_EXCEL:
            logger.warning("Excel libraries not available")
            return {"error": "Excel libraries not available"}
        
        logger.info(f"Using native Excel extraction for: {file_path}")
        
        def extract_sync():
            try:
                excel_file = pd.ExcelFile(file_path)
                result = {
                    "tipo_extração": "excel_nativo",
                    "arquivo": Path(file_path).name,
                    "planilhas": [],
                    "lotes": [],
                    "resumo": {
                        "total_planilhas": len(excel_file.sheet_names),
                        "total_itens": 0
                    }
                }
                
                for sheet_name in excel_file.sheet_names:
                    logger.info(f"Processing sheet: {sheet_name}")
                    
                    try:
                        df = pd.read_excel(file_path, sheet_name=sheet_name)
                        
                        if df.empty:
                            continue
                        
                        # Extract items from this sheet
                        items = self._extract_items_from_dataframe(df, sheet_name)
                        
                        sheet_info = {
                            "nome": sheet_name,
                            "linhas": len(df),
                            "colunas": len(df.columns),
                            "colunas_detectadas": list(df.columns),
                            "itens_extraidos": len(items)
                        }
                        
                        result["planilhas"].append(sheet_info)
                        result["resumo"]["total_itens"] += len(items)
                        
                        # Add items to a single lote for this sheet
                        if items:
                            lote = {
                                "lote_number": f"Planilha_{sheet_name}",
                                "description": f"Itens da planilha {sheet_name}",
                                "total_value": None,
                                "items": items
                            }
                            result["lotes"].append(lote)
                    
                    except Exception as e:
                        logger.warning(f"Failed to process sheet {sheet_name}: {e}")
                        continue
                
                return result
            
            except Exception as e:
                logger.error(f"Excel extraction failed: {e}")
                return {"error": str(e)}
        
        return await asyncio.get_event_loop().run_in_executor(None, extract_sync)

    def _extract_items_from_dataframe(self, df: 'pd.DataFrame', sheet_name: str) -> List[Dict]:
        """Extract item list from pandas DataFrame."""
        items = []
        
        # Find relevant columns
        desc_col = self._find_column(df.columns.tolist(), 
                                   ['descrição', 'descricao', 'produto', 'item', 'material', 'especificação'])
        
        qty_col = self._find_column(df.columns.tolist(),
                                  ['quantidade', 'qtd', 'qtde', 'quant'])
        
        unit_col = self._find_column(df.columns.tolist(),
                                   ['unidade', 'un', 'und', 'unit'])
        
        value_col = self._find_column(df.columns.tolist(),
                                    ['valor', 'preço', 'preco', 'price', 'custo', 'total'])
        
        logger.info(f"Sheet {sheet_name} - Detected columns: desc={desc_col}, qty={qty_col}, unit={unit_col}, value={value_col}")
        
        # If no description column found, can't extract items
        if desc_col is None:
            logger.warning(f"No description column found in sheet {sheet_name}, skipping item extraction")
            return items
        
        # Extract items
        for index, row in df.iterrows():
            desc_value = row.get(desc_col)
            if pd.isna(desc_value) or str(desc_value).strip() == "":
                continue
            
            # Skip placeholder content
            if self._is_placeholder_content(desc_value):
                logger.debug(f"Skipping placeholder content: {desc_value}")
                continue
            
            item = {
                "item_number": str(index + 1),
                "description": str(row.get(desc_col, "")).strip(),
                "quantity": str(row.get(qty_col, "")).strip() if qty_col else "",
                "unit": str(row.get(unit_col, "")).strip() if unit_col else "",
                "estimated_value": str(row.get(value_col, "")).strip() if value_col else "",
                "specifications": ""
            }
            
            # Clean up empty values
            for key, value in item.items():
                if value in ["nan", "None", ""]:
                    item[key] = None if key != "item_number" else str(index + 1)
            
            items.append(item)
        
        return items

    def _find_column(self, columns: List[str], patterns: List[str]) -> str:
        """Find column that matches any of the given patterns."""
        # Filter out None values and convert to string
        columns_str = [str(col) if col is not None else "" for col in columns]
        columns_lower = [col.lower() for col in columns_str]
        
        for pattern in patterns:
            for i, col in enumerate(columns_lower):
                if pattern.lower() in col:
                    return columns[i]
        
        return None

    async def _extract_pdf_tabular_enhanced(self, file_path: str) -> Dict[str, Any]:
        """Enhanced PDF table extraction using multiple strategies."""
        logger.info(f"Using enhanced PDF tabular extraction for: {file_path}")
        
        def extract_sync():
            try:
                # Try camelot first for table extraction
                if HAS_CAMELOT:
                    try:
                        tables = camelot.read_pdf(file_path, pages='all', flavor='stream')
                        if len(tables) > 0:
                            logger.info(f"Camelot found {len(tables)} tables")
                            return self._process_camelot_tables(tables, file_path)
                    except Exception as e:
                        logger.warning(f"Camelot extraction failed: {e}")
                
                # Fallback to pdfplumber table extraction
                return self._extract_pdf_tables_pdfplumber(file_path)
            
            except Exception as e:
                logger.error(f"PDF tabular extraction failed: {e}")
                return {"error": str(e)}
        
        return await asyncio.get_event_loop().run_in_executor(None, extract_sync)

    def _process_camelot_tables(self, tables, file_path: str) -> Dict[str, Any]:
        """Process tables extracted by camelot."""
        result = {
            "tipo_extração": "pdf_camelot",
            "arquivo": Path(file_path).name,
            "tabelas": [],
            "lotes": [],
            "resumo": {
                "total_tabelas": len(tables),
                "total_itens": 0
            }
        }
        
        for i, table in enumerate(tables):
            df = table.df
            if df.empty:
                continue
            
            items = self._extract_items_from_dataframe(df, f"Tabela_{i+1}")
            
            table_info = {
                "numero": i + 1,
                "linhas": len(df),
                "colunas": len(df.columns),
                "accuracy": getattr(table, 'accuracy', 0),
                "itens_extraidos": len(items)
            }
            
            result["tabelas"].append(table_info)
            result["resumo"]["total_itens"] += len(items)
            
            if items:
                lote = {
                    "lote_number": f"Tabela_{i+1}",
                    "description": f"Itens da tabela {i+1}",
                    "total_value": None,
                    "items": items
                }
                result["lotes"].append(lote)
        
        return result

    def _extract_pdf_tables_pdfplumber(self, file_path: str) -> Dict[str, Any]:
        """Extract tables using pdfplumber."""
        result = {
            "tipo_extração": "pdf_pdfplumber",
            "arquivo": Path(file_path).name,
            "tabelas": [],
            "lotes": [],
            "resumo": {
                "total_tabelas": 0,
                "total_itens": 0
            }
        }
        
        try:
            with pdfplumber.open(file_path) as pdf:
                table_count = 0
                
                for page_num, page in enumerate(pdf.pages):
                    tables = page.extract_tables()
                    
                    for table in tables:
                        if not table or len(table) < 2:  # Skip empty or single-row tables
                            continue
                        
                        if self._is_form_template(table):  # Skip form templates
                            logger.info(f"Skipping form template table on page {page_num+1}")
                            continue
                        
                        table_count += 1
                        
                        # Convert to DataFrame
                        df = pd.DataFrame(table[1:], columns=table[0])
                        items = self._extract_items_from_dataframe(df, f"Pagina_{page_num+1}_Tabela_{table_count}")
                        
                        table_info = {
                            "numero": table_count,
                            "pagina": page_num + 1,
                            "linhas": len(table),
                            "colunas": len(table[0]) if table else 0,
                            "itens_extraidos": len(items)
                        }
                        
                        result["tabelas"].append(table_info)
                        result["resumo"]["total_itens"] += len(items)
                        
                        if items:
                            lote = {
                                "lote_number": f"P{page_num+1}_T{table_count}",
                                "description": f"Tabela {table_count} da página {page_num+1}",
                                "total_value": None,
                                "items": items
                            }
                            result["lotes"].append(lote)
                
                result["resumo"]["total_tabelas"] = table_count
        
        except Exception as e:
            logger.error(f"PDFplumber table extraction failed: {e}")
            result["error"] = str(e)
        
        return result

    async def _extract_tabular_fallback(self, file_path: str) -> Dict[str, Any]:
        """Fallback tabular extraction using text analysis."""
        logger.info(f"Using fallback tabular extraction for: {file_path}")
        
        text = await self._extract_text(file_path)
        
        return {
            "tipo_extração": "fallback_texto",
            "arquivo": Path(file_path).name,
            "caracteres": len(text),
            "estrutura_detectada": self._identify_table_structure(text),
            "texto_amostra": text[:1000] if text else ""
        }

    def _identify_table_structure(self, text: str) -> Dict[str, Any]:
        """Analyze text to identify potential table structures."""
        structure = {
            "linhas_com_pipes": 0,
            "linhas_com_tabs": 0,
            "linhas_numeradas": 0,
            "padrao_item_detectado": False,
            "indicadores_tabela": []
        }
        
        lines = text.split('\n')
        
        for line in lines:
            if '|' in line:
                structure["linhas_com_pipes"] += 1
            if '\t' in line:
                structure["linhas_com_tabs"] += 1
            if re.match(r'^\s*\d+[\.\)]\s+', line):
                structure["linhas_numeradas"] += 1
            if re.search(r'item|descrição|quantidade|valor|unidade', line.lower()):
                structure["indicadores_tabela"].append(line.strip()[:100])
        
        # Detect if this looks like a structured item list
        if structure["linhas_numeradas"] > 5 or len(structure["indicadores_tabela"]) > 2:
            structure["padrao_item_detectado"] = True
        
        return structure

    async def _extract_basic_info_tabular(self, text_sample: str) -> Dict[str, str]:
        """Extract basic info from tabular data text sample."""
        # This is a simple regex-based extraction
        # In the full refactor, this would use the LLM backend
        info = {}
        
        # Look for process numbers
        processo_match = re.search(r'processo\s*n[º°]?\s*(\d+/\d+)', text_sample, re.IGNORECASE)
        if processo_match:
            info["processo_id"] = processo_match.group(1)
        
        # Look for cities
        city_patterns = [
            r'município\s*de\s+([A-Za-zÀ-ÿ\s]+)',
            r'prefeitura\s*de\s+([A-Za-zÀ-ÿ\s]+)',
            r'cidade\s*de\s+([A-Za-zÀ-ÿ\s]+)'
        ]
        
        for pattern in city_patterns:
            match = re.search(pattern, text_sample, re.IGNORECASE)
            if match:
                info["city"] = match.group(1).strip()
                break
        
        return info

    async def _extract_items_in_batches(self, table_text: str, total_rows: int) -> List[Dict[str, str]]:
        """Extract items from large tables in batches."""
        # This is a placeholder implementation
        # In the full refactor, this would coordinate with the LLM backend
        items = []
        
        lines = table_text.split('\n')
        batch_size = min(50, len(lines))
        
        for i in range(0, len(lines), batch_size):
            batch_lines = lines[i:i+batch_size]
            batch_text = '\n'.join(batch_lines)
            
            # Simple regex extraction for now
            for line in batch_lines:
                if re.match(r'^\s*\d+', line):
                    parts = re.split(r'\s{2,}|\t', line.strip())
                    if len(parts) >= 2:
                        item = {
                            "item_number": parts[0],
                            "description": parts[1] if len(parts) > 1 else "",
                            "quantity": parts[2] if len(parts) > 2 else "",
                            "unit": parts[3] if len(parts) > 3 else "",
                            "estimated_value": parts[4] if len(parts) > 4 else ""
                        }
                        items.append(item)
        
        return items