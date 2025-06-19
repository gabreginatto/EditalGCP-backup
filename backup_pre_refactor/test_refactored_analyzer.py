#!/usr/bin/env python3
"""
Integration test for the refactored EditalAnalyzer.

This test verifies that all modules can be imported and the basic
orchestrator functionality works correctly.
"""

import sys
import os
import asyncio
import logging

# Add the analyzers directory to the path
sys.path.insert(0, '/Users/gabrielreginatto/Desktop/Code/EditalGCP/analyzers')

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger("RefactorTest")


async def test_module_imports():
    """Test that all modules can be imported successfully."""
    logger.info("Testing module imports...")
    
    try:
        # Test individual component imports
        from models import ProcessoItem, ProcessoLote, ProcessoReport
        logger.info("✅ Models imported successfully")
        
        from extractor import DocumentExtractor
        logger.info("✅ Extractor imported successfully")
        
        from llm_backend import LLMBackend
        logger.info("✅ LLM Backend imported successfully")
        
        from merger import DataMerger
        logger.info("✅ Merger imported successfully")
        
        from analyzer import DocumentAnalyzer
        logger.info("✅ Analyzer imported successfully")
        
        from orchestrator import EditalAnalyzer
        logger.info("✅ Orchestrator imported successfully")
        
        return True
        
    except ImportError as e:
        logger.error(f"❌ Import failed: {e}")
        return False


async def test_orchestrator_initialization():
    """Test that the orchestrator can be initialized."""
    logger.info("Testing orchestrator initialization...")
    
    try:
        from orchestrator import EditalAnalyzer
        
        # Create analyzer instance (with dummy project ID for testing)
        analyzer = EditalAnalyzer(
            project_id="test-project",
            location="us-central1",
            model_id="gemini-1.5-flash-002"
        )
        
        logger.info("✅ Orchestrator created successfully")
        
        # Test component access
        assert analyzer.extractor is not None
        assert analyzer.llm_backend is not None
        assert analyzer.merger is not None
        assert analyzer.analyzer is not None
        
        logger.info("✅ All components accessible")
        
        # Test configuration
        config = analyzer.get_config()
        assert isinstance(config, dict)
        assert "enable_tabular_extraction" in config
        
        logger.info("✅ Configuration accessible")
        
        # Test component info
        info = analyzer.get_component_info()
        assert isinstance(info, dict)
        assert "orchestrator" in info
        
        logger.info("✅ Component info accessible")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Orchestrator test failed: {e}")
        return False


async def test_prompt_loading():
    """Test that the prompt system works with the new modules."""
    logger.info("Testing prompt loading...")
    
    try:
        from llm_backend import LLMBackend
        
        # Create LLM backend instance
        backend = LLMBackend("test-project")
        
        # Test prompt loading methods
        prompt1 = backend.get_analysis_prompt("test document text")
        assert "test document text" in prompt1
        logger.info("✅ Analysis prompt loaded")
        
        prompt2 = backend.get_consolidation_prompt("test documents")
        assert "test documents" in prompt2
        logger.info("✅ Consolidation prompt loaded")
        
        prompt3 = backend.get_chunked_analysis_prompt("test chunk")
        assert "test chunk" in prompt3
        logger.info("✅ Chunked analysis prompt loaded")
        
        prompt4 = backend.get_item_extraction_prompt("test items")
        assert "test items" in prompt4
        logger.info("✅ Item extraction prompt loaded")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Prompt loading test failed: {e}")
        return False


async def test_data_structures():
    """Test the data structure creation and conversion."""
    logger.info("Testing data structures...")
    
    try:
        from models import ProcessoItem, ProcessoLote, ProcessoReport
        from merger import DataMerger
        
        # Create test data structures
        item = ProcessoItem(
            item_number="1",
            description="Test item",
            quantity="10",
            unit="kg",
            estimated_value="R$ 100,00"
        )
        
        lote = ProcessoLote(
            lote_number="1",
            description="Test lote",
            items=[item],
            total_value="R$ 1000,00"
        )
        
        report = ProcessoReport(
            processo_id="123/2024",
            city="Test City",
            organization="Test Org",
            object_description="Test procurement",
            lotes=[lote]
        )
        
        logger.info("✅ Data structures created successfully")
        
        # Test merger functionality
        merger = DataMerger()
        
        # Test merge with dummy data
        test_data1 = {
            "processo_id": "123/2024",
            "city": "Test City",
            "lotes": [{"lote_number": "1", "items": [{"item_number": "1", "description": "Item 1"}]}]
        }
        
        test_data2 = {
            "processo_id": "123/2024",
            "organization": "Test Org",
            "lotes": [{"lote_number": "2", "items": [{"item_number": "2", "description": "Item 2"}]}]
        }
        
        merged = merger._merge_json_data([test_data1, test_data2])
        assert merged["processo_id"] == "123/2024"
        assert merged["city"] == "Test City"
        assert merged["organization"] == "Test Org"
        assert len(merged["lotes"]) == 2
        
        logger.info("✅ Data merging works correctly")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Data structure test failed: {e}")
        return False


async def main():
    """Run all integration tests."""
    logger.info("Starting EditalAnalyzer refactor integration tests")
    logger.info("=" * 60)
    
    tests = [
        ("Module Imports", test_module_imports),
        ("Orchestrator Initialization", test_orchestrator_initialization),
        ("Prompt Loading", test_prompt_loading),
        ("Data Structures", test_data_structures)
    ]
    
    passed = 0
    failed = 0
    
    for test_name, test_func in tests:
        logger.info(f"\nRunning test: {test_name}")
        logger.info("-" * 40)
        
        try:
            success = await test_func()
            if success:
                logger.info(f"✅ {test_name}: PASSED")
                passed += 1
            else:
                logger.error(f"❌ {test_name}: FAILED")
                failed += 1
        except Exception as e:
            logger.error(f"❌ {test_name}: ERROR - {e}")
            failed += 1
    
    logger.info("\n" + "=" * 60)
    logger.info(f"Test Results: {passed} passed, {failed} failed")
    
    if failed == 0:
        logger.info("🎉 All tests passed! Refactor integration successful.")
        return True
    else:
        logger.error(f"💥 {failed} tests failed. Integration issues detected.")
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)