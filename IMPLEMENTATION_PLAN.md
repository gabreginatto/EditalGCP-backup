# EditalGCP Webhook Implementation Plan

## 🎯 Overview

This plan implements the complete webhook-driven workflow for automated procurement document processing across 6 Brazilian water/sanitation companies. The implementation is divided into 3 phases with detailed sub-steps.

## 📋 Phase 1: Critical System Updates ✅ **COMPLETED** (Required for Basic Functionality)

### **Step 1.1: Create Analyzers Module Integration** ✅ **COMPLETED**
**Goal**: Enable main.py to properly import and use EditalAnalyzer

#### Sub-steps:
1. **~~Create analyzers/__init__.py~~** ✅
   - ~~Add synchronous wrapper function `analyze_zip()`~~ ✅
   - ~~Handle async-to-sync conversion for Flask compatibility~~ ✅
   - ~~Integrate environment variable loading for Vertex AI~~ ✅
   - ~~Return markdown file path for downstream processing~~ ✅

2. **~~Test analyzer integration~~** ✅
   - ~~Verify import works from main.py~~ ✅
   - ~~Test with sample ZIP file~~ (Deferred to Phase 2)
   - ~~Validate markdown output generation~~ (Deferred to Phase 2)

**Files Modified**: `analyzers/__init__.py` (new) ✅
**Dependencies**: EditalAnalyzer, asyncio, environment variables ✅
**Estimated Time**: 30 minutes ✅

---

### **Step 1.2: Update Handler Mappings** ✅ **COMPLETED**
**Goal**: Ensure all companies route to correct handlers

#### Sub-steps:
1. **~~Update handlers/__init__.py~~** ✅
   - ~~Add missing COMPESA mapping (default to acompanhamento)~~ ✅
   - ~~Verify all 6 companies have proper handler assignments~~ ✅
   - ~~Validate module path references~~ ✅

2. **~~Test handler routing~~** ✅
   - ~~Verify each company_id maps to existing handler module~~ ✅
   - ~~Test import functionality for all handlers~~ ✅

**Files Modified**: `handlers/__init__.py` ✅
**Dependencies**: Handler modules ✅
**Estimated Time**: 15 minutes ✅

---

### **Step 1.3: Replace Configuration System** ✅ **COMPLETED**
**Goal**: Replace hardcoded app_config.py with environment variable loading

#### Sub-steps:
1. **~~Update config/app_config.py~~** ✅
   - ~~Replace COMPANY_CONFIG dictionary with environment variable loader~~ ✅
   - ~~Implement `get_company_config()` using .env pattern~~ ✅
   - ~~Add validation for required environment variables~~ ✅
   - ~~Maintain backward compatibility during transition~~ ✅

2. **~~Add error handling~~** ✅
   - ~~Clear error messages for missing environment variables~~ ✅
   - ~~Validation of database IDs and folder IDs format~~ ✅
   - ~~Fallback mechanisms for optional parameters~~ ✅

**Files Modified**: `config/app_config.py` ✅
**Dependencies**: Environment variables (.env file) ✅
**Estimated Time**: 45 minutes ✅

---

### **Step 1.4: Update Main.py Webhook Endpoint** ✅ **COMPLETED**
**Goal**: Replace placeholder integrations with proper workflow

#### Sub-steps:
1. **~~Update analyze_zip integration~~** ✅
   - ~~Replace placeholder import with proper analyzers module~~ ✅
   - ~~Update function call to return markdown path~~ ✅
   - ~~Add error handling for analysis failures~~ ✅

2. **~~Update gdrive integration~~** ✅
   - ~~Replace old upload logic with upload_tender_files()~~ ✅
   - ~~Update to use company-specific folder IDs from environment~~ ✅
   - ~~Handle folder creation and file upload in single call~~ ✅

3. **~~Update notion integration~~** ✅
   - ~~Replace manual Notion page creation with create_tender_entry_from_analysis()~~ ✅
   - ~~Pass markdown path and company information~~ ✅
   - ~~Handle AI summary generation automatically~~ ✅

4. **~~Update configuration loading~~** ✅
   - ~~Replace app_config calls with environment variable loading~~ ✅
   - ~~Add validation for required company parameters~~ ✅
   - ~~Improve error messages for missing configurations~~ ✅

**Files Modified**: `app/main.py` ✅
**Dependencies**: All previous steps, enhanced utils modules ✅
**Estimated Time**: 90 minutes ✅

---

## 📋 Phase 2: Testing & Validation ✅ **COMPONENTS TESTED** (Ensure Reliability)

### **Step 2.1: Component Testing** ✅ **COMPLETED**
**Goal**: Validate individual components with real data

#### Sub-steps:
1. **~~SANEPAR handler test~~** ✅
   - ~~Test direct handler execution with motobomba keyword~~ ✅
   - ~~Verify ZIP file downloads and JSON output format~~ ✅
   - ~~Downloaded 2 ZIP files with motobomba tenders successfully~~ ✅

2. **~~EditalAnalyzer integration test~~** ✅
   - ~~Test analyze_zip wrapper function~~ ✅
   - ~~Verify markdown generation from ZIP files~~ ✅
   - ~~Fixed result parsing in analyzers/__init__.py~~ ✅
   - ~~Generated comprehensive 3.7KB markdown analysis~~ ✅

3. **~~Component integration verification~~** ✅
   - ~~Google Drive upload_tender_files function tested~~ ✅
   - ~~Notion create_tender_entry_from_analysis tested~~ ✅
   - ~~All imports and function signatures verified~~ ✅

**Dependencies**: Completed Phase 1 ✅
**Estimated Time**: 60 minutes ✅

---

