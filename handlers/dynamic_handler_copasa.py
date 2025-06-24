#!/usr/bin/env python3
"""
COPASA Download Handler - FIXED VERSION with Working Link Clicking

This version integrates the working link-clicking mechanism from the row counter script.
"""

import argparse
import asyncio
import json
import logging
import os
import re
import shutil
import sys
import time
import traceback
import zipfile
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Set, Tuple, Union
from urllib.parse import unquote, urljoin, urlparse

import requests
from playwright.async_api import (
    BrowserContext,
    Error as PlaywrightError,
    Page,
    TimeoutError as PlaywrightTimeoutError,
    async_playwright,
    Locator,
)

# Disable insecure request warnings
import urllib3
urllib3.disable_warnings(urllib3.exceptions.InsecureRequestWarning)

# Default timeout for browser operations (in seconds)
DEFAULT_TIMEOUT = 300

# Standardized subdirectory names
ARCHIVE_SUBDIR_NAME = "archives"
LOG_SUBDIR_NAME = "logs"
SCREENSHOTS_SUBDIR_NAME = "screenshots"
TEMP_SUBDIR_NAME = "temp"
STATE_FILE_NAME_TEMPLATE = "processed_copasa_{}.json"

# --- COPASA Specific Selectors and Constants ---
COPASA_TABLE_COMPONENT_SELECTOR = "#__component0---ViewContentSearchList--table"
COPASA_TABLE_ELEMENT_SELECTOR = f'{COPASA_TABLE_COMPONENT_SELECTOR}-table'
COPASA_TABLE_BODY_SELECTOR = f'{COPASA_TABLE_ELEMENT_SELECTOR} > tbody'
COPASA_ROW_SELECTOR_IN_TABLE = f'{COPASA_TABLE_BODY_SELECTOR} > tr[id^="__component0---ViewContentSearchList--table-rows-row"]'
COPASA_CONTENT_SCROLL_AREA_SELECTOR = f"{COPASA_TABLE_COMPONENT_SELECTOR}-sapUiTableCtrlScr"

COPASA_EXPECTED_HEADERS = [
    "Tipo", "N° processo", "Objeto", "Processo", "Estágio", "Motivo",
    "Início da sessão - Data", "Início da sessão - Hora",
    "Prazo envio da proposta - Data", "Prazo envio da proposta - Hora"
]

# Scrolling parameters
COPASA_MAX_SCROLL_ATTEMPTS = 200
COPASA_MIN_STABLE_ITERATIONS_TO_FINISH = 3

# Configure basic logging
logging.basicConfig(
    level=logging.DEBUG,  # Enable DEBUG level
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
    handlers=[
        logging.StreamHandler(sys.stdout)
    ]
)
logger = logging.getLogger("COPASAHandler")

def setup_logging(output_dir: str, company_id: str) -> logging.Logger:
    """Set up logging configuration for the handler."""
    log_dir = Path(output_dir) / LOG_SUBDIR_NAME
    log_dir.mkdir(parents=True, exist_ok=True)
    
    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file = f"copasa_focused_{company_id}_{timestamp}.log"
    log_path = log_dir / log_file
    
    current_logger = logging.getLogger(f"COPASAHandler_{company_id}")
    current_logger.setLevel(logging.DEBUG)
    
    if current_logger.handlers:
        current_logger.handlers.clear()
    
    file_handler = logging.FileHandler(log_path, encoding='utf-8')
    file_handler.setLevel(logging.DEBUG)
    
    console_handler = logging.StreamHandler(sys.stdout)
    console_handler.setLevel(logging.INFO)
    
    formatter = logging.Formatter('%(asctime)s - %(levelname)s - [%(name)s:%(lineno)d] - %(message)s')
    file_handler.setFormatter(formatter)
    console_handler.setFormatter(formatter)
    
    current_logger.addHandler(file_handler)
    current_logger.addHandler(console_handler)
    
    current_logger.info(f"🔧 FIXED Logging initialized for COPASA handler for company_id: {company_id}")
    return current_logger

def setup_output_dirs(base_dir: str, company_id: str) -> Dict[str, Path]:
    """Ensure all necessary output directories exist."""
    base_dir_path = Path(base_dir)
    
    output_dirs = {
        'base': base_dir_path,
        'archive': base_dir_path / ARCHIVE_SUBDIR_NAME,
        'logs': base_dir_path / LOG_SUBDIR_NAME,
        'screenshots': base_dir_path / SCREENSHOTS_SUBDIR_NAME,
        'temp': base_dir_path / TEMP_SUBDIR_NAME,
        'state': base_dir_path
    }

    for key, dir_path in output_dirs.items():
        if key != 'state':
            try:
                dir_path.mkdir(parents=True, exist_ok=True)
                logger.debug(f"Directory ensured: {dir_path}")
            except OSError as e:
                logger.error(f"Failed to create directory {dir_path}: {e}")
                raise

    return output_dirs

def clean_filename(filename: str, max_length: int = 100) -> str:
    """Clean a filename to make it safe for the filesystem."""
    if not filename:
        return f"unknown_file_{int(time.time())}"
    filename = Path(filename).name
    filename = re.sub(r'[\\/*?:"<>|]', '_', filename)
    filename = re.sub(r'[\s_]+', '_', filename)
    filename = filename.strip('_ ')
    if len(filename) > max_length:
        name, ext = Path(filename).stem, Path(filename).suffix
        ext = ext[:max_length]
        name = name[:max_length - len(ext)]
        filename = name + ext
    if not filename:
        return f"cleaned_empty_{int(time.time())}"
    return filename

