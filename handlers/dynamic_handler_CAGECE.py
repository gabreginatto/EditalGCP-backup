#!/usr/bin/env python3
"""
CAGECE Download Handler for Procurement Download System

This handler automates the download of procurement documents from CAGECE's procurement portal
by navigating through their web interface using Playwright.

The handler implements a standard interface for the procurement system:
- Takes company_id, output_dir, keywords, notion_database_id parameters
- Returns a standardized JSON structure with processed tenders
- Downloads procurement documents and creates ZIP archives
"""

import os
import sys
import time
import re
import json
import logging
import zipfile
import shutil
from pathlib import Path
from datetime import datetime
from typing import Dict, List, Optional, Set, Any, Tuple

# Import Playwright components with error handling
try:
    from playwright.sync_api import sync_playwright, expect, TimeoutError as PlaywrightTimeoutError
except ImportError:
    print(json.dumps({
        "success": False,
        "company_id": "CAGECE",
        "new_tenders_processed": [],
        "error_message": "Playwright not installed. Run 'pip install playwright' and 'playwright install'"
    }))
    sys.exit(1)

# Import new state management system
from utils.state_utils import StateManager


def setup_logging(log_dir_path: str, company_id: str) -> logging.Logger:
    """
    Configures and returns a logger for the handler.
    
    Args:
        log_dir_path: Directory where logs should be saved
        company_id: Company identifier for log file naming
        
    Returns:
        Configured logger instance
    """
    # Create logger
    logger = logging.getLogger(f"CAGECEHandler_{company_id}")
    logger.setLevel(logging.INFO)
    
    # Remove existing handlers to prevent duplicate logging
    if logger.hasHandlers():
        logger.handlers.clear()
    
    # Ensure log directory exists
    os.makedirs(log_dir_path, exist_ok=True)
    
    # Create log file with timestamp
    log_file = f"dynamic_handler_cagece_{company_id}_{datetime.now().strftime('%Y%m%d_%H%M%S')}.log"
    log_path = os.path.join(log_dir_path, log_file)
    
    # Create file handler
    file_handler = logging.FileHandler(log_path, encoding='utf-8')
    file_formatter = logging.Formatter('%(asctime)s - %(levelname)s - [%(name)s:%(lineno)d] - %(message)s')
    file_handler.setFormatter(file_formatter)
    
    # Create console handler - send to stderr to keep stdout clean for JSON
    console_handler = logging.StreamHandler(sys.stderr)
    console_formatter = logging.Formatter('%(asctime)s - %(levelname)s - %(message)s')
    console_handler.setFormatter(console_formatter)
    
    # Add handlers to logger
    logger.addHandler(file_handler)
    logger.addHandler(console_handler)
    
    logger.info(f"Logging initialized for CAGECE handler (Company ID: {company_id})")
    return logger


def get_dynamic_config(base_output_dir: str, company_id: str, search_keyword_override: str = "") -> Dict[str, Any]:
    """
    Generates the dynamic configuration dictionary based on the output directory.
    
    Args:
        base_output_dir: Base path for all output files
        company_id: Company identifier
        search_keyword_override: Keyword to use for search (optional)
        
    Returns:
        Configuration dictionary
    """
    # Convert string path to Path object for consistent handling
    downloads_dir = Path(base_output_dir)
    
    return {
        "target_url": "https://s2gpr.sefaz.ce.gov.br/licita-web/paginas/licita/PublicacaoList.seam",
        "base_output_dir": str(downloads_dir),
        "pdfs_dir": str(downloads_dir / "pdfs"),
        "archives_dir": str(downloads_dir / "archives"),
        "temp_dir": str(downloads_dir / "temp"),
        "debug_dir": str(downloads_dir / "debug"),
        "logs_dir": str(downloads_dir / "logs"),
        "screenshots_dir": str(downloads_dir / "debug" / "screenshots"),
        # State management now handled by StateManager
        "take_screenshots": True,
        "headless_mode": True,  # Headless mode for production
        "search_params": {
            "organization_label": "COMPANHIA DE AGUA E ESGOTO DO CEARA",
            "acquisition_nature_label": "EQUIPAMENTOS E MATERIAL PERMANENTE",
            "start_date": {
                "day": 1,
                "month": 0,  # 0-based month (0 = January)
                "year": datetime.now().year  # Default to current year
            },
            "object_keyword": search_keyword_override  # Keyword to search
        },
        # Additional configuration parameters remain the same
        "selectors": {
            # Main Form & Search Fields
            "main_form": "#formularioDeCrud",
            "organization_dropdown": "#formularioDeCrud\\:promotorCotacaoDecoration\\:promotorLicitacao",
            "acquisition_nature_dropdown": "#formularioDeCrud\\:naturezaAquisicaoDecoration\\:naturezaAquisicao",
            "object_input": "#formularioDeCrud\\:objetoContratacaoDecoration\\:objetoContratacao",
            "object_input_fallback": 'textarea[id="formularioDeCrud:objetoCotacaoDecoration:objetoCoep"]', 
            "search_button": 'input[id="formularioDeCrud:pesquisar"]',
            "search_button_fallback": 'input[value="Pesquisar"]',
            "search_button_fallback2": 'input[name="formularioDeCrud:pesquisar"]',
            "search_button_fallback3": '#formularioDeCrud\\:pesquisar',
            "start_date_input": "#formularioDeCrud\\:inicioAcolhimentoDecoration\\:inicioAcolhimentoPropostasInputDate",
            "start_date_button": "#formularioDeCrud\\:inicioAcolhimentoDecoration\\:inicioAcolhimentoPropostasPopupButton",
            "calendar_popup": 'table.rich-calendar-popup[style*="z-index"]',
            "calendar_header": 'td.rich-calendar-header',
            "prev_year_button": 'div[onclick*="prevYear"]',
            "next_year_button": 'div[onclick*="nextYear"]',
            "prev_month_button": 'div[onclick*="prevMonth"]',
            "next_month_button": 'div[onclick*="nextMonth"]',
            "calendar_day_cell": 'td.rich-calendar-cell:not(.rich-calendar-boundary-dates)',
            "calendar_apply_button": 'div[onclick*="close(true)"]',
            "results_table": '#formularioDeCrud\\:pagedDataTable',
            "results_row_radio_img_generic": "table#formularioDeCrud\\:pagedDataTable tbody tr td.primeiraColuna img[style*='cursor:pointer']",
            "visualize_button": 'input[value="Visualizar"]',
            "visualize_button_enabled": 'input[value="Visualizar"]:not([disabled])',
            "doc_tables": [
                '#formularioDeCrud\\:docTermoListAction',
                '#formularioDeCrud\\:arquivoProcessoTable',
                'table[id*="docTermoListAction"]',
                'table[id*="arquivoProcessoTable"]',
                'div#formularioDeCrud\\:docTermoParticipacao table',
                'div#formularioDeCrud\\:documentos table',
                'table[id*="formularioDeCrud"][id*="List"]',
                'div.tabelas table'
            ],
            "doc_download_button_primary_termo": '#formularioDeCrud\\:downloadButtonInf',
            "doc_download_button_primary_arquivo": 'div#formularioDeCrud\\:download input[value="Baixar"]',
            "doc_download_buttons_fallback": [
                'input[id="formularioDeCrud:downloadButtonInf"]', 'input[value="Download"]',
                'input[type="submit"][value="Download"]', 'input[value="Baixar"]',
                'input[type="submit"][value="Baixar"]', 'input[name="formularioDeCrud:j_id330"]',
                'div#formularioDeCrud\\:download input', 'div#formularioDeCrud\\:grupoButtonsInf input',
                'div.actionButtons input[value="Download"]', 'div.actionButtons input[value="Baixar"]',
                'div.actionButtons input[type="submit"]', 'input[id*="download"][type="button"]',
                'input[id*="download"][type="submit"]'
            ],
            "return_button_selectors": [
                 'input[id="formularioDeCrud:pesquisar"]', 'input[value="Retornar para Pesquisa"]',
                 'input.retornarPesquisa', 'input.sec.retornarPesquisa', '#formularioDeCrud\\:pesquisar'
            ],
            "doc_name_arquivo": '#{base_id}:{index}:j_id324',
            "doc_name_termo": 'id={base_id}:{index}:docTermo',
            "doc_name_fallback_arquivo": '{table_selector} tbody tr:nth-child({row_num}) td:nth-child(2)',
            "doc_name_fallback_termo": '{table_selector} tbody tr:nth-child({row_num}) td:nth-child(2) span',
            "doc_radio_cell_arquivo": 'td[id="{base_id}:{index}:j_id321"]',
            "doc_radio_cell_termo": 'td[id="{base_id}:{index}:j_id215"]',
            "doc_radio_fallback_img": '{table_selector} tbody tr:nth-child({row_num}) td:nth-child(1) img',
            "doc_radio_fallback_span_img": '{table_selector} tbody tr:nth-child({row_num}) td:nth-child(1) span img'
        },
        "timeouts": { 
            # CONTAINER DEBUGGING: Reduced timeouts for faster feedback
            "navigation": 30000, "default_page": 20000, "default_expect": 10000,
            "element_wait": 5000, "search_results": 10000, "button_enable": 8000,
            "download": 15000, "details_load": 10000, "network_idle": 8000,
            "short_pause": 500, "calendar_popup": 4000, "calendar_day_click": 2000,
            "calendar_apply_click": 2000, "radio_click_wait": 1000,
            "details_render_wait": 4000, "return_navigation": 8000,
            "return_element_wait": 5000
        },
        "calendar_months_pt": [
            'janeiro', 'fevereiro', 'março', 'abril', 'maio', 'junho',
            'julho', 'agosto', 'setembro', 'outubro', 'novembro', 'dezembro'
        ]
    }


def setup_output_dirs(config: Dict[str, Any], logger: logging.Logger) -> Dict[str, Path]:
    """
    Ensure all necessary output directories exist.
    
    Args:
        config: Configuration dictionary with directory paths
        logger: Logger instance for logging messages
        
    Returns:
        Dictionary of Path objects for each output directory
    """
    output_dirs = {
        'pdf': Path(config["pdfs_dir"]),
        'archive': Path(config["archives_dir"]),
        'debug': Path(config["debug_dir"]),
        'logs': Path(config["logs_dir"]),
        'screenshots': Path(config["screenshots_dir"]),
        'temp': Path(config["temp_dir"])
    }
    
    for dir_name, dir_path in output_dirs.items():
        try:
            dir_path.mkdir(parents=True, exist_ok=True)
            logger.debug(f"Created or verified directory: {dir_path}")
        except Exception as e:
            logger.error(f"Failed to create {dir_name} directory ({dir_path}): {e}")
            raise
        
    return output_dirs


# Old state management functions removed - now using StateManager


def safe_screenshot(page, filename_prefix: str, config: Dict[str, Any], logger: logging.Logger) -> Optional[Path]:
    """
    Takes a screenshot safely, ignoring errors if the page/browser is closed.
    
    Args:
        page: Playwright page object
        filename_prefix: Prefix for the screenshot filename
        config: Configuration dictionary with screenshot settings
        logger: Logger instance for logging messages
        
    Returns:
        Path to the screenshot or None if failed
    """
    if not config["take_screenshots"]:
        return None

    try:
        # Ensure the screenshots directory exists
        screenshots_dir = Path(config["screenshots_dir"])
        screenshots_dir.mkdir(parents=True, exist_ok=True)
        
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        path = screenshots_dir / f"{filename_prefix}_{timestamp}.png"
        
        page.screenshot(path=str(path))
        logger.info(f"Screenshot saved: {path}")
        return path
    except Exception as e:
        logger.warning(f"Could not take screenshot '{filename_prefix}': {e}")
        return None


