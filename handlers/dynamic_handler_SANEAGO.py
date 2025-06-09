#!/usr/bin/env python3
"""
SANEAGO Download Handler for Procurement Download System (Fixed Version)

This handler automates the download of procurement documents from SANEAGO's procurement portal
using pure Python and Playwright. Fixed version with improved download handling and navigation.

Key fixes:
1. Fixed download.suggested_filename() -> download.suggested_filename (property not method)
2. Improved navigation between keywords with better page state management
3. Added more robust error handling and recovery mechanisms
4. Better element waiting strategies
"""

import os
import sys
import json
import time
import logging
import asyncio
import shutil
import zipfile
import re
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Any, Set, Tuple

# Import Playwright components
try:
    from playwright.async_api import (
        async_playwright,
        Page,
        BrowserContext,
        TimeoutError as PlaywrightTimeoutError,
        Error as PlaywrightError
    )
except ImportError:
    print(json.dumps({
        "success": False,
        "company_id": "SANEAGO",
        "new_tenders_processed": [],
        "error_message": "Playwright not installed. Run 'pip install playwright' and 'playwright install'"
    }))
    sys.exit(1)

# --- Constants ---
HANDLER_NAME = "SANEAGOHandler"
DEFAULT_TARGET_URL = "https://www.saneago.com.br/#/fornecedores"
DEFAULT_KEYWORDS = ['tubo', 'polietileno', 'PEAD', 'polimero', 'PAM', 'hidrômetro', 'medidor']

# Standard directory structure
ARCHIVE_SUBDIR_NAME = "archives"
LOG_SUBDIR_NAME = "logs" 
TEMP_SUBDIR_NAME = "temp"
DOWNLOADS_SUBDIR_NAME = "downloads"
SCREENSHOTS_SUBDIR_NAME = "screenshots"
STATE_FILE_NAME_TEMPLATE = "processed_saneago_{}.json"

# Placeholder logger, will be replaced by setup_logging
logger = logging.getLogger(f"{HANDLER_NAME}_placeholder")

# --- Logging Configuration ---
def setup_logging(log_output_dir: str, company_id: str, handler_name_prefix: str = HANDLER_NAME) -> logging.Logger:
    """Configures and returns a logger for the handler."""
    current_logger = logging.getLogger(handler_name_prefix)
    
    # Clear any existing handlers to prevent duplicate logging
    if current_logger.handlers:
        current_logger.handlers.clear()
    current_logger.propagate = False  # Prevent duplicate logs in parent loggers

    log_dir_path = Path(log_output_dir) / LOG_SUBDIR_NAME
    log_dir_path.mkdir(parents=True, exist_ok=True)

    timestamp = datetime.now().strftime('%Y%m%d_%H%M%S')
    log_file_name = f"dynamic_handler_{handler_name_prefix.lower()}_{company_id}_{timestamp}.log"
    log_file_path = log_dir_path / log_file_name

    # Create file handler
    file_handler = logging.FileHandler(log_file_path, encoding='utf-8')
    file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - [%(name)s:%(lineno)d] - %(message)s')
    file_handler.setFormatter(file_formatter)

    # Create stream handler (for console output)
    stream_handler = logging.StreamHandler(sys.stdout)
    stream_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    stream_handler.setFormatter(stream_formatter)

    current_logger.addHandler(file_handler)
    current_logger.addHandler(stream_handler)
    current_logger.setLevel(logging.INFO)

    return current_logger

# --- Directory Setup ---
def setup_output_dirs(base_output_dir: str, current_logger: logging.Logger) -> Dict[str, Path]:
    """Ensure all necessary output directories exist relative to the base_output_dir."""
    base_dir_path = Path(base_output_dir).resolve()
    current_logger.info(f"Setting up output directories relative to: {base_dir_path}")

    output_dirs_map = {
        'base': base_dir_path,
        'archive': base_dir_path / ARCHIVE_SUBDIR_NAME,
        'logs': base_dir_path / LOG_SUBDIR_NAME,
        'temp': base_dir_path / TEMP_SUBDIR_NAME,
        'downloads': base_dir_path / TEMP_SUBDIR_NAME / DOWNLOADS_SUBDIR_NAME,
        'screenshots': base_dir_path / SCREENSHOTS_SUBDIR_NAME,
    }

    for dir_key, dir_path_obj in output_dirs_map.items():
        try:
            dir_path_obj.mkdir(parents=True, exist_ok=True)
            current_logger.debug(f"Directory ensured: {dir_path_obj}")
        except OSError as e:
            current_logger.error(f"OSError creating directory {dir_path_obj}: {e}")
            if dir_key in ['archive', 'temp', 'downloads']:
                current_logger.critical(f"Failed to create critical directory: {dir_path_obj}")
                raise
    return output_dirs_map

