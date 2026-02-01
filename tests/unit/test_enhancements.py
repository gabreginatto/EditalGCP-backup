#!/usr/bin/env python3
"""
Unit tests for the analyzer enhancements module.

Tests cover:
- OCR extraction
- Analysis caching
- Database persistence
- Table extraction
- Financial validation
- Confidence scoring
- Semantic merging
"""

import os
import json
import pytest
import tempfile
import shutil
from pathlib import Path
from decimal import Decimal
from unittest.mock import Mock, patch, MagicMock

# Import the enhancements module
from analyzers.enhancements import (
    ExtractionConfidence,
    ValidatedFinancialData,
    ExtractedTable,
    OCRExtractor,
    AnalysisCache,
    TenderDatabase,
    TableExtractor,
    FinancialValidator,
    ConfidenceScorer,
    SemanticMerger,
    AnalyzerEnhancements,
)


# =============================================================================
# Test ExtractionConfidence
# =============================================================================

class TestExtractionConfidence:
    """Tests for ExtractionConfidence dataclass"""

    def test_default_values(self):
        """Test default values are set correctly"""
        conf = ExtractionConfidence()
        assert conf.overall == 0.0
        assert conf.financial == 0.0
        assert conf.items == 0.0
        assert conf.dates == 0.0
        assert conf.contact == 0.0
        assert conf.specifications == 0.0
        assert conf.reasons == []

    def test_to_dict(self):
        """Test conversion to dictionary"""
        conf = ExtractionConfidence(
            overall=0.8,
            financial=0.9,
            items=0.7,
            dates=1.0,
            contact=0.5,
            specifications=0.6,
            reasons=["Test reason"]
        )
        d = conf.to_dict()
        assert d['overall'] == 0.8
        assert d['reasons'] == ["Test reason"]

    def test_quality_level_high(self):
        """Test HIGH quality level"""
        conf = ExtractionConfidence(overall=0.85)
        assert conf.quality_level == "HIGH"

    def test_quality_level_medium(self):
        """Test MEDIUM quality level"""
        conf = ExtractionConfidence(overall=0.6)
        assert conf.quality_level == "MEDIUM"

    def test_quality_level_low(self):
        """Test LOW quality level"""
        conf = ExtractionConfidence(overall=0.3)
        assert conf.quality_level == "LOW"


# =============================================================================
# Test ExtractedTable
# =============================================================================

class TestExtractedTable:
    """Tests for ExtractedTable dataclass"""

    def test_to_markdown_with_headers(self):
        """Test markdown generation with headers"""
        table = ExtractedTable(
            page_number=1,
            table_index=0,
            headers=["Item", "Description", "Value"],
            rows=[
                ["1", "Test item", "R$ 100,00"],
                ["2", "Another item", "R$ 200,00"]
            ],
            accuracy=95.0
        )
        md = table.to_markdown()
        assert "| Item | Description | Value |" in md
        assert "|---|---|---|" in md
        assert "| 1 | Test item | R$ 100,00 |" in md

    def test_to_markdown_escapes_pipes(self):
        """Test that pipes in cell content are escaped"""
        table = ExtractedTable(
            page_number=1,
            table_index=0,
            headers=["Name"],
            rows=[["Item | with pipe"]],
            accuracy=90.0
        )
        md = table.to_markdown()
        assert "Item \\| with pipe" in md

    def test_to_markdown_empty_table(self):
        """Test markdown generation for empty table"""
        table = ExtractedTable(
            page_number=1,
            table_index=0,
            headers=[],
            rows=[],
            accuracy=0.0
        )
        md = table.to_markdown()
        assert md == ""


# =============================================================================
# Test OCRExtractor
# =============================================================================

class TestOCRExtractor:
    """Tests for OCRExtractor"""

    def test_availability_check(self):
        """Test availability is correctly reported"""
        ocr = OCRExtractor()
        # Just check it doesn't raise
        assert isinstance(ocr.is_available(), bool)

    def test_needs_ocr_empty_text(self):
        """Test needs_ocr returns True for empty text"""
        ocr = OCRExtractor()
        assert ocr.needs_ocr("", 5) is True

    def test_needs_ocr_sufficient_text(self):
        """Test needs_ocr returns False for sufficient text"""
        ocr = OCRExtractor()
        text = "A" * 500  # Plenty of text for 5 pages
        assert ocr.needs_ocr(text, 5) is False

    def test_needs_ocr_insufficient_text(self):
        """Test needs_ocr returns True for insufficient text"""
        ocr = OCRExtractor()
        text = "Short"  # Too little for 10 pages
        assert ocr.needs_ocr(text, 10) is True

    def test_needs_ocr_garbage_characters(self):
        """Test needs_ocr detects garbage characters"""
        ocr = OCRExtractor()
        # Text with many non-printable characters
        text = "AB\x00\x01\x02\x03CD" * 100
        assert ocr.needs_ocr(text, 1) is True


