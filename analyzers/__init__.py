"""
Analyzers Module for EditalGCP

This module provides a synchronous interface to the EditalAnalyzer
for integration with Flask webhook endpoints.
"""

import os
import asyncio
import logging
from datetime import datetime
from typing import Optional

# Import main analyzer
from .edital_analyzer_refactored import EditalAnalyzer
# from .edital_analyzer_BIG import EditalAnalyzerBIG  # Temporarily commented out for testing
# from .unused.edital_analyzer_simple import EditalAnalyzer as SimpleAnalyzer  # Moved to unused

logger = logging.getLogger(__name__)

def analyze_zip(zip_path: str, company_id: Optional[str] = None) -> str:
    """
    Synchronous wrapper for EditalAnalyzer to process procurement documents.
    
    This function uses EditalAnalyzerBIG for all ZIP files to ensure optimal analysis:
    - All ZIP files use EditalAnalyzerBIG (gold mine strategy for document collections)
    - Provides smart document discovery and cost-optimized analysis
    
    Args:
        zip_path: Path to ZIP file to analyze
        company_id: Company identifier for context (optional)
        
    Returns:
        Path to generated markdown analysis file
        
    Raises:
        Exception: If analysis fails or required environment variables are missing
    """
    try:
        # Always use BIG analyzer for ZIP files (gold mine strategy for all archives)
        file_size_mb = os.path.getsize(zip_path) / (1024 * 1024)  # Convert to MB
        use_big_analyzer = True  # Force BIG analyzer for all ZIP files
        
        analyzer_type = "BIG" if use_big_analyzer else "Standard"
        logger.info(f"Starting analysis for ZIP file: {zip_path} (Company: {company_id})")
        logger.info(f"File size: {file_size_mb:.2f} MB - Using {analyzer_type} analyzer")
        
        # Load configuration from environment variables
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
        location = os.getenv("VERTEX_AI_LOCATION", "us-central1")
        model_id = "gemini-2.0-flash-001"
        
        # Validate required environment variables
        if not project_id:
            raise ValueError("GOOGLE_CLOUD_PROJECT_ID environment variable not set")
        
        vertex_key_path = os.getenv("VERTEX_AI_KEY_PATH")
        if vertex_key_path and not os.path.exists(vertex_key_path):
            logger.warning(f"VERTEX_AI_KEY_PATH points to non-existent file: {vertex_key_path}")
        
        # Run async analysis in sync context with appropriate analyzer
        result = asyncio.run(_run_analysis(zip_path, project_id, location, model_id, company_id, use_big_analyzer))
        
        logger.info(f"Analysis completed successfully. Markdown file: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Error analyzing ZIP file {zip_path}: {e}", exc_info=True)
        raise Exception(f"Analysis failed for {zip_path}: {str(e)}") from e