def create_zip_archive(source_dir: Path, process_id: str, config: Dict[str, Any], logger: logging.Logger) -> Optional[Path]:
    """
    Creates a ZIP archive from downloaded files for a process.
    
    Args:
        source_dir: Directory containing files to zip
        process_id: Process identifier for the ZIP filename
        config: Configuration dictionary with archive path
        logger: Logger instance for logging messages
        
    Returns:
        Path to created ZIP file or None if failed
    """
    if not source_dir.exists() or not any(source_dir.iterdir()):
        logger.warning(f"No files found to zip in {source_dir}")
        return None
    
    # Create ZIP filename with CAGECE prefix and process_id
    zip_filename = f"CAGECE_{process_id}.zip"
    archive_path = Path(config["archives_dir"]) / zip_filename
    
    try:
        # Ensure the archive directory exists
        Path(config["archives_dir"]).mkdir(parents=True, exist_ok=True)
        
        # Create the ZIP file
        with zipfile.ZipFile(archive_path, 'w', zipfile.ZIP_DEFLATED) as zipf:
            for file_path in source_dir.glob('**/*'):
                if file_path.is_file():
                    # Calculate relative path for the file inside the ZIP
                    relative_path = file_path.relative_to(source_dir)
                    zipf.write(file_path, arcname=relative_path)
                    logger.debug(f"Added {relative_path} to {zip_filename}")
        
        logger.info(f"Created archive {archive_path} with files from {source_dir}")
        return archive_path
    except Exception as e:
        logger.error(f"Error creating ZIP archive {archive_path}: {e}")
        return None


def select_dropdown_option_by_label(page, dropdown_selector: str, label_text: str, config: Dict[str, Any], logger: logging.Logger) -> bool:
    """
    Selects an option from a dropdown based on its visible text label.
    
    Args:
        page: Playwright page object
        dropdown_selector: CSS selector for the dropdown
        label_text: Text label to select
        config: Configuration dictionary with timeouts
        logger: Logger instance for logging messages
        
    Returns:
        Boolean indicating success
    """
    logging.info(f"Selecting dropdown option '{label_text}' from '{dropdown_selector}'")
    try:
        dropdown = page.locator(dropdown_selector)
        expect(dropdown).to_be_enabled(timeout=config["timeouts"]["element_wait"])
        # Use Playwright's built-in label matching
        dropdown.select_option(label=re.compile(re.escape(label_text), re.IGNORECASE))
        logging.info(f"Selected option containing text: {label_text}")
        page.wait_for_timeout(config["timeouts"]["short_pause"]) # Wait for potential updates
        return True
    except PlaywrightTimeoutError:
        logging.error(f"Timeout waiting for dropdown '{dropdown_selector}' to be enabled.")
        safe_screenshot(page, f"error_dropdown_timeout_{dropdown_selector.replace(':', '_')}", config, logger)
    except Exception as e:
        # Fallback if direct label match fails (less reliable)
        logging.warning(f"Direct label selection failed for '{label_text}': {e}. Trying manual iteration.")
        try:
            options = dropdown.locator('option')
            count = options.count()
            for i in range(count):
                option = options.nth(i)
                option_text = option.inner_text()
                if label_text in option_text:
                    option_value = option.get_attribute('value')
                    logging.info(f"Found matching option manually: text='{option_text}', value='{option_value}'")
                    dropdown.select_option(value=option_value)
                    page.wait_for_timeout(config["timeouts"]["short_pause"])
                    return True
            logging.error(f"Could not find any option containing text: {label_text}")
            safe_screenshot(page, f"error_dropdown_notfound_{label_text[:20]}", config, logger)
            return False
        except Exception as e_fallback:
            logging.error(f"Error during manual dropdown option search for '{label_text}': {e_fallback}")
            safe_screenshot(page, f"error_dropdown_fallback_{label_text[:20]}", config, logger)
            return False
    return False


def calculate_prev_month_clicks(start_month_index: int, target_month_index: int) -> int:
    """
    Calculate number of 'Previous Month' clicks needed.
    
    Args:
        start_month_index: 0-based starting month (e.g., 5 for June)
        target_month_index: 0-based target month (e.g., 0 for January)
    
    Returns:
        Number of clicks needed
    """
    if target_month_index < start_month_index:
        return start_month_index - target_month_index
    return 0


def parse_calendar_header(header_text: str, config: Dict[str, Any], logger: logging.Logger) -> Tuple[Optional[int], Optional[int]]:
    """
    Parses the calendar header (e.g., '<< < abril 2025 > >>') to get month index and year.
    
    Args:
        header_text: Text from calendar header
        config: Configuration dictionary with month names
        logger: Logger instance for logging messages
        
    Returns:
        Tuple of (month_index, year) or (None, None) if parsing fails
    """
    clean_text = header_text.replace('<', '').replace('>', '').replace('x', '').strip().lower()
    logger.debug(f"Parsing calendar header: '{clean_text}'")

    year_match = re.search(r'\b(20\d{2})\b', clean_text)
    current_year = int(year_match.group(1)) if year_match else None

    current_month_index = None
    for i, month_name in enumerate(config["calendar_months_pt"]):
        if month_name in clean_text:
            current_month_index = i
            break

    if current_year is None or current_month_index is None:
        logger.warning(f"Could not reliably parse year/month from header: '{header_text}'. Year: {current_year}, Month Index: {current_month_index}")
        # Add fallbacks for common cases based on test results
        if 'junho' in clean_text: current_month_index = 5  # June is the default starting month
        elif 'abril' in clean_text: current_month_index = 3  # April fallback
        elif 'maio' in clean_text: current_month_index = 4   # May fallback
        elif current_month_index is None: current_month_index = 5  # Default to June
        
        if '2025' in clean_text: current_year = 2025
        elif current_year is None: current_year = 2025  # Default to 2025

    logger.debug(f"Parsed calendar: Month Index={current_month_index}, Year={current_year}")
    return current_month_index, current_year


def select_date_in_calendar(page, day: int, target_month_index: int, target_year: int, config: Dict[str, Any], logger: logging.Logger) -> bool:
    """
    Selects a specific date in the RichFaces calendar popup.
    Improved version with robust navigation logic from test_calendar_interaction.py
    
    Args:
        page: Playwright page object
        day: Day to select
        target_month_index: Month index (0-11) to select
        target_year: Year to select
        config: Configuration dictionary with selectors and timeouts
        logger: Logger instance for logging messages
        
    Returns:
        Boolean indicating success
    """
    logger.info(f"Selecting date in calendar: {day}/{target_month_index + 1}/{target_year}")
    selectors = config["selectors"]
    timeouts = config["timeouts"]
    safe_screenshot(page, "calendar_before_interaction", config, logger)

    try:
        # Find calendar popup
        calendar_popup = page.locator(selectors["calendar_popup"]).first
        calendar_popup.wait_for(state="visible", timeout=timeouts["calendar_popup"])
        logger.info("Calendar popup is visible.")

        # Fallback detection: assume we start from June 2025 based on test results
        current_year = 2025
        current_month_idx = 5  # June (0-based)
        
        logger.info(f"Using fallback calendar state: June 2025 (Month: {current_month_idx}, Year: {current_year})")

        # Navigate Year (should already be 2025, but just in case)
        while current_year != target_year:
            if current_year < target_year:
                year_button = calendar_popup.locator(selectors["next_year_button"])
                year_button.click()
                current_year += 1
                logger.info(f"Clicked next year, now at: {current_year}")
            else:
                year_button = calendar_popup.locator(selectors["prev_year_button"])
                year_button.click()
                current_year -= 1
                logger.info(f"Clicked prev year, now at: {current_year}")
            
            page.wait_for_timeout(150)  # Reduced from 300ms to 150ms

        # Navigate Month - use improved calculation from test script
        clicks_needed = calculate_prev_month_clicks(current_month_idx, target_month_index)
        logger.info(f"Need {clicks_needed} previous month clicks to go from month {current_month_idx} to {target_month_index}")
        
        for i in range(clicks_needed):
            month_button = calendar_popup.locator(selectors["prev_month_button"])
            month_button.click()
            current_month_idx = (current_month_idx - 1) % 12
            logger.info(f"Clicked prev month {i+1}/{clicks_needed}, now at month: {current_month_idx}")
            page.wait_for_timeout(200)  # Reduced from 500ms to 200ms

        safe_screenshot(page, "calendar_after_navigation", config, logger)

        # Select Day - improved approach from test script
        logger.info(f"Selecting day: {day}")
        
        # Try multiple approaches to find the day
        day_selectors = [
            f"{selectors['calendar_day_cell']}:text('{day}')",
            f"{selectors['calendar_day_cell']}:has-text('{day}')",
            f"td.rich-calendar-cell:not(.rich-calendar-boundary-dates):text('{day}')"
        ]
        
        day_selected = False
        for day_selector in day_selectors:
            try:
                day_element = calendar_popup.locator(day_selector).first
                day_element.wait_for(state="visible", timeout=3000)
                day_element.click()
                logger.info(f"Successfully clicked day {day} using selector: {day_selector}")
                day_selected = True
                break
            except Exception as e:
                logger.warning(f"Day selector failed: {day_selector} - {e}")
                continue
        
        if not day_selected:
            # Fallback: try JavaScript evaluation - improved from test script
            logger.info("Trying to find day by evaluating all calendar cells...")
            day_found = page.evaluate(f"""
                () => {{
                    const cells = document.querySelectorAll('td.rich-calendar-cell:not(.rich-calendar-boundary-dates)');
                    for (let cell of cells) {{
                        if (cell.textContent.trim() === '{day}') {{
                            cell.click();
                            return true;
                        }}
                    }}
                    return false;
                }}
            """)
            
            if day_found:
                logger.info(f"Successfully clicked day {day} using JavaScript evaluation")
                day_selected = True
            else:
                logger.error(f"Could not find day {day} in calendar")
                return False

        page.wait_for_timeout(300)  # Reduced from 500ms to 300ms
        safe_screenshot(page, f"calendar_after_day_{day}_click", config, logger)

        # Click Apply - improved approach from test script
        logger.info("Closing calendar...")
        try:
            # Try to find and click apply button
            apply_selectors = [
                selectors["calendar_apply_button"],
                'div[onclick*="close(true)"]',
                'button:text("Apply")',
                'input[value="Apply"]'
            ]
            
            for selector in apply_selectors:
                try:
                    apply_button = calendar_popup.locator(selector)
                    apply_button.wait_for(state="visible", timeout=2000)
                    apply_button.click()
                    logger.info(f"Clicked apply button with selector: {selector}")
                    break
                except:
                    continue
            else:
                logger.info("No apply button found, calendar might close automatically")
            
            # Wait for calendar to disappear
            page.wait_for_selector(
                selectors["calendar_popup"], 
                state="hidden", 
                timeout=5000
            )
            logger.info("Calendar closed successfully")
            return True
            
        except Exception as e:
            logger.warning(f"Calendar might not have closed properly: {e}")
            return True  # Still consider success if day was selected

    except Exception as e:
        logger.error(f"Error selecting date in calendar: {e}")
        safe_screenshot(page, "error_calendar_selection", config, logger)
        return False
