#!/usr/bin/env python3
"""
SANEAGO Download Handler for Procurement Download System (Refactored)

This handler automates the download of procurement documents from SANEAGO's
procurement portal using Playwright browser automation.

Refactored to use shared utilities from handlers.handler_utils while
maintaining all site-specific navigation and scraping logic.

Site Characteristics:
    - Angular SPA with hash-based routing (#/fornecedores)
    - Procurement listing embedded in iframe (#frameAplicacao)
    - Year selection via radio buttons with custom attributes
    - Dimension toggles for filtering results
    - Downloads open in new browser tabs
"""

import sys
import json
import asyncio
from pathlib import Path
from typing import Dict, List, Optional, Any, Tuple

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

# Import shared utilities from handler_utils
from handlers.handler_utils import (
    setup_handler_logging,
    setup_output_directories,
    StateManager,
    clean_filename,
    sanitize_processo_id,
    create_zip_archive,
    build_handler_response,
)

# =============================================================================
# Handler Constants
# =============================================================================

HANDLER_NAME = "SANEAGO"
DEFAULT_TARGET_URL = "https://www.saneago.com.br/#/fornecedores"
DEFAULT_KEYWORDS = ['tubo', 'polietileno', 'PEAD', 'polimero', 'PAM', 'hidrômetro', 'medidor']

# Module-level logger (initialized in run_handler)
logger = None


# =============================================================================
# Site-Specific Navigation Functions
# =============================================================================

async def navigate_to_main_page(page: Page) -> bool:
    """Navigate to main page and ensure it's fully loaded."""
    try:
        logger.info(f"Navigating to main page: {DEFAULT_TARGET_URL}")
        await page.goto(DEFAULT_TARGET_URL, wait_until='networkidle', timeout=60000)

        # Wait for the main content to be available
        await page.wait_for_timeout(3000)
        logger.info("Main page loaded successfully.")
        return True
    except Exception as e:
        logger.error(f"Error navigating to main page: {e}")
        return False


async def click_licitacoes_link(page: Page) -> bool:
    """
    Click the 'Consulta de Licitações em Andamento' link.

    Uses multiple fallback strategies to handle dynamic Angular content.
    """
    try:
        logger.info("Attempting to click 'Consulta de Licitações em Andamento'...")

        # Strategy 1: Full text match
        try:
            await page.locator('text="Consulta de Licitações em Andamento"').click(timeout=5000)
            logger.info("Clicked using full text match.")
            return True
        except PlaywrightTimeoutError:
            logger.debug("Full text match failed, trying partial match...")

        # Strategy 2: Partial text match
        try:
            await page.locator('text="Licitações em Andamento"').click(timeout=5000)
            logger.info("Clicked using partial text match.")
            return True
        except PlaywrightTimeoutError:
            logger.debug("Partial text match failed, trying link selector...")

        # Strategy 3: Link selector with text content
        try:
            await page.locator('a:has-text("Licitações")').click(timeout=5000)
            logger.info("Clicked using link selector with text content.")
            return True
        except PlaywrightTimeoutError:
            logger.debug("Link selector failed, trying JavaScript approach...")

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
                logger.info("Clicked using JavaScript approach.")
                return True
            else:
                logger.warning("JavaScript approach found no suitable link.")
        except Exception as js_error:
            logger.error(f"JavaScript approach failed: {js_error}")

        logger.error("All strategies to click the link have failed.")
        return False

    except Exception as e:
        logger.error(f"Error clicking licitacoes link: {e}")
        return False