async def _run_analysis(zip_path: str, project_id: str, location: str, model_id: str, company_id: Optional[str], use_big_analyzer: bool = False) -> str:
    """
    Internal async function to run the appropriate EditalAnalyzer.
    
    Args:
        zip_path: Path to ZIP file
        project_id: Google Cloud project ID
        location: Vertex AI location
        model_id: Model identifier
        company_id: Company identifier for context
        use_big_analyzer: Whether to use the BIG analyzer for large files
        
    Returns:
        Path to generated markdown file
    """
    # Initialize the appropriate analyzer based on file size
    # For now, always use the refactored analyzer
    analyzer = EditalAnalyzer(
        project_id=project_id,
        location=location,
        model_id=model_id
    )
    
    # Initialize the analyzer (sets up Vertex AI client)
    await analyzer.initialize()
    
    # Create output directory for analysis results
    zip_filename = os.path.basename(zip_path)
    output_dir = f"analysis_results_{zip_filename}_{datetime.now().strftime('%Y%m%d_%H%M%S')}"
    os.makedirs(output_dir, exist_ok=True)
    
    # Run analysis with output directory
    result = await analyzer.analyze_file(zip_path, output_dir=output_dir)
    
    # Extract markdown path from result
    if isinstance(result, dict):
        # Check for different possible keys
        if "markdown_path" in result:
            return result["markdown_path"]
        elif "consolidated_file" in result:
            # Handle the case where EditalAnalyzer returns consolidated_file
            # But first check if there's a detailed file in the same directory
            consolidated_path = result["consolidated_file"]
            if os.path.exists(consolidated_path):
                # Look for detailed file in the same directory
                consolidated_dir = os.path.dirname(consolidated_path)
                consolidated_base = os.path.basename(consolidated_path)
                detailed_name = consolidated_base.replace("_consolidated.md", "_detailed.md")
                detailed_path = os.path.join(consolidated_dir, detailed_name)
                
                if os.path.exists(detailed_path):
                    logger.info(f"Found detailed markdown file at: {detailed_path} (preferred over consolidated)")
                    return detailed_path
                else:
                    logger.info(f"Found consolidated markdown file at: {consolidated_path}")
                    return consolidated_path
            else:
                # Try to find it relative to current directory
                if os.path.exists(os.path.join(os.getcwd(), consolidated_path)):
                    full_path = os.path.join(os.getcwd(), consolidated_path)
                    # Check for detailed version here too
                    detailed_full_path = full_path.replace("_consolidated.md", "_detailed.md")
                    if os.path.exists(detailed_full_path):
                        logger.info(f"Found detailed markdown file at: {detailed_full_path} (preferred over consolidated)")
                        return detailed_full_path
                    else:
                        logger.info(f"Found consolidated markdown file at: {full_path}")
                        return full_path
        
        # If result contains file info, try to construct path
        if result.get("success") and result.get("consolidated"):
            # Look for markdown files in analysis_results directory
            analysis_dir = "analysis_results"
            if os.path.exists(analysis_dir):
                import glob
                md_files = glob.glob(os.path.join(analysis_dir, "*.md"))
                if md_files:
                    # Return the most recent one as absolute path
                    latest_file = max(md_files, key=os.path.getmtime)
                    absolute_path = os.path.abspath(latest_file)
                    logger.info(f"Found latest markdown file: {absolute_path}")
                    return absolute_path
    elif isinstance(result, str):
        # If result is directly the markdown path
        return result
    
    # Fallback: look for markdown files in the output directory we just created
    search_locations = [
        output_dir,                 # The output directory we just created
        os.path.dirname(zip_path),  # Same directory as ZIP
        "analysis_results",         # Default EditalAnalyzer output directory
        os.getcwd()                # Current working directory
    ]
    
    zip_name = os.path.splitext(os.path.basename(zip_path))[0]
    
    for search_dir in search_locations:
        if not os.path.exists(search_dir):
            continue
            
        # Try common markdown file patterns, prioritizing detailed files
        possible_patterns = [
            f"{zip_name}_analysis.md",
            f"{zip_name}.md",
            "analysis.md",
            "*licitação*.md",  # Common pattern for EditalAnalyzer
            "*.md"            # Any markdown file (as last resort)
        ]
        
        for pattern in possible_patterns:
            import glob
            matches = glob.glob(os.path.join(search_dir, pattern))
            if matches:
                # Prioritize detailed files over consolidated files
                detailed_files = [f for f in matches if "_detailed.md" in f]
                if detailed_files:
                    latest_file = max(detailed_files, key=os.path.getmtime)
                    absolute_path = os.path.abspath(latest_file)
                    logger.info(f"Found detailed markdown file at: {absolute_path} (preferred)")
                    return absolute_path
                else:
                    # Return the most recent match as absolute path
                    latest_file = max(matches, key=os.path.getmtime)
                    absolute_path = os.path.abspath(latest_file)
                    logger.info(f"Found markdown file at: {absolute_path}")
                    return absolute_path
    
    # If no markdown file found, raise error
    raise Exception(f"No markdown analysis file found for {zip_path}. Analysis result: {result}")

# Export the main function for import
__all__ = ["analyze_zip"]