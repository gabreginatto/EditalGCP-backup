# Fix Specific Handler

Fix the tender automation handler for a specific company.

## Usage
```
/fix-handler COPASA
/fix-handler CESAN
/fix-handler SANEAGO
```

## Available Handlers

| Company | Handler File | Portal Type |
|---------|-------------|-------------|
| COPASA | `dynamic_handler_copasa.py` | SAP UI5 |
| CESAN | `dynamic_handler_CESAN.py` | Custom |
| SANEAGO | `dynamic_handler_SANEAGO.py` | Custom |
| SANEPAR | `dynamic_handler_SANEPAR.py` | Custom |
| CAGECE | `dynamic_handler_CAGECE.py` | Custom |
| COMPESA_acompanhamento | `dynamic_handler_compesa_acompanhamento.py` | Custom |
| COMPESA_aviso | `dynamic_handler_compesa_aviso.py` | Custom |

## Workflow

1. **Read the handler code** to understand current implementation
2. **Run the handler** with test parameters:
   ```bash
   python handlers/dynamic_handler_{company}.py --output-dir ./test_output --keywords "teste"
   ```
3. **If it fails**, use Playwright MCP tools to diagnose:
   - `browser_navigate` to the portal URL
   - `browser_snapshot` to see current page structure
   - Compare expected selectors vs actual DOM
4. **Fix the Python code** - update selectors, timing, navigation logic
5. **Re-run and verify** - iterate until working
6. **Commit the fix** with a descriptive message

## Common Issues by Portal

### COPASA
- SAP UI5 table virtualization - must scroll to load rows
- Dynamic component IDs change on reload
- Anexos tab must be explicitly selected

### CESAN
- iframe context switching required
- Multiple tabs may open during downloads

### General
- Network timing - pages load content via AJAX
- Session timeouts on long operations
- Modal dialogs blocking actions

## Test Command

Quick test with minimal output:
```bash
cd /Users/gabrielreginatto/Desktop/Code/EditalGCP && python -m handlers --company-id {COMPANY} --output-dir ./test_healer --keywords "teste" 2>&1 | head -100
```

## After Fixing

1. Verify handler completes without errors
2. Check `./test_healer/archives/` for downloaded files
3. Commit changes:
   ```bash
   git add handlers/dynamic_handler_{company}.py
   git commit -m "fix({company}): {description of fix}"
   ```