async def setup_search_page(page: Page) -> bool:
    """
    Set up the search page (select year, handle toggles, etc.).

    The SANEAGO portal uses an iframe for the procurement listing with
    custom attribute-based radio buttons for year selection.
    """
    try:
        # Wait for iframe and content to load
        logger.info("Waiting for iframe content to load...")
        await page.wait_for_load_state('networkidle', timeout=30000)
        await page.wait_for_timeout(5000)

        # Get the iframe
        frame_locator = page.frame_locator('#frameAplicacao')

        # Wait for the frame content to be available
        await frame_locator.locator('body').wait_for(state='attached', timeout=15000)
        logger.info("Iframe content is available.")

        # Select Year 2025 using custom attribute selector
        logger.info("Selecting year 2025...")
        year_radio_selector = 'label:has(input[name="sfsCjjNL"][dval="3"])'
        try:
            await frame_locator.locator(year_radio_selector).click(timeout=15000)
            await page.wait_for_timeout(2000)
            logger.info("Year 2025 selected successfully.")
        except PlaywrightTimeoutError as year_error:
            logger.warning(f"Could not select year 2025 with primary selector: {year_error}")
            # Try alternative selector
            try:
                await frame_locator.locator('input[dval="3"]').click(timeout=8000)
                logger.info("Year 2025 selected using alternative selector.")
            except Exception as alt_year_error:
                logger.error(f"Failed to select year with all methods: {alt_year_error}")
                return False

        # Handle dimension toggles (optional, for filtering)
        logger.info("Attempting to handle dimension toggles...")
        toggle_texts = ["Finalidade", "Modalidade", "Data de Publicação do Edital"]
        for toggle_text in toggle_texts:
            try:
                await frame_locator.locator(f'text="{toggle_text}"').first.click(timeout=2000)
                await page.wait_for_timeout(300)
            except Exception:
                pass  # Ignore toggle errors as they're optional

        logger.info("Search page setup completed.")
        return True

    except Exception as e:
        logger.error(f"Error setting up search page: {e}")
        return False


# =============================================================================
# Main Processing Functions
# =============================================================================