# --- State Management ---
def load_processed_list(processed_file_path: Path, current_logger: logging.Logger) -> List[str]:
    """Load the list of processed processo numbers from the state file."""
    try:
        if processed_file_path.exists():
            with open(processed_file_path, 'r', encoding='utf-8') as f:
                data = json.load(f)
                processed_list = data if isinstance(data, list) else []
                current_logger.info(f"Loaded {len(processed_list)} processed items from {processed_file_path}")
                return processed_list
        else:
            current_logger.info(f"State file not found ({processed_file_path}). Starting fresh.")
            return []
    except (json.JSONDecodeError, IOError, Exception) as e:
        current_logger.error(f"Error loading state file {processed_file_path}: {e}. Starting fresh.")
        return []

def save_processed_list(processed_file_path: Path, processed_list: List[str], current_logger: logging.Logger) -> None:
    """Save the list of processed processo numbers to the state file."""
    try:
        processed_file_path.parent.mkdir(parents=True, exist_ok=True)
        with open(processed_file_path, 'w', encoding='utf-8') as f:
            json.dump(processed_list, f, indent=2, ensure_ascii=False)
        current_logger.info(f"Saved {len(processed_list)} processed items to {processed_file_path}")
    except (IOError, Exception) as e:
        current_logger.error(f"Error saving state file {processed_file_path}: {e}")

# --- Helper Functions ---
def clean_filename(filename: str) -> str:
    """Clean a filename to make it safe for the filesystem."""
    if not filename:
        return "unknown_file"
    # Replace problematic characters
    cleaned = re.sub(r'[\\/*?:"<>|\n\r]', '_', filename)
    cleaned = re.sub(r'[\s_]+', '_', cleaned)
    cleaned = cleaned.strip('_ ')
    return cleaned or "unknown_file"

def sanitize_processo_number(processo: str) -> str:
    """Clean processo ID for use in filenames."""
    return re.sub(r'[\\/*?:"<>|\n\r]', '-', processo).strip() or 'UNKNOWN_PROCESSO'

