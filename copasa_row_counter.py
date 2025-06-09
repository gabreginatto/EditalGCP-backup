import asyncio
import pandas as pd
from playwright.async_api import async_playwright, Playwright, TimeoutError as PlaywrightTimeoutError

# --- Define Selectors and Constants ---
URL = "https://www2.copasa.com.br/PortalComprasPrd/#/pesquisa/oAno=2025&oModalidade=PREGAO_ELETRONICO&oEstagioSigla=HO"
APP_MAIN_VIEW_SELECTOR = "#__xmlview0"
TABLE_VIEW_SELECTOR = "#__component0---ViewContentSearchList"
TABLE_COMPONENT_SELECTOR = "#__component0---ViewContentSearchList--table" # Starts with #
TABLE_ELEMENT_SELECTOR = f'{TABLE_COMPONENT_SELECTOR}-table'
TABLE_BODY_SELECTOR = f'{TABLE_ELEMENT_SELECTOR} > tbody'
ROW_SELECTOR_IN_TABLE = f'{TABLE_BODY_SELECTOR} > tr[id^="__component0---ViewContentSearchList--table-rows-row"]'
CONTENT_SCROLL_AREA_SELECTOR = f"{TABLE_COMPONENT_SELECTOR}-sapUiTableCtrlScr" # Inherits #
_HEADER_TABLE_ID = f"{TABLE_COMPONENT_SELECTOR}-header".lstrip('#') # Get ID part only
HEADER_TABLE_LOCATOR_ID_PREFIX = f"#{_HEADER_TABLE_ID}" # Add # back for locator

EXPECTED_HEADERS = [
    "Tipo", "N° processo", "Objeto", "Processo", "Estágio", "Motivo",
    "Início da sessão - Data", "Início da sessão - Hora",
    "Prazo envio da proposta - Data", "Prazo envio da proposta - Hora"
]
# --- End Selectors and Constants ---


