"""
Analyzers package for EditalGCP.

This package provides AI-powered document analysis capabilities using
Google's Vertex AI and Gemini models to extract structured information
from procurement documents.

Main Components:
- EditalAnalyzer: Main class for analyzing procurement documents
- analyze_zip: Convenience function for analyzing ZIP archives

Usage:
    from analyzers import analyze_zip, EditalAnalyzer

    # Quick analysis of a ZIP file
    result = await analyze_zip("/path/to/tender.zip", company_id="COPASA")

    # Or use the class directly for more control
    analyzer = EditalAnalyzer(project_id="my-gcp-project")
    await analyzer.initialize()
    result = await analyzer.analyze_file("/path/to/document.pdf")
"""

import asyncio
import logging
from typing import Optional

# Import main components from the analyzer module
from analyzers.edital_analyzer import (
    EditalAnalyzer,
    ProcessoReport,
    ProcessoLote,
    ProcessoItem,
    analyze_zip as _analyze_zip_async,
)

# Import enhancement components
try:
    from analyzers.enhancements import (
        AnalyzerEnhancements,
        ExtractionConfidence,
        ExtractedTable,
        ValidatedFinancialData,
        OCRExtractor,
        AnalysisCache,
        TenderDatabase,
        TableExtractor,
        FinancialValidator,
        ConfidenceScorer,
        SemanticMerger,
    )
    HAS_ENHANCEMENTS = True
except ImportError:
    HAS_ENHANCEMENTS = False

logger = logging.getLogger(__name__)


async def analyze_zip(zip_path: str, company_id: Optional[str] = None) -> str:
    """
    Analyze a ZIP file containing procurement documents.

    This is a convenience wrapper around the EditalAnalyzer class that handles
    initialization and cleanup automatically. For batch processing, consider
    using EditalAnalyzer directly to avoid repeated initialization.

    Args:
        zip_path: Path to the ZIP file to analyze
        company_id: Company ID for context (optional, used for logging)

    Returns:
        Analysis result as markdown text

    Example:
        result = await analyze_zip("/path/to/COPASA_PE-123.zip", "COPASA")
        print(result)  # Markdown formatted analysis
    """
    return await _analyze_zip_async(zip_path, company_id)


def analyze_zip_sync(zip_path: str, company_id: Optional[str] = None) -> str:
    """
    Synchronous wrapper for analyze_zip.

    Use this when calling from synchronous code (like Flask routes).
    Creates a new event loop if needed.

    Args:
        zip_path: Path to the ZIP file to analyze
        company_id: Company ID for context (optional)

    Returns:
        Analysis result as markdown text
    """
    try:
        # Try to get existing event loop
        loop = asyncio.get_event_loop()
        if loop.is_running():
            # If loop is already running (e.g., in Jupyter), create a new one
            import concurrent.futures
            with concurrent.futures.ThreadPoolExecutor() as executor:
                future = executor.submit(
                    asyncio.run,
                    analyze_zip(zip_path, company_id)
                )
                return future.result()
        else:
            return loop.run_until_complete(analyze_zip(zip_path, company_id))
    except RuntimeError:
        # No event loop exists, create one
        return asyncio.run(analyze_zip(zip_path, company_id))


# Export all public symbols
__all__ = [
    # Core analyzer
    'EditalAnalyzer',
    'ProcessoReport',
    'ProcessoLote',
    'ProcessoItem',
    'analyze_zip',
    'analyze_zip_sync',
    # Enhancements (conditionally available)
    'HAS_ENHANCEMENTS',
]

# Add enhancement exports if available
if HAS_ENHANCEMENTS:
    __all__.extend([
        'AnalyzerEnhancements',
        'ExtractionConfidence',
        'ExtractedTable',
        'ValidatedFinancialData',
        'OCRExtractor',
        'AnalysisCache',
        'TenderDatabase',
        'TableExtractor',
        'FinancialValidator',
        'ConfidenceScorer',
        'SemanticMerger',
    ])
