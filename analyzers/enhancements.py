#!/usr/bin/env python3
"""
Analyzer Enhancements Module

This module provides enhanced functionality for the EditalAnalyzer:
- OCR fallback for scanned PDFs
- Analysis result caching
- Structured data persistence
- Table pre-extraction
- Confidence scoring
- Semantic item merging
- Financial data validation
"""

import os
import re
import json
import hashlib
import logging
import sqlite3
from pathlib import Path
from datetime import datetime
from decimal import Decimal, InvalidOperation
from typing import Dict, List, Any, Optional, Tuple, Set
from dataclasses import dataclass, asdict, field
from difflib import SequenceMatcher

logger = logging.getLogger("EditalAnalyzer.Enhancements")

# Optional dependencies
try:
    from pdf2image import convert_from_path
    import pytesseract
    HAS_OCR = True
except ImportError:
    HAS_OCR = False
    logger.info("OCR dependencies (pdf2image, pytesseract) not available")

try:
    import camelot
    HAS_CAMELOT = True
except ImportError:
    HAS_CAMELOT = False
    logger.info("Camelot not available for table extraction")

try:
    import tabula
    HAS_TABULA = True
except ImportError:
    HAS_TABULA = False
    logger.info("Tabula not available for table extraction")

try:
    import pandas as pd
    HAS_PANDAS = True
except ImportError:
    HAS_PANDAS = False


# =============================================================================
# Data Classes
# =============================================================================

@dataclass
class ExtractionConfidence:
    """Represents confidence scores for data extraction quality"""
    overall: float = 0.0  # 0.0 - 1.0
    financial: float = 0.0
    items: float = 0.0
    dates: float = 0.0
    contact: float = 0.0
    specifications: float = 0.0
    reasons: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        return asdict(self)

    @property
    def quality_level(self) -> str:
        """Return human-readable quality level"""
        if self.overall >= 0.8:
            return "HIGH"
        elif self.overall >= 0.5:
            return "MEDIUM"
        else:
            return "LOW"


@dataclass
class ValidatedFinancialData:
    """Represents validated and parsed financial information"""
    original_value: str
    parsed_value: Optional[Decimal] = None
    currency: str = "BRL"
    is_valid: bool = False
    value_type: str = "unknown"  # total, unit, budget, guarantee
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        result = asdict(self)
        if self.parsed_value is not None:
            result['parsed_value'] = float(self.parsed_value)
        return result


@dataclass
class ExtractedTable:
    """Represents a table extracted from a document"""
    page_number: int
    table_index: int
    headers: List[str]
    rows: List[List[str]]
    accuracy: float = 0.0

    def to_markdown(self) -> str:
        """Convert table to markdown format"""
        if not self.headers and not self.rows:
            return ""

        lines = []

        # Use headers or generate from first row
        if self.headers:
            lines.append("| " + " | ".join(str(h) for h in self.headers) + " |")
            lines.append("|" + "|".join(["---"] * len(self.headers)) + "|")
        elif self.rows:
            # Use first row as header
            lines.append("| " + " | ".join(str(c) for c in self.rows[0]) + " |")
            lines.append("|" + "|".join(["---"] * len(self.rows[0])) + "|")
            self.rows = self.rows[1:]

        for row in self.rows:
            # Escape pipe characters
            escaped = [str(c).replace("|", "\\|") for c in row]
            lines.append("| " + " | ".join(escaped) + " |")

        return "\n".join(lines)


# =============================================================================
# OCR Module
# =============================================================================