# =============================================================================
# Test AnalysisCache
# =============================================================================

class TestAnalysisCache:
    """Tests for AnalysisCache"""

    @pytest.fixture
    def cache_dir(self):
        """Create temporary cache directory"""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir, ignore_errors=True)

    @pytest.fixture
    def test_file(self, cache_dir):
        """Create a test file"""
        test_path = os.path.join(cache_dir, "test.txt")
        with open(test_path, 'w') as f:
            f.write("Test content for hashing")
        return test_path

    def test_cache_miss(self, cache_dir, test_file):
        """Test cache miss returns None"""
        cache = AnalysisCache(os.path.join(cache_dir, "cache"))
        result = cache.get(test_file)
        assert result is None

    def test_cache_set_and_get(self, cache_dir, test_file):
        """Test setting and getting cached result"""
        cache = AnalysisCache(os.path.join(cache_dir, "cache"))

        test_result = {"success": True, "data": "test value"}
        cache.set(test_file, test_result)

        cached = cache.get(test_file)
        assert cached is not None
        assert cached["data"] == "test value"
        assert "_cache_metadata" in cached

    def test_cache_clear(self, cache_dir, test_file):
        """Test clearing cache"""
        cache = AnalysisCache(os.path.join(cache_dir, "cache"))

        test_result = {"success": True}
        cache.set(test_file, test_result)

        count = cache.clear()
        assert count >= 1

        cached = cache.get(test_file)
        assert cached is None

    def test_memory_cache_limit(self, cache_dir):
        """Test memory cache size limit"""
        cache = AnalysisCache(os.path.join(cache_dir, "cache"))
        cache._max_memory_items = 5

        # Create and cache more files than the limit
        for i in range(10):
            file_path = os.path.join(cache_dir, f"file_{i}.txt")
            with open(file_path, 'w') as f:
                f.write(f"Content {i}")
            cache.set(file_path, {"index": i})

        # Memory cache should be limited
        assert len(cache.memory_cache) <= 5


# =============================================================================
# Test TenderDatabase
# =============================================================================

class TestTenderDatabase:
    """Tests for TenderDatabase"""

    @pytest.fixture
    def db(self):
        """Create temporary database"""
        temp_dir = tempfile.mkdtemp()
        db_path = os.path.join(temp_dir, "test.db")
        database = TenderDatabase(db_path)
        yield database
        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_store_and_retrieve_tender(self, db):
        """Test storing and retrieving tender data"""
        data = {
            "processo_id": "PE-2024-001",
            "city": "São Paulo",
            "organization": "SABESP",
            "object_description": "Aquisição de hidrômetros",
            "opening_date": "15/01/2024",
            "estimated_total_value": "R$ 500.000,00"
        }

        tender_id = db.store_tender(data)
        assert tender_id is not None

        retrieved = db.get_tender("PE-2024-001")
        assert retrieved is not None
        assert retrieved['city'] == "São Paulo"

    def test_store_with_confidence(self, db):
        """Test storing tender with confidence scores"""
        data = {
            "processo_id": "PE-2024-002",
            "city": "Rio",
            "organization": "CEDAE",
            "object_description": "Test"
        }
        confidence = ExtractionConfidence(overall=0.85)

        tender_id = db.store_tender(data, confidence)
        assert tender_id is not None

        retrieved = db.get_tender("PE-2024-002")
        assert retrieved['extraction_confidence'] == 0.85

    def test_store_with_items(self, db):
        """Test storing tender with lotes and items"""
        data = {
            "processo_id": "PE-2024-003",
            "city": "Curitiba",
            "organization": "SANEPAR",
            "object_description": "Materiais",
            "lotes": [
                {
                    "lote_number": "1",
                    "items": [
                        {
                            "item_number": "1",
                            "description": "Item teste",
                            "quantity": "100",
                            "unit": "unid",
                            "estimated_value": "R$ 50,00"
                        }
                    ]
                }
            ]
        }

        tender_id = db.store_tender(data)
        assert tender_id is not None

    def test_search_by_organization(self, db):
        """Test searching tenders by organization"""
        for i, org in enumerate(["COPASA", "COPASA", "CESAN"]):
            db.store_tender({
                "processo_id": f"PE-{i}",
                "city": "City",
                "organization": org,
                "object_description": "Test"
            })

        results = db.search_tenders(organization="COPASA")
        assert len(results) == 2

    def test_search_by_value_range(self, db):
        """Test searching tenders by value range"""
        for i, value in enumerate(["R$ 100.000,00", "R$ 500.000,00", "R$ 1.000.000,00"]):
            db.store_tender({
                "processo_id": f"VAL-{i}",
                "city": "City",
                "organization": "ORG",
                "object_description": "Test",
                "estimated_total_value": value
            })

        results = db.search_tenders(min_value=200000, max_value=600000)
        assert len(results) == 1

    def test_get_nonexistent_tender(self, db):
        """Test retrieving non-existent tender returns None"""
        result = db.get_tender("NONEXISTENT-ID")
        assert result is None


