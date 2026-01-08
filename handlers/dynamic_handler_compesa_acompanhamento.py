#!/usr/bin/env python3
"""
COMPESA ACOMPANHAMENTO Download Handler for Procurement Download System

This handler automates the search and download of bidding processes from Compesa's portal:
- Navigates to the target URL and enters the specified search keywords
- Selects the "ACOMPANHAMENTO" tab
- Filters by 2025 dates and searches specified keywords in the "OBJETO" field
- Downloads files for matching entries
- Creates ZIP archives for each downloaded file
- Tracks processed entries to avoid duplication

Usage:
    run_handler(company_id, output_dir, keywords, notion_database_id)

Returns:
    Dict with structure:
    {
        "success": bool,
        "company_id": str,
        "new_tenders_processed": [
            {
                "tender_id": str,
                "title": str,
                "downloaded_zip_path": str,
                "source_url": str
            }
        ],
        "error_message": Optional[str]
    }
"""

import os
import sys
import logging
import asyncio
import traceback
import zipfile
from pathlib import Path
from typing import Dict, List, Set, Optional, Any

# Import shared handler utilities
from handlers.handler_utils import (
    setup_handler_logging,
    setup_output_directories,
    StateManager,
    create_zip_archive,
    build_handler_response,
)

# Handler constants
HANDLER_NAME = "COMPESA_ACOMP"
DEFAULT_KEYWORDS = ['tubo', 'polietileno', 'PEAD', 'polimero', 'PAM', 'hidrômetro', 'medidor']

# Import Playwright components
try:
    from playwright.async_api import (
        async_playwright,
        Page,
        BrowserContext,
        TimeoutError as PlaywrightTimeoutError
    )
    import json
except ImportError:
    import json
    print(json.dumps({
        "success": False,
        "company_id": "COMPESA_ACOMPANHAMENTO",
        "new_tenders_processed": [],
        "error_message": "Playwright not installed. Run 'pip install playwright' and 'playwright install'"
    }))
    sys.exit(1)

