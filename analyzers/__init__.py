"""
Analyzers Module for EditalGCP

This module provides a synchronous interface to the EditalAnalyzer
for integration with Flask webhook endpoints.
"""

import os
import asyncio
import logging
from typing import Optional

# Import the main analyzer
from .edital_analyzer import EditalAnalyzer

logger = logging.getLogger(__name__)

def analyze_zip(zip_path: str, company_id: Optional[str] = None) -> str:
    """
    Synchronous wrapper for EditalAnalyzer to process procurement documents.
    
    This function provides a synchronous interface to the async EditalAnalyzer,
    making it compatible with Flask webhook endpoints.
    
    Args:
        zip_path: Path to ZIP file to analyze
        company_id: Company identifier for context (optional)
        
    Returns:
        Path to generated markdown analysis file
        
    Raises:
        Exception: If analysis fails or required environment variables are missing
    """
    try:
        logger.info(f"Starting analysis for ZIP file: {zip_path} (Company: {company_id})")
        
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
        
        # Run async analysis in sync context
        result = asyncio.run(_run_analysis(zip_path, project_id, location, model_id, company_id))
        
        logger.info(f"Analysis completed successfully. Markdown file: {result}")
        return result
        
    except Exception as e:
        logger.error(f"Error analyzing ZIP file {zip_path}: {e}", exc_info=True)
        raise Exception(f"Analysis failed for {zip_path}: {str(e)}") from e

async def _run_analysis(zip_path: str, project_id: str, location: str, model_id: str, company_id: Optional[str]) -> str:
    """
    Internal async function to run the EditalAnalyzer.
    
    Args:
        zip_path: Path to ZIP file
        project_id: Google Cloud project ID
        location: Vertex AI location
        model_id: Model identifier
        company_id: Company identifier for context
        
    Returns:
        Path to generated markdown file
    """
    # Initialize analyzer
    analyzer = EditalAnalyzer(
        project_id=project_id,
        location=location,
        model_id=model_id
    )
    
    # Initialize the analyzer (sets up Vertex AI client)
    await analyzer.initialize()
    
    # Run analysis
    result = await analyzer.analyze_file(zip_path)
    
    # Extract markdown path from result
    if isinstance(result, dict) and "markdown_path" in result:
        return result["markdown_path"]
    elif isinstance(result, str):
        # If result is directly the markdown path
        return result
    else:
        # Fallback: look for markdown files in the same directory as ZIP
        zip_dir = os.path.dirname(zip_path)
        zip_name = os.path.splitext(os.path.basename(zip_path))[0]
        
        # Try common markdown file patterns
        possible_paths = [
            os.path.join(zip_dir, f"{zip_name}_analysis.md"),
            os.path.join(zip_dir, f"{zip_name}.md"),
            os.path.join(zip_dir, "analysis.md")
        ]
        
        for path in possible_paths:
            if os.path.exists(path):
                logger.info(f"Found markdown file at: {path}")
                return path
        
        # If no markdown file found, raise error
        raise Exception(f"No markdown analysis file found for {zip_path}. Analysis result: {result}")

# Export the main function for import
__all__ = ["analyze_zip"]