class OCRExtractor:
    """Handles OCR extraction for scanned PDFs"""

    def __init__(self, language: str = "por", dpi: int = 300):
        self.language = language
        self.dpi = dpi
        self.available = HAS_OCR

    def is_available(self) -> bool:
        return self.available

    def extract_text(self, pdf_path: str) -> str:
        """
        Extract text from a scanned PDF using OCR.

        Args:
            pdf_path: Path to the PDF file

        Returns:
            Extracted text from all pages
        """
        if not self.available:
            logger.warning("OCR not available - pdf2image and pytesseract required")
            return ""

        try:
            logger.info(f"Starting OCR extraction for {pdf_path}")

            # Convert PDF to images
            images = convert_from_path(pdf_path, dpi=self.dpi)
            logger.info(f"Converted PDF to {len(images)} images")

            text_parts = []
            for i, img in enumerate(images):
                logger.info(f"Processing page {i + 1}/{len(images)} with OCR")
                page_text = pytesseract.image_to_string(img, lang=self.language)
                if page_text.strip():
                    text_parts.append(f"\n--- PAGE {i + 1} (OCR) ---\n{page_text}")

            full_text = "\n".join(text_parts)
            logger.info(f"OCR extracted {len(full_text)} characters")
            return full_text

        except Exception as e:
            logger.error(f"OCR extraction failed: {e}")
            return ""

    def needs_ocr(self, extracted_text: str, page_count: int = 1) -> bool:
        """
        Determine if a document needs OCR based on extracted text quality.

        Args:
            extracted_text: Text extracted via standard methods
            page_count: Number of pages in the document

        Returns:
            True if OCR should be attempted
        """
        if not extracted_text:
            return True

        # Calculate expected minimum characters per page (very conservative)
        min_chars_per_page = 50
        expected_min = min_chars_per_page * page_count

        # Check if we have enough text
        if len(extracted_text.strip()) < expected_min:
            return True

        # Check for high ratio of non-printable/garbage characters
        printable_ratio = sum(1 for c in extracted_text if c.isprintable() or c.isspace()) / len(extracted_text)
        if printable_ratio < 0.8:
            return True

        return False


# =============================================================================
# Caching Module
# =============================================================================

class AnalysisCache:
    """Handles caching of analysis results to avoid duplicate API calls"""

    def __init__(self, cache_dir: str = ".analysis_cache"):
        self.cache_dir = Path(cache_dir)
        self.cache_dir.mkdir(parents=True, exist_ok=True)
        self.memory_cache: Dict[str, Dict] = {}
        self._max_memory_items = 100

    def _get_file_hash(self, file_path: str) -> str:
        """Generate SHA-256 hash of file content"""
        sha256 = hashlib.sha256()
        with open(file_path, 'rb') as f:
            # Read in chunks for large files
            for chunk in iter(lambda: f.read(8192), b''):
                sha256.update(chunk)
        return sha256.hexdigest()

    def _get_cache_path(self, file_hash: str) -> Path:
        """Get path to cache file for given hash"""
        return self.cache_dir / f"{file_hash}.json"

    def get(self, file_path: str) -> Optional[Dict[str, Any]]:
        """
        Retrieve cached analysis result for a file.

        Args:
            file_path: Path to the original file

        Returns:
            Cached analysis result or None if not found
        """
        try:
            file_hash = self._get_file_hash(file_path)

            # Check memory cache first
            if file_hash in self.memory_cache:
                logger.info(f"Cache hit (memory) for {file_path}")
                return self.memory_cache[file_hash]

            # Check disk cache
            cache_path = self._get_cache_path(file_hash)
            if cache_path.exists():
                with open(cache_path, 'r', encoding='utf-8') as f:
                    cached = json.load(f)
                    # Add to memory cache
                    self._add_to_memory_cache(file_hash, cached)
                    logger.info(f"Cache hit (disk) for {file_path}")
                    return cached

            return None

        except Exception as e:
            logger.warning(f"Cache lookup failed: {e}")
            return None

    def set(self, file_path: str, result: Dict[str, Any]) -> bool:
        """
        Store analysis result in cache.

        Args:
            file_path: Path to the original file
            result: Analysis result to cache

        Returns:
            True if caching succeeded
        """
        try:
            file_hash = self._get_file_hash(file_path)

            # Add metadata
            result['_cache_metadata'] = {
                'file_hash': file_hash,
                'cached_at': datetime.now().isoformat(),
                'original_file': os.path.basename(file_path)
            }

            # Save to disk
            cache_path = self._get_cache_path(file_hash)
            with open(cache_path, 'w', encoding='utf-8') as f:
                json.dump(result, f, ensure_ascii=False, indent=2)

            # Add to memory cache
            self._add_to_memory_cache(file_hash, result)

            logger.info(f"Cached analysis result for {file_path}")
            return True

        except Exception as e:
            logger.warning(f"Failed to cache result: {e}")
            return False

    def _add_to_memory_cache(self, file_hash: str, result: Dict):
        """Add item to memory cache with size limit"""
        if len(self.memory_cache) >= self._max_memory_items:
            # Remove oldest item (first inserted)
            oldest_key = next(iter(self.memory_cache))
            del self.memory_cache[oldest_key]
        self.memory_cache[file_hash] = result

    def clear(self) -> int:
        """Clear all cached results. Returns number of items cleared."""
        count = 0
        for cache_file in self.cache_dir.glob("*.json"):
            cache_file.unlink()
            count += 1
        self.memory_cache.clear()
        logger.info(f"Cleared {count} cached items")
        return count