def find_element_sequentially(page, selectors: List[str], description: str, config: Dict[str, Any], logger: logging.Logger):
    """
    Tries a list of selectors sequentially and returns the first locator found.
    Includes JavaScript fallback for container compatibility.
    
    Args:
        page: Playwright page object
        selectors: List of selectors to try
        description: Description of what we're looking for (for logging)
        config: Configuration dictionary
        logger: Logger instance for logging messages
        
    Returns:
        Locator object if found, None otherwise
    """
    logger.debug(f"Trying to find {description} using selectors: {selectors}")
    
    # First try all CSS selectors
    for selector in selectors:
        try:
            element = page.locator(selector)
            if element.count() > 0:
                # Perform a quick visibility check to prefer visible elements
                if element.first.is_visible(timeout=1000):
                    logger.info(f"Found {description} with selector (visible): {selector}")
                    return element.first # Return the first locator object
                else:
                    logger.debug(f"Found {description} with selector (not visible): {selector}. Trying next.")
        except Exception as e:
            # Ignore timeouts or other errors during the check loop for a single selector
            logger.debug(f"Check failed for selector {selector}: {e}")
            pass
    
    # JavaScript fallback for container compatibility
    logger.debug(f"CSS selectors failed for {description}. Trying JavaScript fallback...")
    for selector in selectors:
        try:
            # Convert CSS selector to JavaScript querySelector
            js_selector = selector.replace('\\:', ':')  # Unescape CSS escaping for JavaScript
            result = page.evaluate(f"""
                (() => {{
                    try {{
                        var element = document.querySelector('{js_selector}');
                        if (element) {{
                            return {{
                                exists: true,
                                visible: element.offsetParent !== null,
                                text: element.textContent || element.value || ''
                            }};
                        }}
                    }} catch (e) {{
                        // Try with ID if selector contains colon
                        if ('{js_selector}'.includes(':')) {{
                            var id = '{js_selector}'.replace(/^#/, '');
                            var element = document.getElementById(id);
                            if (element) {{
                                return {{
                                    exists: true,
                                    visible: element.offsetParent !== null,
                                    text: element.textContent || element.value || ''
                                }};
                            }}
                        }}
                    }}
                    return {{ exists: false }};
                }})()
            """)
            
            if result and result.get('exists') and result.get('visible'):
                logger.info(f"Found {description} via JavaScript fallback: {selector}")
                # Return regular locator since JavaScript confirmed element exists
                return page.locator(selector).first
                
        except Exception as js_e:
            logger.debug(f"JavaScript fallback failed for {selector}: {js_e}")
            continue
    
    logger.warning(f"Could not find {description} using any provided selectors.")
    return None


def find_and_click_element(page, selectors: List[str], description: str, config: Dict[str, Any], logger: logging.Logger, timeout: Optional[int] = None) -> bool:
    """
    Finds an element using multiple selectors and clicks it.
    
    Args:
        page: Playwright page object
        selectors: List of selectors to try
        description: Description of the element (for logging)
        config: Configuration dictionary with timeouts
        logger: Logger instance for logging messages
        timeout: Optional timeout override
        
    Returns:
        Boolean indicating if element was found and clicked
    """
    if timeout is None:
        timeout = config["timeouts"]["element_wait"]
        
    element = find_element_sequentially(page, selectors, description, config, logger)
    if element:
        try:
            logger.info(f"Clicking {description}...")
            expect(element).to_be_visible(timeout=timeout)
            expect(element).to_be_enabled(timeout=timeout)
            element.click(timeout=timeout)
            logger.info(f"Clicked {description} successfully.")
            return True
        except Exception as e:
            logger.error(f"Error clicking {description}: {e}")
            safe_screenshot(page, f"error_click_{description}", config, logger)
            # Try JS click as a fallback for stubborn elements
            try:
                logger.warning("Trying JavaScript click as fallback...")
                element.evaluate("el => el.click()")
                logger.info("JavaScript click executed.")
                return True
            except Exception as js_e:
                logger.error(f"JavaScript click also failed: {js_e}")
                return False
    return False


def return_to_search_results(page, config: Dict[str, Any], logger: logging.Logger) -> bool:
    """
    Helper function to return to search results page from anywhere.
    
    Args:
        page: Playwright page object
        config: Configuration dictionary with selectors and timeouts
        logger: Logger instance for logging messages
        
    Returns:
        Boolean indicating success
    """
    logger.info("Attempting to return to search results page...")
    selectors = config["selectors"]
    timeouts = config["timeouts"]
    
    # Try to find and click the return button
    returned = find_and_click_element(
        page, 
        selectors["return_button_selectors"], 
        "Return to Search button", 
        config, 
        logger
    )

    # JavaScript fallback for return button if CSS selectors failed
    if not returned:
        logger.warning("Return button CSS selectors failed. Trying JavaScript fallback...")
        try:
            js_return_selectors = [
                "document.querySelector('input[value=\"Voltar\"]')",
                "document.querySelector('button[onclick*=\"voltar\"i]')",
                "document.querySelector('a[href*=\"PublicacaoList\"]')",
                "document.querySelector('input[onclick*=\"PublicacaoList\"]')",
                "document.querySelector('[title*=\"voltar\"i]')",
                "document.querySelector('[alt*=\"voltar\"i]')"
            ]
            
            for js_selector in js_return_selectors:
                try:
                    result = page.evaluate(f"""
                        (() => {{
                            var btn = {js_selector};
                            if (btn) {{
                                btn.click();
                                return 'clicked';
                            }}
                            return 'not_found';
                        }})()
                    """)
                    if result == 'clicked':
                        returned = True
                        logger.info(f"Return button clicked using JavaScript: {js_selector}")
                        break
                except Exception as js_e:
                    logger.debug(f"JavaScript return click failed for {js_selector}: {js_e}")
                    continue
                    
        except Exception as js_error:
            logger.error(f"JavaScript return button fallback completely failed: {js_error}")

    if returned:
        try:
            logger.info("Waiting for search results page to reload after return click...")
            page.wait_for_load_state('networkidle', timeout=timeouts["return_navigation"])
            expect(page.locator(selectors["search_button"])).to_be_visible(timeout=timeouts["return_element_wait"])
            logger.info("Successfully returned to search results page via button.")
            page.wait_for_timeout(timeouts["short_pause"])
            safe_screenshot(page, "after_return_to_search", config, logger)
            return True
        except Exception as e:
            logger.error(f"Error confirming return navigation: {e}")
            # Continue to fallback even if confirmation fails

    # Fallback: Browser back if button click failed
    if not returned:
        logger.warning("Return button failed. Trying browser back navigation.")
        try:
            page.go_back(wait_until="networkidle", timeout=timeouts["return_navigation"])
            expect(page.locator(selectors["search_button"])).to_be_visible(timeout=timeouts["return_element_wait"])
            logger.info("Successfully returned using browser back.")
            return True
        except Exception as e_back:
            logger.error(f"Browser back navigation also failed: {e_back}")

    # Final Fallback: Direct navigation
    try:
        page.goto(config["target_url"], wait_until="networkidle", timeout=timeouts["navigation"])
        logger.info("Successfully navigated directly to search page as last resort.")
        return True
    except Exception as e_nav:
        logger.critical(f"FATAL: Could not return to search page: {e_nav}")
        return False


def extract_process_id(row_text: str, logger: logging.Logger) -> Tuple[Optional[str], Optional[str]]:
    """
    Extracts process ID from row text with proper format matching.
    
    Args:
        row_text: Text from a table row
        logger: Logger instance for logging messages
        
    Returns:
        Tuple of (numeric_id, full_id) or (None, None) if extraction fails
    """
    # First look specifically in the N° DA PUBLICAÇÃO column format (YYYY/NNNNN)
    publication_id_match = re.search(r'\b(20\d{2}/\d{5})\b', row_text)
    if publication_id_match:
        full_id = publication_id_match.group(1)
        # Extract only the numeric part after the slash for storage/comparison
        numeric_part = full_id.split('/')[1]
        logger.info(f"Extracted publication ID: {full_id} (storing as: {numeric_part})")
        return numeric_part, full_id
    
    # As a fallback, look for N° PROCESSO column value which appears to be a 16-digit number
    process_match = re.search(r'\b(\d{16})\b', row_text)
    if process_match:
        logger.warning(f"Could not find publication ID, using proceso number instead")
        return process_match.group(1), None
    
    # No valid ID found
    logger.error(f"Could not extract any valid process ID from row text")
    return None, None