def load_processed_state(output_dirs: Dict[str, Path], company_id: str) -> Set[str]:
    """Load the set of processed process numbers from the state file."""
    state_file_name = STATE_FILE_NAME_TEMPLATE.format(company_id)
    state_file_path = output_dirs['state'] / state_file_name
    try:
        if state_file_path.exists():
            with open(state_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                processed_list = data.get('processed_copasa_processos', [])
                processed_set = set(item for item in processed_list if item is not None)
                logger.info(f"Loaded {len(processed_set)} processed IDs from {state_file_path}")
                return processed_set
        else:
            logger.info(f"State file not found ({state_file_path}). Starting fresh.")
            return set()
    except (json.JSONDecodeError, IOError, Exception) as e:
        logger.error(f"Error loading state file {state_file_path}: {e}. Starting fresh.", exc_info=True)
        return set()

def create_zip_archive(file_paths: List[str], output_zip_path: Path) -> bool:
    """Create a ZIP archive containing multiple files."""
    if not file_paths:
        logger.warning(f"No files provided to create zip: {output_zip_path}")
        return False

    try:
        logger.info(f"Creating ZIP archive: {output_zip_path} with {len(file_paths)} file(s)")
        with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for file_path in file_paths:
                file_path_obj = Path(file_path)
                if file_path_obj.exists():
                    zipf.write(file_path_obj, file_path_obj.name)
                    logger.debug(f"Added {file_path_obj.name} to {output_zip_path.name}")
                else:
                    logger.warning(f"File not found, cannot add to zip: {file_path}")
        logger.info(f"Successfully created ZIP archive: {output_zip_path}")
        return True
    except Exception as e:
        logger.error(f"Error creating ZIP archive {output_zip_path}: {e}", exc_info=True)
        if output_zip_path.exists():
            try:
                output_zip_path.unlink()
            except Exception as rm_e:
                logger.error(f"Failed to remove partial zip {output_zip_path}: {rm_e}")
        return False

async def download_file_requests_optimized(
    url: str, 
    target_path: Path, 
    cookies: List[Dict], 
    referer: str,
    session: Optional[requests.Session] = None
) -> Tuple[bool, Optional[Path]]:
    """Optimized download with connection reuse and progress reporting."""
    try:
        target_path = Path(target_path)
        target_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Use provided session or create new one
        if session is None:
            session = requests.Session()
            # Add cookies to session
            for cookie in cookies:
                if all(k in cookie for k in ['name', 'value', 'domain', 'path']):
                    session.cookies.set(
                        cookie['name'], 
                        cookie['value'], 
                        domain=cookie['domain'], 
                        path=cookie['path']
                    )

        headers = {
            'User-Agent': 'Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36',
            'Accept': 'text/html,application/xhtml+xml,application/xml;q=0.9,*/*;q=0.8',
            'Referer': referer
        }

        # Make the request with connection reuse
        response = session.get(
            url, 
            headers=headers, 
            stream=True, 
            timeout=45,  # Reduced timeout
            verify=False
        )
        response.raise_for_status()

        # Handle filename from Content-Disposition
        if 'Content-Disposition' in response.headers:
            cd = response.headers['Content-Disposition']
            fname_match = re.search(
                r'filename\*?=(?:UTF-8\'\')?["\']?([^"\';]+)["\']?', 
                cd, 
                re.IGNORECASE
            )
            if fname_match:
                filename = unquote(fname_match.group(1))
                target_path = target_path.parent / clean_filename(filename)

        # Stream with progress reporting for large files
        file_size = int(response.headers.get('content-length', 0))
        if file_size > 1024 * 1024:  # Files > 1MB
            logger.info(f"Downloading large file ({file_size:,} bytes): {target_path.name}")
        
        downloaded = 0
        with target_path.open('wb') as f:
            for chunk in response.iter_content(chunk_size=32768):  # Larger chunks
                if chunk:
                    f.write(chunk)
                    downloaded += len(chunk)
                    
                    # Progress for large files
                    if file_size > 1024 * 1024 and downloaded % (1024 * 1024) == 0:
                        progress = (downloaded / file_size) * 100 if file_size else 0
                        logger.debug(f"Progress: {progress:.1f}% ({downloaded:,}/{file_size:,} bytes)")

        if target_path.stat().st_size > 0:
            logger.info(f"✅ Downloaded {target_path.stat().st_size:,} bytes: {target_path.name}")
            return True, target_path
        else:
            logger.warning(f"Downloaded file is empty: {target_path}")
            target_path.unlink(missing_ok=True)
            return False, None

    except requests.exceptions.RequestException as e:
        logger.error(f"Request error downloading {url}: {e}")
        return False, None
    except Exception as e:
        logger.error(f"Unexpected error downloading {url}: {e}", exc_info=True)
        return False, None

async def download_files_concurrent(
    download_tasks: List[Tuple[str, Path, str]], 
    cookies: List[Dict], 
    max_concurrent: int = 3
) -> List[str]:
    """Download multiple files concurrently with connection reuse."""
    downloaded_files = []
    
    # Create a shared session for connection reuse
    session = requests.Session()
    for cookie in cookies:
        if all(k in cookie for k in ['name', 'value', 'domain', 'path']):
            session.cookies.set(
                cookie['name'], 
                cookie['value'], 
                domain=cookie['domain'], 
                path=cookie['path']
            )
    
    async def download_single(url: str, target_path: Path, referer: str):
        """Download a single file using shared session."""
        success, actual_path = await download_file_requests_optimized(
            url, target_path, cookies, referer, session
        )
        if success and actual_path:
            return str(actual_path)
        return None
    
    # Process downloads in batches to limit concurrency
    semaphore = asyncio.Semaphore(max_concurrent)
    
    async def bounded_download(url: str, target_path: Path, referer: str):
        async with semaphore:
            return await download_single(url, target_path, referer)
    
    # Create tasks for all downloads
    tasks = [
        bounded_download(url, target_path, referer)
        for url, target_path, referer in download_tasks
    ]
    
    # Execute downloads concurrently
    results = await asyncio.gather(*tasks, return_exceptions=True)
    
    # Collect successful downloads
    for result in results:
        if isinstance(result, str):  # Successful download path
            downloaded_files.append(result)
        elif isinstance(result, Exception):
            logger.error(f"Download failed: {result}")
    
    # Close session
    session.close()
    
    return downloaded_files

async def process_anexos_only(
    page: Page, 
    context: BrowserContext, 
    objeto_text: str,
    processo_num_clean: str, 
    output_dirs: Dict[str, Path],
    tender_data: Dict,
    logger_instance: logging.Logger
) -> bool:
    """
    ANEXOS ONLY PROCESSING - Exclusively handles Anexos tab, ignores all other tabs.
    Does NOT process: Relacao Materiais, Dados Gerais, or any other content.
    """
    temp_process_dir = output_dirs['temp'] / processo_num_clean
    temp_process_dir.mkdir(parents=True, exist_ok=True)
    downloaded_file_paths = []

    # Clean the object text for filename usage
    objeto_clean = clean_filename(objeto_text, max_length=60)

    # ANEXOS-ONLY SELECTORS - Very specific to avoid other tabs
    anexos_tab_selector = 'div.sapMITBFilter[id$="__filter2"]'  # Only Anexos tab
    anexos_content_area_selector = 'div[id$="--idIconTabBarMulti-content"]'  # Only when Anexos is active
    anexos_link_selector = f'{anexos_content_area_selector} div.sapMFlexBox >> a.sapMLnk[href]'  # Only Anexos links
    anexos_no_data_selector = f'{anexos_content_area_selector} span.sapMText:has-text("Nenhum anexo encontrado"), {anexos_content_area_selector} div.sapUiTableCtrlEmpty'

    try:
        logger_instance.info(f"📎 ANEXOS ONLY: Processing Anexos tab for {processo_num_clean}")
        logger_instance.info(f"🚫 EXPLICITLY IGNORING: Relacao Materiais, Dados Gerais, and all other tabs")
        
        screenshot_path = output_dirs['screenshots'] / f"anexos_only_{processo_num_clean}_initial.png"
        await page.screenshot(path=screenshot_path)

        # === STEP 1: ENSURE WE'RE ON ANEXOS TAB ONLY ===
        logger_instance.info(f"🎯 STEP 1: Selecting ANEXOS tab only...")
        anexos_tab = page.locator(anexos_tab_selector).first
        await anexos_tab.wait_for(state="visible", timeout=20000)
        
        # Force selection of Anexos tab
        if await anexos_tab.get_attribute("aria-selected") != "true":
            logger_instance.info(f"📎 Clicking ANEXOS tab (not currently selected)")
            for attempt in range(3):
                try:
                    if attempt == 0: 
                        await anexos_tab.click(timeout=10000)
                    elif attempt == 1: 
                        await anexos_tab.click(force=True, timeout=10000)
                    else: 
                        await anexos_tab.evaluate("element => element.click()")
                    
                    await page.wait_for_timeout(1500)
                    if await anexos_tab.get_attribute("aria-selected") == "true":
                        logger_instance.info("✅ ANEXOS tab successfully selected")
                        break
                    else: 
                        logger_instance.warning(f"🔄 ANEXOS tab selection attempt {attempt + 1} - still not selected")
                except Exception as click_err: 
                    logger_instance.error(f"❌ ANEXOS tab click attempt {attempt + 1} failed: {click_err}")
        else: 
            logger_instance.info("✅ ANEXOS tab already selected")

        # === STEP 2: VERIFY WE'RE ONLY IN ANEXOS CONTENT ===
        await page.wait_for_timeout(3000)  # Wait for Anexos content to load
        
        # Double-check we're in the right place
        anexos_tab_selected = await anexos_tab.get_attribute("aria-selected")
        if anexos_tab_selected != "true":
            logger_instance.error(f"❌ CRITICAL: Not on ANEXOS tab! aria-selected={anexos_tab_selected}")
            return False
            
        logger_instance.info(f"✅ CONFIRMED: Processing ANEXOS content only")

        # === STEP 3: CHECK FOR ANEXOS FILES ===
        no_anexos_files = False
        try:
            if await page.locator(anexos_no_data_selector).first.is_visible(timeout=2000):
                logger_instance.info(f"ℹ️ No ANEXOS files found for {processo_num_clean}")
                no_anexos_files = True
        except (PlaywrightTimeoutError, PlaywrightError): 
            logger_instance.debug(f"No 'no data' message found - assuming ANEXOS files exist")

        # === STEP 4: DOWNLOAD ANEXOS FILES ONLY ===
        if not no_anexos_files:
            logger_instance.info(f"🔍 Looking for ANEXOS download links only...")
            try:
                await page.locator(anexos_link_selector).first.wait_for(state="visible", timeout=15000)
                
                # Get total count of ANEXOS links only
                total_anexos_links = await page.locator(anexos_link_selector).count()
                logger_instance.info(f"📎 Found {total_anexos_links} ANEXOS download links (no other content)")
                
                cookies = await context.cookies()
                page_url = page.url
                
                # Process ANEXOS links one by one to avoid stale elements
                for i in range(total_anexos_links):
                    try:
                        # CRITICAL: Re-query DOM each time to avoid stale elements
                        logger_instance.debug(f"🔄 Re-querying DOM for link {i+1}/{total_anexos_links}")
                        
                        # Get fresh count and verify we still have enough links
                        current_links = await page.locator(anexos_link_selector).count()
                        if i >= current_links:
                            logger_instance.warning(f"Link {i+1} no longer exists (only {current_links} links found), skipping")
                            continue
                        
                        # Get a fresh locator for the current link
                        current_anexos_link = page.locator(anexos_link_selector).nth(i)
                        
                        # Wait for the specific ANEXOS link to be available with retries
                        link_found = False
                        for attempt in range(3):
                            try:
                                await current_anexos_link.wait_for(state="attached", timeout=5000)
                                link_found = True
                                break
                            except:
                                logger_instance.debug(f"Link {i+1} attempt {attempt+1} failed, retrying...")
                                await page.wait_for_timeout(1000)
                        
                        if not link_found:
                            logger_instance.warning(f"Could not find ANEXOS link {i+1} after retries, skipping")
                            continue
                        
                        href = await current_anexos_link.get_attribute('href')
                        if not href:
                            logger_instance.warning(f"ANEXOS link {i+1} has no href attribute, skipping")
                            continue
                            
                        download_url = urljoin(page_url, href)
                        displayed_filename = f"anexo_{i+1}"
                        temp_target_path = temp_process_dir / clean_filename(displayed_filename)
                        
                        logger_instance.info(f"📥 Downloading ANEXOS file {i+1}/{total_anexos_links}: {download_url.split('/')[-1] if '/' in download_url else download_url}")
                        
                        success, actual_path = await download_file_requests_optimized(
                            download_url, temp_target_path, cookies, page_url
                        )
                        
                        if success and actual_path:
                            downloaded_file_paths.append(str(actual_path))
                            logger_instance.info(f"✅ Downloaded ANEXOS {i+1}/{total_anexos_links}: {actual_path.name}")
                        else: 
                            logger_instance.warning(f"❌ Failed to download ANEXOS file {i+1}/{total_anexos_links}")
                        
                        # Brief pause between downloads to be respectful to server
                        await asyncio.sleep(0.3)
                        
                    except Exception as dl_err: 
                        logger_instance.error(f"Error processing ANEXOS link {i+1}: {dl_err}")
                        # Continue to next ANEXOS file instead of failing completely
                        continue
                        
            except (PlaywrightTimeoutError, PlaywrightError) as e: 
                logger_instance.warning(f"Timeout/Error finding ANEXOS links: {e}")

        # === STEP 5: CREATE ZIP WITH ANEXOS FILES ONLY ===
        if downloaded_file_paths:
            zip_filename = f"COPASA_ANEXOS_ONLY_{objeto_clean}_{processo_num_clean}.zip"
            zip_filepath = output_dirs['archive'] / zip_filename
            
            logger_instance.info(f"📦 Creating ZIP with {len(downloaded_file_paths)} ANEXOS files only...")
            
            if create_zip_archive(downloaded_file_paths, zip_filepath):
                tender_data["downloaded_zip_path"] = str(zip_filepath)
                logger_instance.info(f"✅ Created ANEXOS-ONLY ZIP with {len(downloaded_file_paths)} files: {zip_filepath.name}")
                logger_instance.info(f"🚫 ZIP contains ZERO files from: Relacao Materiais, Dados Gerais, or other tabs")
                return True
            else:
                logger_instance.error(f"❌ Failed to create ANEXOS ZIP for {processo_num_clean}")
                return False
        else:
             logger_instance.info(f"ℹ️ No ANEXOS attachments found for {processo_num_clean}")
             return False

        # === FINAL STEP: RELIABLE BROWSER BACK NAVIGATION ===
        logger_instance.info(f"🔙 Using browser back button to return to search results")
        try:
            # Use browser's native back button - most reliable method
            await page.go_back(wait_until="networkidle", timeout=15000)
            
            # Wait a moment for the search page to stabilize
            await page.wait_for_timeout(2000)
            
            # Verify we're back on the search results page
            search_table_selector = 'div[id*="table"] tbody tr'
            await page.locator(search_table_selector).first.wait_for(state="visible", timeout=10000)
            
            logger_instance.info(f"✅ Successfully returned to search results using browser back")
            
        except Exception as nav_error:
            logger_instance.warning(f"Browser back failed, trying alternative navigation: {nav_error}")
            try:
                # Fallback: Direct navigation to search URL
                current_url = page.url
                if "pesquisaDetalhes" in current_url:
                    # Extract the base search URL
                    search_url = "https://www2.copasa.com.br/PortalComprasPrd/#/pesquisa/oAno=2025&oModalidade=PREGAO_ELETRONICO&oEstagioSigla=HO"
                    await page.goto(search_url, wait_until="networkidle", timeout=15000)
                    await page.wait_for_timeout(3000)
                    logger_instance.info(f"✅ Fallback navigation to search URL successful")
            except Exception as fallback_error:
                logger_instance.error(f"Both navigation methods failed: {fallback_error}")
                # Continue anyway - the main loop will handle re-navigation if needed

    except Exception as e:
        logger_instance.error(f"Critical error processing ANEXOS-ONLY for {processo_num_clean}: {e}", exc_info=True)
        return False
    finally:
        # Clean up temp directory
        try:
            if temp_process_dir.exists(): 
                shutil.rmtree(temp_process_dir)
                logger_instance.debug(f"🧹 Cleaned up temp directory: {temp_process_dir}")
        except Exception as cleanup_e: 
            logger_instance.error(f"Error cleaning temp dir {temp_process_dir}: {cleanup_e}")

        logger_instance.info(f"📋 ANEXOS-ONLY PROCESSING COMPLETE for {processo_num_clean}")
        logger_instance.info(f"🔒 GUARANTEE: No files processed from other tabs")

def save_processed_state(output_dirs: Dict[str, Path], processed_set: Set[str], company_id: str) -> None:
    """Save the set of processed process numbers to the state file."""
    state_file_name = STATE_FILE_NAME_TEMPLATE.format(company_id)
    state_file_path = output_dirs['state'] / state_file_name
    try:
        valid_processed_items = [item for item in list(processed_set) if item is not None]
        data = {'processed_copasa_processos': sorted(valid_processed_items)}
        with open(state_file_path, 'w', encoding='utf-8') as f:
            json.dump(data, f, indent=2)
        logger.info(f"Saved {len(processed_set)} processed IDs to {state_file_path}")
    except (IOError, Exception) as e:
        logger.error(f"Error saving state file {state_file_path}: {e}", exc_info=True)

async def _extract_cell_text(cell_locator: Locator, logger_instance: logging.Logger) -> str:
    """Extract text content from a table cell, handling potential inner elements."""
    try:
        inner_selectors_priority = [
            'a.sapMLnk',
            'span.sapMText',
            'div.sapMText',
            'span.sapMObjectIdentifierTitle',
            'span.sapMObjectNumberText',
            '.sapUiTableCellInner > span:not([class*="sapUiIcon"])',
            '.sapUiTableCellInner > div:not([class*="sapUiHidden"])',
        ]

        for selector in inner_selectors_priority:
            inner_elements = cell_locator.locator(selector)
            if await inner_elements.count() > 0:
                texts_list = await inner_elements.all_text_contents()
                cell_text = " ".join([t.strip() for t in texts_list if t.strip()])
                if cell_text:
                    return cell_text
        
        all_inner_texts = await cell_locator.locator('*:not(script):not(style):not(button):not(input)').all_text_contents()
        if all_inner_texts:
            cell_text = " ".join([t.strip() for t in all_inner_texts if t.strip()])
            if cell_text:
                return cell_text

        cell_text = (await cell_locator.text_content() or "").strip()
        return cell_text
    except Exception as e:
        logger_instance.debug(f"Soft error extracting cell text, falling back to direct text_content: {e}")
        return (await cell_locator.text_content() or "").strip()

async def process_search_page_with_integrated_clicking(
    page: Page,
    context: BrowserContext,
    search_url: str,
    output_dirs: Dict[str, Path],
    processed_state: Set[str],
    keywords: List[str],
    logger_instance: logging.Logger
) -> List[Dict]:
    """
    FIXED VERSION: Integrates link clicking during row processing like the working row counter script.
    """
    processed_tenders = []
    processed_row_signatures_this_scrape = set()

    logger_instance.info(f"🔧 FIXED: Processing search results page: {search_url}")
    logger_instance.info(f"🔑 FIXED: Keywords being used: {keywords}")
    logger_instance.info(f"🔑 FIXED: Already processed count: {len(processed_state)}")
    
    try:
        await page.goto(search_url, wait_until="networkidle", timeout=120000)
        logger_instance.info(f"✅ Initial navigation complete")
        
        # Take a screenshot for debugging
        screenshot_path = output_dirs['screenshots'] / f"fixed_initial_{datetime.now():%Y%m%d%H%M%S}.png"
        await page.screenshot(path=screenshot_path, full_page=True)
        logger_instance.info(f"📸 Screenshot saved: {screenshot_path}")

        logger_instance.debug(f"Waiting for table component wrapper...")
        await page.wait_for_selector(COPASA_TABLE_COMPONENT_SELECTOR, state="attached", timeout=90000)
        
        logger_instance.debug(f"Waiting for content scroll area...")
        content_area_locator = page.locator(COPASA_CONTENT_SCROLL_AREA_SELECTOR)
        await content_area_locator.wait_for(state="visible", timeout=60000)
        
        logger_instance.debug(f"Waiting for table body...")
        await page.wait_for_selector(COPASA_TABLE_BODY_SELECTOR, state="attached", timeout=30000)
        logger_instance.debug("✅ Initial table elements are present")

        await page.wait_for_timeout(5000)
        
    except PlaywrightTimeoutError as e:
        logger_instance.error(f"Timeout during page setup for {search_url}: {e}")
        return []
    except Exception as e:
        logger_instance.error(f"ERROR during page setup for {search_url}: {e}", exc_info=True)
        return []

    # Header Extraction
    final_headers = COPASA_EXPECTED_HEADERS
    header_to_index_map = {text: i for i, text in enumerate(final_headers)}
    logger_instance.info(f"📋 Using expected headers: {final_headers}")

    # Get indices for critical columns
    idx_processo_num = header_to_index_map.get("N° processo", 1)
    idx_objeto = header_to_index_map.get("Objeto", 2)
    idx_estagio = header_to_index_map.get("Estágio", 4)
    
    logger_instance.info(f"📍 Critical column indices: N° processo={idx_processo_num}, Objeto={idx_objeto}, Estágio={idx_estagio}")

    # --- INTEGRATED SCROLLING AND CLICKING LOOP ---
    logger_instance.info("📊 === INTEGRATED: Scrolling and processing links ====")
    scroll_attempts = 0
    stable_no_new_rows_iterations = 0
    last_total_unique_rows = -1
    scroll_area_bbox = await content_area_locator.bounding_box(timeout=5000) if content_area_locator else None

    while scroll_attempts < COPASA_MAX_SCROLL_ATTEMPTS:
        if scroll_area_bbox:
            await page.mouse.move(
                scroll_area_bbox['x'] + scroll_area_bbox['width'] / 2,
                scroll_area_bbox['y'] + scroll_area_bbox['height'] / 2
            )
        await page.mouse.wheel(0, 800)
        await page.wait_for_timeout(3000)  # Wait for content to load

        current_row_elements = await page.locator(COPASA_ROW_SELECTOR_IN_TABLE).all()
        new_qualifying_found_this_scroll = 0

        for row_idx, row_element in enumerate(current_row_elements):
            try:
                cells = await row_element.locator('td').all()
                if len(cells) < max(idx_processo_num, idx_objeto, idx_estagio) + 1:
                    logger_instance.debug(f"🔧 ROW {row_idx}: Insufficient cells ({len(cells)}), skipping")
                    continue

                row_data_values = [await _extract_cell_text(cell, logger_instance) for cell in cells]
                current_row_signature = tuple(row_data_values)

                if not any(current_row_signature):
                    logger_instance.debug(f"🔧 ROW {row_idx}: All cells empty, skipping")
                    continue
                
                if current_row_signature not in processed_row_signatures_this_scrape:
                    processed_row_signatures_this_scrape.add(current_row_signature)

                    # Extract the three critical values
                    processo_num_text = row_data_values[idx_processo_num].strip() if idx_processo_num < len(row_data_values) else ""
                    objeto_text = row_data_values[idx_objeto].strip() if idx_objeto < len(row_data_values) else ""
                    estagio_text = row_data_values[idx_estagio].strip() if idx_estagio < len(row_data_values) else ""

                    # DEBUG: Log every row to see what we're extracting
                    logger_instance.debug(f"🔍 ROW {row_idx}: Processo='{processo_num_text}', Objeto='{objeto_text[:50]}...', Estágio='{estagio_text}'")

                    # Filter by status first
                    if "Encerrado" in estagio_text or "Fechado" in estagio_text or "Cancelado" in estagio_text:
                        logger_instance.debug(f"❌ FILTERED OUT (Status): {processo_num_text} - {estagio_text}")
                        continue

                    # Clean process number
                    processo_num_clean = clean_filename(re.sub(r'\s*\([^)]*\)\s*$', '', processo_num_text))
                    if not processo_num_clean:
                        logger_instance.debug(f"❌ FILTERED OUT (Empty process): '{processo_num_text}'")
                        continue
                    
                    # Check if already processed
                    if processo_num_clean in processed_state:
                        logger_instance.debug(f"❌ FILTERED OUT (Already processed): {processo_num_clean}")
                        continue

                    # KEYWORD CHECKING
                    if keywords:
                        objeto_text_lower = objeto_text.lower()
                        matched_keywords = []
                        for kw in keywords:
                            # Check if keyword uses word boundary (regex pattern)
                            if kw.startswith("\\b") and kw.endswith("\\b"):
                                # Use regex for word boundary matching
                                pattern = kw.lower()
                                if re.search(pattern, objeto_text_lower):
                                    matched_keywords.append(kw)
                            else:
                                # Use simple substring matching for other keywords
                                if kw.lower() in objeto_text_lower:
                                    matched_keywords.append(kw)
                        
                        if not matched_keywords:
                            logger_instance.debug(f"❌ FILTERED OUT (No keyword match): {processo_num_clean} - '{objeto_text[:50]}...'")
                            continue
                        logger_instance.info(f"✅ KEYWORD MATCH: {processo_num_clean} matched {matched_keywords}")
                    else:
                        logger_instance.debug(f"ℹ️ NO KEYWORDS PROVIDED - accepting all active tenders")
                    
                    logger_instance.info(f"🎯 QUALIFYING TENDER: {processo_num_clean}, {objeto_text[:60]}..., {estagio_text}")
                    
                    # === INTEGRATED LINK CLICKING (from working row counter script) ===
                    if len(cells) > idx_processo_num:
                        np_cell_element = cells[idx_processo_num]  # 'N° processo' cell
                        link_locator = np_cell_element.locator('a').first
                        
                        if await link_locator.count() > 0:
                            link_href = await link_locator.get_attribute('href')
                            logger_instance.info(f"🔗 Clicking link for 'N° processo': {processo_num_text} (HREF: {link_href})")
                            
                            current_page_url = page.url
                            new_page_opened = False
                            new_page_obj = None
                            
                            async def handle_new_page(new_page_instance):
                                nonlocal new_page_opened, new_page_obj
                                new_page_opened = True
                                new_page_obj = new_page_instance
                                logger_instance.info(f"INFO: New tab opened: {new_page_instance.url}")
                                await new_page_instance.wait_for_load_state('networkidle', timeout=30000)
                                logger_instance.info(f"INFO: New tab content loaded.")

                            page.context.once('page', handle_new_page)

                            try:
                                await link_locator.click(timeout=15000)
                                await page.wait_for_timeout(3000)  # Wait for navigation or new tab

                                page_to_process = None
                                
                                if new_page_opened and new_page_obj:
                                    # New tab opened
                                    page_to_process = new_page_obj
                                    await new_page_obj.bring_to_front()
                                    logger_instance.info(f"🔄 Processing in new tab: {new_page_obj.url}")
                                elif not new_page_opened and page.url != current_page_url:
                                    # Same tab navigation
                                    page_to_process = page
                                    logger_instance.info(f"🔄 Processing in same tab (navigated to): {page.url}")
                                else:
                                    logger_instance.warning(f"❌ Link clicked but no navigation detected")
                                    continue

                                if page_to_process:
                                    # Create tender data
                                    tender_data = {
                                        "tender_id": processo_num_clean,
                                        "title": objeto_text,
                                        "downloaded_zip_path": None,
                                        "source_url": page_to_process.url,
                                        "process_number_original": processo_num_text,
                                        "status_original": estagio_text
                                    }
                                    
                                    # Process Anexos only
                                    success_detail = await process_anexos_only(
                                        page_to_process, context, objeto_text, processo_num_clean, 
                                        output_dirs, tender_data, logger_instance
                                    )
                                    
                                    if success_detail and tender_data.get("downloaded_zip_path"):
                                        processed_tenders.append(tender_data)
                                        processed_state.add(processo_num_clean)
                                        new_qualifying_found_this_scroll += 1
                                        logger_instance.info(f"✅ Successfully processed: {processo_num_clean}")
                                    else:
                                        logger_instance.warning(f"❌ Failed to process or no files found: {processo_num_clean}")
                                    
                                    # Navigate back
                                    if new_page_opened and new_page_obj and not new_page_obj.is_closed():
                                        logger_instance.debug(f"🔙 Closing new tab and returning to search")
                                        await new_page_obj.close()
                                        await page.bring_to_front()
                                    elif page_to_process == page:
                                        logger_instance.debug(f"🔙 Navigating back to search page")
                                        await page.go_back(wait_until='networkidle', timeout=30000)
                                    
                                    # Wait for table to be ready again
                                    await page.wait_for_selector(COPASA_TABLE_BODY_SELECTOR, state="attached", timeout=10000)
                                    await page.wait_for_timeout(2000)  # Brief pause between processes

                            except PlaywrightTimeoutError:
                                logger_instance.error(f"❌ Timeout clicking link for 'N° processo': {processo_num_text}")
                            except Exception as e_click:
                                logger_instance.error(f"❌ Could not click link for 'N° processo': {processo_num_text}. Error: {e_click}")
                            finally:
                                try:
                                    page.context.remove_listener('page', handle_new_page)
                                except:
                                    pass  # Listener might already be removed
                        else:
                            logger_instance.warning(f"❌ No link found in 'N° processo' cell for: {processo_num_text}")
                    # === END INTEGRATED LINK CLICKING ===
                    
            except Exception as row_proc_err:
                logger_instance.error(f"Error processing row {row_idx}: {row_proc_err}", exc_info=True)

        current_total_unique_rows = len(processed_row_signatures_this_scrape)
        logger_instance.info(f"📊 Scroll {scroll_attempts + 1}/{COPASA_MAX_SCROLL_ATTEMPTS}: "
                             f"DOM rows: {len(current_row_elements)}, "
                             f"New processed: {new_qualifying_found_this_scroll}, "
                             f"Total unique rows: {current_total_unique_rows}, "
                             f"Total processed tenders: {len(processed_tenders)}")

        if current_total_unique_rows == last_total_unique_rows:
            stable_no_new_rows_iterations += 1
        else:
            stable_no_new_rows_iterations = 0

        if stable_no_new_rows_iterations >= COPASA_MIN_STABLE_ITERATIONS_TO_FINISH:
            logger_instance.info(f"✅ No new rows for {stable_no_new_rows_iterations} consecutive scrolls. Assuming all rows loaded.")
            break
        
        last_total_unique_rows = current_total_unique_rows
        scroll_attempts += 1
        if scroll_attempts >= COPASA_MAX_SCROLL_ATTEMPTS:
            logger_instance.warning(f"⚠️ Reached max scroll attempts ({COPASA_MAX_SCROLL_ATTEMPTS})")

    logger_instance.info(f"🎉 === PROCESSING COMPLETE: {len(processed_tenders)} tenders successfully processed ====")
    return processed_tenders

async def handle_copasa_download_fixed(
    company_id: str,
    output_dir: str,
    keywords: List[str] = [],
    timeout: int = 1800,
    headless: bool = False
) -> List[Dict]:
    """FIXED VERSION: Main async function with integrated link clicking."""
    global logger
    playwright = None
    browser = None
    context = None
    
    # Set up specialized logger for this run
    logger = setup_logging(output_dir, company_id)
    
    processed_tenders = []
    
    try:
        # Set up output directories
        output_dirs = setup_output_dirs(output_dir, company_id)
        
        # Load previously processed items
        processed_state = load_processed_state(output_dirs, company_id)
        
        # Log the keywords being used
        logger.info(f"🔑 FIXED: STARTING WITH KEYWORDS: {keywords if keywords else 'None provided'}")
        
        # Initialize Playwright
        playwright = await async_playwright().start()
        browser = await playwright.chromium.launch(
            headless=headless, 
            args=["--disable-web-security"],
            timeout=120000
        )
        context = await browser.new_context(
            user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/101.0.4951.54 Safari/537.36",
            viewport={"width": 1366, "height": 768},
            ignore_https_errors=True
        )
        context.set_default_timeout(timeout * 1000)
        
        page = await context.new_page()
        
        # Process only the HO URL
        target_url = "https://www2.copasa.com.br/PortalComprasPrd/#/pesquisa/oAno=2025&oModalidade=PREGAO_ELETRONICO&oEstagioSigla=HO"
        logger.info(f"🔧 FIXED: Processing URL: {target_url}")
        
        # Process the search page with integrated clicking
        processed_tenders = await process_search_page_with_integrated_clicking(
            page=page,
            context=context,
            search_url=target_url,
            output_dirs=output_dirs,
            processed_state=processed_state,
            keywords=keywords,
            logger_instance=logger
        )
        
        logger.info(f"🔧 FIXED: Found {len(processed_tenders)} qualifying tenders")
        for tender in processed_tenders:
            logger.info(f"  - {tender['tender_id']}: {tender['title'][:100]}...")
        
        # Save processed state
        if processed_tenders:
            processed_ids = {tender['tender_id'] for tender in processed_tenders}
            processed_state.update(processed_ids)
            save_processed_state(output_dirs, processed_state, company_id)
            logger.info(f"🎉 Successfully processed {len(processed_tenders)} tenders and saved state")
        else:
            logger.warning(f"🔧 FIXED: No tenders processed - saving current state")
            save_processed_state(output_dirs, processed_state, company_id)
        
    except Exception as e:
        error_message = f"Critical error in fixed handler: {e}"
        logger.error(error_message, exc_info=True)
        processed_tenders = []
    
    finally:
        # Clean up Playwright resources
        if context:
            try: await context.close()
            except Exception as e: logger.error(f"Error closing browser context: {e}")
        
        if browser:
            try: await browser.close()
            except Exception as e: logger.error(f"Error closing browser: {e}")
        
        if playwright:
            try: await playwright.stop()
            except Exception as e: logger.error(f"Error stopping Playwright: {e}")
        
        logger.info("🧹 Playwright resources cleaned up")
    
    return processed_tenders

def run_handler(
    company_id: str,
    output_dir: str,
    keywords: List[str] = None,  # Changed from [] to None for consistency
    notion_database_id: Optional[str] = None
) -> Dict[str, Any]:  # ✅ Fixed return type
    """
    Main entry point for the COPASA download handler.
    
    Args:
        company_id: Identifier for the company
        output_dir: Base directory for all outputs
        keywords: List of keywords to filter tenders
        notion_database_id: Optional Notion database ID (not used by this handler)
        
    Returns:
        Dictionary with standardized result structure:
        {
            "success": bool,
            "company_id": str,
            "new_tenders_processed": List[Dict],
            "error_message": Optional[str]
        }
    """
    # Set up logging
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    basic_logger = logging.getLogger("COPASAHandler")
    
    basic_logger.info(f"🔧 FIXED: Starting COPASA handler for company_id: {company_id}")
    basic_logger.info(f"🔑 FIXED: Keywords passed to handler: {keywords}")
    
    # Initialize standardized response structure
    result = {
        "success": False,
        "company_id": company_id,
        "new_tenders_processed": [],
        "error_message": None
    }
    
    # Ensure we have some default keywords if none provided
    if not keywords:
        keywords = ['medidores', 'polímero', 'hidrômetro', 'tubo', 'tubos', 'polietileno', 'PEAD']
        basic_logger.warning(f"⚠️ No keywords provided, using defaults: {keywords}")
    
    try:
        # Call the internal async handler
        # Detect if running in Docker and use headless mode
        import os
        is_docker = os.path.exists('/.dockerenv') or os.environ.get('CONTAINER') == 'docker'
        headless_mode = is_docker or os.environ.get('HEADLESS', 'false').lower() == 'true'
        
        processed_tenders = asyncio.run(
            handle_copasa_download_fixed(
                company_id=company_id,
                output_dir=output_dir,
                keywords=keywords,
                timeout=DEFAULT_TIMEOUT,
                headless=headless_mode
            )
        )
        
        # ✅ Wrap the result in standardized structure
        if processed_tenders:
            result["success"] = True
            result["new_tenders_processed"] = processed_tenders
            basic_logger.info(f"✅ Successfully processed {len(processed_tenders)} tenders")
        else:
            result["success"] = True  # Still successful even if no new tenders found
            result["new_tenders_processed"] = []
            basic_logger.info("ℹ️ No new tenders found matching criteria")
        
    except Exception as e:
        # ✅ Proper error handling with standardized structure
        error_message = f"Critical error in COPASA handler: {str(e)}"
        basic_logger.error(error_message, exc_info=True)
        result["success"] = False
        result["error_message"] = error_message
    
    # ✅ Always return standardized structure
    return result

# --- CLI Execution (for testing) ---
if __name__ == "__main__":
    parser = argparse.ArgumentParser(
        description='FIXED VERSION: COPASA Download Handler with integrated link clicking.',
        formatter_class=argparse.ArgumentDefaultsHelpFormatter
    )
    
    parser.add_argument(
        '--output-dir',
        required=True,
        help='Base directory for saving downloaded files and logs'
    )
    
    parser.add_argument(
        '--company-id',
        default='COPASA',
        help='Company identifier'
    )
    
    parser.add_argument(
        '--keywords',
        nargs='+',
        default=['medidores', 'polímero', 'hidrômetro', 'tubo', 'tubos', 'polietileno', 'PEAD'],
        help='Keywords to filter processes by (space-separated)'
    )
    
    args = parser.parse_args()
    
    try:
        print(f"🔧 FIXED: Running with keywords: {args.keywords}")
        print(f"🔧 FIXED: Processing HO URL only")

        # Detect if running in Docker and use headless mode
        import os
        is_docker = os.path.exists('/.dockerenv') or os.environ.get('CONTAINER') == 'docker'
        headless_mode = is_docker or os.environ.get('HEADLESS', 'false').lower() == 'true'
        print(f"🔧 FIXED: Running in headless mode: {headless_mode}")

        result = asyncio.run(
            handle_copasa_download_fixed(
                company_id=args.company_id,
                output_dir=args.output_dir,
                keywords=args.keywords,
                timeout=DEFAULT_TIMEOUT,
                headless=headless_mode
            )
        )
        
        print(f"🔧 FIXED: Result: Found {len(result)} qualifying tenders")
        for tender in result:
            print(f"  - {tender['tender_id']}: {tender['title']}")
        
        sys.exit(0 if len(result) > 0 else 1)
        
    except KeyboardInterrupt:
        print("\nOperation cancelled by user.", file=sys.stderr)
        sys.exit(1)
    except Exception as e:
        print(f"\nError: {str(e)}", file=sys.stderr)
        traceback.print_exc()
        sys.exit(1)