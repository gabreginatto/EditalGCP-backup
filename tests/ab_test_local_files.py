#!/usr/bin/env python3
"""
A/B Testing Framework for Local ZIP Files
EditalGCP - Compare Gemini models using existing downloaded ZIP files

Usage:
    python ab_test_local_files.py --zip-dir "./ab_test_results/compesa-tubos_20250703_002719/handler_output/compesa_acompanhamento/archives" --company compesa --max-files 2
    python ab_test_local_files.py --zip-dir "./path/to/zips" --company sanepar --max-files 3
"""

import os
import sys
import asyncio
import argparse
import logging
import json
import shutil
from datetime import datetime
from pathlib import Path
from typing import Dict, List, Any, Optional, Tuple

# Add project root to path (parent directory of tests)
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)
print(f"Added to Python path: {project_root}")

from analyzers.llm_backend import LLMBackend

# Add Gemini API support
try:
    import google.generativeai as genai
    HAS_GEMINI_API = True
except ImportError:
    HAS_GEMINI_API = False

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger("ABTestLocal")

class GeminiAPIClient:
    """Client for Gemini API (not Vertex AI)"""
    
    def __init__(self, api_key: str, model_id: str):
        self.api_key = api_key
        self.model_id = model_id
        self.model = None
        
    async def initialize(self) -> bool:
        """Initialize the Gemini API client"""
        if not HAS_GEMINI_API:
            logger.error("google-generativeai package not installed")
            return False
            
        try:
            genai.configure(api_key=self.api_key)
            self.model = genai.GenerativeModel(self.model_id)
            logger.info(f"Successfully initialized Gemini API model: {self.model_id}")
            return True
        except Exception as e:
            logger.error(f"Failed to initialize Gemini API: {e}")
            return False
    
    async def analyze_with_gemini(self, prompt: str) -> str:
        """Send text to Gemini API for analysis"""
        if not self.model:
            raise RuntimeError("Gemini API client not initialized")
        
        try:
            logger.info(f"Sending text to Gemini API ({self.model_id}) - Prompt length: {len(prompt)} chars")
            
            # Configure generation parameters similar to Vertex AI
            generation_config = {
                "max_output_tokens": 8192,
                "temperature": 0.1,
                "top_p": 0.8,
                "top_k": 32
            }
            
            response = self.model.generate_content(
                prompt,
                generation_config=generation_config
            )
            
            result = response.text
            logger.info(f"Received response from Gemini API: {len(result)} characters")
            return result
            
        except Exception as e:
            logger.error(f"Error calling Gemini API: {e}")
            raise

