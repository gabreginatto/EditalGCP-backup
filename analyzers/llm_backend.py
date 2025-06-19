#!/usr/bin/env python3
"""
LLM Backend module for EditalAnalyzer.

This module handles all interactions with the Large Language Model (Gemini),
including initialization, prompt management, API calls, and response parsing.
"""

import os
import asyncio
import logging
import json
import re
from typing import Dict, List, Any, Optional
from pathlib import Path

# For Vertex AI and Gemini
try:
    from google.cloud import aiplatform
    from vertexai.preview.generative_models import GenerativeModel, Part
    HAS_VERTEX_AI = True
except ImportError:
    HAS_VERTEX_AI = False
    logging.warning("Vertex AI libraries not installed. Analysis functionality will be limited.")

# Import prompt management
from prompt_store import get_prompt

logger = logging.getLogger("EditalAnalyzer.LLMBackend")


class LLMBackend:
    """Handles all LLM interactions for document analysis."""
    
    def __init__(self, project_id: str, location: str = "us-central1", model_id: str = "gemini-1.5-flash-002"):
        self.project_id = project_id
        self.location = location
        self.model_id = model_id
        self.model = None
        self.initialized = False
        
        # Configuration for different analysis types
        self.configs = {
            "default": {
                "max_output_tokens": 16384,
                "temperature": 0.1,
                "top_p": 0.8,
                "top_k": 32
            },
            "consolidation": {
                "max_output_tokens": 32768,
                "temperature": 0.1,
                "top_p": 0.8,
                "top_k": 32
            },
            "chunked": {
                "max_output_tokens": 8192,
                "temperature": 0.1,
                "top_p": 0.8,
                "top_k": 32
            }
        }

    async def initialize(self) -> bool:
        """Initialize the Vertex AI model."""
        if not HAS_VERTEX_AI:
            logger.error("Vertex AI libraries not available")
            return False
        
        if self.initialized:
            return True
        
        try:
            logger.info(f"Initializing Vertex AI with project: {self.project_id}, location: {self.location}")
            aiplatform.init(project=self.project_id, location=self.location)
            
            # Initialize the generative model
            self.model = GenerativeModel(self.model_id)
            self.initialized = True
            
            logger.info(f"Successfully initialized Gemini model: {self.model_id}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to initialize Vertex AI: {e}")
            return False

    async def _analyze_with_gemini(self, prompt: str, config_type: str = "default") -> str:
        """Send text to Gemini for analysis with specified configuration."""
        if not self.initialized:
            raise RuntimeError("LLM Backend not initialized. Call initialize() first.")
        
        config = self.configs.get(config_type, self.configs["default"])
        
        try:
            logger.info(f"Sending text to Gemini ({config_type} config) - Prompt length: {len(prompt)} chars")
            
            generation_config = {
                "max_output_tokens": config["max_output_tokens"],
                "temperature": config["temperature"],
                "top_p": config["top_p"],
                "top_k": config["top_k"]
            }
            
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.model.generate_content(
                    prompt,
                    generation_config=generation_config
                )
            )
            
            if hasattr(response, 'text') and response.text:
                logger.info(f"Received response from Gemini: {len(response.text)} characters")
                return response.text
            else:
                logger.warning("Empty response from Gemini")
                return ""
                
        except Exception as e:
            logger.error(f"Error calling Gemini API: {e}")
            raise

    async def _analyze_with_gemini_custom(self, prompt: str, max_tokens: int = 16384, temperature: float = 0.1) -> str:
        """Send text to Gemini with custom parameters."""
        if not self.initialized:
            raise RuntimeError("LLM Backend not initialized. Call initialize() first.")
        
        try:
            logger.info(f"Sending custom request to Gemini - tokens: {max_tokens}, temp: {temperature}")
            
            generation_config = {
                "max_output_tokens": max_tokens,
                "temperature": temperature,
                "top_p": 0.8,
                "top_k": 32
            }
            
            response = await asyncio.get_event_loop().run_in_executor(
                None,
                lambda: self.model.generate_content(
                    prompt,
                    generation_config=generation_config
                )
            )
            
            if hasattr(response, 'text') and response.text:
                return response.text
            else:
                return ""
                
        except Exception as e:
            logger.error(f"Error in custom Gemini call: {e}")
            raise

    def _parse_json_response(self, response_text: str) -> Dict[str, Any]:
        """Parse JSON response from LLM, with error recovery."""
        if not response_text or not response_text.strip():
            logger.warning("Empty response text")
            return {}
        
        # Clean the response text
        cleaned_text = response_text.strip()
        
        # Remove markdown code blocks if present
        if cleaned_text.startswith('```json'):
            cleaned_text = cleaned_text[7:]
        if cleaned_text.startswith('```'):
            cleaned_text = cleaned_text[3:]
        if cleaned_text.endswith('```'):
            cleaned_text = cleaned_text[:-3]
        
        cleaned_text = cleaned_text.strip()
        
        try:
            # Try to parse directly first
            parsed = json.loads(cleaned_text)
            logger.info("Successfully parsed JSON response")
            return parsed
            
        except json.JSONDecodeError as e:
            logger.warning(f"JSON parsing failed: {e}")
            
            # Try to recover the JSON
            recovered = self._recover_malformed_json(cleaned_text)
            if recovered:
                return recovered
            
            # If all else fails, return structured error
            return {
                "error": "JSON parsing failed",
                "raw_response": cleaned_text[:1000],  # First 1000 chars for debugging
                "lotes": [],
                "processo_id": "ERRO_PARSING"
            }

    def _recover_malformed_json(self, text: str) -> Optional[Dict[str, Any]]:
        """Attempt to recover malformed JSON responses."""
        try:
            # Strategy 1: Find JSON between first { and last }
            start_idx = text.find('{')
            end_idx = text.rfind('}')
            
            if start_idx != -1 and end_idx != -1 and end_idx > start_idx:
                json_candidate = text[start_idx:end_idx + 1]
                
                # Try to fix common issues
                json_candidate = re.sub(r',\s*}', '}', json_candidate)  # Remove trailing commas
                json_candidate = re.sub(r',\s*]', ']', json_candidate)  # Remove trailing commas in arrays
                
                try:
                    parsed = json.loads(json_candidate)
                    logger.info("Successfully recovered malformed JSON")
                    return parsed
                except json.JSONDecodeError:
                    pass
            
            # Strategy 2: Look for specific patterns
            lotes_match = re.search(r'"lotes":\s*\[(.*?)\]', text, re.DOTALL)
            if lotes_match:
                logger.info("Attempting partial JSON recovery")
                return {
                    "lotes": [],
                    "partial_recovery": True,
                    "recovered_section": lotes_match.group(1)[:500]
                }
            
        except Exception as e:
            logger.error(f"JSON recovery failed: {e}")
        
        return None

    async def _classify_relevance(self, text_preview: str) -> Dict[str, Any]:
        """Use LLM to classify document relevance."""
        classification_prompt = f"""
        Analise este texto e determine se é relevante para licitações/editais:
        
        TEXTO:
        {text_preview}
        
        Responda em JSON:
        {{
            "relevante": true/false,
            "confianca": 0.0-1.0,
            "tipo_documento": "edital/ata/contrato/administrativo/outro",
            "motivo": "breve explicação"
        }}
        """
        
        try:
            response = await self._analyze_with_gemini(classification_prompt, "default")
            return self._parse_json_response(response)
        except Exception as e:
            logger.error(f"Classification failed: {e}")
            return {
                "relevante": True,  # Default to relevant if classification fails
                "confianca": 0.5,
                "tipo_documento": "desconhecido",
                "motivo": f"Erro na classificação: {e}"
            }

    def get_analysis_prompt(self, document_text: str) -> str:
        """Get the main analysis prompt with document text."""
        prompt_template = get_prompt("analyze_default")
        return prompt_template.replace("{{DOCUMENT_TEXT}}", document_text)

    def get_consolidation_prompt(self, documents_text: str) -> str:
        """Get the consolidation prompt with multiple documents."""
        prompt_template = get_prompt("consolidate")
        return prompt_template.replace("{{DOCUMENTS}}", documents_text)

    def get_chunked_analysis_prompt(self, document_text: str) -> str:
        """Get the chunked analysis prompt with continuation support."""
        prompt_template = get_prompt("analyze_budget_chunk")
        return prompt_template.replace("{{DOCUMENT_TEXT}}", document_text)

    def get_item_extraction_prompt(self, document_text: str) -> str:
        """Get the item extraction prompt for subsequent chunks."""
        prompt_template = get_prompt("item_extraction")
        return prompt_template.replace("{{DOCUMENT_TEXT}}", document_text)

    async def analyze_document(self, document_text: str, analysis_type: str = "default") -> Dict[str, Any]:
        """High-level document analysis method."""
        if analysis_type == "default":
            prompt = self.get_analysis_prompt(document_text)
            config = "default"
        elif analysis_type == "chunked":
            prompt = self.get_chunked_analysis_prompt(document_text)
            config = "chunked"
        else:
            raise ValueError(f"Unknown analysis type: {analysis_type}")
        
        response = await self._analyze_with_gemini(prompt, config)
        return self._parse_json_response(response)

    async def analyze_item_extraction(self, document_text: str) -> Dict[str, Any]:
        """Analyze document for item extraction in chunked mode."""
        prompt = self.get_item_extraction_prompt(document_text)
        response = await self._analyze_with_gemini(prompt, "chunked")
        return self._parse_json_response(response)

    async def consolidate_analyses(self, documents_text: str) -> str:
        """Consolidate multiple document analyses."""
        prompt = self.get_consolidation_prompt(documents_text)
        return await self._analyze_with_gemini(prompt, "consolidation")

    def estimate_tokens(self, text: str) -> int:
        """Estimate token count for Portuguese text."""
        # Rough estimate: 1 token ≈ 4 characters for Portuguese
        return len(text) // 4

    def check_token_limit(self, text: str, limit: int = 3500) -> bool:
        """Check if text exceeds token limit."""
        estimated_tokens = self.estimate_tokens(text)
        return estimated_tokens <= limit

    def get_model_info(self) -> Dict[str, Any]:
        """Get information about the current model configuration."""
        return {
            "project_id": self.project_id,
            "location": self.location,
            "model_id": self.model_id,
            "initialized": self.initialized,
            "configs": self.configs
        }