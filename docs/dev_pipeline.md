# EditalGCP Development Pipeline - Optimization Roadmap

Based on comprehensive codebase analysis, here are optimization suggestions organized by priority and impact.

## 🚀 High-Priority Optimizations

### 1. **Eliminate Code Duplication in Handlers**
- **Problem**: 7 handlers with ~7,400 lines, 60% duplicated code
- **Solution**: Create a `BaseHandler` class with common functionality:
  ```python
  # handlers/base_handler.py
  class BaseHandler:
      - setup_logging()
      - setup_output_dirs()
      - clean_filename()
      - create_zip_archive()
      - browser lifecycle management
      - common error handling
  ```
- **Impact**: Reduce codebase by ~4,000 lines, easier maintenance

### 2. **Implement Concurrent Processing with API Rate Limiting**
- **Problem**: Sequential tender processing (1.5 min/tender)
- **Challenge**: Gemini API rate limits prevent full concurrent processing
- **Solution**: Hybrid approach with concurrent scraping and rate-limited analysis

#### 2.1 **Hybrid Concurrent Processing Strategy**
Separate scraping from analysis to maximize concurrency where possible:

```python
# Concurrent scraping, sequential analysis
async def smart_process_tenders(tenders, max_concurrent_scraping=3):
    # Phase 1: Concurrent scraping (no API limits)
    scraped_data = await scrape_tenders_concurrently(tenders, max_concurrent_scraping)
    
    # Phase 2: Sequential or rate-limited analysis
    analyzed_results = []
    for data in scraped_data:
        result = await analyze_with_rate_limit(data)
        analyzed_results.append(result)
    
    return analyzed_results
```

#### 2.2 **Token Bucket Rate Limiter**
Implement proper rate limiting for Gemini API calls:

```python
import asyncio
from datetime import datetime, timedelta

class GeminiRateLimiter:
    def __init__(self, calls_per_minute=10):
        self.calls_per_minute = calls_per_minute
        self.tokens = calls_per_minute
        self.last_update = datetime.now()
        self.lock = asyncio.Lock()
    
    async def acquire(self):
        async with self.lock:
            now = datetime.now()
            elapsed = (now - self.last_update).total_seconds()
            
            # Refill tokens based on time elapsed
            self.tokens = min(self.calls_per_minute, 
                            self.tokens + elapsed * (self.calls_per_minute / 60))
            self.last_update = now
            
            if self.tokens >= 1:
                self.tokens -= 1
                return True
            
            # Wait until next token available
            wait_time = (1 - self.tokens) * (60 / self.calls_per_minute)
            await asyncio.sleep(wait_time)
            self.tokens = 0
            return True
```

#### 2.3 **Caching Strategy**
Reduce API calls through intelligent caching:

```python
import hashlib
from datetime import datetime, timedelta

class GeminiCache:
    def __init__(self, ttl_hours=24):
        self.cache = {}
        self.ttl = timedelta(hours=ttl_hours)
    
    def _get_key(self, content, prompt):
        # Create hash of content + prompt
        data = f"{content}:{prompt}".encode()
        return hashlib.sha256(data).hexdigest()
    
    async def get_or_analyze(self, content, prompt):
        key = self._get_key(content, prompt)
        
        # Check cache
        if key in self.cache:
            cached_data, timestamp = self.cache[key]
            if datetime.now() - timestamp < self.ttl:
                return cached_data
        
        # Cache miss - make API call
        result = await gemini_analyze(content, prompt)
        self.cache[key] = (result, datetime.now())
        return result
```

#### 2.4 **Queue-Based Processing with Backpressure**
Control processing flow with queues:

```python
async def process_with_queue(tenders):
    scraping_queue = asyncio.Queue(maxsize=10)
    analysis_queue = asyncio.Queue(maxsize=5)
    
    # Producer: Add tenders to scraping queue
    async def producer():
        for tender in tenders:
            await scraping_queue.put(tender)
    
    # Scraper: Process scraping concurrently
    async def scraper(worker_id):
        while True:
            tender = await scraping_queue.get()
            if tender is None:
                break
            scraped_data = await scrape_tender(tender)
            await analysis_queue.put(scraped_data)
    
    # Analyzer: Process analysis with rate limiting
    async def analyzer():
        while True:
            data = await analysis_queue.get()
            if data is None:
                break
            await analyze_with_rate_limit(data)
    
    # Run all components
    await asyncio.gather(
        producer(),
        *[scraper(i) for i in range(3)],  # 3 concurrent scrapers
        analyzer()  # 1 analyzer respecting rate limits
    )
```