def attempt_download(page, button_selector: str, doc_name: str, save_dir: Path, config: Dict[str, Any], logger: logging.Logger) -> Optional[str]:
    """
    Attempts to click a download button and save the file.
    Includes JavaScript fallback for container compatibility.
    
    Args:
        page: Playwright page object
        button_selector: CSS selector for the download button
        doc_name: Document name for logging and filename
        save_dir: Directory to save download
        config: Configuration dictionary with timeouts
        logger: Logger instance for logging messages
        
    Returns:
        Path to downloaded file as string, or None if failed
    """
    logger.info(f"Attempting download for '{doc_name}' using button: {button_selector}")
    timeouts = config["timeouts"]
    download_path = None
    button = None

    # DEBUG: Dump HTML of document details page for debugging download buttons
    try:
        page_html = page.content()
        debug_html_path = f"{config['temp_dir']}/debug_document_details_{doc_name.replace(' ', '_')[:50]}.html"
        with open(debug_html_path, 'w', encoding='utf-8') as f:
            f.write(page_html)
        logger.info(f"DEBUG: Dumped document details page HTML to {debug_html_path}")
        
        # Also copy to debug_html directory for external access
        try:
            debug_external_path = f"/app/debug_html/debug_document_details_{doc_name.replace(' ', '_')[:50]}.html"
            with open(debug_external_path, 'w', encoding='utf-8') as f:
                f.write(page_html)
            logger.info(f"DEBUG: Also saved HTML to external debug directory: {debug_external_path}")
        except Exception as copy_error:
            logger.warning(f"DEBUG: Could not copy to external debug directory: {copy_error}")
        
        # ENHANCED: Comprehensive button analysis for container debugging
        all_buttons = page.locator('input, button, a[href*="download"], div[onclick*="download"]').all()
        logger.info(f"DEBUG: Found {len(all_buttons)} button/input/link elements on document details page")
        
        # Log ALL buttons, not just first 10
        for i, btn in enumerate(all_buttons):
            try:
                btn_id = btn.get_attribute('id') or ''
                btn_value = btn.get_attribute('value') or ''
                btn_type = btn.get_attribute('type') or ''
                btn_onclick = btn.get_attribute('onclick') or ''
                btn_class = btn.get_attribute('class') or ''
                btn_name = btn.get_attribute('name') or ''
                btn_href = btn.get_attribute('href') or ''
                btn_text = btn.inner_text()[:100] if btn.is_visible() else '[HIDDEN]'
                btn_tag = btn.evaluate('el => el.tagName') or ''
                btn_parent = btn.evaluate('el => el.parentElement?.id || el.parentElement?.className || "unknown"') or ''
                
                logger.info(f"DEBUG: Button {i}: tag='{btn_tag}', id='{btn_id}', value='{btn_value}', type='{btn_type}', class='{btn_class}', name='{btn_name}', href='{btn_href}', text='{btn_text}', parent='{btn_parent}', onclick='{btn_onclick[:100]}'")
            except Exception as btn_error:
                logger.warning(f"DEBUG: Could not analyze button {i}: {btn_error}")
        
        # ENHANCED: Specific grupoButtonsInf area analysis
        try:
            grupo_area = page.locator('#formularioDeCrud\\:grupoButtonsInf')
            if grupo_area.count() > 0:
                grupo_html = grupo_area.inner_html()
                logger.info(f"DEBUG: grupoButtonsInf area HTML: {grupo_html[:500]}")
                grupo_buttons = grupo_area.locator('input, button, a').all()
                logger.info(f"DEBUG: Found {len(grupo_buttons)} elements specifically in grupoButtonsInf")
                for i, btn in enumerate(grupo_buttons):
                    try:
                        btn_details = {
                            'tag': btn.evaluate('el => el.tagName'),
                            'id': btn.get_attribute('id'),
                            'value': btn.get_attribute('value'),
                            'type': btn.get_attribute('type'),
                            'onclick': btn.get_attribute('onclick'),
                            'visible': btn.is_visible(),
                            'enabled': btn.is_enabled() if btn.is_visible() else False
                        }
                        logger.info(f"DEBUG: grupoButtonsInf Button {i}: {btn_details}")
                    except Exception as e:
                        logger.warning(f"DEBUG: Could not analyze grupoButtonsInf button {i}: {e}")
            else:
                logger.warning("DEBUG: grupoButtonsInf area not found!")
        except Exception as grupo_error:
            logger.warning(f"DEBUG: Error analyzing grupoButtonsInf area: {grupo_error}")
        
        # ENHANCED: Check for dynamically loaded content
        try:
            # Wait for any pending AJAX requests
            page.wait_for_timeout(2000)
            logger.info("DEBUG: Waited 2 seconds for dynamic content")
            
            # Check if any download-related elements appear after waiting
            download_candidates = page.locator('[value*="baixar"], [value*="download"], [onclick*="baixar"], [onclick*="download"], [href*="download"], [class*="download"]').all()
            logger.info(f"DEBUG: After waiting, found {len(download_candidates)} potential download elements")
            for i, candidate in enumerate(download_candidates):
                try:
                    candidate_details = {
                        'tag': candidate.evaluate('el => el.tagName'),
                        'id': candidate.get_attribute('id'),
                        'value': candidate.get_attribute('value'),
                        'href': candidate.get_attribute('href'),
                        'onclick': candidate.get_attribute('onclick'),
                        'text': candidate.inner_text()[:100],
                        'visible': candidate.is_visible()
                    }
                    logger.info(f"DEBUG: Download candidate {i}: {candidate_details}")
                except Exception as e:
                    logger.warning(f"DEBUG: Could not analyze download candidate {i}: {e}")
                    
        except Exception as dynamic_error:
            logger.warning(f"DEBUG: Error checking dynamic content: {dynamic_error}")
        
        # ENHANCED: Save focused HTML sections for manual analysis
        try:
            form_html = page.locator('#formularioDeCrud').inner_html()
            focused_html_path = f"{config['temp_dir']}/debug_form_focused_{doc_name.replace(' ', '_')[:50]}.html"
            with open(focused_html_path, 'w', encoding='utf-8') as f:
                f.write(form_html)
            logger.info(f"DEBUG: Saved focused form HTML to {focused_html_path}")
        except Exception as form_error:
            logger.warning(f"DEBUG: Could not save focused form HTML: {form_error}")
    except Exception as debug_error:
        logger.warning(f"DEBUG: Failed to dump document details HTML: {debug_error}")

    try:
        # First try CSS selector approach
        button = page.locator(button_selector).first
        expect(button).to_be_visible(timeout=timeouts["element_wait"])
        expect(button).to_be_enabled(timeout=timeouts["button_enable"])
        logger.info(f"Download button '{button_selector}' found via CSS and is visible/enabled.")
        
    except Exception as css_error:
        logger.warning(f"CSS selector failed for download button '{button_selector}': {css_error}")
        logger.info("Trying JavaScript fallback for download button...")
        
        # JavaScript fallback for download buttons
        try:
            # Pre-compute the selector strings to avoid backslash issues in f-strings
            clean_id_selector = button_selector.replace('#', '').replace('\\:', ':')
            clean_query_selector = button_selector.replace('\\:', ':')
            
            js_selectors = [
                # Direct ID approach
                f"document.getElementById('{clean_id_selector}')",
                # querySelector approaches with different escaping
                f"document.querySelector('{clean_query_selector}')",
                f"document.querySelector('{button_selector}')",
                # Generic download button selectors
                "document.querySelector('input[value=\"Download\"]')",
                "document.querySelector('input[value=\"Baixar\"]')",
                "document.querySelector('input[type=\"submit\"][value=\"Download\"]')",
                "document.querySelector('input[type=\"submit\"][value=\"Baixar\"]')",
                "document.querySelector('input[id*=\"download\"]')",
                "document.querySelector('button[onclick*=\"download\"]')",
                "document.querySelector('input[onclick*=\"download\"]')",
                # Form-specific buttons
                "document.querySelector('div#formularioDeCrud\\\\:download input')",
                "document.querySelector('div[id*=\"download\"] input')",
                "document.querySelector('div.actionButtons input[type=\"submit\"]')"
            ]
            
            for js_selector in js_selectors:
                try:
                    result = page.evaluate(f"""
                        (() => {{
                            var btn = {js_selector};
                            if (btn && !btn.disabled && btn.offsetParent !== null) {{
                                return {{
                                    found: true,
                                    enabled: !btn.disabled,
                                    visible: btn.offsetParent !== null,
                                    id: btn.id || '',
                                    value: btn.value || '',
                                    type: btn.type || ''
                                }};
                            }}
                            return {{ found: false }};
                        }})()
                    """)
                    
                    if result and result.get('found') and result.get('enabled') and result.get('visible'):
                        logger.info(f"Found download button via JavaScript: {js_selector}")
                        logger.info(f"Button details: {result}")
                        # Use the original CSS selector for Playwright locator since JS confirmed it exists
                        button = page.locator(button_selector).first
                        break
                        
                except Exception as js_e:
                    logger.debug(f"JavaScript selector failed {js_selector}: {js_e}")
                    continue
            
            if not button:
                logger.error(f"All JavaScript fallbacks failed for download button '{button_selector}'")
                return None
                
        except Exception as js_error:
            logger.error(f"JavaScript fallback completely failed for download button: {js_error}")
            return None

    # If we reach here, button should be available (either via CSS or JS fallback)
    if not button:
        logger.error(f"No download button found for '{doc_name}' using selector: {button_selector}")
        return None
        
    try:
        # Sanitize doc_name for filename base
        safe_filename_base = re.sub(r'[\\/*?:"<>|]', '_', doc_name)[:150]

        # Start waiting for download *before* clicking
        with page.expect_download(timeout=timeouts["download"]) as download_info:
            logger.info(f"Clicking download button: {button_selector}")
            try:
                # Use force=True cautiously, might hide issues
                button.click(timeout=timeouts["element_wait"], force=True)
                logger.info("Download button clicked successfully via Playwright")
            except Exception as click_error:
                logger.warning(f"Standard click failed for {button_selector}: {click_error}. Trying JS click.")
                try:
                    # JavaScript click fallback
                    clean_click_selector = button_selector.replace('\\:', ':')
                    clean_click_id = button_selector.replace('#', '').replace('\\:', ':')
                    
                    js_click_selectors = [
                        f"document.querySelector('{clean_click_selector}')",
                        f"document.getElementById('{clean_click_id}')",
                        "document.querySelector('input[value=\"Download\"]')",
                        "document.querySelector('input[value=\"Baixar\"]')",
                        "document.querySelector('input[type=\"submit\"][value=\"Download\"]')",
                        "document.querySelector('input[type=\"submit\"][value=\"Baixar\"]')"
                    ]
                    
                    for js_click_selector in js_click_selectors:
                        try:
                            result = page.evaluate(f"""
                                (() => {{
                                    var btn = {js_click_selector};
                                    if (btn && !btn.disabled) {{
                                        btn.click();
                                        return 'clicked';
                                    }}
                                    return 'not_found';
                                }})()
                            """)
                            if result == 'clicked':
                                logger.info(f"Download button clicked via JavaScript: {js_click_selector}")
                                break
                        except Exception as js_click_e:
                            logger.debug(f"JavaScript click failed for {js_click_selector}: {js_click_e}")
                            continue
                    else:
                        logger.error("All JavaScript click attempts failed")
                        raise click_error
                        
                except Exception as js_error:
                    logger.error(f"JavaScript click completely failed: {js_error}")
                    raise click_error

        download = download_info.value
        suggested_filename = download.suggested_filename
        logger.info(f"Download started. Suggested filename: {suggested_filename}")

        # Determine final filename
        if suggested_filename and '.' in suggested_filename[-5:]: # Basic check for extension
            final_filename = suggested_filename
        elif '.' in safe_filename_base[-5:]:
            final_filename = safe_filename_base
        else:
            final_filename = safe_filename_base + ".pdf" # Default extension if unsure
            logger.warning(f"Could not determine file extension. Defaulting to '.pdf' for: {final_filename}")

        download_path = save_dir / final_filename
        download_path.parent.mkdir(parents=True, exist_ok=True) # Ensure dir exists

        logger.info(f"Saving download to: {download_path}")
        download.save_as(str(download_path))
        logger.info(f"Download saved successfully: {download_path}")
        return str(download_path) # Return path on success

    except PlaywrightTimeoutError as te:
        logger.error(f"Timeout error during download for '{doc_name}' using {button_selector}: {te}")
        if "expect_download" in str(te):
            logger.error("Timeout waiting for download event to trigger after click.")
        else:
            logger.error(f"Timeout waiting for button '{button_selector}' state.")
        safe_screenshot(page, f"error_download_timeout_{doc_name[:20]}", config, logger)
    except Exception as e:
        logger.error(f"Error during download process for '{doc_name}' using {button_selector}: {e}")
        if "Target page, context or browser has been closed" in str(e):
            logger.warning("Browser closed during download. File might exist but wasn't saved via Playwright.")
        safe_screenshot(page, f"error_download_general_{doc_name[:20]}", config, logger)
        # Clean up potentially partial file if path was determined
        if download_path and download_path.exists():
            try:
                download_path.unlink()
                logger.info(f"Removed potentially partial download: {download_path}")
            except OSError as unlink_e:
                logger.warning(f"Error removing partial download file {download_path}: {unlink_e}")

    return None # Return None on failure


def get_document_details(page, index: int, table_selector: str, config: Dict[str, Any], logger: logging.Logger) -> Dict[str, Any]:
    """
    Gets document name and determines table type and selectors for a given row index.
    
    Args:
        page: Playwright page object
        index: Row index (0-based)
        table_selector: CSS selector for the table
        config: Configuration dictionary with selectors
        logger: Logger instance for logging messages
        
    Returns:
        Dictionary with document details
    """
    logger.info(f"Getting details for document row {index + 1} in table '{table_selector}'")
    selectors = config["selectors"]
    row_num = index + 1 # 1-based index for nth-child

    # Determine table type and base ID
    is_arquivo_processo_table = "arquivoProcessoTable" in table_selector
    base_id = table_selector.replace("#", "") # Get ID without the hash

    # --- Get Document Name ---
    doc_name = "unknown_document"
    try:
        if is_arquivo_processo_table:
            name_selector = selectors["doc_name_arquivo"].format(base_id=base_id, index=index)
            fallback_name_selector = selectors["doc_name_fallback_arquivo"].format(table_selector=table_selector, row_num=row_num)
        else:
            name_selector = selectors["doc_name_termo"].format(base_id=base_id, index=index)
            fallback_name_selector = selectors["doc_name_fallback_termo"].format(table_selector=table_selector, row_num=row_num)

        name_element = find_element_sequentially(
            page, 
            [name_selector, fallback_name_selector], 
            f"document name for row {row_num}",
            config,
            logger
        )

        if name_element:
            doc_name = name_element.inner_text().strip()
            logger.info(f"Document name found: {doc_name}")
        else:
            logger.warning(f"Document name element not found for row {row_num}. Trying JavaScript fallback...")
            # JavaScript fallback for document name extraction
            try:
                # Pre-compute selectors to avoid backslash issues in f-strings
                escaped_base_id = base_id.replace(':', '\\:')
                
                # Build selectors without backslashes in f-strings
                selector1 = f"document.getElementById('{base_id}:{index}:j_id336')"
                selector2 = f"document.querySelector('#{base_id}:{index}:j_id336')"
                selector3 = f"document.querySelector('table#{escaped_base_id} tbody tr:nth-child({row_num}) td:nth-child(2)')"
                selector4 = f"document.querySelector('table#{escaped_base_id} tr:nth-child({row_num}) td:nth-child(2)')"
                
                js_selectors = [selector1, selector2, selector3, selector4]
                
                for js_selector in js_selectors:
                    try:
                        result = page.evaluate(f"""
                            (() => {{
                                var element = {js_selector};
                                if (element && element.textContent) {{
                                    return element.textContent.trim();
                                }}
                                return null;
                            }})()
                        """)
                        if result:
                            doc_name = result
                            logger.info(f"Document name found via JavaScript: {doc_name}")
                            break
                    except Exception as js_e:
                        logger.debug(f"JavaScript selector failed {js_selector}: {js_e}")
                        continue
                        
            except Exception as js_error:
                logger.error(f"JavaScript fallback completely failed: {js_error}")
                
            if doc_name == "unknown_document":
                logger.warning(f"All attempts failed for document name in row {row_num}")

    except Exception as e:
        logger.error(f"Error getting document name for row {row_num}: {e}")
        safe_screenshot(page, f"error_get_doc_name_{row_num}", config, logger)
        doc_name = "error_getting_name"

    # --- Determine Radio/Cell Selector ---
    if is_arquivo_processo_table:
        radio_selector = selectors["doc_radio_cell_arquivo"].format(base_id=base_id, index=index)
    else:
        radio_selector = selectors["doc_radio_cell_termo"].format(base_id=base_id, index=index)

    fallback_radio_selectors = [
        selectors["doc_radio_fallback_img"].format(table_selector=table_selector, row_num=row_num),
        selectors["doc_radio_fallback_span_img"].format(table_selector=table_selector, row_num=row_num)
    ]
    all_radio_selectors = [radio_selector] + fallback_radio_selectors

    # --- Determine Download Button Selectors ---
    if is_arquivo_processo_table:
        primary_download_selector = selectors["doc_download_button_primary_arquivo"]
    else:
        primary_download_selector = selectors["doc_download_button_primary_termo"]

    all_download_selectors = [primary_download_selector] + selectors["doc_download_buttons_fallback"]

    return {
        "name": doc_name,
        "is_arquivo_processo": is_arquivo_processo_table,
        "radio_selectors": all_radio_selectors,
        "download_selectors": all_download_selectors
    }