class PolimeroSearchDownloader:
    """Handles searching for keyword biddings and downloads relevant documents from 2025 entries."""

    def __init__(self, company_id: str, output_dir: str, logger: logging.Logger):
        """
        Initialize the downloader with company ID and output directory.

        Args:
            company_id: Identifier for the company
            output_dir: Base directory for all outputs
            logger: Configured logger instance
        """
        self.company_id = company_id
        self.logger = logger

        # Setup directories using shared utility
        self.output_dirs = setup_output_directories(output_dir, logger)

        # Map to expected directory names
        self.output_base_dir = str(self.output_dirs['base'])
        self.download_dir = str(self.output_dirs['downloads'])
        self.debug_dir = str(self.output_dirs['debug'])
        self.logs_dir = str(self.output_dirs['logs'])
        self.archives_dir = str(self.output_dirs['archive'])

        # Setup state manager using shared utility
        self.state_manager = StateManager(
            output_dir=self.output_dirs['base'],
            company_id=company_id,
            state_key="processed_compesa_processos",
            logger=logger
        )

        # Target URL
        self.target_url = "https://portalscl.compesa.com.br:8743/webrunstudio/form.jsp?sys=SCL&action=openform&formID=7&align=0&mode=-1&goto=-1&filter=&scrolling=yes"

        self.logger.info(f"PolimeroSearchDownloader initialized for {company_id} with output dir: {output_dir}")
        self.logger.info(f"Target URL: {self.target_url}")

    async def setup_playwright(self):
        """Initialize Playwright browser."""
        self.logger.info("Setting up Playwright...")
        try:
            # Start Playwright
            playwright = await async_playwright().start()
            self.logger.info("Playwright instance started successfully")

            # Launch browser
            browser = await playwright.chromium.launch(
                headless=False,  # Set to False for visual debugging
                slow_mo=250
            )
            self.logger.info("Browser launched successfully")

            # Create browser context
            context = await browser.new_context(
                accept_downloads=True,
                viewport={"width": 1280, "height": 800}
            )
            context.set_default_timeout(60000)
            self.logger.info("Browser context created with 60s timeout")

            # Create page
            page = await context.new_page()
            self.logger.info("Page created successfully")

            self.logger.info("Playwright setup complete")
            return playwright, browser, context, page
        except Exception as e:
            self.logger.error(f"CRITICAL ERROR in setup_playwright: {e}")
            self.logger.error(traceback.format_exc())
            raise

    async def teardown_playwright(self, browser, playwright):
        """Clean up Playwright resources."""
        try:
            self.logger.info("Cleaning up Playwright resources...")
            if browser:
                await browser.close()
                self.logger.info("Browser closed")
            if playwright:
                await playwright.stop()
                self.logger.info("Playwright stopped")
        except Exception as e:
            self.logger.error(f"Error during Playwright teardown: {e}")
            self.logger.error(traceback.format_exc())
    async def process_keyword(self, keyword: str, context: BrowserContext, page: Page) -> List[Dict[str, Any]]:
        """
        Processes a single keyword: navigates, searches, identifies rows, and downloads files.

        Args:
            keyword: The keyword to search for
            context: Playwright browser context
            page: Playwright page

        Returns:
            List of dictionaries with processed tender information
        """
        self.logger.info(f"\n===== PROCESSING KEYWORD: {keyword} =====")
        processed_tenders = []
        try:
            # Step 1: Navigate to the bidding portal (for each keyword)
            self.logger.info(f"Step 1: Navigating to {self.target_url} for keyword '{keyword}'")
            await page.goto(self.target_url)
            await page.wait_for_load_state('networkidle')
            self.logger.info("Page loaded")

            # Step 2: Find the content frame...
            self.logger.info("Step 2: Finding the content frame...")
            content_frame = page.frame(name="mainform")
            if content_frame:
                self.logger.info('Found the content frame using name="mainform"')
            else:
                self.logger.warning('Could not find frame with name="mainform", falling back to searching by content')
                frames = page.frames
                self.logger.info(f"Found {len(frames)} frames")
                for frame in frames:
                    self.logger.debug(f"Checking frame URL: {frame.url}")
                    try:
                        # Check for a distinctive element within the frame
                        if await frame.locator('.HTMLTab:has-text("ACOMPANHAMENTO")').count() > 0:
                            content_frame = frame
                            self.logger.info('Found the content frame by searching for ACOMPANHAMENTO tab text')
                            break
                    except Exception as find_frame_err:
                        self.logger.debug(f"Error checking frame {frame.url}: {find_frame_err}")
                        continue

            if not content_frame:
                self.logger.error('Could not find a suitable content frame. Cannot proceed.')
                return processed_tenders

            # Step 3: Click on the ACOMPANHAMENTO tab...
            self.logger.info("Step 3: Clicking on ACOMPANHAMENTO tab...")
            acompanhamento_tab_selector = '.HTMLTab:has-text("ACOMPANHAMENTO")'
            try:
                await content_frame.locator(acompanhamento_tab_selector).click(timeout=10000)
                await page.wait_for_load_state('networkidle', timeout=15000)
                self.logger.info('Clicked on ACOMPANHAMENTO tab')
                await page.wait_for_timeout(3000)
            except Exception as e:
                self.logger.error(f"Failed to click ACOMPANHAMENTO tab: {e}")
                self.logger.error(traceback.format_exc())
                return processed_tenders

            # Step 4: Find and click the specific search field for 'OBJETO'
            self.logger.info("Step 4: Finding and clicking the search field for OBJETO...")
            search_field_selector = 'div#TAcomp_filtro_3 input[data-camposql="objeto"]'
            try:
                search_field = content_frame.locator(search_field_selector)
                await search_field.wait_for(state="visible", timeout=10000)
                await search_field.click(timeout=5000)
                self.logger.info('Search field clicked')
            except Exception as e:
                self.logger.error(f"Could not find or click the OBJETO search field: {e}")
                self.logger.error(traceback.format_exc())
                return processed_tenders

            # Step 5: Type the keyword in the search field
            self.logger.info(f'Step 5: Typing "{keyword}" in the search field...')
            await search_field.fill(keyword)
            await page.keyboard.press('Enter')
            self.logger.info('Waiting for search results to load...')
            try:
                await content_frame.locator('#TAcomp_corpo_2').wait_for(timeout=15000)
                await page.wait_for_timeout(5000)
                await page.wait_for_load_state('networkidle', timeout=10000)
                self.logger.info(f'Entered "{keyword}" and waited for results.')
            except PlaywrightTimeoutError:
                self.logger.warning(f"Timed out waiting for search results table body for keyword '{keyword}'.")
            except Exception as e:
                self.logger.error(f"Error waiting for search results: {e}")
                self.logger.error(traceback.format_exc())

            # Step 6: Locate rows and download files using selectors
            self.logger.info("Step 6: Locating table rows and processing entries from 2025...")
            table_body_selector = '#TAcomp_corpo_2'
            row_selector = f'{table_body_selector} div.HTMLTableBodyRow'

            try:
                await content_frame.wait_for_selector(table_body_selector, timeout=10000)
                rows = await content_frame.locator(row_selector).all()
                self.logger.info(f"Found {len(rows)} rows in the results table for keyword '{keyword}'.")

                if not rows:
                    self.logger.warning(f"No rows found in the table for keyword '{keyword}'.")
                    return processed_tenders

                for i, row in enumerate(rows):
                    licitacao_code = "N/A"
                    data_value = ""
                    objeto_value = ""

                    try:
                        cells = row.locator('div.HTMLTableBodyCell')

                        # Extract licitacao code (tender ID)
                        try:
                            licitacao_code_raw = await cells.nth(1).text_content(timeout=3000)
                            licitacao_code = licitacao_code_raw.strip() if licitacao_code_raw else "N/A"
                        except Exception as cell_err:
                            self.logger.warning(f"Row {i+1}: Could not extract Licitacao code: {cell_err}")
                            licitacao_code = "N/A"

                        # Extract date (to filter by 2025)
                        try:
                            data_value_raw = await cells.nth(3).text_content(timeout=3000)
                            data_value = data_value_raw.strip() if data_value_raw else ""
                        except Exception as cell_err:
                            self.logger.warning(f"Row {i+1} ({licitacao_code}): Could not extract Data value: {cell_err}")
                            data_value = ""

                        # Extract the tender title (objeto)
                        try:
                            objeto_value_raw = await cells.nth(2).text_content(timeout=3000)
                            objeto_value = objeto_value_raw.strip() if objeto_value_raw else "Unknown object"
                        except Exception as cell_err:
                            self.logger.warning(f"Row {i+1} ({licitacao_code}): Could not extract Objeto value: {cell_err}")
                            objeto_value = "Unknown object"

                        self.logger.debug(f"Row {i+1}: Licitacao='{licitacao_code}', Data='{data_value}', Objeto='{objeto_value}'")

                        # Skip if not 2025
                        if "2025" not in data_value:
                            self.logger.debug(f"Skipping row {i+1} ({licitacao_code}) - DATA field ('{data_value}') does not contain '2025'.")
                            continue

                        # Skip if invalid licitacao code
                        if licitacao_code == "N/A":
                            self.logger.warning(f"Skipping row {i+1} due to missing licitacao code after extraction attempt.")
                            continue

                        # Skip if already processed using StateManager
                        if self.state_manager.is_processed(licitacao_code):
                            self.logger.info(f"Skipping already processed licitacao: {licitacao_code}")
                            continue

                        self.logger.info(f"Processing matching 2025 entry: Licitacao={licitacao_code}, Data={data_value}, Objeto={objeto_value}")

                        # Prepare source URL (for tender info)
                        source_url = self.target_url  # Base URL as a fallback

                        # Find and click the green download arrow in the ANEXOS column
                        self.logger.info(f"Attempting download for {licitacao_code}")
                        download_successful = False
                        download_path = ""
                        zip_path = ""

                        try:
                            # The download button is in the first cell (ANEXOS column)
                            anexos_cell = cells.first

                            # Try multiple selectors for the green download arrow
                            download_selectors = [
                                'img[src*="download"]',
                                'img[src*="arrow"]',
                                'img[src*="seta"]',
                                'img[title*="Download"]',
                                'img[title*="Baixar"]',
                                'a img',
                                'button img',
                                'img[onclick]',
                                'a[onclick]',
                                'button[onclick]',
                                '.download',
                                '[onclick*="download"]',
                                '[onclick*="Download"]',
                                'img'  # fallback to any image in the cell
                            ]

                            download_element = None
                            used_selector = None

                            # Try each selector until we find a clickable element
                            for selector in download_selectors:
                                try:
                                    potential_elements = anexos_cell.locator(selector)
                                    element_count = await potential_elements.count()

                                    if element_count > 0:
                                        self.logger.debug(f"Found {element_count} element(s) with selector '{selector}' for {licitacao_code}")

                                        # Try to get element attributes for debugging
                                        first_element = potential_elements.first
                                        try:
                                            src = await first_element.get_attribute('src', timeout=1000)
                                            onclick = await first_element.get_attribute('onclick', timeout=1000)
                                            title = await first_element.get_attribute('title', timeout=1000)
                                            tag_name = await first_element.evaluate('el => el.tagName', timeout=1000)
                                            self.logger.debug(f"Element info - Tag: {tag_name}, Src: {src}, Onclick: {onclick}, Title: {title}")
                                        except:
                                            pass

                                        download_element = first_element
                                        used_selector = selector
                                        break

                                except Exception as selector_err:
                                    self.logger.debug(f"Selector '{selector}' failed: {selector_err}")
                                    continue

                            if not download_element:
                                self.logger.error(f"Could not find download button in ANEXOS cell for {licitacao_code}")

                                # Save HTML for debugging
                                try:
                                    cell_html = await anexos_cell.inner_html()
                                    debug_filename = f"debug_anexos_cell_{licitacao_code.replace('/', '_')}.html"
                                    debug_filepath = os.path.join(self.debug_dir, debug_filename)
                                    with open(debug_filepath, 'w', encoding='utf-8') as f:
                                        f.write(cell_html)
                                    self.logger.info(f"Saved ANEXOS cell HTML for debugging: {debug_filepath}")
                                except Exception as debug_err:
                                    self.logger.warning(f"Could not save debug HTML: {debug_err}")

                                continue

                            self.logger.info(f"Found download element using selector '{used_selector}' for {licitacao_code}")

                            # Attempt the download
                            async with content_frame.page.expect_download(timeout=30000) as download_info:
                                await download_element.click(timeout=10000)
                                self.logger.info(f"Download button clicked for {licitacao_code}")

                            download = await download_info.value
                            sanitized_code = "".join(c if c.isalnum() or c in '-_' else '_' for c in licitacao_code)
                            temp_filename = f"{keyword.replace(' ', '_')}-{sanitized_code}.zip"

                            # Temporary download path
                            temp_download_path = os.path.join(self.download_dir, temp_filename)
                            os.makedirs(os.path.dirname(temp_download_path), exist_ok=True)

                            self.logger.info(f"Saving download for {licitacao_code} to: {temp_download_path}")
                            await download.save_as(temp_download_path)
                            self.logger.info(f"File saved: {temp_download_path}")

                            # Create the final ZIP archive path
                            zip_filename = f"COMPESA_ACOMPANHAMENTO_{sanitized_code}.zip"
                            zip_path = os.path.join(self.archives_dir, zip_filename)

                            # Create ZIP archive using shared utility
                            if create_zip_archive([temp_download_path], zip_path, self.logger):
                                self.logger.info(f"ZIP archive created: {zip_path}")
                                download_successful = True
                                download_path = temp_download_path

                                # Mark as processed using StateManager
                                self.state_manager.mark_processed(licitacao_code)

                                # Add tender information to results
                                processed_tenders.append({
                                    "tender_id": licitacao_code,
                                    "title": objeto_value,
                                    "downloaded_zip_path": zip_path,
                                    "source_url": source_url
                                })

                        except Exception as download_err:
                            self.logger.error(f"Error downloading for licitacao {licitacao_code}: {download_err}")
                            self.logger.error(traceback.format_exc())

                    except Exception as row_err:
                        self.logger.error(f"Error processing row {i+1} ({licitacao_code}): {row_err}")
                        self.logger.error(traceback.format_exc())

                self.logger.info(f"Finished processing {len(rows)} rows for keyword '{keyword}'. Successfully processed {len(processed_tenders)} tenders.")

            except PlaywrightTimeoutError as pte_table:
                self.logger.error(f"Timed out waiting for table elements for keyword '{keyword}': {pte_table}")
            except Exception as e_table:
                self.logger.error(f"Error locating or iterating through table rows for keyword '{keyword}': {e_table}")
                self.logger.error(traceback.format_exc())

            self.logger.info(f"===== FINISHED PROCESSING KEYWORD: {keyword} =====")
            return processed_tenders

        except Exception as e:
            self.logger.error(f"CRITICAL ERROR processing keyword '{keyword}': {e}")
            self.logger.error(traceback.format_exc())
            return processed_tenders
            
    async def process_all_keywords(self, keywords: List[str]) -> List[Dict[str, Any]]:
        """
        Process all keywords and collect tender information.

        Args:
            keywords: List of keywords to search for

        Returns:
            List of dictionaries with processed tender information
        """
        all_processed_tenders = []

        try:
            playwright, browser, context, page = await self.setup_playwright()

            try:
                for keyword in keywords:
                    keyword_results = await self.process_keyword(keyword, context, page)
                    all_processed_tenders.extend(keyword_results)
            finally:
                if browser:
                    await self.teardown_playwright(browser, playwright)

        except Exception as e:
            self.logger.error(f"Error in process_all_keywords: {e}")
            self.logger.error(traceback.format_exc())

        return all_processed_tenders