#### 2.5 **Recommended Implementation**
Combine strategies for optimal performance:

```python
# handlers/concurrent_processor.py
class ConcurrentTenderProcessor:
    def __init__(self):
        self.rate_limiter = GeminiRateLimiter(calls_per_minute=10)
        self.cache = GeminiCache(ttl_hours=24)
        
    async def process_tenders(self, tenders, max_concurrent_scraping=3):
        # Phase 1: Concurrent scraping (no API limits)
        print(f"📥 Scraping {len(tenders)} tenders concurrently...")
        scraped_data = await self._scrape_concurrently(tenders, max_concurrent_scraping)
        
        # Phase 2: Rate-limited analysis
        print(f"🔍 Analyzing documents with rate limiting...")
        analyzed_results = []
        for data in scraped_data:
            # Check cache first
            cached = await self.cache.get(data['content'])
            if cached:
                print(f"✅ Cache hit for {data['tender_id']}")
                analyzed_results.append(cached)
            else:
                # Rate-limited API call
                await self.rate_limiter.acquire()
                result = await self._analyze_document(data)
                await self.cache.set(data['content'], result)
                analyzed_results.append(result)
        
        return analyzed_results
```

#### 2.6 **Additional Strategies**

**Batch Processing with Delay:**
```python
async def batch_process_with_delay(tenders, batch_size=5, delay_seconds=30):
    results = []
    
    for i in range(0, len(tenders), batch_size):
        batch = tenders[i:i + batch_size]
        
        # Process batch concurrently
        batch_results = await asyncio.gather(*[
            scrape_and_analyze(tender) for tender in batch
        ])
        results.extend(batch_results)
        
        # Delay before next batch (except last)
        if i + batch_size < len(tenders):
            await asyncio.sleep(delay_seconds)
    
    return results
```

**Exponential Backoff for Rate Limit Errors:**
```python
async def analyze_with_retry(content, max_retries=5):
    for attempt in range(max_retries):
        try:
            return await gemini_analyze(content)
        except RateLimitError as e:
            if attempt == max_retries - 1:
                raise
            
            # Exponential backoff
            wait_time = (2 ** attempt) * 5  # 5, 10, 20, 40, 80 seconds
            print(f"Rate limit hit. Waiting {wait_time}s before retry...")
            await asyncio.sleep(wait_time)
```

- **Impact**: 
  - 3x faster scraping through concurrency
  - Respects API rate limits for Gemini
  - Reduces API calls by 40-60% through caching
  - No duplicate analysis of same documents
  - Graceful handling of rate limit errors

### 3. **Optimize State Management**
- **Problem**: File-based JSON state with potential race conditions
- **Solution**: Migrate to SQLite for atomic operations:
  ```python
  # utils/state_manager_v2.py
  - ACID compliance
  - Concurrent access handling
  - Query capabilities
  - Automatic backups
  ```
- **Impact**: Eliminate race conditions, enable complex queries

## 💪 Medium-Priority Optimizations

### 4. **Resource Management & Cleanup**
- **Problem**: Memory leaks from unclosed browser contexts
- **Solution**: 
  - Implement context managers for all resources
  - Add `finally` blocks for cleanup
  - Set browser memory limits
  - Stream large files instead of loading to memory

### 5. **API Connection Pooling**
- **Problem**: New API connections for each operation
- **Solution**: Singleton pattern for Google Drive/Notion clients:
  ```python
  class GoogleDrivePool:
      _instance = None
      # Reuse connections across requests
  ```

### 6. **Centralize Configuration**
- **Problem**: Scattered env vars, repeated config loading
- **Solution**: Single configuration module with validation:
  ```python
  # config/settings.py
  class Settings:
      - Pydantic models for validation
      - Environment-specific configs
      - Hot-reload capability
  ```

## 🔧 Long-Term Architectural Improvements

### 7. **Event-Driven Architecture**
- **Problem**: Synchronous webhook processing
- **Solution**: Use Cloud Pub/Sub for async processing:
  ```
  Webhook → Pub/Sub → Cloud Run Jobs
  ```