# =============================================================================
# Data Persistence Module
# =============================================================================

class TenderDatabase:
    """SQLite-based persistence for structured tender data"""

    def __init__(self, db_path: str = "tender_data.db"):
        self.db_path = db_path
        self._init_database()

    def _init_database(self):
        """Initialize database schema"""
        with sqlite3.connect(self.db_path) as conn:
            cursor = conn.cursor()

            # Main tenders table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tenders (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    processo_id TEXT UNIQUE,
                    city TEXT,
                    organization TEXT,
                    state TEXT,
                    object_description TEXT,
                    opening_date TEXT,
                    proposal_deadline TEXT,
                    estimated_total_value TEXT,
                    estimated_value_decimal REAL,
                    currency TEXT DEFAULT 'BRL',
                    extraction_confidence REAL,
                    created_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    updated_at TEXT DEFAULT CURRENT_TIMESTAMP,
                    raw_json TEXT
                )
            ''')

            # Items table
            cursor.execute('''
                CREATE TABLE IF NOT EXISTS tender_items (
                    id INTEGER PRIMARY KEY AUTOINCREMENT,
                    tender_id INTEGER,
                    lote_number TEXT,
                    item_number TEXT,
                    description TEXT,
                    quantity TEXT,
                    unit TEXT,
                    estimated_value TEXT,
                    estimated_value_decimal REAL,
                    specifications TEXT,
                    FOREIGN KEY (tender_id) REFERENCES tenders(id)
                )
            ''')

            # Create indexes for common queries
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_tenders_org ON tenders(organization)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_tenders_city ON tenders(city)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_tenders_date ON tenders(opening_date)')
            cursor.execute('CREATE INDEX IF NOT EXISTS idx_items_tender ON tender_items(tender_id)')

            conn.commit()
            logger.info(f"Database initialized at {self.db_path}")

    def store_tender(self, data: Dict[str, Any], confidence: Optional[ExtractionConfidence] = None) -> Optional[int]:
        """
        Store tender data in database.

        Args:
            data: Parsed tender data dictionary
            confidence: Optional extraction confidence scores

        Returns:
            Tender ID if successful, None otherwise
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                cursor = conn.cursor()

                processo_id = data.get('processo_id', '')

                # Parse financial value
                value_decimal = None
                if data.get('estimated_total_value'):
                    parsed = FinancialValidator.parse_brazilian_currency(data['estimated_total_value'])
                    if parsed:
                        value_decimal = float(parsed)

                # Insert or update tender
                cursor.execute('''
                    INSERT OR REPLACE INTO tenders
                    (processo_id, city, organization, object_description,
                     opening_date, proposal_deadline, estimated_total_value,
                     estimated_value_decimal, extraction_confidence,
                     updated_at, raw_json)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ''', (
                    processo_id,
                    data.get('city', ''),
                    data.get('organization', ''),
                    data.get('object_description', ''),
                    data.get('opening_date', ''),
                    data.get('proposal_deadline', ''),
                    data.get('estimated_total_value', ''),
                    value_decimal,
                    confidence.overall if confidence else None,
                    datetime.now().isoformat(),
                    json.dumps(data, ensure_ascii=False)
                ))

                tender_id = cursor.lastrowid

                # Store items
                if data.get('lotes'):
                    # Delete existing items for this tender
                    cursor.execute('DELETE FROM tender_items WHERE tender_id = ?', (tender_id,))

                    for lote in data['lotes']:
                        lote_number = lote.get('lote_number', '1')
                        for item in lote.get('items', []):
                            item_value_decimal = None
                            if item.get('estimated_value'):
                                parsed = FinancialValidator.parse_brazilian_currency(item['estimated_value'])
                                if parsed:
                                    item_value_decimal = float(parsed)

                            cursor.execute('''
                                INSERT INTO tender_items
                                (tender_id, lote_number, item_number, description,
                                 quantity, unit, estimated_value, estimated_value_decimal,
                                 specifications)
                                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
                            ''', (
                                tender_id,
                                lote_number,
                                item.get('item_number', ''),
                                item.get('description', ''),
                                item.get('quantity', ''),
                                item.get('unit', ''),
                                item.get('estimated_value', ''),
                                item_value_decimal,
                                item.get('specifications', '')
                            ))

                conn.commit()
                logger.info(f"Stored tender {processo_id} with ID {tender_id}")
                return tender_id

        except Exception as e:
            logger.error(f"Failed to store tender: {e}")
            return None

    def get_tender(self, processo_id: str) -> Optional[Dict[str, Any]]:
        """Retrieve tender by processo_id"""
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()

                cursor.execute('SELECT * FROM tenders WHERE processo_id = ?', (processo_id,))
                row = cursor.fetchone()

                if row:
                    return dict(row)
                return None

        except Exception as e:
            logger.error(f"Failed to retrieve tender: {e}")
            return None

    def search_tenders(self,
                       organization: Optional[str] = None,
                       city: Optional[str] = None,
                       min_value: Optional[float] = None,
                       max_value: Optional[float] = None,
                       limit: int = 100) -> List[Dict[str, Any]]:
        """
        Search tenders with filters.

        Args:
            organization: Filter by organization name (partial match)
            city: Filter by city name (partial match)
            min_value: Minimum estimated value
            max_value: Maximum estimated value
            limit: Maximum results to return

        Returns:
            List of matching tenders
        """
        try:
            with sqlite3.connect(self.db_path) as conn:
                conn.row_factory = sqlite3.Row
                cursor = conn.cursor()

                query = "SELECT * FROM tenders WHERE 1=1"
                params = []

                if organization:
                    query += " AND organization LIKE ?"
                    params.append(f"%{organization}%")

                if city:
                    query += " AND city LIKE ?"
                    params.append(f"%{city}%")

                if min_value is not None:
                    query += " AND estimated_value_decimal >= ?"
                    params.append(min_value)

                if max_value is not None:
                    query += " AND estimated_value_decimal <= ?"
                    params.append(max_value)

                query += " ORDER BY created_at DESC LIMIT ?"
                params.append(limit)

                cursor.execute(query, params)
                return [dict(row) for row in cursor.fetchall()]

        except Exception as e:
            logger.error(f"Search failed: {e}")
            return []


# =============================================================================
# Table Extraction Module
# =============================================================================

class TableExtractor:
    """Extracts tables from PDF documents using camelot or tabula"""

    def __init__(self):
        self.has_camelot = HAS_CAMELOT
        self.has_tabula = HAS_TABULA
        self.has_pandas = HAS_PANDAS

    def is_available(self) -> bool:
        return self.has_camelot or self.has_tabula

    def extract_tables(self, pdf_path: str, min_accuracy: float = 70.0) -> List[ExtractedTable]:
        """
        Extract tables from a PDF file.

        Args:
            pdf_path: Path to the PDF file
            min_accuracy: Minimum accuracy threshold (0-100) for camelot

        Returns:
            List of ExtractedTable objects
        """
        tables = []

        if self.has_camelot:
            tables = self._extract_with_camelot(pdf_path, min_accuracy)
        elif self.has_tabula:
            tables = self._extract_with_tabula(pdf_path)
        else:
            logger.warning("No table extraction library available")

        return tables

    def _extract_with_camelot(self, pdf_path: str, min_accuracy: float) -> List[ExtractedTable]:
        """Extract tables using camelot"""
        try:
            logger.info(f"Extracting tables with camelot from {pdf_path}")

            # Try lattice flavor first (for tables with borders)
            extracted = []

            try:
                tables_lattice = camelot.read_pdf(pdf_path, pages='all', flavor='lattice')
                for i, table in enumerate(tables_lattice):
                    if table.accuracy >= min_accuracy:
                        df = table.df
                        extracted.append(ExtractedTable(
                            page_number=table.page,
                            table_index=i,
                            headers=df.iloc[0].tolist() if len(df) > 0 else [],
                            rows=df.iloc[1:].values.tolist() if len(df) > 1 else [],
                            accuracy=table.accuracy
                        ))
            except Exception as e:
                logger.warning(f"Lattice extraction failed: {e}")

            # Try stream flavor (for tables without borders)
            try:
                tables_stream = camelot.read_pdf(pdf_path, pages='all', flavor='stream')
                for i, table in enumerate(tables_stream):
                    if table.accuracy >= min_accuracy:
                        df = table.df
                        extracted.append(ExtractedTable(
                            page_number=table.page,
                            table_index=i + 1000,  # Offset to distinguish from lattice
                            headers=df.iloc[0].tolist() if len(df) > 0 else [],
                            rows=df.iloc[1:].values.tolist() if len(df) > 1 else [],
                            accuracy=table.accuracy
                        ))
            except Exception as e:
                logger.warning(f"Stream extraction failed: {e}")

            logger.info(f"Extracted {len(extracted)} tables with camelot")
            return extracted

        except Exception as e:
            logger.error(f"Camelot extraction failed: {e}")
            return []

    def _extract_with_tabula(self, pdf_path: str) -> List[ExtractedTable]:
        """Extract tables using tabula"""
        try:
            logger.info(f"Extracting tables with tabula from {pdf_path}")

            dfs = tabula.read_pdf(pdf_path, pages='all', multiple_tables=True)

            extracted = []
            for i, df in enumerate(dfs):
                if df is not None and not df.empty:
                    extracted.append(ExtractedTable(
                        page_number=0,  # Tabula doesn't provide page info easily
                        table_index=i,
                        headers=df.columns.tolist(),
                        rows=df.values.tolist(),
                        accuracy=80.0  # Tabula doesn't provide accuracy
                    ))

            logger.info(f"Extracted {len(extracted)} tables with tabula")
            return extracted

        except Exception as e:
            logger.error(f"Tabula extraction failed: {e}")
            return []

    def tables_to_text(self, tables: List[ExtractedTable]) -> str:
        """Convert extracted tables to text for LLM processing"""
        if not tables:
            return ""

        parts = ["\n\n--- PRE-EXTRACTED TABLES ---\n"]

        for table in tables:
            parts.append(f"\n### Table {table.table_index} (Page {table.page_number}, Accuracy: {table.accuracy:.1f}%)\n")
            parts.append(table.to_markdown())
            parts.append("\n")

        return "\n".join(parts)


# =============================================================================
# Financial Validation Module
# =============================================================================

class FinancialValidator:
    """Validates and parses financial data from tender documents"""

    # Patterns for Brazilian currency
    BRL_PATTERNS = [
        r'R\$\s*([\d.,]+)',  # R$ 1.000,00
        r'([\d.,]+)\s*reais',  # 1.000,00 reais
        r'BRL\s*([\d.,]+)',  # BRL 1000.00
    ]

    USD_PATTERNS = [
        r'US\$\s*([\d.,]+)',  # US$ 1,000.00
        r'USD\s*([\d.,]+)',  # USD 1000.00
        r'\$\s*([\d.,]+)',  # $ 1,000.00 (ambiguous)
    ]

    @staticmethod
    def parse_brazilian_currency(value: str) -> Optional[Decimal]:
        """
        Parse Brazilian currency format to Decimal.

        Handles formats like:
        - R$ 1.000,00
        - R$ 1000,00
        - 1.000.000,00
        - 1000

        Args:
            value: Currency string to parse

        Returns:
            Decimal value or None if parsing fails
        """
        if not value:
            return None

        try:
            # Remove currency symbols and whitespace
            cleaned = re.sub(r'[R$\s]', '', str(value))

            # Handle Brazilian format: 1.000.000,00 -> 1000000.00
            # Count dots and commas to determine format
            dots = cleaned.count('.')
            commas = cleaned.count(',')

            if commas == 1 and dots >= 0:
                # Brazilian format: dots are thousands separators, comma is decimal
                cleaned = cleaned.replace('.', '').replace(',', '.')
            elif dots == 1 and commas == 0:
                # Already in standard format: 1000.00
                pass
            elif dots == 0 and commas == 0:
                # Integer: 1000
                pass
            else:
                # Unknown format, try removing all separators except last
                cleaned = re.sub(r'[.,](?=.*[.,])', '', cleaned).replace(',', '.')

            return Decimal(cleaned)

        except (InvalidOperation, ValueError) as e:
            logger.warning(f"Failed to parse currency value '{value}': {e}")
            return None

    @staticmethod
    def validate_financial_data(data: Dict[str, Any]) -> Dict[str, Any]:
        """
        Validate and enhance financial data in tender information.

        Args:
            data: Tender data dictionary

        Returns:
            Enhanced data with validated financial information
        """
        warnings = []

        # Validate main estimated value
        if data.get('estimated_total_value'):
            parsed = FinancialValidator.parse_brazilian_currency(data['estimated_total_value'])
            if parsed is not None:
                data['estimated_value_decimal'] = float(parsed)

                # Check for suspicious values
                if parsed > Decimal('10000000000'):  # > 10 billion
                    warnings.append("Valor estimado parece muito alto (> R$ 10 bilhões)")
                elif parsed < Decimal('100'):  # < 100
                    warnings.append("Valor estimado parece muito baixo (< R$ 100)")
            else:
                warnings.append(f"Não foi possível interpretar o valor: {data['estimated_total_value']}")

        # Validate item values
        if data.get('lotes'):
            for lote in data['lotes']:
                lote_total = Decimal('0')
                for item in lote.get('items', []):
                    if item.get('estimated_value'):
                        parsed = FinancialValidator.parse_brazilian_currency(item['estimated_value'])
                        if parsed is not None:
                            item['estimated_value_decimal'] = float(parsed)

                            # Calculate item total if quantity available
                            if item.get('quantity'):
                                try:
                                    qty = Decimal(re.sub(r'[^\d.,]', '', item['quantity']).replace(',', '.'))
                                    item['calculated_total'] = float(parsed * qty)
                                    lote_total += parsed * qty
                                except:
                                    pass

                if lote_total > 0:
                    lote['calculated_total'] = float(lote_total)

        # Add validation metadata
        data['financial_validation'] = {
            'validated_at': datetime.now().isoformat(),
            'warnings': warnings,
            'is_valid': len(warnings) == 0
        }

        return data


# =============================================================================
# Confidence Scoring Module
# =============================================================================

class ConfidenceScorer:
    """Calculates extraction confidence scores for tender data"""

    @staticmethod
    def calculate_confidence(data: Dict[str, Any], raw_text: str = "") -> ExtractionConfidence:
        """
        Calculate confidence scores for extracted data.

        Args:
            data: Extracted tender data
            raw_text: Original document text (optional, for additional analysis)

        Returns:
            ExtractionConfidence object with scores
        """
        reasons = []

        # Financial confidence
        financial_score = 0.0
        if data.get('estimated_total_value'):
            parsed = FinancialValidator.parse_brazilian_currency(data['estimated_total_value'])
            if parsed is not None:
                financial_score = 1.0
            else:
                financial_score = 0.3
                reasons.append("Valor estimado não pôde ser validado")
        else:
            # Check if budget might be confidential
            if raw_text and 'sigilo' in raw_text.lower():
                financial_score = 0.5
                reasons.append("Orçamento possivelmente sigiloso")
            else:
                financial_score = 0.0
                reasons.append("Valor estimado não encontrado")

        # Items confidence
        items_count = 0
        if data.get('lotes'):
            for lote in data['lotes']:
                items_count += len(lote.get('items', []))

        items_score = min(1.0, items_count / 10)  # Full score at 10+ items
        if items_count == 0:
            reasons.append("Nenhum item extraído")
        elif items_count < 3:
            reasons.append(f"Poucos itens extraídos ({items_count})")

        # Dates confidence
        dates_score = 0.0
        if data.get('opening_date'):
            dates_score += 0.5
        else:
            reasons.append("Data de abertura não encontrada")
        if data.get('proposal_deadline'):
            dates_score += 0.5

        # Contact confidence
        contact_score = 0.0
        contact = data.get('contact_info', {})
        if contact.get('email'):
            contact_score += 0.4
        if contact.get('phone'):
            contact_score += 0.3
        if contact.get('address'):
            contact_score += 0.3
        if contact_score == 0:
            reasons.append("Informações de contato não encontradas")

        # Specifications confidence
        specs_score = 0.0
        if data.get('technical_specifications'):
            specs_score = min(1.0, len(data['technical_specifications']) / 5)
        if data.get('lotes'):
            specs_with_detail = 0
            total_items = 0
            for lote in data['lotes']:
                for item in lote.get('items', []):
                    total_items += 1
                    if item.get('specifications') and len(str(item['specifications'])) > 20:
                        specs_with_detail += 1
            if total_items > 0:
                specs_score = max(specs_score, specs_with_detail / total_items)

        if specs_score < 0.3:
            reasons.append("Especificações técnicas limitadas")

        # Calculate overall score (weighted average)
        overall = (
            financial_score * 0.3 +
            items_score * 0.25 +
            dates_score * 0.15 +
            contact_score * 0.1 +
            specs_score * 0.2
        )

        return ExtractionConfidence(
            overall=round(overall, 2),
            financial=round(financial_score, 2),
            items=round(items_score, 2),
            dates=round(dates_score, 2),
            contact=round(contact_score, 2),
            specifications=round(specs_score, 2),
            reasons=reasons
        )


# =============================================================================
# Semantic Item Merging Module
# =============================================================================

class SemanticMerger:
    """Handles intelligent merging of items and specifications"""

    @staticmethod
    def similarity(s1: str, s2: str) -> float:
        """Calculate similarity ratio between two strings"""
        if not s1 or not s2:
            return 0.0
        return SequenceMatcher(None, s1.lower(), s2.lower()).ratio()

    @staticmethod
    def merge_specifications(existing: str, new: str, threshold: float = 0.8) -> str:
        """
        Merge two specifications intelligently.

        Args:
            existing: Existing specification text
            new: New specification text to potentially merge
            threshold: Similarity threshold for considering duplicates

        Returns:
            Merged specification text
        """
        if not existing:
            return new or ""
        if not new:
            return existing

        # If very similar, keep the longer one
        if SemanticMerger.similarity(existing, new) > threshold:
            return existing if len(existing) >= len(new) else new

        # Split into components and merge unique parts
        existing_parts = set(p.strip().lower() for p in re.split(r'[,;]', existing) if p.strip())
        new_parts = set(p.strip().lower() for p in re.split(r'[,;]', new) if p.strip())

        # Find truly unique new parts (not similar to existing)
        unique_new = []
        for new_part in new_parts:
            is_unique = True
            for existing_part in existing_parts:
                if SemanticMerger.similarity(new_part, existing_part) > threshold:
                    is_unique = False
                    break
            if is_unique:
                unique_new.append(new_part)

        if unique_new:
            # Return existing with unique parts appended
            return f"{existing}; {', '.join(unique_new)}"

        return existing if len(existing) >= len(new) else new

    @staticmethod
    def merge_items(items_list: List[Dict]) -> Dict[str, Dict]:
        """
        Merge multiple item dictionaries, preserving best specifications.

        Args:
            items_list: List of item dictionaries with 'item_number' keys

        Returns:
            Dictionary mapping item_number to merged item data
        """
        merged = {}

        for item in items_list:
            item_num = str(item.get('item_number', '')).strip()
            if not item_num:
                continue

            if item_num not in merged:
                merged[item_num] = item.copy()
            else:
                existing = merged[item_num]

                # Merge specifications
                existing_spec = existing.get('specifications', '')
                new_spec = item.get('specifications', '')
                merged_spec = SemanticMerger.merge_specifications(existing_spec, new_spec)
                existing['specifications'] = merged_spec

                # Keep longer description
                if len(str(item.get('description', ''))) > len(str(existing.get('description', ''))):
                    existing['description'] = item['description']

                # Keep non-empty values for other fields
                for field in ['quantity', 'unit', 'estimated_value']:
                    if item.get(field) and not existing.get(field):
                        existing[field] = item[field]

        return merged

    @staticmethod
    def merge_lotes(lotes_list: List[List[Dict]]) -> List[Dict]:
        """
        Merge multiple lote lists, preserving structure and items.

        Args:
            lotes_list: List of lote lists from different documents

        Returns:
            Merged list of lotes with deduplicated items
        """
        lotes_map = {}  # lote_number -> lote data

        for lotes in lotes_list:
            for lote in lotes:
                lote_num = str(lote.get('lote_number', '1')).strip()

                if lote_num not in lotes_map:
                    lotes_map[lote_num] = {
                        'lote_number': lote_num,
                        'description': lote.get('description', ''),
                        'total_value': lote.get('total_value'),
                        'items': []
                    }
                else:
                    # Keep longer description
                    if len(str(lote.get('description', ''))) > len(str(lotes_map[lote_num].get('description', ''))):
                        lotes_map[lote_num]['description'] = lote['description']

                    # Keep total_value if not set
                    if lote.get('total_value') and not lotes_map[lote_num].get('total_value'):
                        lotes_map[lote_num]['total_value'] = lote['total_value']

                # Collect items for merging
                lotes_map[lote_num]['items'].extend(lote.get('items', []))

        # Merge items within each lote
        result = []
        for lote_num in sorted(lotes_map.keys(), key=lambda x: int(x) if x.isdigit() else 999):
            lote = lotes_map[lote_num]
            merged_items = SemanticMerger.merge_items(lote['items'])

            # Sort items by item number
            sorted_items = sorted(
                merged_items.values(),
                key=lambda x: int(x.get('item_number', 0)) if str(x.get('item_number', '')).isdigit() else 999
            )

            lote['items'] = sorted_items
            result.append(lote)

        return result


# =============================================================================
# Integration Helper
# =============================================================================

class AnalyzerEnhancements:
    """
    Facade class that integrates all enhancement modules.
    Use this class in EditalAnalyzer for easy access to all enhancements.
    """

    def __init__(self,
                 cache_dir: str = ".analysis_cache",
                 db_path: str = "tender_data.db",
                 enable_cache: bool = True,
                 enable_db: bool = True):

        self.ocr = OCRExtractor()
        self.cache = AnalysisCache(cache_dir) if enable_cache else None
        self.database = TenderDatabase(db_path) if enable_db else None
        self.table_extractor = TableExtractor()
        self.financial_validator = FinancialValidator()
        self.confidence_scorer = ConfidenceScorer()
        self.semantic_merger = SemanticMerger()

        logger.info(f"Analyzer enhancements initialized - OCR: {self.ocr.is_available()}, "
                   f"Tables: {self.table_extractor.is_available()}, "
                   f"Cache: {enable_cache}, DB: {enable_db}")

    def get_cached_result(self, file_path: str) -> Optional[Dict]:
        """Get cached analysis result if available"""
        if self.cache:
            return self.cache.get(file_path)
        return None

    def cache_result(self, file_path: str, result: Dict) -> bool:
        """Cache analysis result"""
        if self.cache:
            return self.cache.set(file_path, result)
        return False

    def extract_text_with_ocr_fallback(self, pdf_path: str, standard_text: str, page_count: int = 1) -> str:
        """Extract text, falling back to OCR if needed"""
        if self.ocr.needs_ocr(standard_text, page_count):
            logger.info("Standard extraction insufficient, attempting OCR")
            ocr_text = self.ocr.extract_text(pdf_path)
            if ocr_text and len(ocr_text) > len(standard_text):
                return ocr_text
        return standard_text

    def extract_tables(self, pdf_path: str) -> Tuple[List[ExtractedTable], str]:
        """Extract tables and convert to text for LLM"""
        tables = self.table_extractor.extract_tables(pdf_path)
        tables_text = self.table_extractor.tables_to_text(tables)
        return tables, tables_text

    def validate_and_enhance(self, data: Dict, raw_text: str = "") -> Tuple[Dict, ExtractionConfidence]:
        """Validate financial data and calculate confidence"""
        # Validate financial data
        validated_data = self.financial_validator.validate_financial_data(data)

        # Calculate confidence
        confidence = self.confidence_scorer.calculate_confidence(validated_data, raw_text)

        # Add confidence to data
        validated_data['extraction_confidence'] = confidence.to_dict()

        return validated_data, confidence

    def store_in_database(self, data: Dict, confidence: Optional[ExtractionConfidence] = None) -> Optional[int]:
        """Store tender data in database"""
        if self.database:
            return self.database.store_tender(data, confidence)
        return None

    def merge_json_data(self, json_data_list: List[Dict]) -> Dict:
        """Merge multiple JSON data objects with semantic merging"""
        if not json_data_list:
            return {}

        # Start with first data object
        merged = json_data_list[0].copy() if json_data_list else {}

        # Collect all lotes for merging
        all_lotes = []
        all_specs = {}

        for json_data in json_data_list:
            if json_data.get('lotes'):
                all_lotes.append(json_data['lotes'])

            if json_data.get('technical_specifications'):
                all_specs.update(json_data['technical_specifications'])

            # Keep longer object_description
            if len(str(json_data.get('object_description', ''))) > len(str(merged.get('object_description', ''))):
                merged['object_description'] = json_data['object_description']

            # Keep non-empty values
            for field in ['opening_date', 'proposal_deadline', 'estimated_total_value', 'city', 'organization']:
                if json_data.get(field) and not merged.get(field):
                    merged[field] = json_data[field]

        # Merge lotes with semantic merging
        if all_lotes:
            merged['lotes'] = self.semantic_merger.merge_lotes(all_lotes)

        merged['technical_specifications'] = all_specs

        return merged
