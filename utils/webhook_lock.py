"""
Webhook Locking System for preventing duplicate concurrent processing.

This module provides lock management to prevent multiple webhook requests
for the same company from processing simultaneously.
"""

import json
import time
import threading
from pathlib import Path
from typing import Optional
import logging

logger = logging.getLogger(__name__)

class WebhookLockManager:
    """Manages webhook processing locks to prevent concurrent execution."""
    
    def __init__(self, base_dir: str = "/app/utils/persistent_state"):
        self.base_dir = Path(base_dir)
        self.lock_timeout = 1800  # 30 minutes max lock time
        self._local_locks = set()  # In-memory lock tracking
        self._lock = threading.Lock()  # Thread safety
    
    def _get_lock_file(self, company_id: str) -> Path:
        """Get the lock file path for a company."""
        company_dir = self.base_dir / company_id.lower().replace('-', '_') / "locks"
        company_dir.mkdir(parents=True, exist_ok=True)
        return company_dir / f"{company_id.lower().replace('-', '_')}_webhook.lock"
    
    def is_locked(self, company_id: str) -> bool:
        """Check if a company webhook is currently locked."""
        with self._lock:
            # Check in-memory lock first (fastest)
            if company_id in self._local_locks:
                return True
            
            # Check file lock
            lock_file = self._get_lock_file(company_id)
            if not lock_file.exists():
                return False
            
            try:
                with open(lock_file, 'r') as f:
                    lock_data = json.load(f)
                
                # Check if lock is stale
                lock_time = lock_data.get('timestamp', 0)
                if time.time() - lock_time > self.lock_timeout:
                    logger.warning(f"Removing stale lock for {company_id}")
                    self._remove_lock_file(company_id)
                    return False
                
                # Valid lock exists
                return True
                
            except (json.JSONDecodeError, KeyError, FileNotFoundError):
                logger.warning(f"Corrupted lock file for {company_id}, removing")
                self._remove_lock_file(company_id)
                return False
    
    def acquire_lock(self, company_id: str) -> bool:
        """
        Attempt to acquire a lock for the company.
        Returns True if lock acquired, False if already locked.
        """
        with self._lock:
            if self.is_locked(company_id):
                return False
            
            # Create lock file
            lock_file = self._get_lock_file(company_id)
            lock_data = {
                'company_id': company_id,
                'timestamp': time.time(),
                'process_id': threading.current_thread().ident
            }
            
            try:
                with open(lock_file, 'w') as f:
                    json.dump(lock_data, f, indent=2)
                
                # Add to in-memory tracking
                self._local_locks.add(company_id)
                
                logger.info(f"✅ Acquired webhook lock for {company_id}")
                return True
                
            except Exception as e:
                logger.error(f"Failed to create lock file for {company_id}: {e}")
                return False
    
    def release_lock(self, company_id: str) -> None:
        """Release the lock for a company."""
        with self._lock:
            # Remove from in-memory tracking
            self._local_locks.discard(company_id)
            
            # Remove lock file
            self._remove_lock_file(company_id)
            
            logger.info(f"🔓 Released webhook lock for {company_id}")
    
    def _remove_lock_file(self, company_id: str) -> None:
        """Remove lock file if it exists."""
        try:
            lock_file = self._get_lock_file(company_id)
            if lock_file.exists():
                lock_file.unlink()
        except Exception as e:
            logger.error(f"Failed to remove lock file for {company_id}: {e}")
    
    def get_lock_info(self, company_id: str) -> Optional[dict]:
        """Get information about the current lock."""
        if not self.is_locked(company_id):
            return None
        
        lock_file = self._get_lock_file(company_id)
        try:
            with open(lock_file, 'r') as f:
                lock_data = json.load(f)
            
            # Add human-readable timestamp
            lock_data['locked_since'] = time.strftime(
                '%Y-%m-%d %H:%M:%S', 
                time.localtime(lock_data['timestamp'])
            )
            
            return lock_data
            
        except Exception as e:
            logger.error(f"Failed to read lock info for {company_id}: {e}")
            return None
    
    def cleanup_stale_locks(self) -> int:
        """Clean up all stale locks. Returns number of locks cleaned."""
        cleaned = 0
        
        try:
            # Find all company directories
            for company_dir in self.base_dir.iterdir():
                if not company_dir.is_dir():
                    continue
                
                locks_dir = company_dir / "locks"
                if not locks_dir.exists():
                    continue
                
                # Check all lock files in the directory
                for lock_file in locks_dir.glob("*.lock"):
                    try:
                        with open(lock_file, 'r') as f:
                            lock_data = json.load(f)
                        
                        # Check if stale
                        lock_time = lock_data.get('timestamp', 0)
                        if time.time() - lock_time > self.lock_timeout:
                            lock_file.unlink()
                            cleaned += 1
                            logger.info(f"Cleaned stale lock: {lock_file}")
                            
                    except Exception as e:
                        # Remove corrupted lock files
                        lock_file.unlink()
                        cleaned += 1
                        logger.warning(f"Removed corrupted lock file: {lock_file}")
        
        except Exception as e:
            logger.error(f"Error during stale lock cleanup: {e}")
        
        if cleaned > 0:
            logger.info(f"Cleaned up {cleaned} stale locks")
        
        return cleaned


# Global instance
webhook_lock_manager = WebhookLockManager()