- **Benefits**: Better scalability, retry handling, dead letter queues

### 8. **Monitoring & Observability**
- **Problem**: Limited visibility into system health
- **Solution**:
  - Structured logging with correlation IDs
  - OpenTelemetry integration
  - Custom metrics (processing time, success rate)
  - Error tracking with Sentry/similar

### 9. **Docker Optimization**
- **Current**: ~1GB container size
- **Solution**:
  - Multi-stage builds
  - Distroless base images
  - Better layer caching
  - Target: <500MB container

### 10. **Testing Infrastructure**
- **Problem**: Limited test coverage
- **Solution**:
  - Unit tests for utilities
  - Integration tests with mocked APIs
  - End-to-end tests for critical paths
  - CI/CD pipeline with automated testing

## 📊 Performance Metrics to Track

After implementing optimizations:
- **Processing Speed**: From 1.5 min/tender → 30 sec/tender
- **Container Size**: From 1GB → 500MB
- **Memory Usage**: 50% reduction with proper cleanup
- **Code Duplication**: From 60% → <10%
- **Error Rate**: Track and reduce by 80%

## 🎯 Quick Wins (Implement First)

1. **Extract common handler functions** to shared module
2. **Add proper resource cleanup** in all handlers
3. **Implement connection pooling** for APIs
4. **Add structured logging** with trace IDs
5. **Create health check endpoint** with detailed status

## 📋 Implementation Timeline

### Phase 1: Foundation (Week 1-2)
- [ ] Create BaseHandler class
- [ ] Extract common utilities
- [ ] Implement proper resource cleanup
- [ ] Add structured logging

### Phase 2: Performance (Week 3-4)
- [ ] Implement concurrent processing
- [ ] Add connection pooling
- [ ] Optimize Docker image
- [ ] Migrate to SQLite state management

### Phase 3: Architecture (Week 5-6)
- [ ] Design event-driven architecture
- [ ] Implement monitoring/observability
- [ ] Create comprehensive test suite
- [ ] Document new architecture

### Phase 4: Production Hardening (Week 7-8)
- [ ] Load testing and optimization
- [ ] Security audit
- [ ] Documentation update
- [ ] Team training

## 🏗️ Architecture Analysis Summary

### Current Architecture
```
EditalGCP/
├── handlers/           # Company-specific web scrapers using Playwright
├── analyzers/          # Document analysis using Vertex AI (Gemini)
├── utils/              # Shared utilities (GDrive, Notion, state management)
├── config/             # Configuration management
├── jobs/               # Cloud Run job processing
├── persistent_state/   # State persistence for avoiding duplicates
└── credentials/        # Service account keys (not in repo)
```

### Key Components
- **Flask Web App**: Webhook endpoints to trigger processing
- **Handler System**: Playwright-based scrapers for 6+ Brazilian water companies
- **Analyzer System**: AI-powered document analysis using Vertex AI
- **Integration Layer**: Google Drive for storage, Notion for tracking

### Identified Issues

1. **Code Duplication**
   - 7 handler files totaling 7,414 lines
   - Common functions duplicated in each handler
   - ~60% of handler code could be shared

2. **Performance Bottlenecks**
   - Sequential processing of tenders
   - Large container size with all Playwright browsers
   - Synchronous document analysis
   - No connection pooling

3. **Resource Usage**
   - High memory usage from browser instances
   - Temporary files not always cleaned properly
   - Redundant API calls without caching
   - CPU underutilized during I/O operations

4. **Error Handling**
   - Inconsistent error handling across handlers
   - Limited retry logic for transient failures
   - Some handlers catch all exceptions, hiding root causes

5. **State Management**
   - File-based with potential race conditions
   - No transactional guarantees
   - Limited querying capabilities

6. **API Design**
   - Multiple webhook endpoints per company/keyword
   - No rate limiting or request validation
   - Basic token authentication only

## 🚀 Expected Outcomes

Implementing these optimizations will transform the codebase from a functional MVP to a production-grade system with:
- **3x faster processing** through concurrency
- **60% less code** through deduplication
- **50% smaller containers** through optimization
- **Zero duplicate processing** through better state management
- **99.9% uptime** through proper error handling and monitoring

This roadmap provides a clear path to evolve the EditalGCP system into a robust, scalable, and maintainable solution.