def run_handler(company_id: str, output_dir: str, keywords: List[str], notion_database_id: Optional[str] = None) -> Dict[str, Any]:
    """
    Main handler function for COMPESA ACOMPANHAMENTO downloads.

    Args:
        company_id: Identifier for the company
        output_dir: Base directory for all outputs
        keywords: List of keywords to search for
        notion_database_id: Optional Notion database ID (not used by this handler)

    Returns:
        Dictionary with standardized structure:
        {
            "success": bool,
            "company_id": str,
            "new_tenders_processed": [
                {
                    "tender_id": str,
                    "title": str,
                    "downloaded_zip_path": str,
                    "source_url": str
                }
            ],
            "error_message": Optional[str]
        }
    """
    # Set up logger using shared utility
    logger = setup_handler_logging(output_dir, HANDLER_NAME, company_id)

    if not keywords:
        # Default keywords if none provided
        keywords = DEFAULT_KEYWORDS

    logger.info(f"=== Starting COMPESA ACOMPANHAMENTO Handler (Company ID: {company_id}) ===")
    logger.info(f"Output directory: {output_dir}")
    logger.info(f"Keywords: {keywords}")

    try:
        downloader = PolimeroSearchDownloader(company_id, output_dir, logger)

        # Create event loop and run async process
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        processed_tenders = loop.run_until_complete(downloader.process_all_keywords(keywords))
        loop.close()

        logger.info(f"=== COMPESA ACOMPANHAMENTO Handler completed. Processed {len(processed_tenders)} tenders ===")
        return build_handler_response(True, company_id, processed_tenders, None)

    except Exception as e:
        error_message = f"Critical error: {str(e)}"
        logger.error(error_message)
        logger.error(traceback.format_exc())
        return build_handler_response(False, company_id, [], error_message)

# For CLI testing
if __name__ == "__main__":
    import argparse
    
    parser = argparse.ArgumentParser(description="COMPESA ACOMPANHAMENTO Download Handler")
    parser.add_argument("--output-dir", required=True, help="Base output directory")
    parser.add_argument("--company-id", default="COMPESA_ACOMPANHAMENTO", help="Company ID")
    parser.add_argument("--keywords", nargs="+", default=DEFAULT_KEYWORDS, help="Keywords to search for")
    
    args = parser.parse_args()
    
    result = run_handler(
        company_id=args.company_id,
        output_dir=args.output_dir,
        keywords=args.keywords
    )
    
    print(json.dumps(result, indent=2))