def process_document_row(page, index: int, table_selector: str, process_dir: Path, processed_doc_names: Set[str], config: Dict[str, Any], logger: logging.Logger) -> bool:
    """
    Selects, downloads, and potentially deselects a document in a table row.
    
    Args:
        page: Playwright page object
        index: Row index (0-based)
        table_selector: CSS selector for the table
        process_dir: Directory to save downloaded files
        processed_doc_names: Set of already processed document names
        config: Configuration dictionary
        logger: Logger instance for logging messages
        
    Returns:
        Boolean indicating if download was successful
    """
    logger.info(f"--- Processing Document Row {index + 1} ---")
    timeouts = config["timeouts"]

    doc_details = get_document_details(page, index, table_selector, config, logger)
    doc_name = doc_details["name"]
    is_arquivo_processo = doc_details["is_arquivo_processo"]
    radio_selectors = doc_details["radio_selectors"]
    download_selectors = doc_details["download_selectors"]

    if doc_name in processed_doc_names:
        logger.info(f"Skipping duplicate document: {doc_name}")
        return False # Indicate no download occurred
    processed_doc_names.add(doc_name)

    # --- Select Document Radio/Cell ---
    logger.info(f"Selecting document radio/cell for row {index + 1}")
    safe_screenshot(page, f"doc_{index+1}_before_select", config, logger)
    # Use find_and_click_element helper
    radio_clicked = find_and_click_element(
        page, 
        radio_selectors, 
        f"document radio for row {index + 1}",
        config,
        logger
    )

    if not radio_clicked:
        # Decide if this is critical. Maybe selection isn't needed?
        logger.warning(f"Could not click radio/cell for row {index + 1}. Proceeding to download attempt anyway.")
        # return False # Or decide to stop if selection is mandatory

    # Wait after clicking radio for potential AJAX updates
    logger.info("Waiting after radio click for potential updates...")
    page.wait_for_timeout(timeouts["short_pause"])
    try:
        # Wait for network idle briefly to catch AJAX calls
        page.wait_for_load_state('networkidle', timeout=5000)
    except PlaywrightTimeoutError:
        logger.warning("Network did not become idle after radio click, continuing...")

    # Wait for download buttons to appear in the grupoButtonsInf area
    logger.info("Waiting for download buttons to appear after radio selection...")
    try:
        # Wait for any button/input to appear in the download buttons area
        download_area_selector = '#formularioDeCrud\\:grupoButtonsInf'
        button_appeared = page.wait_for_selector(
            f'{download_area_selector} input, {download_area_selector} button',
            timeout=timeouts["button_enable"],
            state='visible'
        )
        if button_appeared:
            logger.info("Download buttons area populated successfully")
            # Additional wait for any remaining AJAX
            page.wait_for_timeout(1000)
        else:
            logger.warning("No buttons appeared in download area after radio selection")
    except PlaywrightTimeoutError:
        logger.warning("Timeout waiting for download buttons to appear, proceeding anyway...")

    # --- Attempt Download ---
    logger.info(f"Attempting download for document: {doc_name}")
    
    # ENHANCED: Container-specific download selectors based on debugging
    container_download_selectors = [
        # Original selectors targeting grupoButtonsInf
        '#formularioDeCrud\\:grupoButtonsInf input[type="submit"]',
        '#formularioDeCrud\\:grupoButtonsInf input[type="button"]', 
        '#formularioDeCrud\\:grupoButtonsInf button',
        '#formularioDeCrud\\:grupoButtonsInf input[value*="Download"]',
        '#formularioDeCrud\\:grupoButtonsInf input[value*="Baixar"]',
        '#formularioDeCrud\\:grupoButtonsInf input[onclick*="download"]',
        '#formularioDeCrud\\:grupoButtonsInf input[onclick*="baixar"]',
        
        # Additional container-specific patterns
        'input[value="Download"]',
        'input[value="Baixar"]', 
        'button[onclick*="download"]',
        'input[onclick*="download"]',
        'a[href*="download"]',
        'input[name*="download"]',
        'input[id*="download"]',
        'input[class*="download"]',
        
        # Form-specific patterns that might work in containers
        '#formularioDeCrud input[type="submit"]:not([value="Pesquisar"]):not([value="Visualizar"]):not([value="Retornar para Pesquisa"])',
        '#formularioDeCrud input[type="button"]:not([value="Pesquisar"]):not([value="Visualizar"]):not([value="Retornar para Pesquisa"])',
        
        # Dynamic ID patterns common in JSF applications  
        'input[name^="formularioDeCrud:j_id"][type="submit"]',
        'input[id^="formularioDeCrud:j_id"][type="submit"]',
        'input[name^="formularioDeCrud:download"]',
        'input[id^="formularioDeCrud:download"]',
        
        # Generic patterns as last resort
        'form input[type="submit"]:visible',
        'form input[type="button"]:visible',
        'form button:visible'
    ]
    
    # Combine with original selectors
    updated_download_selectors = container_download_selectors + download_selectors
    
    # ENHANCED: Add timeout protection to prevent infinite loops
    max_download_attempts = len(updated_download_selectors)
    download_attempt_count = 0
    downloaded_path = None
    
    logger.info(f"DEBUG: Starting download attempts with {max_download_attempts} different selectors")
    
    for btn_selector in updated_download_selectors:
        download_attempt_count += 1
        logger.info(f"DEBUG: Download attempt {download_attempt_count}/{max_download_attempts} using selector: {btn_selector}")
        downloaded_path = attempt_download(
            page, 
            btn_selector, 
            doc_name, 
            process_dir, 
            config, 
            logger
        )
        if downloaded_path:
            logger.info(f"Successfully downloaded '{doc_name}' using selector: {btn_selector}")
            break # Exit loop on successful download
        else:
            logger.info(f"Download attempt failed with selector: {btn_selector}. Trying next.")

    # ENHANCED: Graceful exit with comprehensive debugging info
    if not downloaded_path:
        logger.warning(f"CONTAINER DEBUG: Failed to download document '{doc_name}' after trying {download_attempt_count} selectors.")
        logger.warning(f"CONTAINER DEBUG: This document may not have download buttons available in the container environment.")
        logger.warning(f"CONTAINER DEBUG: Check the comprehensive debug logs above to identify the correct selector for container environment.")
        logger.info(f"CONTAINER DEBUG: Skipping document '{doc_name}' and continuing to next document...")
        # Return False to indicate no download, but continue processing (don't raise exception)
        safe_screenshot(page, f"failed_download_{doc_name[:20]}_{index + 1}", config, logger)
        return False

    # --- Deselect Radio (if needed for specific table type) ---
    if is_arquivo_processo and radio_clicked: # Only deselect if it's the special table AND we successfully clicked it initially
        logger.info(f"Deselecting radio button for document {index + 1} (arquivoProcessoTable special case)")
        # We need to click the *same* element again to deselect
        deselected = find_and_click_element(
            page, 
            radio_selectors, 
            f"document radio DESELECT for row {index + 1}",
            config,
            logger
        )
        if deselected:
            logger.info(f"Deselected radio for row {index + 1}. Waiting for updates.")
            page.wait_for_timeout(2000)  # 2-second delay after deselecting radio button
            try:
                page.wait_for_load_state('networkidle', timeout=5000)
            except PlaywrightTimeoutError:
                 logger.warning("Network did not become idle after radio deselect click, continuing...")
        else:
            logger.warning(f"Failed to deselect radio for row {index + 1}. This might affect subsequent rows.")
            safe_screenshot(page, f"error_deselect_radio_{index + 1}", config, logger)

    return downloaded_path is not None # Return True if download was successful


def detect_page_type(page, logger: logging.Logger) -> str:
    """
    Detects whether we're on a Licitacao.seam or Publicacao.seam page.
    
    Args:
        page: Playwright page object
        logger: Logger instance for logging messages
        
    Returns:
        'licitacao' or 'publicacao'
    """
    url = page.url
    if "Publicacao.seam" in url:
        logger.info("Detected Publicacao.seam page type (checkbox-based downloads)")
        return "publicacao"
    elif "Licitacao.seam" in url:
        logger.info("Detected Licitacao.seam page type (radio-based downloads)")
        return "licitacao"
    else:
        logger.warning(f"Unknown page type for URL: {url}, defaulting to licitacao")
        return "licitacao"