async def extract_table_data_full_script_v10_1(playwright: Playwright, url: str) -> list:
    KEYWORDS_TO_CLICK = ["medidores"] # Case-insensitive
    print("Launching browser (headful, maximized)...")
    browser = await playwright.chromium.launch(headless=False, args=['--start-maximized'])
    context = await browser.new_context(
        user_agent="Mozilla/5.0 (Windows NT 10.0; Win64; x64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/91.0.4472.124 Safari/537.36",
        ignore_https_errors=True,
        no_viewport=True,
        bypass_csp=True
    )
    page = await context.new_page()
    print("Browser context and page created.")

    all_rows_data = []
    processed_row_signatures = set()

    try:
        print(f"Navigating to {url}...")
        await page.goto(url, wait_until="networkidle", timeout=120000)
        print(f"Initial navigation complete. Current URL: {page.url}")
        await page.screenshot(path="debug_01_after_goto.png")

        print(f"Waiting for the table component wrapper ('{TABLE_COMPONENT_SELECTOR}') to be ATTACHED...")
        await page.wait_for_selector(TABLE_COMPONENT_SELECTOR, state="attached", timeout=90000)
        print(f"Table component wrapper ('{TABLE_COMPONENT_SELECTOR}') is ATTACHED.")
        await page.screenshot(path="debug_02_after_table_component_attached.png")

        print(f"Waiting for the content scroll area ('{CONTENT_SCROLL_AREA_SELECTOR}') to be VISIBLE...")
        content_area_locator = page.locator(CONTENT_SCROLL_AREA_SELECTOR)
        await content_area_locator.wait_for(state="visible", timeout=60000)
        print(f"Content scroll area ('{CONTENT_SCROLL_AREA_SELECTOR}') is VISIBLE.")
        await page.screenshot(path="debug_03_after_content_area_visible.png")

        print("Pausing for 5 seconds for table internal rendering stability...")
        await page.wait_for_timeout(5000)

    except Exception as e:
        print(f"ERROR during page setup: {e}")
        if "EvalError" in str(e) and "Content Security Policy" in str(e): print("CSP is likely blocking JavaScript evaluation.")
        if hasattr(e, 'log') and e.log: print(f"Call log:\n{e.log}")
        await page.screenshot(path="debug_ERROR_setup.png")
        await browser.close()
        return []

    try:
        print(f"Ensuring table body ('{TABLE_BODY_SELECTOR}') is present (attached)...")
        await page.wait_for_selector(TABLE_BODY_SELECTOR, state="attached", timeout=30000)
        print("Table body confirmed.")
    except PlaywrightTimeoutError:
        print(f"Table body NOT FOUND after initial load phase.")
        await page.screenshot(path="debug_ERROR_no_table_body.png")
        await browser.close()
        return []

    max_scroll_attempts = 200 
    stable_no_new_rows_iterations = 0
    min_stable_iterations_to_finish = 2 
    last_total_unique_rows = -1
    scroll_area_bbox = None # Initialize

    try:
        scroll_area_bbox = await content_area_locator.bounding_box(timeout=5000)
        if not scroll_area_bbox:
            print(f"Could not get bounding_box for {CONTENT_SCROLL_AREA_SELECTOR}. Mouse.wheel might not target correctly.")
    except Exception as e_bbox:
        print(f"Error getting bounding box for scroll area: {e_bbox}")

    print(f"Starting MOUSE WHEEL scroll strategy on '{CONTENT_SCROLL_AREA_SELECTOR}'...")
    scroll_attempts = 0
    # max_scroll_attempts, min_stable_iterations_to_finish, last_total_unique_rows, stable_no_new_rows_iterations, scroll_area_bbox
    # are defined/initialized before this block by the surrounding code.

    while scroll_attempts < max_scroll_attempts:
        scroll_attempt_type = "Mouse Wheel"
        if scroll_area_bbox:
            await page.mouse.move(
                scroll_area_bbox['x'] + scroll_area_bbox['width'] / 2,
                scroll_area_bbox['y'] + scroll_area_bbox['height'] / 2
            )
        
        await page.mouse.wheel(0, 500) # Standard mouse wheel scroll
        
        # Wait for content to potentially load and render
        await page.wait_for_timeout(2500)

        current_row_elements = await page.locator(ROW_SELECTOR_IN_TABLE).all()
        new_rows_found_this_iteration = 0
        for row_element in current_row_elements:
            # Cells are processed first to get content for signature
            cells = await row_element.locator('td').all()
            if len(cells) != 10: 
                # print(f"DEBUG: Row skipped, expected 10 cells, got {len(cells)}")
                continue
            
            row_data_values = []
            for cell_locator in cells:
                inner_elements_locator = cell_locator.locator('div.sapUiTableCellInner > *:not(script):not(style)')
                if await inner_elements_locator.count() > 0:
                    texts_list = await inner_elements_locator.all_text_contents()
                    cell_text = " ".join([t.strip() for t in texts_list if t.strip()])
                else:
                    cell_text = (await cell_locator.text_content() or "").strip()
                row_data_values.append(cell_text)
            
            # Create a signature from the cell contents
            current_row_signature = tuple(row_data_values)

            if current_row_signature not in processed_row_signatures:
                # row_data_values is already populated from above
                if any(cell_val for cell_val in row_data_values): # Ensure row is not entirely empty
                    all_rows_data.append(row_data_values)
                    processed_row_signatures.add(current_row_signature)
                    new_rows_found_this_iteration += 1

                # Check for keywords and click link
                if len(row_data_values) > 2: # Ensure 'Objeto' column exists
                    objeto_text = row_data_values[2].lower()
                    for keyword in KEYWORDS_TO_CLICK:
                        if keyword.lower() in objeto_text:
                            print(f"\nINFO: Keyword '{keyword}' found in 'Objeto': {row_data_values[2]}")
                            if len(cells) > 1:
                                np_cell_element = cells[1] # 'N° processo' is the 2nd cell (index 1)
                                link_locator = np_cell_element.locator('a').first
                                if await link_locator.count() > 0:
                                    link_href = await link_locator.get_attribute('href')
                                    print(f"INFO: Clicking link for 'N° processo': {row_data_values[1]} (HREF: {link_href})")
                                    
                                    current_page_url = page.url
                                    new_page_opened = False
                                    
                                    async def handle_new_page(new_page_obj):
                                        nonlocal new_page_opened
                                        new_page_opened = True
                                        print(f"INFO: New tab opened: {new_page_obj.url}")
                                        # Potentially interact with new_page_obj here in the future
                                        await new_page_obj.wait_for_load_state('networkidle', timeout=30000)
                                        print(f"INFO: New tab content loaded. Closing it.")
                                        await new_page_obj.close()
                                        await page.bring_to_front()
                                        print(f"INFO: Switched back to original tab: {page.url}")

                                    page.context.once('page', handle_new_page)

                                    try:
                                        await link_locator.click(timeout=15000)
                                        # Wait a bit to see if a new page event is triggered or if navigation occurs
                                        await page.wait_for_timeout(3000) 

                                        if not new_page_opened and page.url != current_page_url:
                                            print(f"INFO: Navigation occurred in the same tab to {page.url}. Navigating back.")
                                            await page.go_back(wait_until='networkidle', timeout=30000)
                                            print(f"INFO: Navigated back to {page.url}")
                                        elif not new_page_opened:
                                            print("INFO: Link clicked, no new tab detected and no same-page navigation detected within timeout.")
                                            # Ensure we are still on the correct page, might need to re-verify table state
                                            await page.wait_for_selector(TABLE_BODY_SELECTOR, state="attached", timeout=10000)

                                    except PlaywrightTimeoutError:
                                        print(f"ERROR: Timeout clicking link for 'N° processo': {row_data_values[1]}")
                                    except Exception as e_click:
                                        print(f"ERROR: Could not click link for 'N° processo': {row_data_values[1]}. Error: {e_click}")
                                    finally:
                                        page.context.remove_listener('page', handle_new_page) # Clean up listener
                                else:
                                    print(f"WARNING: No link found in 'N° processo' cell for row with keyword match: {row_data_values[1]}")
                            break # Keyword found, no need to check others for this row
                # else:
                    # print(f"DEBUG: Row with signature {current_row_signature} was all empty, skipped.")
        
        current_total_unique_rows = len(all_rows_data)
        print(f"Scroll attempt {scroll_attempts + 1}/{max_scroll_attempts} (Type: {scroll_attempt_type}): "
              f"DOM rows: {len(current_row_elements)}. "
              f"New unique: {new_rows_found_this_iteration}. "
              f"Total unique: {current_total_unique_rows}.")

        if current_total_unique_rows == last_total_unique_rows:
            stable_no_new_rows_iterations += 1
        else:
            stable_no_new_rows_iterations = 0

        if stable_no_new_rows_iterations >= min_stable_iterations_to_finish:
            print(f"Total unique row count stable at {current_total_unique_rows} for {stable_no_new_rows_iterations} attempts. Assuming end.")
            break
        
        last_total_unique_rows = current_total_unique_rows
        scroll_attempts += 1
        if scroll_attempts >= max_scroll_attempts: print("Reached maximum scroll attempts."); break
    
    print("Attempting to parse headers...")
    await page.wait_for_timeout(3000)
    final_headers = EXPECTED_HEADERS
    try:
        header_table_loc = page.locator(HEADER_TABLE_LOCATOR_ID_PREFIX)
        if await header_table_loc.count() == 0:
            print(f"Header table '{HEADER_TABLE_LOCATOR_ID_PREFIX}' not found."); raise ValueError("Header table not found")

        first_header_cell_loc_str = f'{HEADER_TABLE_LOCATOR_ID_PREFIX} > thead > tr.sapUiTableColHdrTr:nth-child(1) > td[role="columnheader"]:nth-child(1)'
        try:
            await page.wait_for_selector(first_header_cell_loc_str, state="visible", timeout=10000)
            print("First header cell is visible.")
        except PlaywrightTimeoutError:
            print(f"First header cell ('{first_header_cell_loc_str}') not visible. Header parsing might fail.")
            print("Current HTML of header table:")
            print(await header_table_loc.inner_html(timeout=2000))

        header_row1_cells_loc = header_table_loc.locator('thead > tr.sapUiTableColHdrTr:nth-child(1) > td[role="columnheader"]')
        header_row2_cells_loc = header_table_loc.locator('thead > tr.sapUiTableColHdrTr:nth-child(2) > td[role="columnheader"]')
        print(f"Found {await header_row1_cells_loc.count()} cells in header row 1.")
        print(f"Found {await header_row2_cells_loc.count()} cells in header row 2.")
        
        header_row1_tds = await header_row1_cells_loc.all()
        header_row2_tds = await header_row2_cells_loc.all()
        
        parsed_headers = []
        temp_col_id_map = {} 
        for td1_locator in header_row1_tds:
            main_text_loc = td1_locator.locator('.sapMLabel bdi').first
            main_text = (await main_text_loc.text_content() if await main_text_loc.count() else await td1_locator.text_content() or "").strip()
            col_id = await td1_locator.get_attribute("data-sap-ui-colid")
            colspan_str = await td1_locator.get_attribute("colspan")
            colspan = int(colspan_str) if colspan_str else 1
            if col_id: temp_col_id_map[col_id] = {"main_text": main_text, "colspan": colspan, "sub_headers": [], "order": len(temp_col_id_map)}
        
        for td2_locator in header_row2_tds:
            sub_text_loc = td2_locator.locator('.sapMLabel bdi').first
            sub_text = (await sub_text_loc.text_content() if await sub_text_loc.count() else await td2_locator.text_content() or "").strip()
            related_col_id = await td2_locator.get_attribute("data-sap-ui-related")
            if related_col_id and related_col_id in temp_col_id_map and sub_text:
                 td2_col_id = await td2_locator.get_attribute("data-sap-ui-colid")
                 if td2_col_id: temp_col_id_map[related_col_id]["sub_headers"].append({"text": sub_text, "original_col_id": td2_col_id})
        
        sorted_main_cols = sorted(temp_col_id_map.items(), key=lambda item: item[1]["order"])
        for col_id, info in sorted_main_cols:
            if info["colspan"] > 1 and info["sub_headers"]:
                for sub_head_info in info["sub_headers"]: parsed_headers.append(f"{info['main_text']} - {sub_head_info['text']}")
            elif info["main_text"]: parsed_headers.append(info["main_text"])
        
        parsed_headers = [h for h in parsed_headers if h.strip()]
        if len(parsed_headers) == 10:
            final_headers = parsed_headers
            print(f"\nSuccessfully parsed headers (v10.1): {final_headers}")
        else:
            print(f"\nWarning: Parsed {len(parsed_headers)} headers (v10.1): {parsed_headers}. Falling back to EXPECTED_HEADERS.")
    except Exception as e_header:
        print(f"Error during header parsing (v10.1): {e_header}. Using EXPECTED_HEADERS.")
        final_headers = EXPECTED_HEADERS

    if all_rows_data and final_headers and len(all_rows_data[0]) != len(final_headers):
        print(f"Data columns ({len(all_rows_data[0])}) mismatch headers ({len(final_headers)}). Adjusting data.")
        all_rows_data = [ row[:len(final_headers)] if len(row) > len(final_headers) else row + [''] * (len(final_headers) - len(row)) for row in all_rows_data ]
    elif not final_headers and all_rows_data:
        print("Warning: No headers parsed. DataFrame will have default numbered columns.")
        num_cols = len(all_rows_data[0])
        final_headers = [f"Column_{i+1}" for i in range(num_cols)]
    df = pd.DataFrame(all_rows_data, columns=final_headers)
    print("\n--- DataFrame Head ---"); print(df.head())
    print("\n--- DataFrame Info ---"); df.info()
    print("\n--- Full Extracted Data ---")
    print(df.to_string())
    output_filename = "sap_ui_table_copasa_v10_1.xlsx"
    df.to_excel(output_filename, index=False)
    print(f"\nData saved to {output_filename}")
    print("Closing browser."); await browser.close()
    return all_rows_data

async def main():
    async with async_playwright() as playwright_instance:
        extracted_data = await extract_table_data_full_script_v10_1(playwright_instance, URL)
        print(f"\n--- Script Finished ---")
        print(f"Total unique rows extracted: {len(extracted_data)}")
        if not extracted_data:
            print("\nNo data was extracted. Please review 'debug_*.png' and console output.")

if __name__ == "__main__":
    asyncio.run(main())