# =============================================================================
# Test FinancialValidator
# =============================================================================

class TestFinancialValidator:
    """Tests for FinancialValidator"""

    def test_parse_brazilian_format(self):
        """Test parsing standard Brazilian format"""
        result = FinancialValidator.parse_brazilian_currency("R$ 1.234.567,89")
        assert result == Decimal("1234567.89")

    def test_parse_without_thousands(self):
        """Test parsing without thousands separators"""
        result = FinancialValidator.parse_brazilian_currency("R$ 1234,56")
        assert result == Decimal("1234.56")

    def test_parse_integer(self):
        """Test parsing integer value"""
        result = FinancialValidator.parse_brazilian_currency("R$ 1000")
        assert result == Decimal("1000")

    def test_parse_with_spaces(self):
        """Test parsing with various spaces"""
        result = FinancialValidator.parse_brazilian_currency("R$   500,00")
        assert result == Decimal("500.00")

    def test_parse_empty_returns_none(self):
        """Test parsing empty string returns None"""
        result = FinancialValidator.parse_brazilian_currency("")
        assert result is None

    def test_parse_none_returns_none(self):
        """Test parsing None returns None"""
        result = FinancialValidator.parse_brazilian_currency(None)
        assert result is None

    def test_parse_invalid_format(self):
        """Test parsing invalid format returns None"""
        result = FinancialValidator.parse_brazilian_currency("not a number")
        assert result is None

    def test_validate_financial_data(self):
        """Test validating and enhancing financial data"""
        data = {
            "estimated_total_value": "R$ 100.000,00",
            "lotes": [
                {
                    "lote_number": "1",
                    "items": [
                        {
                            "item_number": "1",
                            "estimated_value": "R$ 100,00",
                            "quantity": "10"
                        }
                    ]
                }
            ]
        }

        result = FinancialValidator.validate_financial_data(data)

        assert "estimated_value_decimal" in result
        assert result["estimated_value_decimal"] == 100000.0
        assert "financial_validation" in result
        assert result["financial_validation"]["is_valid"] is True

    def test_validate_suspicious_high_value(self):
        """Test that suspiciously high values generate warnings"""
        data = {
            "estimated_total_value": "R$ 50.000.000.000,00"  # 50 billion
        }

        result = FinancialValidator.validate_financial_data(data)

        assert "financial_validation" in result
        assert len(result["financial_validation"]["warnings"]) > 0


# =============================================================================
# Test ConfidenceScorer
# =============================================================================