async def create_zip_archive(file_paths: List[str], output_zip_path: Path, current_logger: logging.Logger) -> bool:
    """Create a ZIP archive containing multiple files."""
    if not file_paths:
        current_logger.warning(f"No files provided to create zip: {output_zip_path}")
        return False

    try:
        current_logger.info(f"Creating ZIP archive: {output_zip_path} with {len(file_paths)} file(s)")
        with zipfile.ZipFile(output_zip_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for file_path in file_paths:
                file_path_obj = Path(file_path)
                if file_path_obj.exists():
                    zipf.write(file_path_obj, file_path_obj.name)
                    current_logger.debug(f"Added {file_path_obj.name} to {output_zip_path.name}")
                else:
                    current_logger.warning(f"File not found, cannot add to zip: {file_path}")
        current_logger.info(f"Successfully created ZIP archive: {output_zip_path}")
        return True
    except Exception as e:
        current_logger.error(f"Error creating ZIP archive {output_zip_path}: {e}", exc_info=True)
        return False

# --- Navigation Helper Functions ---
async def navigate_to_main_page(page: Page, current_logger: logging.Logger) -> bool:
    """Navigate to main page and ensure it's fully loaded."""
    try:
        url = "https://www.saneago.com.br/#/fornecedores"
        current_logger.info(f"Navigating to main page: {url}")
        await page.goto(url, wait_until='networkidle', timeout=60000)
        
        # Wait for the main content to be available
        await page.wait_for_timeout(3000)
        current_logger.info("Main page loaded successfully.")
        return True
    except Exception as e:
        current_logger.error(f"Error navigating to main page: {e}")
        return False

async def click_licitacoes_link(page: Page, current_logger: logging.Logger) -> bool:
    """Click the 'Consulta de Licitações em Andamento' link with multiple fallback strategies."""
    try:
        current_logger.info("Attempting to click 'Consulta de Licitações em Andamento'...")
        
        # Strategy 1: Full text match (reduced timeout)
        try:
            await page.locator('text="Consulta de Licitações em Andamento"').click(timeout=5000)
            current_logger.info("Clicked using full text match.")
            return True
        except PlaywrightTimeoutError:
            current_logger.info("Full text match failed, trying partial match...")
        
        # Strategy 2: Partial text match (reduced timeout)
        try:
            await page.locator('text="Licitações em Andamento"').click(timeout=5000)
            current_logger.info("Clicked using partial text match.")
            return True
        except PlaywrightTimeoutError:
            current_logger.info("Partial text match failed, trying link selector...")
        
        # Strategy 3: Link selector with text content (reduced timeout)
        try:
            await page.locator('a:has-text("Licitações")').click(timeout=5000)
            current_logger.info("Clicked using link selector with text content.")
            return True
        except PlaywrightTimeoutError:
            current_logger.info("Link selector failed, trying JavaScript approach...")
        
        # Strategy 4: JavaScript execution as last resort
        try:
            clicked = await page.evaluate("""
                () => {
                    const links = Array.from(document.querySelectorAll('a, button, [role="button"]'));
                    const targetLink = links.find(link => 
                        link.textContent && 
                        (link.textContent.includes('Licitações em Andamento') || 
                         link.textContent.includes('Consulta de Licitações'))
                    );
                    if (targetLink) {
                        targetLink.click();
                        return true;
                    }
                    return false;
                }
            """)
            if clicked:
                current_logger.info("Clicked using JavaScript approach.")
                return True
            else:
                current_logger.warning("JavaScript approach found no suitable link.")
        except Exception as js_error:
            current_logger.error(f"JavaScript approach failed: {js_error}")
        
        current_logger.error("All strategies to click the link have failed.")
        return False
        
    except Exception as e:
        current_logger.error(f"Error clicking licitacoes link: {e}")
        return False

async def setup_search_page(page: Page, current_logger: logging.Logger) -> bool:
    """Set up the search page (select year, handle toggles, etc.)."""
    try:
        # Wait for iframe and content to load (reduced timeout since navigation is already done)
        current_logger.info("Waiting for iframe content to load...")
        await page.wait_for_load_state('networkidle', timeout=30000)
        await page.wait_for_timeout(5000)  # Reduced from 10 seconds
        
        # Get the iframe
        frame_locator = page.frame_locator('#frameAplicacao')
        
        # Wait for the frame content to be available (reduced timeout)
        await frame_locator.locator('body').wait_for(state='attached', timeout=15000)
        current_logger.info("Iframe content is available.")

        # Step: Select Year 2025
        current_logger.info("Selecting year 2025...")
        year_radio_selector = 'label:has(input[name="sfsCjjNL"][dval="3"])'
        try:
            await frame_locator.locator(year_radio_selector).click(timeout=15000)
            await page.wait_for_timeout(2000)  # Reduced from 3 seconds
            current_logger.info("Year 2025 selected successfully.")
        except PlaywrightTimeoutError as year_error:
            current_logger.warning(f"Could not select year 2025: {year_error}")
            # Try alternative selector
            try:
                await frame_locator.locator('input[dval="3"]').click(timeout=8000)
                current_logger.info("Year 2025 selected using alternative selector.")
            except Exception as alt_year_error:
                current_logger.error(f"Failed to select year with all methods: {alt_year_error}")
                return False

        # Step: Handle dimension toggles (optional, faster execution)
        current_logger.info("Attempting to handle dimension toggles...")
        toggle_texts = ["Finalidade", "Modalidade", "Data de Publicação do Edital"]
        for toggle_text in toggle_texts:
            try:
                # Try to click each toggle, but don't fail if it doesn't work (reduced timeout)
                await frame_locator.locator(f'text="{toggle_text}"').first.click(timeout=2000)
                await page.wait_for_timeout(300)  # Much shorter wait
            except Exception:
                pass  # Ignore toggle errors as they're optional
        
        current_logger.info("Search page setup completed.")
        return True
        
    except Exception as e:
        current_logger.error(f"Error setting up search page: {e}")
        return False

# --- Main Processing Functions ---
async def process_keyword_search(
    page: Page, 
    context: BrowserContext, 
    keyword: str, 
    output_dirs: Dict[str, Path],
    processed_list: List[str],
    current_logger: logging.Logger
) -> List[Dict[str, str]]:
    """
    Process a single keyword search and return list of processed tenders.
    """
    processed_tenders = []
    current_logger.info(f"===== Starting processing for keyword: '{keyword}' =====")
    
    try:
        # Step 1: Navigate to main page
        if not await navigate_to_main_page(page, current_logger):
            current_logger.error(f"Failed to navigate to main page for keyword '{keyword}'")
            return processed_tenders

        # Step 2: Click the licitações link
        if not await click_licitacoes_link(page, current_logger):
            current_logger.error(f"Failed to click licitações link for keyword '{keyword}'")
            return processed_tenders

        # Step 3: Set up the search page
        if not await setup_search_page(page, current_logger):
            current_logger.error(f"Failed to set up search page for keyword '{keyword}'")
            return processed_tenders

        # Get the iframe for subsequent operations
        frame_locator = page.frame_locator('#frameAplicacao')

        # Step 4: Click Objeto Header and Search
        current_logger.info("Setting up search...")
        try:
            # Click Objeto header
            objeto_header_selector = "th[tid='st.header.search'][aria-label*='Objeto column']"
            await frame_locator.locator(objeto_header_selector).click(timeout=15000)
            await page.wait_for_timeout(1000)
            current_logger.info("Clicked 'Objeto' header.")

            # Type keyword and search
            current_logger.info(f"Searching for keyword '{keyword}'...")
            objeto_search_input_selector = "input[data-testid='search-input-field']"
            search_input = frame_locator.locator(objeto_search_input_selector)
            await search_input.wait_for(state='visible', timeout=20000)
            await search_input.focus()
            await search_input.clear()  # Clear any existing content
            await search_input.fill(keyword)
            await page.wait_for_timeout(2000)
            await search_input.press('Enter')
            await page.wait_for_timeout(3000)  # Wait for search results
            current_logger.info(f"Search completed for '{keyword}'.")

        except Exception as search_error:
            current_logger.error(f"Error during search setup for '{keyword}': {search_error}")
            return processed_tenders

        # Step 5: Process Results with validation
        current_logger.info(f"Processing search results for '{keyword}'...")
        main_link_selector = "a[qva-activate^='openUrl']"
        
        try:
            # Wait for results to load and table to update
            await page.wait_for_timeout(5000)
            
            # Check if the table actually updated with new results
            current_logger.info(f"Validating search results for keyword '{keyword}'...")
            
            # First, check if there are any results at all
            links = frame_locator.locator(main_link_selector)
            count = await links.count()
            current_logger.info(f"Found {count} potential link(s) for '{keyword}'.")
            
            if count == 0:
                current_logger.info(f"No results found for keyword '{keyword}'.")
                return processed_tenders
            
            # Validate that the results actually match our search keyword
            valid_results = []
            for i in range(count):
                link = links.nth(i)
                try:
                    # Get the row content to check if it contains our keyword
                    row_element = link.locator('xpath=./ancestor::tr')
                    row_text = (await row_element.text_content() or '').lower()
                    
                    # Check if this result actually contains our keyword
                    if keyword.lower() in row_text:
                        # Extract processo number for additional validation
                        processo_element = link.locator('xpath=./ancestor::td/preceding-sibling::td[1]//span')
                        processo_number = (await processo_element.text_content() or '').strip()
                        
                        if processo_number:
                            valid_results.append({
                                'link': link,
                                'processo_number': processo_number,
                                'index': i
                            })
                            current_logger.info(f"Valid result {len(valid_results)}: {processo_number} contains '{keyword}'")
                        else:
                            current_logger.warning(f"Link {i+1} has no processo number, skipping")
                    else:
                        current_logger.info(f"Link {i+1} row text doesn't contain '{keyword}', skipping stale result")
                        
                except Exception as validation_error:
                    current_logger.warning(f"Error validating link {i+1}: {validation_error}")
                    continue
            
            if not valid_results:
                current_logger.info(f"No valid results found for keyword '{keyword}' after validation. All results appear to be stale.")
                return processed_tenders
            
            current_logger.info(f"Found {len(valid_results)} valid result(s) for '{keyword}' after validation.")

            # Process only the validated results
            for result_info in valid_results:
                link = result_info['link']
                processo_number = result_info['processo_number']
                result_index = result_info['index']
                
                if processo_number in processed_list:
                    current_logger.info(f"Skipping already processed Processo: {processo_number}")
                    continue

                current_logger.info(f"Processing validated result {result_index + 1} for Processo {processo_number}...")
                all_downloads_successful = True
                downloaded_file_paths = []
                new_page = None

                try:
                    # Click link and wait for new page
                    async with context.expect_page(timeout=30000) as new_page_info:
                        await link.click(timeout=15000)
                    new_page = await new_page_info.value

                    current_logger.info(f"  New page opened: {new_page.url}")
                    await new_page.wait_for_load_state('domcontentloaded', timeout=40000)
                    
                    # Wait for the file list to be visible
                    try:
                        await new_page.locator("div.z-listbox-body").wait_for(state='visible', timeout=20000)
                    except PlaywrightTimeoutError:
                        current_logger.warning("Listbox body not found, trying alternative selector...")
                        await new_page.wait_for_timeout(5000)

                    # Find files to download
                    file_selector = "tr.z-listitem > td.z-listcell:nth-of-type(2) > div.z-listcell-content"
                    file_elements = new_page.locator(file_selector)
                    file_count = await file_elements.count()
                    current_logger.info(f"  Found {file_count} file(s).")

                    if file_count == 0:
                        current_logger.info(f"  No files to download for {processo_number}.")
                        all_downloads_successful = True
                    else:
                        # Download each file
                        for j in range(file_count):
                            file_element = file_elements.nth(j)
                            file_name = (await file_element.text_content() or 'unknown_file').strip()
                            current_logger.info(f"    Downloading File {j + 1}: {file_name}")
                            
                            try:
                                async with new_page.expect_download(timeout=60000) as download_info:
                                    await file_element.click()
                                download = await download_info.value
                                
                                # FIXED: Use suggested_filename as property, not method
                                suggested_filename = download.suggested_filename or f"download_{j}.bin"
                                safe_filename = clean_filename(suggested_filename)
                                save_path = output_dirs['downloads'] / safe_filename
                                
                                # Ensure unique filename
                                counter = 1
                                original_save_path = save_path
                                while save_path.exists():
                                    name_parts = original_save_path.stem, original_save_path.suffix
                                    save_path = original_save_path.with_name(f"{name_parts[0]}_{counter}{name_parts[1]}")
                                    counter += 1
                                
                                await download.save_as(save_path)
                                current_logger.info(f"      Saved: {save_path}")
                                downloaded_file_paths.append(str(save_path))
                                
                            except Exception as download_error:
                                current_logger.error(f"      ERROR downloading {file_name}: {download_error}")
                                all_downloads_successful = False
                            
                            await new_page.wait_for_timeout(1000)

                    # Create ZIP if downloads were successful
                    if all_downloads_successful and downloaded_file_paths:
                        safe_processo_number = sanitize_processo_number(processo_number)
                        zip_filename = f"Saneago_{safe_processo_number}.zip"
                        zip_file_path = output_dirs['archive'] / zip_filename
                        
                        if await create_zip_archive(downloaded_file_paths, zip_file_path, current_logger):
                            current_logger.info(f"  ZIP created: {zip_file_path}")
                            
                            # Clean up original files
                            for file_path in downloaded_file_paths:
                                try:
                                    file_path_obj = Path(file_path)
                                    if file_path_obj.exists():
                                        file_path_obj.unlink()
                                except Exception as del_error:
                                    current_logger.warning(f"Could not delete original file: {del_error}")
                            
                            # Add to processed list
                            if processo_number not in processed_list:
                                processed_list.append(processo_number)
                            
                            # Add to processed tenders for return
                            processed_tenders.append({
                                "tender_id": processo_number,
                                "title": f"SANEAGO - {keyword} - {processo_number}",
                                "downloaded_zip_path": str(zip_file_path),
                                "source_url": new_page.url if new_page else DEFAULT_TARGET_URL
                            })
                        else:
                            current_logger.error(f"  Failed to create ZIP for {processo_number}")
                    
                    elif downloaded_file_paths and not all_downloads_successful:
                        current_logger.warning(f"  Some downloads failed for {processo_number}, skipping ZIP creation.")
                    
                    elif file_count == 0:
                        current_logger.info(f"  No files found for {processo_number}, marking as processed anyway.")
                        if processo_number not in processed_list:
                            processed_list.append(processo_number)

                except Exception as link_processing_error:
                    current_logger.error(f"Error processing link for {processo_number}: {link_processing_error}")
                finally:
                    # Always close the new page
                    if new_page and not new_page.is_closed():
                        try:
                            await new_page.close()
                            current_logger.debug(f"  Closed page for {processo_number}")
                        except Exception as close_error:
                            current_logger.warning(f"Error closing page: {close_error}")

                # Small delay between processing links
                await page.wait_for_timeout(1000)

        except Exception as results_error:
            current_logger.error(f"Error processing results for '{keyword}': {results_error}")

        current_logger.info(f"===== Finished processing for keyword: '{keyword}' =====")
        
    except Exception as keyword_error:
        current_logger.error(f"Critical error processing keyword '{keyword}': {keyword_error}", exc_info=True)
    
    return processed_tenders

async def _run_handler_async(
    company_id: str,
    output_dirs: Dict[str, Path],
    keywords: List[str],
    processed_file_path: Path,
    current_logger: logging.Logger,
    headless: bool = True
) -> Tuple[bool, List[Dict[str, str]], Optional[str]]:
    """
    Internal async function to run the Playwright-based handler.
    """
    browser = None
    all_processed_tenders = []
    overall_success = True
    error_message = None
    
    try:
        # Load processed list
        processed_list = load_processed_list(processed_file_path, current_logger)
        current_logger.info(f"Loaded {len(processed_list)} previously processed items.")
        
        # Initialize Playwright
        async with async_playwright() as playwright:
            current_logger.info("Initializing browser...")
            browser = await playwright.chromium.launch(
                headless=headless,
                args=['--start-maximized'] if not headless else [],
                slow_mo=50 if not headless else 0  # Only slow down if not headless
            )
            context = await browser.new_context(
                viewport=None,
                accept_downloads=True,
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            )
            page = await context.new_page()
            current_logger.info("Browser initialized successfully.")
            
            # Process each keyword
            for i, keyword in enumerate(keywords):
                try:
                    current_logger.info(f"Processing keyword {i+1}/{len(keywords)}: '{keyword}'")
                    
                    # For subsequent keywords, force a fresh start by navigating to a blank page first
                    if i > 0:
                        current_logger.info("Resetting page state for next keyword...")
                        await page.goto("about:blank", wait_until='domcontentloaded', timeout=10000)
                        await page.wait_for_timeout(1000)  # Brief pause to ensure clean state
                    
                    keyword_tenders = await process_keyword_search(
                        page, context, keyword, output_dirs, processed_list, current_logger
                    )
                    all_processed_tenders.extend(keyword_tenders)
                    
                    # Save processed list after each keyword
                    save_processed_list(processed_file_path, processed_list, current_logger)
                    
                    # Brief pause between keywords (except for the last one)
                    if i < len(keywords) - 1:
                        current_logger.info("Waiting 2 seconds before processing next keyword...")
                        await page.wait_for_timeout(2000)
                    
                except Exception as keyword_error:
                    current_logger.error(f"Error processing keyword '{keyword}': {keyword_error}", exc_info=True)
                    # Try to reset page state before continuing to next keyword
                    try:
                        await page.goto("about:blank", wait_until='domcontentloaded', timeout=5000)
                        await page.wait_for_timeout(1000)
                    except Exception:
                        pass  # If reset fails, continue anyway
                    continue
            
            current_logger.info(f"Automation completed. Processed {len(all_processed_tenders)} tenders total.")
    
    except Exception as main_error:
        current_logger.error(f"Critical error in handler: {main_error}", exc_info=True)
        overall_success = False
        error_message = f"Critical error: {main_error}"
    finally:
        if browser:
            current_logger.info("Closing browser...")
            try:
                await browser.close()
            except Exception as close_error:
                current_logger.warning(f"Error closing browser: {close_error}")
    
    return overall_success, all_processed_tenders, error_message

def run_handler(
    company_id: str,
    output_dir: str,
    keywords: List[str] = None,
    notion_database_id: str = None,
    timeout: int = 1800,
    headless: bool = True  # Default to headless for production
) -> Dict[str, Any]:
    """
    Main entry point for the SANEAGO download handler.
    """
    global logger
    logger = setup_logging(output_dir, company_id, HANDLER_NAME)
    
    logger.info(f"=== Starting SANEAGO Handler for Company ID: {company_id} ===")
    logger.info(f"Output directory: {output_dir}")
    
    # Use default keywords if none provided
    if not keywords:
        keywords = DEFAULT_KEYWORDS
        logger.info(f"No keywords provided, using defaults: {keywords}")
    else:
        logger.info(f"Using provided keywords: {keywords}")
    
    # Initialize output structure
    result = {
        "success": False,
        "company_id": company_id,
        "new_tenders_processed": [],
        "error_message": None
    }
    
    try:
        # Set up output directories
        output_dirs = setup_output_dirs(output_dir, logger)
        
        # Set up state file
        state_file_name = STATE_FILE_NAME_TEMPLATE.format(company_id.lower())
        processed_file_path = output_dirs['base'] / state_file_name
        
        # Run the async handler and get results
        success, processed_tenders, error_message = asyncio.run(
            _run_handler_async(
                company_id=company_id,
                output_dirs=output_dirs,
                keywords=keywords,
                processed_file_path=processed_file_path,
                current_logger=logger,
                headless=headless
            )
        )
        
        # Update result with the async handler output
        result["success"] = success
        result["new_tenders_processed"] = processed_tenders
        result["error_message"] = error_message
        
    except Exception as e:
        logger.exception(f"Critical error in run_handler: {e}")
        result["success"] = False
        result["error_message"] = f"Critical handler error: {e}"
    
    if result["success"]:
        logger.info(f"SANEAGO Handler completed successfully. Processed {len(result['new_tenders_processed'])} tenders.")
    else:
        logger.error(f"SANEAGO Handler failed. Error: {result['error_message']}")
    
    logger.info(f"=== Finished SANEAGO Handler for Company ID: {company_id} ===")
    
    return result

# --- CLI Execution (for testing) ---
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description=f"{HANDLER_NAME} - Fixed Python/Playwright Version")
    parser.add_argument("--company-id", required=True, help="Company ID for logging and context.")
    parser.add_argument("--output-dir", required=True, help="Base directory for all outputs.")
    parser.add_argument("--timeout", type=int, default=1800, help="Timeout in seconds (default: 1800s / 30min).")
    parser.add_argument("--keywords", nargs="*", help="Keywords for filtering (uses defaults if not provided)")
    parser.add_argument("--notion-db-id", help="Notion Database ID (not used by this handler)")
    parser.add_argument("--headless", action="store_true", help="Run browser in headless mode (default: visible)")
    
    args = parser.parse_args()
    
    # Initialize a basic logger for CLI execution
    logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')
    logger = logging.getLogger(f"{HANDLER_NAME}_CLI")

    handler_result = run_handler(
        company_id=args.company_id,
        output_dir=args.output_dir,
        keywords=args.keywords,
        notion_database_id=args.notion_db_id,
        timeout=args.timeout,
        headless=args.headless
    )
    
    # Print JSON result to stdout for orchestration or capture
    print(json.dumps(handler_result, indent=2))
    
    sys.exit(0 if handler_result["success"] else 1)