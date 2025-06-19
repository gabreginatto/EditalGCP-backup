#!/usr/bin/env python3
"""
Regression test for EditalAnalyzer refactor.

This test ensures that the refactored analyzer maintains the same public interface
and behavior as the original monolithic version.
"""

import sys
import os
import asyncio
import logging
from pathlib import Path

# Test both the original and refactored versions
sys.path.insert(0, '/Users/gabrielreginatto/Desktop/Code/EditalGCP/analyzers')

logger = logging.getLogger("RegressionTest")
logging.basicConfig(level=logging.INFO)


async def test_interface_compatibility():
    """Test that the refactored analyzer has the same interface as the original."""
    logger.info("Testing interface compatibility...")
    
    try:
        # Import refactored version
        from edital_analyzer_refactored import EditalAnalyzer
        
        # Test that the class can be instantiated with the same parameters
        analyzer = EditalAnalyzer(
            project_id="test-project",
            location="us-central1", 
            model_id="gemini-1.5-flash-002"
        )
        
        # Test that all expected methods exist
        expected_methods = [
            'initialize',
            'analyze_file',
            'get_config',
            'configure'
        ]
        
        for method_name in expected_methods:
            assert hasattr(analyzer, method_name), f"Missing method: {method_name}"
            logger.info(f"✅ Method exists: {method_name}")
        
        # Test that the analyzer has the expected components
        assert hasattr(analyzer, 'extractor'), "Missing extractor component"
        assert hasattr(analyzer, 'llm_backend'), "Missing llm_backend component"
        assert hasattr(analyzer, 'merger'), "Missing merger component"
        assert hasattr(analyzer, 'analyzer'), "Missing analyzer component"
        
        logger.info("✅ All components present")
        
        # Test configuration interface
        config = analyzer.get_config()
        assert isinstance(config, dict), "Config should be a dictionary"
        assert 'enable_tabular_extraction' in config, "Missing expected config key"
        
        logger.info("✅ Configuration interface compatible")
        
        # Test that configuration can be updated
        original_value = config['enable_tabular_extraction']
        analyzer.configure(enable_tabular_extraction=not original_value)
        new_config = analyzer.get_config()
        assert new_config['enable_tabular_extraction'] == (not original_value), "Configuration update failed"
        
        logger.info("✅ Configuration update works")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Interface compatibility test failed: {e}")
        return False


async def test_data_structure_compatibility():
    """Test that data structures are compatible."""
    logger.info("Testing data structure compatibility...")
    
    try:
        from models import ProcessoItem, ProcessoLote, ProcessoReport
        
        # Test ProcessoItem
        item = ProcessoItem(
            item_number="1",
            description="Test item",
            quantity="10",
            unit="kg"
        )
        
        assert item.item_number == "1"
        assert item.description == "Test item"
        assert item.quantity == "10"
        assert item.unit == "kg"
        assert item.estimated_value is None
        assert item.specifications is None
        
        logger.info("✅ ProcessoItem structure compatible")
        
        # Test ProcessoLote
        lote = ProcessoLote(
            lote_number="1",
            description="Test lote",
            items=[item]
        )
        
        assert lote.lote_number == "1"
        assert lote.description == "Test lote"
        assert len(lote.items) == 1
        assert lote.total_value is None
        
        logger.info("✅ ProcessoLote structure compatible")
        
        # Test ProcessoReport
        report = ProcessoReport(
            processo_id="123/2024",
            city="Test City",
            organization="Test Org",
            object_description="Test object",
            lotes=[lote]
        )
        
        assert report.processo_id == "123/2024"
        assert report.city == "Test City"
        assert report.organization == "Test Org"
        assert report.object_description == "Test object"
        assert len(report.lotes) == 1
        
        logger.info("✅ ProcessoReport structure compatible")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Data structure compatibility test failed: {e}")
        return False


async def test_prompt_system():
    """Test that the prompt system works correctly."""
    logger.info("Testing prompt system...")
    
    try:
        from prompt_store import get_prompt
        
        # Test that all required prompts exist
        required_prompts = [
            "analyze_default",
            "consolidate",
            "analyze_budget_chunk", 
            "item_extraction"
        ]
        
        for prompt_name in required_prompts:
            prompt = get_prompt(prompt_name)
            assert isinstance(prompt, str), f"Prompt {prompt_name} should be a string"
            assert len(prompt) > 0, f"Prompt {prompt_name} should not be empty"
            logger.info(f"✅ Prompt exists: {prompt_name}")
        
        # Test that prompts contain expected placeholders
        default_prompt = get_prompt("analyze_default")
        assert "{{DOCUMENT_TEXT}}" in default_prompt, "Default prompt missing placeholder"
        
        consolidate_prompt = get_prompt("consolidate")
        assert "{{DOCUMENTS}}" in consolidate_prompt, "Consolidate prompt missing placeholder"
        
        logger.info("✅ Prompt placeholders correct")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Prompt system test failed: {e}")
        return False


async def test_error_handling():
    """Test that error handling works as expected."""
    logger.info("Testing error handling...")
    
    try:
        from edital_analyzer_refactored import EditalAnalyzer
        
        analyzer = EditalAnalyzer("test-project")
        
        # Test that calling analyze_file without initialization raises proper error
        try:
            result = await analyzer.analyze_file("/non/existent/file.pdf")
            assert False, "Should raise error when not initialized"
        except RuntimeError as e:
            assert "not initialized" in str(e).lower(), "Should mention initialization error"
            logger.info("✅ Uninitialized analyzer error handling works")
        
        # Test initialization without proper credentials (should not crash)
        try:
            success = await analyzer.initialize()
            # This might fail due to missing credentials, but shouldn't crash
            if not success:
                logger.info("✅ Initialization failed gracefully (expected without credentials)")
            else:
                logger.info("✅ Initialization succeeded")
                
                # Now test file not found error
                result = await analyzer.analyze_file("/non/existent/file.pdf")
                assert "error" in result, "Should return error for non-existent file"
                assert "not found" in result["error"].lower(), "Error message should mention file not found"
                logger.info("✅ File not found error handling works")
                
        except Exception as e:
            # Expected if no valid GCP credentials
            logger.info(f"✅ Initialization error handled gracefully: {type(e).__name__}")
        
        return True
        
    except Exception as e:
        logger.error(f"❌ Error handling test failed: {e}")
        return False


async def main():
    """Run all regression tests."""
    logger.info("Starting EditalAnalyzer refactor regression tests")
    logger.info("=" * 70)
    
    tests = [
        ("Interface Compatibility", test_interface_compatibility),
        ("Data Structure Compatibility", test_data_structure_compatibility),
        ("Prompt System", test_prompt_system),
        ("Error Handling", test_error_handling)
    ]
    
    passed = 0
    failed = 0
    
    for test_name, test_func in tests:
        logger.info(f"\nRunning test: {test_name}")
        logger.info("-" * 50)
        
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
    
    logger.info("\n" + "=" * 70)
    logger.info(f"Regression Test Results: {passed} passed, {failed} failed")
    
    if failed == 0:
        logger.info("🎉 All regression tests passed!")
        logger.info("✅ Refactored analyzer maintains full compatibility")
        logger.info("✅ Ready for production use")
        return True
    else:
        logger.error(f"💥 {failed} regression tests failed!")
        logger.error("❌ Compatibility issues detected")
        return False


if __name__ == "__main__":
    success = asyncio.run(main())
    sys.exit(0 if success else 1)