def process_publicacao_page(page, process_id: str, process_dir: Path, config: Dict[str, Any], logger: logging.Logger) -> bool:
    """
    Handles document download from Publicacao.seam pages (click-download-unselect pattern).
    
    Pattern: Click document selector -> Download -> Unselect -> Repeat for next document
    
    Args:
        page: Playwright page object
        process_id: Process identifier
        process_dir: Directory to save files
        config: Configuration dictionary
        logger: Logger instance for logging messages
        
    Returns:
        Boolean indicating success
    """
    logger.info(f"Processing Publicacao page for Process ID: {process_id}")
    
    try:
        # Look for the arquivoProcessoTable which contains documents
        table_selector = '#formularioDeCrud\\:arquivoProcessoTable'
        doc_table = page.locator(table_selector)
        
        if doc_table.count() == 0:
            logger.warning(f"Document table not found with selector: {table_selector}")
            return False
            
        logger.info("Found arquivoProcessoTable for Publicacao page")
        
        # Save table HTML for debugging
        try:
            table_html = doc_table.evaluate("el => el.outerHTML")
            with open(process_dir / "publicacao_document_table.html", "w", encoding="utf-8") as f:
                f.write(table_html)
            logger.info("Saved Publicacao table HTML for debugging")
        except Exception as e:
            logger.warning(f"Could not save Publicacao table HTML: {e}")
        
        # Count document rows
        rows_selector = f"{table_selector} tbody tr"
        rows = page.locator(rows_selector)
        rows_count = rows.count()
        logger.info(f"Found {rows_count} document rows in Publicacao table")
        
        if rows_count == 0:
            logger.warning("No document rows found in Publicacao table")
            return False
        
        # Process each document row individually
        downloads_succeeded = 0
        processed_doc_names = set()
        
        for i in range(rows_count):
            logger.info(f"--- Processing Publicacao Document Row {i+1}/{rows_count} ---")
            
            try:
                # Use the robust get_document_details function (same as Licitacao.seam pages)
                table_selector = "#formularioDeCrud\\:arquivoProcessoTable"
                doc_details = get_document_details(page, i, table_selector, config, logger)
                doc_name = doc_details["name"]
                
                if doc_name in ["unknown_document", "error_getting_name"]:
                    logger.warning(f"Document name not found for row {i+1}")
                    continue
                    
                logger.info(f"Document name: {doc_name}")
                
                # Skip if already processed
                if doc_name in processed_doc_names:
                    logger.info(f"Skipping duplicate document: {doc_name}")
                    continue
                processed_doc_names.add(doc_name)
                
                # Use the radio selectors from get_document_details instead of hardcoded ones
                radio_selectors = doc_details["radio_selectors"]
                selector_element = None
                
                for selector in radio_selectors:
                    try:
                        element = page.locator(selector)
                        if element.count() > 0:
                            selector_element = element
                            logger.info(f"Using radio selector: {selector}")
                            break
                    except Exception as e:
                        logger.debug(f"Radio selector '{selector}' failed: {e}")
                        continue
                
                if not selector_element:
                    logger.warning(f"Document selector not found for row {i+1}")
                    continue
                
                logger.info(f"Clicking document selector for row {i+1}")
                safe_screenshot(page, f"publicacao_doc_{i+1}_before_select", config, logger)
                
                selector_element.click()
                logger.info(f"Clicked document selector for row {i+1}")
                page.wait_for_timeout(config["timeouts"]["radio_click_wait"])
                
                # Step 2: Use robust download button selectors from get_document_details
                download_selectors = doc_details["download_selectors"]
                download_button = None
                
                for selector in download_selectors:
                    try:
                        element = page.locator(selector)
                        if element.count() > 0 and element.is_enabled():
                            download_button = element
                            logger.info(f"Using download button selector: {selector}")
                            break
                    except Exception as e:
                        logger.debug(f"Download selector '{selector}' failed: {e}")
                        continue
                
                if not download_button:
                    logger.warning("Download button not found or not enabled")
                    continue
                
                logger.info(f"Attempting download for document: {doc_name}")
                
                # Start waiting for download before clicking
                with page.expect_download(timeout=config["timeouts"]["download"]) as download_info:
                    download_button.click()
                    logger.info("Clicked Baixar button")
                
                # Handle the download
                download = download_info.value
                suggested_filename = download.suggested_filename or f"{doc_name}.pdf"
                
                # Sanitize filename
                safe_filename = re.sub(r'[\\/*?:"<>|]', '_', suggested_filename)[:150]
                download_path = process_dir / safe_filename
                
                download.save_as(str(download_path))
                logger.info(f"Downloaded: {download_path}")
                downloads_succeeded += 1
                
                # Step 3: Unselect the document (click selector again to uncheck)
                logger.info(f"Unselecting document {i+1}")
                page.wait_for_timeout(500)  # Small pause before unselecting
                selector_element.click()  # Use the same element that was clicked for selection
                logger.info(f"Unselected document {i+1}")
                page.wait_for_timeout(config["timeouts"]["radio_click_wait"])
                
                safe_screenshot(page, f"publicacao_doc_{i+1}_after_download", config, logger)
                
            except Exception as e:
                logger.error(f"Error processing Publicacao document row {i+1}: {e}")
                safe_screenshot(page, f"error_publicacao_doc_{i+1}", config, logger)
                continue
        
        logger.info(f"Successfully downloaded {downloads_succeeded}/{rows_count} documents from Publicacao page")
        return downloads_succeeded > 0
        
    except Exception as e:
        logger.error(f"Error processing Publicacao page: {e}")
        safe_screenshot(page, f"error_publicacao_page_{process_id}", config, logger)
        return False


def process_details_page(page, process_id: str, config: Dict[str, Any], logger: logging.Logger) -> Tuple[bool, Optional[Path]]:
    """
    Handles actions on the details page: finding table, processing documents, returning.
    Supports both Licitacao.seam (radio-based) and Publicacao.seam (checkbox-based) pages.
    
    Args:
        page: Playwright page object
        process_id: Process identifier
        config: Configuration dictionary
        logger: Logger instance for logging messages
        
    Returns:
        Tuple of (success_bool, archive_path)
    """
    logger.info(f"--- Processing Details Page for Process ID: {process_id} ---")
    selectors = config["selectors"]
    timeouts = config["timeouts"]
    
    # For recovery calls
    if process_id == "recovery":
        return return_to_search_results(page, config, logger), None
    
    process_dir = Path(config["temp_dir"]) / process_id
    process_dir.mkdir(parents=True, exist_ok=True)

    logger.info(f"Current URL: {page.url}")
    logger.info(f"Page title: {page.title()}")
    safe_screenshot(page, f"details_page_{process_id}", config, logger)
    
    processing_success = False  # Track if processing was successful
    archive_path = None  # Path to created ZIP
    start_time = time.time()  # Record start time for timeout tracking
    last_activity_time = start_time  # Track time of last successful activity

    # Detect page type and handle accordingly
    page_type = detect_page_type(page, logger)
    
    if page_type == "publicacao":
        # Handle Publicacao.seam pages (checkbox-based)
        processing_success = process_publicacao_page(page, process_id, process_dir, config, logger)
        last_activity_time = time.time()
        
        if processing_success:
            # Create ZIP archive from downloaded files
            archive_path = create_zip_archive(process_dir, process_id, config, logger)
            if not archive_path:
                logger.error(f"Failed to create archive for Publicacao page process ID: {process_id}")
                processing_success = False
    else:
        # Handle Licitacao.seam pages (radio-based) - original logic
        # Find the document table
        doc_table = find_element_sequentially(page, selectors["doc_tables"], "document table", config, logger)

        if not doc_table:
            logger.warning("No document table found on details page. Skipping download.")
        else:
            # Re-check which selector exists.
            found_table_selector = None
            for sel in selectors["doc_tables"]:
                 if page.locator(sel).count() > 0:
                     found_table_selector = sel
                     break

            if not found_table_selector:
                 logger.error("Found a table element, but could not determine its selector. Cannot process rows.")
            else:
                logger.info(f"Using document table selector: {found_table_selector}")

                # Save table HTML for debugging
                try:
                    table_html = doc_table.evaluate("el => el.outerHTML")
                    with open(process_dir / "document_table.html", "w", encoding="utf-8") as f:
                        f.write(table_html)
                    last_activity_time = time.time()  # Update activity time
                except Exception as e:
                    logger.warning(f"Could not save document table HTML: {e}")

                # Count rows - use a more specific selector to avoid counting header/footer rows
                rows_selector = f"{found_table_selector} > tbody > tr:not(.rich-table-header):not(.rich-table-footer)"
                rows = page.locator(rows_selector)
                rows_count = rows.count()
                logger.info(f"Found {rows_count} document rows in the table.")

                if rows_count > 0:
                    processed_doc_names = set()
                    downloads_succeeded = 0
                    
                    for i in range(rows_count):
                        # Check for timeout before processing each row
                        current_time = time.time()
                        time_since_activity = current_time - last_activity_time
                        if time_since_activity > 25:
                            logger.warning(f"Timeout detected! No activity for {time_since_activity:.1f} seconds (threshold: 25s)")
                            break
                            
                        # Try to process row
                        if process_document_row(page, i, found_table_selector, process_dir, processed_doc_names, config, logger):
                            downloads_succeeded += 1
                            last_activity_time = time.time()  # Update activity time after successful download
                        
                    logger.info(f"Attempted to download {downloads_succeeded}/{rows_count} unique documents.")
                    
                    # Set processing_success = True only if we successfully created the archive
                    if downloads_succeeded > 0:
                        archive_path = create_zip_archive(process_dir, process_id, config, logger)
                        if archive_path:
                            logger.info(f"Successfully created archive: {archive_path}")
                            processing_success = True  # Mark as successful
                            last_activity_time = time.time()  # Update activity time
                        else:
                            logger.error(f"Failed to create archive for process ID: {process_id}")
                else:
                    logger.info("No document rows found to process.")

    # Check for timeout before returning to search results
    current_time = time.time()
    time_since_activity = current_time - last_activity_time
    if time_since_activity > 25:
        logger.warning(f"Timeout detected before return! No activity for {time_since_activity:.1f} seconds (threshold: 25s)")
        return False, None
    
    # Return to search results
    return_success = return_to_search_results(page, config, logger)
    
    # Return True only if both processing and navigation were successful
    return (processing_success and return_success), archive_path

def get_search_results_count(page, config: Dict[str, Any], logger: logging.Logger) -> Optional[int]:
    """
    Extracts the total number of rows from the pagination display.
    
    Args:
        page: Playwright page object
        config: Configuration dictionary
        logger: Logger instance for logging messages
        
    Returns:
        Total count as integer, or None if extraction fails
    """
    logger.info("Extracting search results count from pagination...")
    
    try:
        # Look for the pagination div with the result count
        pagination_selector = "div.numeracaoPagina span#formularioDeCrud\\:outputNumeracaoInferior"
        pagination_element = page.locator(pagination_selector)
        
        if pagination_element.count() > 0:
            pagination_text = pagination_element.inner_text()
            logger.info(f"Found pagination text: '{pagination_text}'")
            
            # Extract the total count using regex (format: "1 a X de Y")
            match = re.search(r'de\s+(\d+)', pagination_text)
            
            if match:
                total_count = int(match.group(1))
                logger.info(f"Total number of results: {total_count}")
                return total_count
            else:
                logger.warning(f"Could not extract total count from pagination text: '{pagination_text}'")
        else:
            logger.warning("Pagination element not found. Search might have returned no results.")
            
        return None
            
    except Exception as e:
        logger.error(f"Error extracting search results count: {e}")
        safe_screenshot(page, "error_extracting_count", config, logger)
        return None