class TestConfidenceScorer:
    """Tests for ConfidenceScorer"""

    def test_full_data_high_confidence(self):
        """Test high confidence for complete data"""
        data = {
            "estimated_total_value": "R$ 100.000,00",
            "opening_date": "15/01/2024",
            "proposal_deadline": "20/01/2024",
            "contact_info": {
                "email": "test@test.com",
                "phone": "11-99999-9999",
                "address": "Rua Test, 123"
            },
            "technical_specifications": {
                "spec1": "value1",
                "spec2": "value2",
                "spec3": "value3",
                "spec4": "value4",
                "spec5": "value5"
            },
            "lotes": [
                {
                    "lote_number": "1",
                    "items": [
                        {"item_number": str(i), "specifications": "A" * 30}
                        for i in range(10)
                    ]
                }
            ]
        }

        confidence = ConfidenceScorer.calculate_confidence(data)

        assert confidence.overall >= 0.8
        assert confidence.financial == 1.0
        assert confidence.dates == 1.0
        assert confidence.quality_level == "HIGH"

    def test_missing_financial_low_confidence(self):
        """Test low confidence when financial data missing"""
        data = {
            "opening_date": "15/01/2024",
            "contact_info": {}
        }

        confidence = ConfidenceScorer.calculate_confidence(data)

        assert confidence.financial == 0.0
        assert "Valor estimado não encontrado" in confidence.reasons

    def test_confidential_budget_detection(self):
        """Test detection of confidential budget"""
        data = {}
        raw_text = "O orçamento está sob sigilo até a data de abertura"

        confidence = ConfidenceScorer.calculate_confidence(data, raw_text)

        assert confidence.financial == 0.5
        assert any("sigiloso" in r for r in confidence.reasons)


# =============================================================================
# Test SemanticMerger
# =============================================================================

class TestSemanticMerger:
    """Tests for SemanticMerger"""

    def test_similarity_identical(self):
        """Test similarity of identical strings"""
        similarity = SemanticMerger.similarity("test string", "test string")
        assert similarity == 1.0

    def test_similarity_different(self):
        """Test similarity of different strings"""
        similarity = SemanticMerger.similarity("abc", "xyz")
        assert similarity < 0.5

    def test_similarity_empty(self):
        """Test similarity with empty string"""
        similarity = SemanticMerger.similarity("", "test")
        assert similarity == 0.0

    def test_merge_specifications_empty(self):
        """Test merging with empty existing spec"""
        result = SemanticMerger.merge_specifications("", "New specification")
        assert result == "New specification"

    def test_merge_specifications_similar(self):
        """Test merging similar specifications"""
        result = SemanticMerger.merge_specifications(
            "Hidrômetro DN 25, vazão 2.5 m³/h",
            "Hidrômetro DN 25, vazão 2.5 m3/h"  # Same but slightly different
        )
        # Should keep one of them (the longer or first)
        assert "Hidrômetro" in result

    def test_merge_specifications_unique_parts(self):
        """Test merging specifications with unique parts"""
        result = SemanticMerger.merge_specifications(
            "Hidrômetro DN 25",
            "Hidrômetro DN 25; classe B; IP68"
        )
        # Should contain original plus unique parts
        assert "DN 25" in result

    def test_merge_items(self):
        """Test merging item lists"""
        items = [
            {"item_number": "1", "description": "Item A", "specifications": "Short"},
            {"item_number": "1", "description": "Item A Extended", "specifications": "Much longer specification"},
            {"item_number": "2", "description": "Item B", "specifications": "Spec B"},
        ]

        merged = SemanticMerger.merge_items(items)

        assert len(merged) == 2
        assert "1" in merged
        assert "2" in merged
        # Should keep longer description
        assert "Extended" in merged["1"]["description"]
        # Specifications are merged (both parts should be present)
        assert "longer specification" in merged["1"]["specifications"].lower()

    def test_merge_lotes(self):
        """Test merging lote lists from multiple documents"""
        lotes1 = [
            {
                "lote_number": "1",
                "description": "Lote 1",
                "items": [{"item_number": "1", "description": "Item 1A"}]
            }
        ]
        lotes2 = [
            {
                "lote_number": "1",
                "description": "Lote 1 - Extended",
                "items": [{"item_number": "1", "description": "Item 1B", "specifications": "Detailed spec"}]
            },
            {
                "lote_number": "2",
                "description": "Lote 2",
                "items": [{"item_number": "1", "description": "Item 2A"}]
            }
        ]

        merged = SemanticMerger.merge_lotes([lotes1, lotes2])

        assert len(merged) == 2
        # Lote 1 should have merged items
        lote1 = next(l for l in merged if l["lote_number"] == "1")
        assert len(lote1["items"]) == 1
        assert "Extended" in lote1["description"]


# =============================================================================
# Test AnalyzerEnhancements (Integration)
# =============================================================================