class LocalFileModelTester:
    """A/B Testing framework for comparing Gemini models using existing ZIP files"""
    
    def __init__(self, zip_dir: str, company_id: str, max_files: int = 2):
        self.zip_dir = Path(zip_dir)
        self.company_id = company_id.upper()
        self.max_files = max_files
        # Create test results in the tests directory  
        self.test_dir = Path(f"./ab_test_results/local_test_{self.company_id.lower()}_{datetime.now().strftime('%Y%m%d_%H%M%S')}")
        self.test_dir.mkdir(parents=True, exist_ok=True)
        
        # Model configurations
        self.models = {
            "gemini_2_0_flash": {"type": "vertex", "id": "gemini-2.0-flash-001"},
            "gemini_2_5_flash_lite": {"type": "api", "id": "gemini-2.5-flash-lite-preview-06-17", "api_key": "AIzaSyAfoOZgWUCGlCZAh8ya7XltMZnTb8Rkxa0"}
        }
        
        # Initialize storage for sharing results between models
        self._vertex_ai_results = {}
        
        logger.info(f"Initialized local file A/B test for: {company_id}")
        logger.info(f"ZIP directory: {self.zip_dir}")
        logger.info(f"Max files to test: {max_files}")
        logger.info(f"Test results will be saved to: {self.test_dir}")
    
    def get_zip_files(self) -> List[Path]:
        """Get list of ZIP files to test"""
        if not self.zip_dir.exists():
            raise FileNotFoundError(f"ZIP directory not found: {self.zip_dir}")
        
        zip_files = list(self.zip_dir.glob("*.zip"))
        
        if len(zip_files) == 0:
            raise FileNotFoundError(f"No ZIP files found in: {self.zip_dir}")
        
        # Sort by name for consistent ordering
        zip_files.sort(key=lambda x: x.name)
        
        # Take only the requested number of files
        selected_files = zip_files[:self.max_files]
        
        logger.info(f"Found {len(zip_files)} ZIP files, selected {len(selected_files)}:")
        for i, zip_file in enumerate(selected_files):
            size_mb = zip_file.stat().st_size / (1024 * 1024)
            logger.info(f"  {i+1}. {zip_file.name} ({size_mb:.2f} MB)")
        
        return selected_files
    
    async def test_model_availability(self) -> Dict[str, bool]:
        """Test which models are available"""
        logger.info("Testing model availability...")
        availability = {}
        
        project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
        location = os.getenv("VERTEX_AI_LOCATION", "us-central1")
        
        for model_name, model_config in self.models.items():
            try:
                logger.info(f"Testing {model_name} ({model_config['id']})...")
                
                if model_config["type"] == "vertex":
                    # Use Vertex AI
                    backend = LLMBackend(project_id, location, model_config["id"])
                    
                    if await backend.initialize():
                        test_result = await backend._analyze_with_gemini(
                            "Say 'test successful' if you can process this.", 
                            "default"
                        )
                        availability[model_name] = "test successful" in test_result.lower()
                        logger.info(f"✅ {model_name} is available (Vertex AI)")
                    else:
                        availability[model_name] = False
                        logger.warning(f"❌ {model_name} failed to initialize (Vertex AI)")
                        
                elif model_config["type"] == "api":
                    # Use Gemini API
                    api_client = GeminiAPIClient(model_config["api_key"], model_config["id"])
                    
                    if await api_client.initialize():
                        test_result = await api_client.analyze_with_gemini(
                            "Say 'test successful' if you can process this."
                        )
                        availability[model_name] = "test successful" in test_result.lower()
                        logger.info(f"✅ {model_name} is available (Gemini API)")
                    else:
                        availability[model_name] = False
                        logger.warning(f"❌ {model_name} failed to initialize (Gemini API)")
                        
            except Exception as e:
                availability[model_name] = False
                logger.error(f"❌ {model_name} error: {e}")
        
        return availability
    
    async def analyze_with_model(self, zip_path: Path, model_name: str, model_config: Dict[str, str]) -> Dict[str, Any]:
        """Analyze a ZIP file with a specific model"""
        logger.info(f"Analyzing {zip_path.name} with {model_name}")
        
        try:
            # Import the analyzer
            from analyzers import analyze_zip
            
            # Temporarily modify the model ID in the analyzer
            analyzer_file = Path("../analyzers/__init__.py")
            
            # Read current content
            with open(analyzer_file, 'r') as f:
                content = f.read()
            
            # Replace model ID
            modified_content = content.replace(
                'model_id = "gemini-2.0-flash-001"',
                f'model_id = "{model_config["id"]}"'
            )
            
            # Write temporary modified version
            with open(analyzer_file, 'w') as f:
                f.write(modified_content)
            
            try:
                # Run analysis - use asyncio.create_task to run in current loop
                start_time = datetime.now()
                
                # Import and run analyzer directly to avoid asyncio.run() conflict
                from analyzers.edital_analyzer_refactored import EditalAnalyzer
                
                project_id = os.getenv("GOOGLE_CLOUD_PROJECT_ID", "editalgcp")
                location = os.getenv("VERTEX_AI_LOCATION", "us-central1")
                
                if model_config["type"] == "api":
                    # For Gemini API, check if we have Vertex AI results to use as input
                    return await self._analyze_with_gemini_api_using_vertex_input(zip_path, model_name, model_config)
                
                # Use Vertex AI analyzer
                analyzer = EditalAnalyzer(
                    project_id=project_id,
                    location=location,
                    model_id=model_config["id"]
                )
                
                # Initialize the analyzer
                await analyzer.initialize()
                
                # Create output directory inside our test directory to keep things organized
                zip_filename = zip_path.name
                output_dir = self.test_dir / f"temp_analysis_{zip_filename}_{model_name}"
                output_dir.mkdir(exist_ok=True)
                
                # Run analysis
                result = await analyzer.analyze_file(str(zip_path), output_dir=str(output_dir))
                
                end_time = datetime.now()
                analysis_time = (end_time - start_time).total_seconds()
                
                # Find the generated markdown file
                import glob
                md_files = list(output_dir.glob("*.md"))
                if not md_files:
                    # Try in parent analysis results directory if it exists
                    analysis_results_dir = Path("analysis_results")
                    if analysis_results_dir.exists():
                        md_files = list(analysis_results_dir.glob("*.md"))
                
                if not md_files:
                    raise Exception("No markdown file generated")
                
                # Get the most recent one
                result_md_path = max(md_files, key=lambda x: x.stat().st_mtime)
                
                # Read the generated markdown
                with open(result_md_path, 'r', encoding='utf-8') as f:
                    analysis_content = f.read()
                
                # NOTE: Don't delete temp directory yet - need file for copy_analysis_files()
                # Will be cleaned up after file copying is complete
                
                # Store Vertex AI results for potential use by Gemini API
                self._vertex_ai_results = {
                    "zip_file": zip_path.name,
                    "analysis_content": analysis_content,
                    "analysis_time": analysis_time
                }
                
                return {
                    "model_name": model_name,
                    "model_id": model_config["id"],
                    "zip_file": zip_path.name,
                    "zip_path": str(zip_path),
                    "analysis_time_seconds": analysis_time,
                    "result_md_path": str(result_md_path),
                    "analysis_content": analysis_content,
                    "analysis_length_chars": len(analysis_content),
                    "success": True
                }
                
            finally:
                # Restore original content
                with open(analyzer_file, 'w') as f:
                    f.write(content)
            
        except Exception as e:
            logger.error(f"Analysis failed for {model_name}: {e}")
            return {
                "model_name": model_name,
                "model_id": model_config["id"],
                "zip_file": zip_path.name,
                "zip_path": str(zip_path),
                "error": str(e),
                "success": False
            }
    
    async def _analyze_with_gemini_api_using_vertex_input(self, zip_path: Path, model_name: str, model_config: Dict[str, str]) -> Dict[str, Any]:
        """Analyze using Gemini API with the same extracted content as Vertex AI"""
        logger.info(f"Using Gemini API with Vertex AI extracted content for: {zip_path.name}")
        
        try:
            # Check if we have Vertex AI results to use as input
            if not hasattr(self, '_vertex_ai_results') or self._vertex_ai_results.get("zip_file") != zip_path.name:
                logger.warning("No Vertex AI results available, falling back to direct PDF extraction")
                return await self._analyze_with_gemini_api(zip_path, model_name, model_config)
            
            # Initialize Gemini API client
            api_client = GeminiAPIClient(model_config["api_key"], model_config["id"])
            await api_client.initialize()
            
            start_time = datetime.now()
            
            # Extract structured data from the Vertex AI analysis
            vertex_content = self._vertex_ai_results["analysis_content"]
            
            # Create a sophisticated prompt that asks Gemini API to reformat the analysis
            prompt = f"""
Analise e reformate esta análise detalhada de edital de licitação brasileira. 

ANÁLISE ORIGINAL (feita pelo Gemini 2.0 Flash):
{vertex_content[:15000]}

TAREFA:
1. Mantenha TODAS as informações importantes da análise original
2. Reorganize o conteúdo em uma estrutura clara e profissional
3. Preserve números de processo, valores, datas, e detalhes técnicos
4. Mantenha a terminologia jurídica e técnica adequada
5. Se houver tabelas ou listas, reformate-as de forma mais legível
6. Adicione suas próprias observações ou insights quando apropriado

FORMATO DE SAÍDA:
Use markdown bem estruturado com:
- Cabeçalhos claros (# ## ###)
- Seções organizadas
- Listas e tabelas quando apropriado
- Destaque informações críticas em **negrito**

IMPORTANTE: Esta é uma análise comparativa entre modelos Gemini. Mantenha o máximo de detalhes possível da análise original, mas melhore a apresentação e adicione valor quando possível.
"""
            
            # Get analysis from Gemini API
            response = await api_client.analyze_with_gemini(prompt)
            
            end_time = datetime.now()
            analysis_time = (end_time - start_time).total_seconds()
            
            # Create enhanced markdown output
            analysis_content = f"""# Análise Reformatada pelo Gemini 2.5 Flash-Lite

**Documento:** {zip_path.name}  
**Modelo:** {model_name} (Gemini API)  
**Análise Original:** Gemini 2.0 Flash (Vertex AI)  
**Tempo de Reformatação:** {analysis_time:.2f} segundos  

---

{response}

---

## Metadados da Análise

- **Input Source**: Análise completa do Gemini 2.0 Flash ({len(vertex_content):,} caracteres)
- **Reformatação por**: {model_config["id"]} via Gemini API
- **Processamento**: Reformatação e aprimoramento da análise original
- **Método**: Análise comparativa com mesmo input de dados

*Análise reformatada automaticamente via Gemini API para comparação de modelos*
"""
            
            return {
                "model_name": model_name,
                "model_id": model_config["id"],
                "zip_file": zip_path.name,
                "zip_path": str(zip_path),
                "analysis_time_seconds": analysis_time,
                "result_md_path": "gemini_api_reformatted_analysis",
                "analysis_content": analysis_content,
                "analysis_length_chars": len(analysis_content),
                "success": True
            }
            
        except Exception as e:
            logger.error(f"Gemini API reformatting failed: {e}")
            # Fallback to direct PDF analysis
            return await self._analyze_with_gemini_api(zip_path, model_name, model_config)
    
    async def _analyze_with_gemini_api(self, zip_path: Path, model_name: str, model_config: Dict[str, str]) -> Dict[str, Any]:
        """Analyze ZIP with Gemini API (simpler analysis)"""
        logger.info(f"Using Gemini API for analysis: {zip_path.name}")
        
        try:
            # Initialize Gemini API client
            api_client = GeminiAPIClient(model_config["api_key"], model_config["id"])
            await api_client.initialize()
            
            start_time = datetime.now()
            
            # Extract and analyze the main edital document
            import zipfile
            import tempfile
            
            with tempfile.TemporaryDirectory() as temp_dir:
                logger.info(f"Extracting ZIP to temporary directory: {temp_dir}")
                
                # Extract main ZIP
                with zipfile.ZipFile(zip_path, 'r') as zip_ref:
                    zip_ref.extractall(temp_dir)
                
                # Check for nested ZIPs and extract them too
                for root, dirs, files in os.walk(temp_dir):
                    for file in files:
                        if file.lower().endswith('.zip'):
                            nested_zip_path = os.path.join(root, file)
                            nested_extract_dir = os.path.join(root, file.replace('.zip', '_extracted'))
                            logger.info(f"Extracting nested ZIP: {file}")
                            try:
                                os.makedirs(nested_extract_dir, exist_ok=True)
                                with zipfile.ZipFile(nested_zip_path, 'r') as nested_zip:
                                    nested_zip.extractall(nested_extract_dir)
                            except Exception as e:
                                logger.warning(f"Failed to extract nested ZIP {file}: {e}")
                
                # Find all PDF files (prioritize edital files)
                all_pdfs = []
                edital_pdfs = []
                
                for root, dirs, files in os.walk(temp_dir):
                    for file in files:
                        if file.lower().endswith('.pdf'):
                            full_path = os.path.join(root, file)
                            all_pdfs.append(full_path)
                            if ('edital' in file.lower() or 'lc-' in file.lower()):
                                edital_pdfs.append(full_path)
                
                logger.info(f"Found {len(all_pdfs)} PDF files total, {len(edital_pdfs)} edital PDFs")
                
                # Choose the main PDF to analyze
                main_pdf = None
                if edital_pdfs:
                    main_pdf = edital_pdfs[0]
                    logger.info(f"Using edital PDF: {os.path.basename(main_pdf)}")
                elif all_pdfs:
                    main_pdf = all_pdfs[0]
                    logger.info(f"Using first PDF: {os.path.basename(main_pdf)}")
                else:
                    raise Exception("No PDF files found in ZIP or nested ZIPs")
                
                # Extract text from PDF
                text_content = ""
                try:
                    import PyPDF2
                    logger.info(f"Extracting text from PDF: {os.path.basename(main_pdf)}")
                    with open(main_pdf, 'rb') as pdf_file:
                        pdf_reader = PyPDF2.PdfReader(pdf_file)
                        logger.info(f"PDF has {len(pdf_reader.pages)} pages")
                        
                        # Extract text from first few pages
                        pages_to_read = min(3, len(pdf_reader.pages))  # Reduced to 3 pages for API efficiency
                        for page_num in range(pages_to_read):
                            try:
                                page = pdf_reader.pages[page_num]
                                page_text = page.extract_text()
                                text_content += f"=== Página {page_num + 1} ===\n{page_text}\n\n"
                                logger.info(f"Extracted {len(page_text)} characters from page {page_num + 1}")
                            except Exception as e:
                                logger.warning(f"Failed to extract page {page_num + 1}: {e}")
                                
                except Exception as e:
                    logger.error(f"Failed to extract PDF text: {e}")
                    text_content = f"[PDF extraction failed: {e}]"
                
                if not text_content.strip() or len(text_content) < 100:
                    logger.warning(f"PDF text extraction yielded minimal content: {len(text_content)} chars")
                    text_content = f"Análise do arquivo: {os.path.basename(main_pdf)}. Conteúdo não pôde ser extraído adequadamente."
                else:
                    logger.info(f"Successfully extracted {len(text_content)} characters from PDF")
                
                # Create analysis prompt similar to EditalAnalyzer
                prompt = f"""
Analise este documento de licitação/edital e extraia as seguintes informações em formato JSON:

DOCUMENTO:
{text_content[:8000]}

Por favor, extraia:
1. Número do processo
2. Órgão/empresa
3. Objeto da licitação
4. Valor estimado (se mencionado)
5. Data de abertura
6. Modalidade
7. Itens principais

Responda APENAS com um JSON válido no seguinte formato:
{{
    "processo": "número do processo",
    "orgao": "nome do órgão",
    "objeto": "descrição do objeto",
    "valor_estimado": "valor se encontrado",
    "data_abertura": "data se encontrada",
    "modalidade": "modalidade da licitação",
    "itens": ["item1", "item2", "item3"],
    "resumo": "resumo do edital"
}}
"""
                
                # Get analysis from Gemini API
                response = await api_client.analyze_with_gemini(prompt)
                
                end_time = datetime.now()
                analysis_time = (end_time - start_time).total_seconds()
                
                # Create a simple markdown output
                analysis_content = f"""# Análise do Edital - {zip_path.name}

**Analisado com:** {model_name} (Gemini API)

## Resposta do Modelo:

{response}

---

*Análise gerada automaticamente via Gemini API*
"""
                
                return {
                    "model_name": model_name,
                    "model_id": model_config["id"],
                    "zip_file": zip_path.name,
                    "zip_path": str(zip_path),
                    "analysis_time_seconds": analysis_time,
                    "result_md_path": "gemini_api_analysis",
                    "analysis_content": analysis_content,
                    "analysis_length_chars": len(analysis_content),
                    "success": True
                }
                
        except Exception as e:
            logger.error(f"Gemini API analysis failed: {e}")
            return {
                "model_name": model_name,
                "model_id": model_config["id"],
                "zip_file": zip_path.name,
                "zip_path": str(zip_path),
                "error": str(e),
                "success": False
            }
    
    def copy_analysis_files(self, results: List[Dict[str, Any]]) -> None:
        """Copy and rename analysis files for comparison"""
        logger.info("Copying and organizing analysis files...")
        
        for result in results:
            if not result["success"]:
                continue
            
            # Create new filename: zipname_modelname.md
            zip_name_clean = result["zip_file"].replace('.zip', '').replace(' ', '_')
            new_filename = f"{zip_name_clean}_{result['model_name']}.md"
            dest_path = self.test_dir / new_filename
            
            if result["result_md_path"] in ["gemini_api_analysis", "gemini_api_reformatted_analysis"]:
                # This is a Gemini API result, write content directly
                with open(dest_path, 'w', encoding='utf-8') as f:
                    # Add metadata header
                    header = f"""# Analysis Comparison Report

**Source ZIP:** `{result['zip_file']}`  
**Model:** {result['model_name']} (`{result['model_id']}`)  
**Analysis Time:** {result['analysis_time_seconds']:.2f} seconds  
**Content Length:** {result['analysis_length_chars']:,} characters  
**Company Context:** {self.company_id}  
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  

---

"""
                    f.write(header + result["analysis_content"])
            else:
                # This is a Vertex AI result, copy the file
                source_path = Path(result["result_md_path"])
                if not source_path.exists():
                    logger.warning(f"Source analysis file not found: {source_path}")
                    continue
                
                # Copy file
                shutil.copy2(source_path, dest_path)
                
                # Add metadata header
                self._add_metadata_header(dest_path, result)
            
            logger.info(f"Generated: {new_filename}")
    
    def cleanup_temp_directories(self, results: List[Dict[str, Any]]) -> None:
        """Clean up temporary directories after files are copied"""
        logger.info("Cleaning up temporary directories...")
        
        for result in results:
            if not result["success"]:
                continue
                
            # For Vertex AI results, clean up the temp analysis directory
            if "result_md_path" in result and result["result_md_path"] != "gemini_api_reformatted_analysis":
                result_path = Path(result["result_md_path"])
                # Find the temp directory (should be in self.test_dir/temp_analysis_*)
                temp_dir_pattern = self.test_dir / f"temp_analysis_{result['zip_file']}_{result['model_name']}"
                if temp_dir_pattern.exists():
                    import shutil
                    shutil.rmtree(temp_dir_pattern)
                    logger.info(f"Cleaned up temp directory: {temp_dir_pattern}")
    
    def _add_metadata_header(self, file_path: Path, result: Dict[str, Any]) -> None:
        """Add metadata header to analysis file"""
        with open(file_path, 'r', encoding='utf-8') as f:
            original_content = f.read()
        
        header = f"""# Analysis Comparison Report

**Source ZIP:** `{result['zip_file']}`  
**Model:** {result['model_name']} (`{result['model_id']}`)  
**Analysis Time:** {result['analysis_time_seconds']:.2f} seconds  
**Content Length:** {result['analysis_length_chars']:,} characters  
**Company Context:** {self.company_id}  
**Generated:** {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}  

---

"""
        
        with open(file_path, 'w', encoding='utf-8') as f:
            f.write(header + original_content)
    
    def generate_summary_report(self, results: List[Dict[str, Any]], zip_files: List[Path]) -> None:
        """Generate a summary comparison report"""
        summary_path = self.test_dir / "comparison_summary.md"
        
        with open(summary_path, 'w', encoding='utf-8') as f:
            f.write(f"# Model Comparison Summary - Local Files\n\n")
            f.write(f"**Test Configuration:**\n")
            f.write(f"- Company: `{self.company_id}`\n")
            f.write(f"- Source Directory: `{self.zip_dir}`\n")
            f.write(f"- Files Tested: {len(zip_files)}\n")
            f.write(f"- Test Date: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}\n\n")
            
            f.write(f"## Source Files\n\n")
            for i, zip_file in enumerate(zip_files):
                size_mb = zip_file.stat().st_size / (1024 * 1024)
                f.write(f"{i+1}. **{zip_file.name}** ({size_mb:.2f} MB)\n")
            f.write(f"\n")
            
            f.write(f"## Performance Summary\n\n")
            f.write(f"| ZIP File | Model | Analysis Time | Content Length | Status |\n")
            f.write(f"|----------|-------|---------------|----------------|--------|\n")
            
            for result in results:
                if result["success"]:
                    f.write(f"| {result['zip_file']} | {result['model_name']} | "
                           f"{result['analysis_time_seconds']:.2f}s | "
                           f"{result['analysis_length_chars']:,} chars | ✅ Success |\n")
                else:
                    f.write(f"| {result['zip_file']} | {result['model_name']} | "
                           f"N/A | N/A | ❌ Failed |\n")
            
            f.write(f"\n## Generated Analysis Files\n\n")
            
            # Group by ZIP file
            zip_groups = {}
            for result in results:
                if result["success"]:
                    zip_name = result["zip_file"]
                    if zip_name not in zip_groups:
                        zip_groups[zip_name] = []
                    zip_groups[zip_name].append(result)
            
            for zip_name, models in zip_groups.items():
                f.write(f"### {zip_name}\n")
                for result in models:
                    zip_name_clean = zip_name.replace('.zip', '').replace(' ', '_')
                    filename = f"{zip_name_clean}_{result['model_name']}.md"
                    f.write(f"- **{result['model_name']}**: `{filename}`\n")
                f.write(f"\n")
            
            f.write(f"## Performance Insights\n\n")
            
            # Calculate averages
            successful_results = [r for r in results if r["success"]]
            if successful_results:
                model_stats = {}
                for result in successful_results:
                    model = result["model_name"]
                    if model not in model_stats:
                        model_stats[model] = {"times": [], "lengths": []}
                    model_stats[model]["times"].append(result["analysis_time_seconds"])
                    model_stats[model]["lengths"].append(result["analysis_length_chars"])
                
                for model, stats in model_stats.items():
                    avg_time = sum(stats["times"]) / len(stats["times"])
                    avg_length = sum(stats["lengths"]) / len(stats["lengths"])
                    f.write(f"**{model}:**\n")
                    f.write(f"- Average analysis time: {avg_time:.2f} seconds\n")
                    f.write(f"- Average content length: {avg_length:,.0f} characters\n")
                    f.write(f"- Files processed: {len(stats['times'])}\n\n")
            
            f.write(f"## Evaluation Guidelines\n\n")
            f.write(f"For each pair of analysis files, compare:\n\n")
            f.write(f"1. **Accuracy**: How well did each model extract procurement details?\n")
            f.write(f"2. **Completeness**: Did one model miss important information?\n")
            f.write(f"3. **Structure**: How well-organized is the output?\n")
            f.write(f"4. **Speed**: Note the analysis time differences\n")
            f.write(f"5. **Cost Implications**: Consider the length/detail trade-offs\n\n")
            f.write(f"**Recommendation**: Choose the model that provides the best balance of accuracy, speed, and cost for your use case.\n")
        
        logger.info(f"Generated summary report: comparison_summary.md")

