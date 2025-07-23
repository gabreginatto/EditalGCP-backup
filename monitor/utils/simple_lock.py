"""
Simple in-memory webhook locking system.
Step 1: Basic locking functionality without file system operations.
"""
import threading
import time
from typing import Dict, Optional


class SimpleLock:
    """Basic thread-safe lock manager for webhook processing."""
    
    def __init__(self, timeout: int = 1800):  # 30 minutes default
        self.timeout = timeout
        self._locks: Dict[str, float] = {}  # company_id -> timestamp
        self._thread_lock = threading.Lock()  # Protects the _locks dict
    
    def acquire_lock(self, company_id: str) -> bool:
        """
        Try to acquire a lock for the company.
        Returns True if lock acquired, False if already locked.
        """
        import logging
        logger = logging.getLogger(__name__)
        
        with self._thread_lock:
            current_time = time.time()
            
            # Check if there's an existing lock
            if company_id in self._locks:
                lock_time = self._locks[company_id]
                # Check if lock has expired
                if current_time - lock_time < self.timeout:
                    logger.warning(f"🔒 Lock already exists for {company_id}, rejecting duplicate request")
                    return False  # Still locked
                else:
                    # Lock expired, remove it
                    logger.info(f"🔓 Lock expired for {company_id}, removing old lock")
                    del self._locks[company_id]
            
            # Acquire new lock
            self._locks[company_id] = current_time
            logger.info(f"🔐 Lock successfully acquired for {company_id}")
            return True
    
    def release_lock(self, company_id: str) -> None:
        """Release the lock for the company."""
        import logging
        logger = logging.getLogger(__name__)
        
        with self._thread_lock:
            if company_id in self._locks:
                del self._locks[company_id]
                logger.info(f"🔓 Lock released for {company_id}")
            else:
                logger.warning(f"🔒 Attempted to release non-existent lock for {company_id}")
    
    def is_locked(self, company_id: str) -> bool:
        """Check if company is currently locked."""
        with self._thread_lock:
            if company_id not in self._locks:
                return False
            
            current_time = time.time()
            lock_time = self._locks[company_id]
            
            if current_time - lock_time >= self.timeout:
                # Lock expired, remove it
                del self._locks[company_id]
                return False
            
            return True


# Global instance
webhook_lock = SimpleLock()