class TestAnalyzerEnhancements:
    """Integration tests for AnalyzerEnhancements"""

    @pytest.fixture
    def output_dir(self):
        """Create temporary output directory"""
        temp_dir = tempfile.mkdtemp()
        yield temp_dir
        shutil.rmtree(temp_dir, ignore_errors=True)

    def test_initialization(self, output_dir):
        """Test enhancements initialization"""
        enhancements = AnalyzerEnhancements(
            cache_dir=os.path.join(output_dir, ".cache"),
            db_path=os.path.join(output_dir, "tender.db"),
            enable_cache=True,
            enable_db=True
        )

        assert enhancements.ocr is not None
        assert enhancements.cache is not None
        assert enhancements.database is not None

    def test_initialization_disabled(self, output_dir):
        """Test enhancements with features disabled"""
        enhancements = AnalyzerEnhancements(
            cache_dir=os.path.join(output_dir, ".cache"),
            db_path=os.path.join(output_dir, "tender.db"),
            enable_cache=False,
            enable_db=False
        )

        assert enhancements.cache is None
        assert enhancements.database is None

    def test_validate_and_enhance(self, output_dir):
        """Test validate and enhance integration"""
        enhancements = AnalyzerEnhancements(
            cache_dir=os.path.join(output_dir, ".cache"),
            db_path=os.path.join(output_dir, "tender.db")
        )

        data = {
            "processo_id": "PE-TEST",
            "estimated_total_value": "R$ 100.000,00",
            "opening_date": "15/01/2024",
            "lotes": [
                {
                    "lote_number": "1",
                    "items": [
                        {"item_number": "1", "description": "Test", "specifications": "Spec"}
                    ]
                }
            ]
        }

        validated, confidence = enhancements.validate_and_enhance(data)

        assert "extraction_confidence" in validated
        assert confidence.overall > 0
        assert "financial_validation" in validated

    def test_merge_json_data(self, output_dir):
        """Test JSON data merging integration"""
        enhancements = AnalyzerEnhancements(
            cache_dir=os.path.join(output_dir, ".cache"),
            db_path=os.path.join(output_dir, "tender.db")
        )

        data1 = {
            "processo_id": "PE-001",
            "object_description": "Short",
            "lotes": [
                {
                    "lote_number": "1",
                    "items": [{"item_number": "1", "description": "Item 1"}]
                }
            ]
        }

        data2 = {
            "processo_id": "PE-001",
            "object_description": "A much longer description of the object",
            "lotes": [
                {
                    "lote_number": "1",
                    "items": [{"item_number": "2", "description": "Item 2"}]
                }
            ]
        }

        merged = enhancements.merge_json_data([data1, data2])

        # Should keep longer description
        assert "much longer" in merged["object_description"]
        # Should have merged items
        assert len(merged["lotes"][0]["items"]) == 2


# =============================================================================
# Test Edge Cases
# =============================================================================

class TestEdgeCases:
    """Test edge cases and error handling"""

    def test_financial_validator_with_various_formats(self):
        """Test financial validator with various currency formats"""
        test_cases = [
            ("R$ 1.000,00", Decimal("1000.00")),
            ("R$1000", Decimal("1000")),
            ("1.000.000,50", Decimal("1000000.50")),
            ("R$  123,45", Decimal("123.45")),
            ("500", Decimal("500")),
        ]

        for input_val, expected in test_cases:
            result = FinancialValidator.parse_brazilian_currency(input_val)
            assert result == expected, f"Failed for {input_val}"

    def test_confidence_scorer_empty_data(self):
        """Test confidence scorer with empty data"""
        confidence = ConfidenceScorer.calculate_confidence({})

        assert confidence.overall < 0.5
        assert confidence.quality_level == "LOW"
        assert len(confidence.reasons) > 0

    def test_semantic_merger_none_values(self):
        """Test semantic merger handles None values"""
        result = SemanticMerger.merge_specifications(None, None)
        assert result == ""

        result = SemanticMerger.merge_specifications("Test", None)
        assert result == "Test"

    def test_extracted_table_without_headers(self):
        """Test extracted table markdown without headers"""
        table = ExtractedTable(
            page_number=1,
            table_index=0,
            headers=[],
            rows=[
                ["Header1", "Header2"],
                ["Value1", "Value2"]
            ],
            accuracy=90.0
        )
        md = table.to_markdown()
        assert "Header1" in md
        assert "Value1" in md
