# Fix All Handlers - Batch Operation

Autonomously work through ALL tender automation handlers, fixing each one until they work.

## Handler Queue

Test and fix in this order:

1. **COPASA** - `handlers/dynamic_handler_copasa.py`
2. **CESAN** - `handlers/dynamic_handler_CESAN.py`
3. **CAGECE** - `handlers/dynamic_handler_CAGECE.py`
4. **SANEAGO** - `handlers/dynamic_handler_SANEAGO.py`
5. **SANEPAR** - `handlers/dynamic_handler_SANEPAR.py`
6. **COMPESA_acompanhamento** - `handlers/dynamic_handler_compesa_acompanhamento.py`
7. **COMPESA_aviso** - `handlers/dynamic_handler_compesa_aviso.py`

## For Each Handler

### 1. Test Run
```bash
python handlers/dynamic_handler_{company}.py --output-dir ./test_batch/{company} --keywords "teste"
```

### 2. Evaluate Result
- **PASS**: Handler completes, downloads files (or reports no matching tenders)
- **FAIL**: Errors, timeouts, or unexpected behavior

### 3. If FAIL: Debug and Fix
- Use `browser_navigate` + `browser_snapshot` to inspect live page
- Identify root cause (selector change, timing, structure change)
- Fix the Python code
- Re-run until PASS

### 4. Commit Fix
```bash
git add handlers/dynamic_handler_{company}.py
git commit -m "fix({company}): {brief description}"
```

### 5. Move to Next Handler

## Stopping Conditions

**STOP fixing a handler if:**
- 10+ fix attempts without progress
- Portal requires complete redesign
- Blocked by captcha/authentication
- Portal is down or unreachable

Mark these as "NEEDS MANUAL ATTENTION" and continue to next handler.

## Progress Tracking

Create a task list to track progress:

| Handler | Status | Issue | Fix Applied |
|---------|--------|-------|-------------|
| COPASA | | | |
| CESAN | | | |
| CAGECE | | | |
| SANEAGO | | | |
| SANEPAR | | | |
| COMPESA_acompanhamento | | | |
| COMPESA_aviso | | | |

## Final Report

When complete, generate a summary:

```markdown
## Handler Fix Summary

### Successfully Fixed
- COPASA: Updated table row selector
- CESAN: Added iframe context switch

### Already Working
- SANEAGO: No issues found
- SANEPAR: No issues found

### Needs Manual Attention
- COMPESA_aviso: Portal completely redesigned, requires new handler

### Statistics
- Total handlers: 7
- Fixed: 2
- Already working: 2
- Needs attention: 1
- Skipped: 2
```

## Clean Up

After all handlers are tested:
```bash
rm -rf ./test_batch
```
