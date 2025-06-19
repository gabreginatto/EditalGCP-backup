#!/usr/bin/env python3
"""
Refactored EditalAnalyzer - Drop-in replacement for the original monolithic analyzer.

This module provides the same interface as the original edital_analyzer.py but uses
the new modular architecture under the hood. It serves as a compatibility layer
and main entry point for the refactored system.

Usage:
    # Same as the original
    analyzer = EditalAnalyzer(project_id, location, model_id)
    await analyzer.initialize()
    result = await analyzer.analyze_file(file_path)
"""

import os
import sys
import logging
from pathlib import Path

# Add the analyzers directory to the path for imports
current_dir = Path(__file__).parent
sys.path.insert(0, str(current_dir))

# Import the refactored orchestrator
from orchestrator import EditalAnalyzer

# Re-export the main class for backward compatibility
__all__ = ['EditalAnalyzer']

# Configure logging to match original behavior
logger = logging.getLogger("EditalAnalyzer")

# Ensure prompt_store.py is available
from prompt_store import get_prompt

# Make sure all required models are available
from models import ProcessoItem, ProcessoLote, ProcessoReport


def get_version_info():
    """Get version information about the refactored analyzer."""
    return {
        "version": "2.0.0-refactored",
        "architecture": "modular",
        "components": [
            "orchestrator",
            "analyzer", 
            "extractor",
            "llm_backend",
            "merger",
            "models"
        ],
        "features": {
            "prompt_externalization": True,
            "modular_architecture": True,
            "parallel_processing": True,
            "tabular_extraction": True,
            "smart_chunking": True,
            "administrative_filtering": True
        }
    }


# Legacy compatibility functions
def create_analyzer(project_id: str, location: str = "us-central1", model_id: str = "gemini-1.5-flash-002"):
    """Legacy function to create analyzer instance."""
    return EditalAnalyzer(project_id, location, model_id)


if __name__ == "__main__":
    # Simple test when run directly
    import asyncio
    
    async def test_basic_functionality():
        """Basic functionality test."""
        print("Testing refactored EditalAnalyzer...")
        
        try:
            # Create analyzer
            analyzer = EditalAnalyzer("test-project")
            print("✅ Analyzer created")
            
            # Test configuration
            config = analyzer.get_config()
            print(f"✅ Configuration: {len(config)} settings")
            
            # Test component info
            info = analyzer.get_component_info()
            print(f"✅ Component info: {len(info)} components")
            
            # Test version info
            version = get_version_info()
            print(f"✅ Version: {version['version']}")
            print(f"✅ Architecture: {version['architecture']}")
            
            print("\n🎉 Refactored EditalAnalyzer is working correctly!")
            print("\nKey improvements:")
            for feature, enabled in version['features'].items():
                print(f"  - {feature.replace('_', ' ').title()}: {'✅' if enabled else '❌'}")
            
        except Exception as e:
            print(f"❌ Test failed: {e}")
            return False
        
        return True
    
    success = asyncio.run(test_basic_functionality())
    sys.exit(0 if success else 1)