async def process_keyword_search(
    page: Page,
    context: BrowserContext,
    keyword: str,
    output_dirs: Dict[str, Path],
    state_manager: StateManager,
) -> List[Dict[str, str]]:
    """
    Process a single keyword search and return list of processed tenders.

    This function handles the complete workflow for one keyword:
    1. Navigate to main page
    2. Click licitações link
    3. Set up search page (year, toggles)
    4. Search for keyword in 'Objeto' column
    5. Validate and process matching results
    6. Download files and create ZIP archives
    """
    processed_tenders = []
    logger.info(f"===== Starting processing for keyword: '{keyword}' =====")

    try:
        # Step 1: Navigate to main page
        if not await navigate_to_main_page(page):
            logger.error(f"Failed to navigate to main page for keyword '{keyword}'")
            return processed_tenders

        # Step 2: Click the licitações link
        if not await click_licitacoes_link(page):
            logger.error(f"Failed to click licitações link for keyword '{keyword}'")
            return processed_tenders

        # Step 3: Set up the search page
        if not await setup_search_page(page):
            logger.error(f"Failed to set up search page for keyword '{keyword}'")
            return processed_tenders

        # Get the iframe for subsequent operations
        frame_locator = page.frame_locator('#frameAplicacao')

        # Step 4: Click Objeto Header and Search
        logger.info("Setting up search...")
        try:
            # Click Objeto header to enable search
            objeto_header_selector = "th[tid='st.header.search'][aria-label*='Objeto column']"
            await frame_locator.locator(objeto_header_selector).click(timeout=15000)
            await page.wait_for_timeout(1000)
            logger.info("Clicked 'Objeto' header.")

            # Type keyword and search
            logger.info(f"Searching for keyword '{keyword}'...")
            objeto_search_input_selector = "input[data-testid='search-input-field']"
            search_input = frame_locator.locator(objeto_search_input_selector)
            await search_input.wait_for(state='visible', timeout=20000)
            await search_input.focus()
            await search_input.clear()
            await search_input.fill(keyword)
            await page.wait_for_timeout(2000)
            await search_input.press('Enter')
            await page.wait_for_timeout(3000)  # Wait for search results
            logger.info(f"Search completed for '{keyword}'.")

        except Exception as search_error:
            logger.error(f"Error during search setup for '{keyword}': {search_error}")
            return processed_tenders

        # Step 5: Process Results with validation
        logger.info(f"Processing search results for '{keyword}'...")
        main_link_selector = "a[qva-activate^='openUrl']"

        try:
            # Wait for results to load
            await page.wait_for_timeout(5000)

            logger.info(f"Validating search results for keyword '{keyword}'...")

            # Check if there are any results
            links = frame_locator.locator(main_link_selector)
            count = await links.count()
            logger.info(f"Found {count} potential link(s) for '{keyword}'.")

            if count == 0:
                logger.info(f"No results found for keyword '{keyword}'.")
                return processed_tenders

            # Validate that results actually match our search keyword
            valid_results = []
            for i in range(count):
                link = links.nth(i)
                try:
                    # Get the row content to check if it contains our keyword
                    row_element = link.locator('xpath=./ancestor::tr')
                    row_text = (await row_element.text_content() or '').lower()

                    # Check if this result actually contains our keyword
                    if keyword.lower() in row_text:
                        # Extract processo number
                        processo_element = link.locator('xpath=./ancestor::td/preceding-sibling::td[1]//span')
                        processo_number = (await processo_element.text_content() or '').strip()

                        if processo_number:
                            valid_results.append({
                                'link': link,
                                'processo_number': processo_number,
                                'index': i
                            })
                            logger.info(f"Valid result {len(valid_results)}: {processo_number} contains '{keyword}'")
                        else:
                            logger.warning(f"Link {i+1} has no processo number, skipping")
                    else:
                        logger.debug(f"Link {i+1} row text doesn't contain '{keyword}', skipping stale result")

                except Exception as validation_error:
                    logger.warning(f"Error validating link {i+1}: {validation_error}")
                    continue

            if not valid_results:
                logger.info(f"No valid results found for keyword '{keyword}' after validation.")
                return processed_tenders

            logger.info(f"Found {len(valid_results)} valid result(s) for '{keyword}' after validation.")

            # Process only the validated results
            for result_info in valid_results:
                link = result_info['link']
                processo_number = result_info['processo_number']
                result_index = result_info['index']

                # Skip if already processed
                if state_manager.is_processed(processo_number):
                    logger.info(f"Skipping already processed Processo: {processo_number}")
                    continue

                logger.info(f"Processing validated result {result_index + 1} for Processo {processo_number}...")
                all_downloads_successful = True
                downloaded_file_paths = []
                new_page = None

                try:
                    # Click link and wait for new page
                    async with context.expect_page(timeout=30000) as new_page_info:
                        await link.click(timeout=15000)
                    new_page = await new_page_info.value

                    logger.info(f"  New page opened: {new_page.url}")
                    await new_page.wait_for_load_state('domcontentloaded', timeout=40000)

                    # Wait for the file list to be visible
                    try:
                        await new_page.locator("div.z-listbox-body").wait_for(state='visible', timeout=20000)
                    except PlaywrightTimeoutError:
                        logger.warning("Listbox body not found, trying alternative selector...")
                        await new_page.wait_for_timeout(5000)

                    # Find files to download
                    file_selector = "tr.z-listitem > td.z-listcell:nth-of-type(2) > div.z-listcell-content"
                    file_elements = new_page.locator(file_selector)
                    file_count = await file_elements.count()
                    logger.info(f"  Found {file_count} file(s).")

                    if file_count == 0:
                        logger.info(f"  No files to download for {processo_number}.")
                        all_downloads_successful = True
                    else:
                        # Download each file
                        for j in range(file_count):
                            file_element = file_elements.nth(j)
                            file_name = (await file_element.text_content() or 'unknown_file').strip()
                            logger.info(f"    Downloading File {j + 1}: {file_name}")

                            try:
                                async with new_page.expect_download(timeout=60000) as download_info:
                                    await file_element.click()
                                download = await download_info.value

                                # Use suggested_filename property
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
                                logger.info(f"      Saved: {save_path}")
                                downloaded_file_paths.append(str(save_path))

                            except Exception as download_error:
                                logger.error(f"      ERROR downloading {file_name}: {download_error}")
                                all_downloads_successful = False

                            await new_page.wait_for_timeout(1000)

                    # Create ZIP if downloads were successful
                    if all_downloads_successful and downloaded_file_paths:
                        safe_processo_number = sanitize_processo_id(processo_number)
                        zip_filename = f"SANEAGO_{safe_processo_number}.zip"
                        zip_file_path = output_dirs['archive'] / zip_filename

                        if create_zip_archive(downloaded_file_paths, zip_file_path, logger):
                            logger.info(f"  ZIP created: {zip_file_path}")

                            # Clean up original files
                            for file_path in downloaded_file_paths:
                                try:
                                    file_path_obj = Path(file_path)
                                    if file_path_obj.exists():
                                        file_path_obj.unlink()
                                except Exception as del_error:
                                    logger.warning(f"Could not delete original file: {del_error}")

                            # Mark as processed
                            state_manager.mark_processed(processo_number)

                            # Add to processed tenders for return
                            processed_tenders.append({
                                "tender_id": processo_number,
                                "title": f"SANEAGO - {keyword} - {processo_number}",
                                "downloaded_zip_path": str(zip_file_path),
                                "source_url": new_page.url if new_page else DEFAULT_TARGET_URL
                            })
                        else:
                            logger.error(f"  Failed to create ZIP for {processo_number}")

                    elif downloaded_file_paths and not all_downloads_successful:
                        logger.warning(f"  Some downloads failed for {processo_number}, skipping ZIP creation.")

                    elif file_count == 0:
                        logger.info(f"  No files found for {processo_number}, marking as processed anyway.")
                        state_manager.mark_processed(processo_number)

                except Exception as link_processing_error:
                    logger.error(f"Error processing link for {processo_number}: {link_processing_error}")
                finally:
                    # Always close the new page
                    if new_page and not new_page.is_closed():
                        try:
                            await new_page.close()
                            logger.debug(f"  Closed page for {processo_number}")
                        except Exception as close_error:
                            logger.warning(f"Error closing page: {close_error}")

                # Small delay between processing links
                await page.wait_for_timeout(1000)

        except Exception as results_error:
            logger.error(f"Error processing results for '{keyword}': {results_error}")

        logger.info(f"===== Finished processing for keyword: '{keyword}' =====")

    except Exception as keyword_error:
        logger.error(f"Critical error processing keyword '{keyword}': {keyword_error}", exc_info=True)

    return processed_tenders