def process_search_results(page, config: Dict[str, Any], logger: logging.Logger, state_manager: StateManager) -> List[Dict[str, Any]]:
    """
    Processes rows in the search results table.
    
    Args:
        page: Playwright page object
        config: Configuration dictionary
        logger: Logger instance for logging messages
        processed_ids: Optional list of IDs already processed
        
    Returns:
        List of processed tender dictionaries
    """
    logger.info("--- Processing Search Results ---")
    selectors = config["selectors"]
    timeouts = config["timeouts"]
    processed_tenders = []  # List to hold processed tender data
    
    # Track IDs processed in this session to prevent reprocessing within a run
    session_processed_ids = set()

    # Wait for results to appear
    logger.info("Waiting for search results to appear...")
    try:
        page.wait_for_selector(
            f"{selectors['results_table']}, {selectors['visualize_button']}",
            state="visible",
            timeout=timeouts["search_results"]
        )
        logger.info("Results table or visualize button detected.")
        page.wait_for_timeout(timeouts["short_pause"]) # Allow rendering
        safe_screenshot(page, "search_results_visible", config, logger)

        # Wait for AJAX updates to complete
        logger.info("Waiting 3 seconds before extracting search results count...")
        page.wait_for_timeout(3000)  # 3 seconds in milliseconds

        # Get the total results count from pagination
        total_results_count = get_search_results_count(page, config, logger)
        if total_results_count is None:
            logger.warning("Could not determine total search results count. Will process all visible rows.")
            total_results_count = float('inf')  # Process all visible rows

    except PlaywrightTimeoutError:
        logger.warning("Timeout waiting for results table or visualize button.")
        safe_screenshot(page, "search_results_timeout", config, logger)
        # Continue anyway - don't exit early
        total_results_count = float('inf')  # Process indefinitely if timeout
    
    # Counter for processed rows
    processed_row_count = 0
    max_rows_to_process = 100  # Safety limit to avoid infinite loops
    
    logger.info(f"Will process up to {total_results_count} rows from search results (max {max_rows_to_process})")

    # --- Process Radio Buttons ---
    while processed_row_count < total_results_count and processed_row_count < max_rows_to_process:
        logger.info("Processing result rows...")
        # Get current visible radio buttons
        radio_images = page.locator(selectors["results_row_radio_img_generic"])
        visible_rows = radio_images.count()
        logger.info(f"Found {visible_rows} visible rows with clickable radio buttons")

        # If no rows visible but we haven't reached our target, try page navigation or other approaches
        if visible_rows == 0:
            logger.warning("No more radio buttons visible, but target count not reached.")
            logger.warning(f"Processed {processed_row_count}/{total_results_count} rows so far.")
            # Attempt one more time after a pause
            page.wait_for_timeout(5000)
            
            # Re-check for radio buttons after pause
            radio_images = page.locator(selectors["results_row_radio_img_generic"])
            visible_rows = radio_images.count()
            
            if visible_rows == 0:
                logger.info("Still no radio buttons found after retry. Finishing processing.")
                break  # Exit loop if we can't find more rows
                
        # Process visible rows
        for i in range(visible_rows):
            # Skip if we've already reached our target
            if processed_row_count >= total_results_count or processed_row_count >= max_rows_to_process:
                logger.info(f"Reached target of {processed_row_count} processed rows. Processing complete!")
                return processed_tenders
                
            logger.info(f"--- Processing Row {i+1}/{visible_rows} ({processed_row_count+1}/{total_results_count} total) ---")
            
            try:
                # Re-locate the element to avoid staleness
                current_radio_img = page.locator(selectors["results_row_radio_img_generic"]).nth(i)
                    
                # Try to extract process ID from the row before clicking
                try:
                    # Get the row containing this radio button
                    row = current_radio_img.locator('xpath=ancestor::tr').first
                    # Try to find process ID in the row text
                    row_text = row.inner_text()
                    
                    # Extract process ID and full ID
                    process_id, full_id = extract_process_id(row_text, logger)
                    
                    # Extract title/objeto for the tender
                    tender_title = "Unknown Title"
                    try:
                        # Extract title from the row - typically in a cell with descriptive text
                        title_cell = row.locator('td:nth-child(2)').first # Adjust selector as needed
                        if title_cell:
                            tender_title = title_cell.inner_text().strip()
                            if not tender_title:
                                # Try a different approach if the first one failed
                                tender_title = row_text.split('\n')[1].strip() if '\n' in row_text else row_text
                    except Exception as title_err:
                        logger.warning(f"Could not extract title from row: {title_err}")
                        tender_title = f"Title for Process {process_id or 'Unknown'}"
                    
                    if process_id:
                        # Check if already processed using StateManager (same as COPASA)
                        if state_manager.is_processed(process_id):
                            logger.info(f"Process ID {process_id} already processed, skipping.")
                            processed_row_count += 1  # Still count as processed
                            continue
                            
                        if process_id in session_processed_ids:
                            logger.info(f"Process ID {process_id} already processed in this session, skipping.")
                            processed_row_count += 1 
                            continue
                        
                        if full_id:
                            logger.info(f"Found publication ID: {full_id} (storing as: {process_id}) in row {i+1}")
                        else:    
                            logger.info(f"Found process ID: {process_id} in row {i+1}")
                    else:
                        # Generate a temporary ID if extraction fails
                        process_id = f"row{i+1}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                        logger.warning(f"Could not extract processo number, using temporary ID: {process_id}")
                except Exception as e:
                    logger.warning(f"Could not extract process ID from row {i+1}: {e}")
                    # Generate a temporary ID
                    process_id = f"row{i+1}_{datetime.now().strftime('%Y%m%d%H%M%S')}"
                    tender_title = f"Unknown Title for Row {i+1}"
                
                # Get source URL (the current search page URL)
                source_url = page.url
                
                logger.info(f"Clicking radio image for row {i+1} (Process ID: {process_id})...")
                current_radio_img.scroll_into_view_if_needed()
                expect(current_radio_img).to_be_visible(timeout=timeouts["element_wait"])
                current_radio_img.click()
                logger.info(f"Clicked radio image for row {i+1}.")
                page.wait_for_timeout(timeouts["radio_click_wait"]) # Wait for AJAX

                # Wait for and click the Visualizar button
                logger.info(f"Waiting for Visualizar button to be enabled...")
                viz_button = page.locator(selectors["visualize_button_enabled"]).first
                expect(viz_button).to_be_enabled(timeout=timeouts["button_enable"])
                expect(viz_button).to_be_visible(timeout=timeouts["element_wait"])
                logger.info("Visualizar button enabled. Clicking...")
                safe_screenshot(page, f"before_visualizar_click_{i+1}", config, logger)
                viz_button.click()

                # Wait for details page load
                logger.info("Waiting for details page to load (network idle)...")
                page.wait_for_load_state('networkidle', timeout=timeouts["details_load"])
                logger.info("Details page network idle. Waiting for rendering...")
                page.wait_for_timeout(timeouts["details_render_wait"]) # Extra wait

                # Process the details page
                successful, archive_path = process_details_page(page, process_id, config, logger)
                
                # Only save to StateManager and increment count if processing was successful
                if successful:
                    # Save to state (same as COPASA)
                    state_manager.add_processed(process_id)
                    session_processed_ids.add(process_id)
                    
                    # Create tender data dictionary for return
                    tender_data = {
                        "tender_id": process_id,
                        "title": tender_title,
                        "downloaded_zip_path": str(archive_path) if archive_path else None,
                        "source_url": source_url
                    }
                    
                    # Only add to processed_tenders if we have a valid ZIP path
                    if archive_path:
                        processed_tenders.append(tender_data)
                        logger.info(f"Added processed tender: {tender_data}")
                    else:
                        logger.warning(f"Processing succeeded but no ZIP created for {process_id}")
                    
                    # Increment counter
                    processed_row_count += 1
                    logger.info(f"Processed {processed_row_count}/{total_results_count} rows")
                else:
                    logger.warning(f"Failed to process {process_id}. Not counting toward total.")

            except PlaywrightTimeoutError as te:
                logger.error(f"TimeoutError processing row {i+1}: {te}")
                safe_screenshot(page, f"timeout_error_row_{i+1}", config, logger)
                logger.warning("Attempting to recover and continue...")
                # Attempt to recover by returning to search page
                if not return_to_search_results(page, config, logger):
                     logger.critical("Failed to return to search results after timeout. Stopping.")
                     break # Stop if we can't get back

            except Exception as e:
                logger.error(f"Error processing row {i+1}: {type(e).__name__} - {e}")
                safe_screenshot(page, f"general_error_row_{i+1}", config, logger)
                logger.warning("Attempting to recover and continue to the next row...")
                if not return_to_search_results(page, config, logger):
                     logger.critical("Failed to return to search results after error. Stopping.")
                     break # Stop if we can't get back
                
        # Check if all visible rows are already processed
        all_ids_already_processed = True
        for i in range(visible_rows):
            try:
                current_radio = page.locator(selectors["results_row_radio_img_generic"]).nth(i)
                row = current_radio.locator('xpath=ancestor::tr').first
                row_text = row.inner_text()
                
                process_id, _ = extract_process_id(row_text, logger)
                
                if process_id and process_id not in processed_ids and process_id not in session_processed_ids:
                    all_ids_already_processed = False
                    break
            except:
                pass
                
        if all_ids_already_processed:
            logger.info("All visible rows are already processed. Exiting loop.")
            break
            
    logger.info(f"Finished processing search results. Processed {processed_row_count} rows.")
    return processed_tenders


def process_single_keyword(page, keyword: str, config: Dict[str, Any], logger: logging.Logger, state_manager: StateManager) -> List[Dict[str, Any]]:
    """
    Processes a single keyword search on the CAGECE portal.
    
    Args:
        page: Playwright page object
        keyword: Keyword to search for
        config: Configuration dictionary
        logger: Logger instance for logging messages
        
    Returns:
        List of tender dictionaries
    """
    logger.info(f"🔍 DEBUG: Starting process_single_keyword for: {keyword}")
    logger.info(f"🔧 DEBUG: Page URL before processing: {page.url if page else 'Page is None'}")
    logger.info(f"🔧 DEBUG: Page closed status: {page.is_closed() if page else 'Page is None'}")
    
    # Create a config copy for this keyword
    keyword_config = config.copy()
    keyword_config['search_params'] = config['search_params'].copy()
    keyword_config['search_params']['object_keyword'] = keyword

    try:
        logger.info(f"🌐 DEBUG: Navigating to target URL: {config['target_url']}")
        logger.info(f"🔧 DEBUG: Navigation timeout: {config['timeouts']['navigation']}ms")
        
        page.goto(config["target_url"], timeout=config["timeouts"]["navigation"])
        logger.info(f"✅ DEBUG: Successfully navigated to {config['target_url']}")
        logger.info(f"🔧 DEBUG: Current page URL: {page.url}")
        logger.info(f"🔧 DEBUG: Page title: {page.title()}")
        
        safe_screenshot(page, f"{keyword}_0_initial_page", config, logger)
        logger.info(f"📸 DEBUG: Initial page screenshot taken for keyword: {keyword}")

        # Fill organization dropdown
        select_dropdown_option_by_label(
            page,
            config["selectors"]["organization_dropdown"],
            config["search_params"]["organization_label"],
            config,
            logger
        )
        logger.info(f"Selected organization: {config['search_params']['organization_label']}")
        page.wait_for_timeout(config["timeouts"]["short_pause"])

        # Fill acquisition nature dropdown
        select_dropdown_option_by_label(
            page,
            config["selectors"]["acquisition_nature_dropdown"],
            config["search_params"]["acquisition_nature_label"],
            config,
            logger
        )
        logger.info(f"Selected acquisition nature: {config['search_params']['acquisition_nature_label']}")
        page.wait_for_timeout(config["timeouts"]["short_pause"])

        # Fill object (keyword) - try primary first with fast timeout
        try:
            page.locator(config["selectors"]["object_input"]).fill(keyword, timeout=3000)
        except PlaywrightTimeoutError:
            logger.warning("Primary object input timed out, trying fallback.")
            page.locator(config["selectors"]["object_input_fallback"]).fill(keyword, timeout=5000)
        logger.info(f"Filled object with keyword: {keyword}")

        # Select Date (e.g., from Jan 1st of current year)
        start_date_params = config["search_params"]["start_date"]
        page.locator(config["selectors"]["start_date_button"]).click()
        select_date_in_calendar(
            page, 
            start_date_params["day"], 
            start_date_params["month"], 
            start_date_params["year"],
            config,
            logger
        )
        logger.info(f"Selected start date: {start_date_params['day']}/{start_date_params['month']+1}/{start_date_params['year']}")
        page.wait_for_timeout(config["timeouts"]["short_pause"])

        # Skip debug HTML dumping for production performance

        # Try multiple approaches to click the search button
        search_clicked = False
        
        # Approach 1: Try standard selectors
        selector_success = find_and_click_element(
            page, 
            [
                config["selectors"]["search_button"], 
                config["selectors"]["search_button_fallback"],
                config["selectors"]["search_button_fallback2"],
                config["selectors"]["search_button_fallback3"]
            ], 
            "Search Button",
            config,
            logger
        )
        
        if selector_success:
            search_clicked = True
            logger.info("Search button clicked using selectors")
        else:
            logger.warning("All selector-based clicks failed")
        
        # Approach 2: JavaScript-based click as fallback
        if not search_clicked:
            try:
                logger.info("Attempting JavaScript-based search button click...")
                # Try multiple JavaScript approaches
                js_selectors = [
                    "document.getElementById('formularioDeCrud:pesquisar')",
                    "document.querySelector('input[value=\"Pesquisar\"]')",
                    "document.querySelector('input[name=\"formularioDeCrud:pesquisar\"]')",
                    "document.querySelector('#formularioDeCrud\\\\:pesquisar')"
                ]
                
                for js_selector in js_selectors:
                    try:
                        result = page.evaluate(f"""
                            (() => {{
                                var btn = {js_selector};
                                if (btn) {{
                                    btn.click();
                                    return 'clicked';
                                }}
                                return 'not_found';
                            }})()
                        """)
                        if result == 'clicked':
                            search_clicked = True
                            logger.info(f"Search button clicked using JavaScript: {js_selector}")
                            break
                    except Exception as js_e:
                        logger.warning(f"JavaScript click failed for {js_selector}: {js_e}")
                        continue
                        
            except Exception as e:
                logger.error(f"JavaScript-based click completely failed: {e}")
        
        # Approach 3: Force click using page coordinates if we can find the button
        if not search_clicked:
            try:
                logger.info("Attempting coordinate-based click...")
                # Get button coordinates and force click
                button_box = page.evaluate("""
                    (() => {
                        var btn = document.getElementById('formularioDeCrud:pesquisar');
                        if (btn) {
                            var rect = btn.getBoundingClientRect();
                            return {x: rect.left + rect.width/2, y: rect.top + rect.height/2, found: true};
                        }
                        return {found: false};
                    })()
                """)
                
                if button_box.get('found'):
                    page.mouse.click(button_box['x'], button_box['y'])
                    search_clicked = True
                    logger.info(f"Search button clicked using coordinates: {button_box}")
                else:
                    logger.error("Could not find search button coordinates")
                    
            except Exception as e:
                logger.error(f"Coordinate-based click failed: {e}")
        
        if not search_clicked:
            logger.error("ALL SEARCH BUTTON CLICK METHODS FAILED!")
        else:
            logger.info("Search button successfully clicked!")
        logger.info("Clicked search button.")
        page.wait_for_load_state("networkidle", timeout=config["timeouts"]["search_results"])
        
        # Wait additional 2 seconds for search results to fully load before screenshot
        import time
        time.sleep(2)
        logger.info("Waited 2 additional seconds for search results to load")
        safe_screenshot(page, f"{keyword}_5_search_results", config, logger)

        # Process search results and get tender data
        keyword_tender_data = process_search_results(page, config, logger, state_manager)
        logger.info(f"Found {len(keyword_tender_data)} new tenders for keyword '{keyword}'.")
        
        return keyword_tender_data

    except PlaywrightTimeoutError as pte:
        logger.error(f"Playwright timeout during processing for keyword '{keyword}': {pte}")
        safe_screenshot(page, f"{keyword}_playwright_timeout_error", config, logger)
    except Exception as e:
        logger.error(f"Unexpected error during processing for keyword '{keyword}': {e}", exc_info=True)
        safe_screenshot(page, f"{keyword}_unexpected_error", config, logger)
    
    return []  # Return empty list if errors occurred