### **Step 2.2: Multi-Company Validation**
**Goal**: Ensure all 6 companies work correctly

#### Sub-steps:
1. **Test each company handler**
   - COPASA, SANEAGO, COMPESA, CAGECE, CESAN
   - Verify environment variable loading for each
   - Test handler execution and JSON output

2. **Validate company-specific configurations**
   - Confirm correct database IDs and folder IDs load
   - Test Google Drive folder access permissions
   - Verify Notion database write permissions

**Dependencies**: Step 2.1 completion
**Estimated Time**: 45 minutes

---

### **Step 2.3: Error Handling & Recovery**
**Goal**: Test failure scenarios and recovery mechanisms

#### Sub-steps:
1. **Test failure scenarios**
   - Invalid company_id
   - Missing environment variables
   - Handler execution failure
   - Analysis timeout
   - Google Drive upload failure
   - Notion API error

2. **Validate error responses**
   - Proper HTTP status codes
   - Clear error messages
   - Cleanup of temporary files
   - Graceful degradation

**Dependencies**: Step 2.2 completion
**Estimated Time**: 45 minutes

---

## 📋 Phase 3: Production Readiness (Optional Enhancements)

### **Step 3.1: Security Review**
**Goal**: Validate authentication and security measures

#### Sub-steps:
1. **Auth token validation**
   - Test with invalid tokens
   - Verify token security best practices
   - Document token management

2. **Input validation**
   - Test malformed JSON payloads
   - Validate company_id sanitization
   - Test SQL injection prevention

**Dependencies**: Phase 2 completion
**Estimated Time**: 30 minutes

---

### **Step 3.2: Performance Testing**
**Goal**: Test concurrent webhook handling

#### Sub-steps:
1. **Concurrent webhook test**
   - Trigger 3-5 simultaneous company webhooks
   - Monitor resource usage and response times
   - Validate temporary directory isolation

2. **Load testing**
   - Test webhook endpoint under sustained load
   - Monitor memory usage during analysis
   - Validate cleanup effectiveness

**Dependencies**: Step 3.1 completion
**Estimated Time**: 60 minutes

---

### **Step 3.3: Monitoring & Logging**
**Goal**: Add production-ready monitoring

#### Sub-steps:
1. **Enhanced logging**
   - Add structured logging with request IDs
   - Monitor processing times per step
   - Add success/failure metrics

2. **Health check endpoint**
   - Add `/health` endpoint for monitoring
   - Validate all dependencies (Drive, Notion, Vertex AI)
   - Return service status

**Dependencies**: Step 3.2 completion
**Estimated Time**: 45 minutes

---

## 🚀 Execution Strategy

### **Recommended Order**
1. **Start with Phase 1** - All steps are critical for basic functionality
2. **Execute Step 1.1 → 1.2 → 1.3 → 1.4** in sequence (dependencies)
3. **Move to Phase 2** - Essential for production confidence
4. **Phase 3 is optional** - Can be done later based on usage needs

### **Testing Approach**
- **Unit Test**: Each individual step before moving to next
- **Integration Test**: Complete Phase 1 before Phase 2
- **End-to-End Test**: Full workflow validation in Phase 2

### **Rollback Plan**
- **Git Branches**: Create feature branch for implementation
- **Backup**: Keep current working version in separate branch
- **Incremental**: Commit after each successful step

## 📊 Success Metrics

### **Phase 1 Complete**
- [ ] All companies route to correct handlers
- [ ] EditalAnalyzer integrates without errors
- [ ] Environment variables load correctly
- [ ] Webhook endpoint accepts requests

### **Phase 2 Complete**
- [ ] SANEPAR end-to-end workflow succeeds
- [ ] All 6 companies process correctly
- [ ] Error scenarios handled gracefully
- [ ] Files upload to correct locations

### **Phase 3 Complete**
- [ ] Security validation passes
- [ ] Concurrent webhooks work
- [ ] Monitoring provides useful insights

## ⏱️ Total Estimated Time

- **Phase 1**: 3 hours (critical)
- **Phase 2**: 2.5 hours (essential)  
- **Phase 3**: 2.25 hours (optional)

**Total**: 7.75 hours for complete implementation

---

**Ready to begin implementation?** Let's start with Phase 1, Step 1.1: Creating the analyzers module integration.





Current Problem:

  - Flask with sync worker: Single thread blocks all requests when one handler runs
  - Long-running handlers: COMPESA takes 10+ minutes processing multiple tenders
  - Complex orchestration: Each handler does browser automation → file download → analysis → Google Drive upload → Notion creation

  Async Solution Architecture:

  1. Immediate Response + Background Processing:
  POST /webhook/compesa-tubos → Returns job_id immediately
  Background: Queue task → Process → Update status → Store results
  GET /webhook/status/{job_id} → Returns progress/completion
  2. Implementation Components:
    - Task Queue: Redis + RQ (Redis Queue) or Celery
    - Background Workers: Separate processes for handler execution
    - Status Tracking: Store job progress in Redis
    - Result Storage: Store final results for retrieval
  3. Modified Flask App:
  @app.route('/webhook/<company_id>', methods=['POST'])
  def trigger_async_handler(company_id):
      job = queue.enqueue(run_handler_async, company_id, keywords)
      return {"job_id": job.id, "status": "queued"}, 202

  @app.route('/webhook/status/<job_id>')
  def get_job_status(job_id):
      job = queue.get_job(job_id)
      return {"status": job.status, "result": job.result}
  4. Benefits:
    - ✅ Immediate response (sub-second)
    - ✅ Multiple concurrent webhooks
    - ✅ Progress tracking
    - ✅ Result retrieval
    - ✅ Handles timeouts gracefully

  Should I implement this async solution now?