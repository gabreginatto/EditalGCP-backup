# Portal-Specific Patterns and Debugging Guide

This document captures domain knowledge about each tender portal to help with debugging and fixing automation handlers.

---

## COPASA (SAP UI5 Portal)

**URL**: `https://www2.copasa.com.br/PortalComprasPrd/`

### Technology Stack
- SAP UI5 Framework
- Virtualized tables (lazy loading)
- Dynamic component IDs

### Key Selectors
```python
# Table component wrapper
TABLE_COMPONENT = "#__component0---ViewContentSearchList--table"

# Table element
TABLE_ELEMENT = f"{TABLE_COMPONENT}-table"

# Table body
TABLE_BODY = f"{TABLE_ELEMENT} > tbody"

# Row selector (dynamic IDs)
ROW_SELECTOR = f'{TABLE_BODY} > tr[id^="__component0---ViewContentSearchList--table-rows-row"]'

# Scroll area for virtualized table
SCROLL_AREA = f"{TABLE_COMPONENT}-sapUiTableCtrlScr"

# Anexos tab (for attachments)
ANEXOS_TAB = 'div.sapMITBFilter[id$="__filter2"]'
```

### Common Issues
1. **Virtualized Table**: Rows load on scroll, must scroll multiple times to see all rows
2. **Dynamic IDs**: Component IDs include numbers that may change
3. **Anexos Tab**: Must explicitly click tab before downloading attachments
4. **Network Timing**: SAP UI5 has continuous background polling, use `domcontentloaded` instead of `networkidle`

### Debugging Tips
- Always wait for `TABLE_BODY` to be attached before processing
- Scroll incrementally and check for new rows
- Use `aria-selected="true"` to verify tab selection
- Take screenshots after each major action

---

## CESAN

**URL**: TBD

### Technology Stack
- Custom web application
- Uses iframes for document lists

### Key Patterns
- Document list is inside an iframe
- Must switch to frame context before interacting
- Downloads may open in new tabs

### Common Issues
1. **iframe Context**: Must use `page.frame()` or `frame_locator()` to access content
2. **New Tabs**: Handle `context.on('page')` for downloads that open new tabs
3. **Session Timeout**: Long operations may timeout session

### Debugging Tips
```python
# Switch to iframe
frame = page.frame_locator("iframe#documents")
await frame.locator("a.download").click()

# Handle new tab
async def handle_new_page(new_page):
    await new_page.wait_for_load_state()
    # Process download

context.on('page', handle_new_page)
```

---

## CAGECE

**URL**: TBD

### Technology Stack
- TBD

### Key Patterns
- TBD

### Common Issues
- TBD

---

## SANEAGO

**URL**: TBD

### Technology Stack
- Custom calendar picker
- Modal dialogs

### Key Patterns
- Date filtering via calendar widget
- Modals for confirmation dialogs

### Common Issues
1. **Calendar Picker**: Must interact with custom date picker component
2. **Modal Blocking**: Modals may block interaction with main page

### Debugging Tips
```python
# Wait for modal to appear
await page.wait_for_selector(".modal-dialog", state="visible")

# Dismiss modal
await page.click(".modal-close")
```

---

## SANEPAR

**URL**: TBD

### Technology Stack
- TBD

### Key Patterns
- TBD

### Common Issues
- TBD

---

## COMPESA (Acompanhamento)

**URL**: TBD

### Technology Stack
- TBD

### Key Patterns
- TBD

### Common Issues
- TBD

---

## COMPESA (Aviso)

**URL**: TBD

### Technology Stack
- TBD

### Key Patterns
- TBD

### Common Issues
- TBD

---

## General Debugging Strategies

### 1. Selector Not Found
```
Error: Timeout waiting for selector
```

**Diagnosis**:
1. Use `browser_snapshot` to see current page structure
2. Compare expected selector vs actual DOM
3. Check if page loaded correctly

**Common Fixes**:
- Update selector to match new DOM structure
- Add explicit wait before selector
- Use more robust selector (text-based, aria-label)

### 2. Timeout on Navigation
```
Error: Navigation timeout
```

**Diagnosis**:
1. Check if page is loading slowly
2. Check for redirects
3. Check for JavaScript errors

**Common Fixes**:
- Increase timeout
- Use `domcontentloaded` instead of `networkidle`
- Handle redirects explicitly

### 3. Element Not Clickable
```
Error: Element is not clickable at point
```

**Diagnosis**:
1. Check if element is covered by another element
2. Check if element is in viewport
3. Check for overlay/modal

**Common Fixes**:
- Scroll element into view
- Close any overlays/modals
- Use `force=True` click (last resort)

### 4. Download Failed
```
Error: Download timeout / empty file
```

**Diagnosis**:
1. Check network requests
2. Verify cookies are being sent
3. Check for authentication issues

**Common Fixes**:
- Use `requests` library with browser cookies
- Add proper headers (Referer, User-Agent)
- Handle session refresh

---

## MCP Debugging Workflow

When a handler fails, use this workflow:

1. **Navigate to the portal**
   ```
   browser_navigate to portal URL
   ```

2. **Get page structure**
   ```
   browser_snapshot - this shows accessibility tree
   ```

3. **Check console errors**
   ```
   browser_console_messages
   ```

4. **Test selectors interactively**
   ```
   browser_click with the expected selector
   ```

5. **Take screenshot for reference**
   ```
   browser_take_screenshot
   ```

6. **Compare and fix**
   - Compare expected selectors in handler code vs actual DOM
   - Update selectors in Python code
   - Re-run handler to verify

---

## Selector Best Practices

### Prefer (in order)
1. `data-testid` attributes (if available)
2. `aria-label` attributes
3. Text-based selectors: `text="Click here"`
4. Role-based selectors: `role=button[name="Submit"]`
5. CSS with stable classes

### Avoid
1. Dynamic IDs: `#element-12345`
2. Long CSS paths: `div > div > div > span`
3. Index-based selectors: `nth(5)` (fragile)

### Example Transformations
```python
# Bad: Dynamic ID
"#__component0---ViewContentSearchList--table-rows-row5"

# Better: Attribute pattern
'tr[id^="__component0---ViewContentSearchList--table-rows-row"]'

# Best: Role + content
'role=row:has-text("processo 123")'
```