async def _run_handler_async(
    company_id: str,
    output_dirs: Dict[str, Path],
    keywords: List[str],
    state_manager: StateManager,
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
        logger.info(f"Starting with {state_manager.count} previously processed items.")

        # Initialize Playwright
        async with async_playwright() as playwright:
            logger.info("Initializing browser...")
            browser = await playwright.chromium.launch(
                headless=headless,
                args=['--start-maximized'] if not headless else [],
                slow_mo=50 if not headless else 0
            )
            context = await browser.new_context(
                viewport=None,
                accept_downloads=True,
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36"
            )
            page = await context.new_page()
            logger.info("Browser initialized successfully.")

            # Process each keyword
            for i, keyword in enumerate(keywords):
                try:
                    logger.info(f"Processing keyword {i+1}/{len(keywords)}: '{keyword}'")

                    # For subsequent keywords, reset page state
                    if i > 0:
                        logger.info("Resetting page state for next keyword...")
                        await page.goto("about:blank", wait_until='domcontentloaded', timeout=10000)
                        await page.wait_for_timeout(1000)

                    keyword_tenders = await process_keyword_search(
                        page, context, keyword, output_dirs, state_manager
                    )
                    all_processed_tenders.extend(keyword_tenders)

                    # Brief pause between keywords (except for the last one)
                    if i < len(keywords) - 1:
                        logger.info("Waiting 2 seconds before processing next keyword...")
                        await page.wait_for_timeout(2000)

                except Exception as keyword_error:
                    logger.error(f"Error processing keyword '{keyword}': {keyword_error}", exc_info=True)
                    # Try to reset page state before continuing
                    try:
                        await page.goto("about:blank", wait_until='domcontentloaded', timeout=5000)
                        await page.wait_for_timeout(1000)
                    except Exception:
                        pass
                    continue

            logger.info(f"Automation completed. Processed {len(all_processed_tenders)} tenders total.")

    except Exception as main_error:
        logger.error(f"Critical error in handler: {main_error}", exc_info=True)
        overall_success = False
        error_message = f"Critical error: {main_error}"
    finally:
        if browser:
            logger.info("Closing browser...")
            try:
                await browser.close()
            except Exception as close_error:
                logger.warning(f"Error closing browser: {close_error}")

    return overall_success, all_processed_tenders, error_message


# =============================================================================
# Public Entry Point
# =============================================================================

def run_handler(
    company_id: str,
    output_dir: str,
    keywords: List[str],
    notion_database_id: Optional[str] = None
) -> Dict[str, Any]:
    """
    Main entry point for the SANEAGO download handler.

    Args:
        company_id: Company identifier for logging and state management
        output_dir: Base directory for all outputs (archives, logs, temp files)
        keywords: List of keywords to search for in procurement listings
        notion_database_id: Notion database ID (passed through but not used directly)

    Returns:
        Standardized result dictionary with success status and processed tenders
    """
    global logger

    # Initialize logging using shared utility
    logger = setup_handler_logging(output_dir, HANDLER_NAME, company_id)

    logger.info(f"=== Starting SANEAGO Handler for Company ID: {company_id} ===")
    logger.info(f"Output directory: {output_dir}")
    logger.info(f"Keywords: {keywords}")

    try:
        # Set up output directories using shared utility
        output_dirs = setup_output_directories(output_dir, logger)

        # Initialize state manager for tracking processed items
        state_manager = StateManager(
            output_dir=output_dirs['base'],
            company_id=company_id,
            logger=logger
        )

        # Run the async handler
        success, processed_tenders, error_message = asyncio.run(
            _run_handler_async(
                company_id=company_id,
                output_dirs=output_dirs,
                keywords=keywords,
                state_manager=state_manager,
                headless=True
            )
        )

        # Build and return response using shared utility
        result = build_handler_response(
            success=success,
            company_id=company_id,
            processed_tenders=processed_tenders,
            error_message=error_message
        )

    except Exception as e:
        logger.exception(f"Critical error in run_handler: {e}")
        result = build_handler_response(
            success=False,
            company_id=company_id,
            processed_tenders=[],
            error_message=f"Critical handler error: {e}"
        )

    if result["success"]:
        logger.info(f"SANEAGO Handler completed successfully. Processed {len(result['new_tenders_processed'])} tenders.")
    else:
        logger.error(f"SANEAGO Handler failed. Error: {result['error_message']}")

    logger.info(f"=== Finished SANEAGO Handler for Company ID: {company_id} ===")

    return result


# =============================================================================
# CLI Entry Point
# =============================================================================

if __name__ == "__main__":
    import argparse
    import logging as stdlib_logging

    parser = argparse.ArgumentParser(description=f"{HANDLER_NAME} Handler - Refactored Version")
    parser.add_argument("--company-id", required=True, help="Company ID for logging and context.")
    parser.add_argument("--output-dir", required=True, help="Base directory for all outputs.")
    parser.add_argument("--keywords", nargs="*", default=DEFAULT_KEYWORDS, help="Keywords for filtering")
    parser.add_argument("--notion-db-id", help="Notion Database ID (not used by this handler)")

    args = parser.parse_args()

    # Initialize basic logging for CLI
    stdlib_logging.basicConfig(level=stdlib_logging.INFO, format='%(asctime)s - %(levelname)s - %(message)s')

    handler_result = run_handler(
        company_id=args.company_id,
        output_dir=args.output_dir,
        keywords=args.keywords or DEFAULT_KEYWORDS,
        notion_database_id=args.notion_db_id
    )

    # Print JSON result to stdout
    print(json.dumps(handler_result, indent=2))

    sys.exit(0 if handler_result["success"] else 1)