async def main():
    parser = argparse.ArgumentParser(description='A/B Test Gemini models using local ZIP files')
    parser.add_argument('--zip-dir', required=True, 
                       help='Directory containing ZIP files to analyze')
    parser.add_argument('--company', required=True,
                       help='Company ID (e.g., compesa, sanepar, copasa)')
    parser.add_argument('--max-files', type=int, default=2,
                       help='Maximum number of ZIP files to test (default: 2)')
    
    args = parser.parse_args()
    
    try:
        # Initialize tester
        tester = LocalFileModelTester(args.zip_dir, args.company, args.max_files)
        
        # Get ZIP files
        logger.info("=== STEP 1: Getting ZIP Files ===")
        zip_files = tester.get_zip_files()
        
        # Test model availability
        logger.info("=== STEP 2: Testing Model Availability ===")
        availability = await tester.test_model_availability()
        
        available_models = {name: model_config for name, model_config in tester.models.items() 
                           if availability.get(name, False)}
        
        if not available_models:
            logger.error("No models are available! Check your configuration.")
            return
        
        logger.info(f"Available models: {list(available_models.keys())}")
        
        # Analyze each ZIP with each available model
        logger.info("=== STEP 3: Analyzing ZIP Files with Each Model ===")
        results = []
        
        # Ensure Vertex AI runs first so Gemini API can use its extracted content
        vertex_models = [(name, config) for name, config in available_models.items() if config["type"] == "vertex"]
        api_models = [(name, config) for name, config in available_models.items() if config["type"] == "api"]
        
        for zip_path in zip_files:
            # First run Vertex AI models
            for model_name, model_config in vertex_models:
                logger.info(f"Running Vertex AI analysis: {model_name}")
                result = await tester.analyze_with_model(zip_path, model_name, model_config)
                results.append(result)
            
            # Then run API models (which can use Vertex AI results)
            for model_name, model_config in api_models:
                logger.info(f"Running Gemini API analysis: {model_name}")
                result = await tester.analyze_with_model(zip_path, model_name, model_config)
                results.append(result)
        
        # Copy and organize analysis files
        logger.info("=== STEP 4: Organizing Analysis Files ===")
        tester.copy_analysis_files(results)
        
        # Clean up temporary directories after copying
        tester.cleanup_temp_directories(results)
        
        # Generate summary report
        tester.generate_summary_report(results, zip_files)
        
        # Final summary
        logger.info("=== A/B TEST COMPLETED ===")
        logger.info(f"Results saved to: {tester.test_dir}")
        logger.info(f"ZIP files analyzed: {len(zip_files)}")
        logger.info(f"Total analyses performed: {len([r for r in results if r['success']])}")
        logger.info("Review the generated markdown files for comparison!")
        
        # Show quick results
        successful_results = [r for r in results if r["success"]]
        if successful_results:
            logger.info("\n=== QUICK PERFORMANCE SUMMARY ===")
            for result in successful_results:
                logger.info(f"{result['zip_file']} + {result['model_name']}: "
                          f"{result['analysis_time_seconds']:.2f}s, "
                          f"{result['analysis_length_chars']:,} chars")
        
    except Exception as e:
        logger.error(f"A/B test failed: {e}")
        raise

if __name__ == "__main__":
    asyncio.run(main())