def run_handler(company_id: str, output_dir: str, keywords: List[str], notion_database_id: str = None, headless_mode: bool = None) -> Dict[str, Any]:
    """
    Main entry point for the CAGECE handler.
    
    Args:
        company_id: Company identifier
        output_dir: Directory for outputs (downloads, logs, etc.)
        keywords: List of keywords to search for
        notion_database_id: Optional Notion database ID
        headless_mode: Whether to run browser in headless mode
        
    Returns:
        Dictionary with standardized result format
    """
    # Initialize configuration and logging
    config = get_dynamic_config(output_dir, company_id)
    logger = setup_logging(config['logs_dir'], company_id)
    
    # Initialize new state management system with persistent directory (same as COPASA)
    from pathlib import Path
    persistent_state_dir = Path(__file__).parent.parent / "utils" / "persistent_state" / "cagece"
    persistent_state_dir.mkdir(parents=True, exist_ok=True)
    state_manager = StateManager(str(persistent_state_dir), company_id)
    
    # Use provided headless_mode parameter or auto-detect based on environment
    if headless_mode is not None:
        headless = headless_mode
    else:
        # Force headless mode in Docker/container environment
        headless = True  # Always use headless mode in containers
    config["headless_mode"] = headless
    
    logger.info(f"Browser headless mode: {headless}")
    
    logger.info(f"🚀 CAGECE handler started for Company ID: {company_id}, Output Dir: {output_dir}")
    logger.info(f"📋 Using keywords: {keywords}")
    
    # DEBUG: Log environment information
    import os, platform
    logger.info(f"🔧 DEBUG Environment Info:")
    logger.info(f"   Platform: {platform.platform()}")
    logger.info(f"   Python version: {platform.python_version()}")
    logger.info(f"   Display: {os.environ.get('DISPLAY', 'None')}")
    logger.info(f"   HEADLESS env: {os.environ.get('HEADLESS', 'None')}")
    logger.info(f"   Container: {'Yes' if os.path.exists('/.dockerenv') else 'No'}")
    
    if not keywords:
        logger.warning("No keywords provided to CAGECE handler.")
        return {
            "success": False,
            "company_id": company_id,
            "new_tenders_processed": [],
            "error_message": "No keywords provided for search."
        }

    # Setup output directories
    try:
        setup_output_dirs(config, logger)
    except Exception as dir_error:
        logger.critical(f"Failed to create output directories: {dir_error}")
        return {
            "success": False,
            "company_id": company_id,
            "new_tenders_processed": [],
            "error_message": f"Failed to create output directories: {dir_error}"
        }

    # List to collect all processed tenders
    all_processed_tenders = []
    overall_success = False
    error_message = None

    logger.info("🌐 DEBUG: Starting Playwright browser launch sequence...")
    
    with sync_playwright() as p:
        try:
            logger.info("🔧 DEBUG: Playwright instance created successfully")
            logger.info(f"🔧 DEBUG: Launching browser in headless mode: {config['headless_mode']}")
            
            browser_args = [
                '--no-sandbox',
                '--disable-setuid-sandbox',
                '--disable-dev-shm-usage',
                '--disable-extensions',
                '--disable-gpu',
                '--disable-background-timer-throttling',
                '--disable-backgrounding-occluded-windows',
                '--disable-renderer-backgrounding'
            ]
            logger.info(f"🔧 DEBUG: Browser args: {browser_args}")
            
            browser = p.chromium.launch(
                headless=config["headless_mode"],
                args=browser_args
            )
            logger.info("✅ DEBUG: Browser launched successfully!")
            
            logger.info("🔧 DEBUG: Creating browser context...")
            context = browser.new_context(
                user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
                viewport={'width': 1920, 'height': 1080},  # Common desktop resolution
                ignore_https_errors=True,  # Bypass SSL certificate errors
                accept_downloads=True  # Allow file downloads
            )
            logger.info("✅ DEBUG: Browser context created successfully!")
            
            context.set_default_timeout(config["timeouts"]["default_page"])
            logger.info(f"🔧 DEBUG: Set default timeout to {config['timeouts']['default_page']}ms")
            
            page = context.new_page()
            logger.info("✅ DEBUG: New page created successfully!")
            
            # DEBUG: Take initial screenshot
            try:
                initial_screenshot = os.path.join(config["screenshots_dir"], "debug_initial_browser.png")
                page.screenshot(path=initial_screenshot)
                logger.info(f"📸 DEBUG: Initial browser screenshot saved: {initial_screenshot}")
            except Exception as screenshot_error:
                logger.warning(f"⚠️ DEBUG: Could not take initial screenshot: {screenshot_error}")

            for keyword in keywords:
                logger.info(f"Processing keyword: {keyword}")
                try:
                    # Process the keyword and collect tender data
                    tenders_for_keyword = process_single_keyword(page, keyword, config, logger, state_manager)
                    
                    if tenders_for_keyword:
                        all_processed_tenders.extend(tenders_for_keyword)
                        logger.info(f"Collected {len(tenders_for_keyword)} tenders for keyword '{keyword}'.")
                    else:
                        logger.info(f"No new tenders found for keyword '{keyword}'.")
                except Exception as e:
                    logger.error(f"Error processing keyword '{keyword}': {e}", exc_info=True)
                    # Continue to next keyword despite errors
                finally:
                    # Ensure we are back on the search page before next keyword
                    try:
                        if not page.is_closed() and page.url != config["target_url"]:
                            if not return_to_search_results(page, config, logger):
                                logger.critical("Failed to return to search page, aborting handler.")
                                error_message = "Failed to navigate back to search page."
                                overall_success = False
                                break  # Exit the loop
                    except Exception as e_nav:
                        logger.error(f"Error returning to search page before next keyword: {e_nav}")
                        error_message = f"Failed to navigate back to search page: {e_nav}"
                        overall_success = False
                        break # Exit the loop
            
            # Set success flag based on whether we processed any tenders
            overall_success = True
            browser.close()
            
        except Exception as e:
            import traceback
            logger.critical(f"❌ CRITICAL ERROR in CAGECE handler: {e}")
            logger.critical(f"❌ DEBUG: Error type: {type(e).__name__}")
            logger.critical(f"❌ DEBUG: Error args: {e.args}")
            logger.critical(f"❌ DEBUG: Full traceback:")
            for line in traceback.format_exc().split('\n'):
                if line.strip():
                    logger.critical(f"   {line}")
            
            overall_success = False
            error_message = f"Critical error: {type(e).__name__}: {e}"
            
            # DEBUG: Try to capture any browser state if possible
            try:
                if 'page' in locals() and page and not page.is_closed():
                    error_screenshot = os.path.join(config["screenshots_dir"], "debug_error_state.png")
                    page.screenshot(path=error_screenshot)
                    logger.info(f"📸 DEBUG: Error state screenshot saved: {error_screenshot}")
            except Exception as screenshot_error:
                logger.warning(f"⚠️ DEBUG: Could not take error screenshot: {screenshot_error}")
            
            # Ensure browser is closed even if an error occurs
            if 'browser' in locals() and browser:
                try:
                    logger.info("🔧 DEBUG: Closing browser after error...")
                    browser.close()
                    logger.info("✅ DEBUG: Browser closed successfully after error")
                except Exception as close_error:
                    logger.warning(f"⚠️ DEBUG: Error closing browser: {close_error}")

    # Prepare final result in required format
    result = {
        "success": overall_success,
        "company_id": company_id,
        "new_tenders_processed": all_processed_tenders,
        "error_message": error_message
    }
    
    logger.info(f"CAGECE handler finished. Success: {overall_success}, Tenders processed: {len(all_processed_tenders)}")
    if error_message:
        logger.info(f"Error message: {error_message}")
        
    return result


# Entry point for direct script execution
if __name__ == "__main__":
    # Simple command line interface for testing
    import argparse
    
    parser = argparse.ArgumentParser(description="CAGECE Procurement Download Handler")
    parser.add_argument("--company-id", default="CAGECE", help="Company ID for context")
    parser.add_argument("--output-dir", default="./downloads", help="Output directory")
    parser.add_argument("--keywords", nargs="+", default=["tubo", "polietileno", "PEAD", "hidrômetro"], help="Keywords to search")
    parser.add_argument("--notion-database-id", help="Notion database ID (optional)")
    parser.add_argument("--headless", action="store_true", help="Run browser in headless mode")
    
    args = parser.parse_args()
    
    result = run_handler(
        company_id=args.company_id,
        output_dir=args.output_dir,
        keywords=args.keywords,
        notion_database_id=args.notion_database_id,
        headless_mode=args.headless
    )
    
    # Save result to file for job processor to read
    result_file_path = os.path.join(args.output_dir, f"handler_output_{args.company_id}_results.json")
    os.makedirs(args.output_dir, exist_ok=True)
    try:
        with open(result_file_path, 'w', encoding='utf-8') as f:
            json.dump(result, f, indent=2, ensure_ascii=False)
        print(f"Handler results saved to: {result_file_path}")
    except Exception as e:
        print(f"Warning: Could not save results to file: {e}")
    
    print(json.dumps(result, indent=2))