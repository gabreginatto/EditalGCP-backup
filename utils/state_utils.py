#!/usr/bin/env python3
"""
Standardized State Management Utility for EditalGCP Handlers

This module provides a consistent way for all handlers to track processed tenders,
preventing reprocessing and ensuring data consistency.
"""

import json
import logging
import os
import tempfile
from pathlib import Path
from typing import Set, Optional
import fcntl
import time

logger = logging.getLogger(__name__)

class StateManager:
    """
    Centralized state management for tracking processed tenders.
    
    Features:
    - Standardized file naming and structure
    - Atomic writes to prevent corruption
    - File locking to prevent race conditions
    - Automatic backup and recovery
    - Organized storage in state/ subdirectory
    """
    
    def __init__(self, output_dir: str, company_id: str):
        """
        Initialize state manager for a specific company/handler.
        
        Args:
            output_dir: Base output directory
            company_id: Company identifier (e.g., "COPASA-TUBOS", "SANEPAR-MEDIDORES")
        """
        self.output_dir = Path(output_dir)
        self.company_id = company_id
        
        # Create state directory
        self.state_dir = self.output_dir / "state"
        self.state_dir.mkdir(parents=True, exist_ok=True)
        
        # Standardized file naming: processed_{company_id}.json
        self.state_file = self.state_dir / f"processed_{company_id.lower().replace('-', '_')}.json"
        self.backup_file = self.state_dir / f"processed_{company_id.lower().replace('-', '_')}.backup.json"
        
        logger.debug(f"StateManager initialized for {company_id}")
        logger.debug(f"State file: {self.state_file}")
    
    def load_processed(self) -> Set[str]:
        """
        Load set of processed tender IDs from state file.
        
        Returns:
            Set of processed tender ID strings
        """
        processed_set = set()
        
        # Try main state file first
        if self._load_from_file(self.state_file, processed_set):
            return processed_set
            
        # Fall back to backup file
        if self._load_from_file(self.backup_file, processed_set):
            logger.warning(f"Loaded state from backup file for {self.company_id}")
            # Restore main file from backup
            self._copy_file(self.backup_file, self.state_file)
            return processed_set
            
        logger.info(f"No existing state found for {self.company_id}, starting fresh")
        return processed_set
    
    def _load_from_file(self, file_path: Path, processed_set: Set[str]) -> bool:
        """
        Attempt to load processed set from a specific file.
        
        Args:
            file_path: Path to state file
            processed_set: Set to populate with loaded data
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if not file_path.exists():
                return False
                
            with open(file_path, 'r', encoding='utf-8') as f:
                # Apply file lock for reading
                fcntl.flock(f.fileno(), fcntl.LOCK_SH)
                try:
                    data = json.load(f)
                    
                    # Handle both old and new formats
                    if isinstance(data, list):
                        # Old simple array format
                        processed_set.update(str(item) for item in data)
                    elif isinstance(data, dict) and 'processed_items' in data:
                        # New standardized format
                        processed_set.update(str(item) for item in data['processed_items'])
                    else:
                        logger.warning(f"Unknown state file format in {file_path}")
                        return False
                        
                    logger.info(f"Loaded {len(processed_set)} processed items for {self.company_id}")
                    return True
                    
                finally:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
                    
        except json.JSONDecodeError as e:
            logger.error(f"Corrupted state file {file_path}: {e}")
            return False
        except Exception as e:
            logger.error(f"Error loading state from {file_path}: {e}")
            return False
    
    def save_processed(self, processed_set: Set[str]) -> bool:
        """
        Save set of processed tender IDs to state file atomically.
        
        Args:
            processed_set: Set of processed tender ID strings
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Create backup of current state file
            if self.state_file.exists():
                self._copy_file(self.state_file, self.backup_file)
            
            # Prepare standardized data structure
            state_data = {
                "company_id": self.company_id,
                "last_updated": time.time(),
                "total_processed": len(processed_set),
                "processed_items": sorted(list(processed_set))  # Sort for consistency
            }
            
            # Write to temporary file first (atomic write)
            temp_file = self.state_dir / f"temp_{self.company_id.lower().replace('-', '_')}.json"
            
            with open(temp_file, 'w', encoding='utf-8') as f:
                # Apply exclusive lock for writing
                fcntl.flock(f.fileno(), fcntl.LOCK_EX)
                try:
                    json.dump(state_data, f, indent=2, ensure_ascii=False)
                    f.flush()
                    os.fsync(f.fileno())  # Force write to disk
                finally:
                    fcntl.flock(f.fileno(), fcntl.LOCK_UN)
            
            # Atomic rename (replace old file)
            temp_file.rename(self.state_file)
            
            logger.info(f"Saved state for {self.company_id}: {len(processed_set)} processed items")
            return True
            
        except Exception as e:
            logger.error(f"Error saving state for {self.company_id}: {e}")
            # Clean up temp file if it exists
            temp_file = self.state_dir / f"temp_{self.company_id.lower().replace('-', '_')}.json"
            if temp_file.exists():
                try:
                    temp_file.unlink()
                except:
                    pass
            return False
    
    def _copy_file(self, source: Path, destination: Path) -> bool:
        """
        Copy file safely.
        
        Args:
            source: Source file path
            destination: Destination file path
            
        Returns:
            True if successful, False otherwise
        """
        try:
            if source.exists():
                import shutil
                shutil.copy2(source, destination)
                return True
        except Exception as e:
            logger.warning(f"Could not copy {source} to {destination}: {e}")
        return False
    
    def add_processed(self, tender_id: str) -> bool:
        """
        Add a single tender ID to processed set and save immediately.
        
        Args:
            tender_id: Tender ID to mark as processed
            
        Returns:
            True if successful, False otherwise
        """
        try:
            processed_set = self.load_processed()
            processed_set.add(str(tender_id))
            return self.save_processed(processed_set)
        except Exception as e:
            logger.error(f"Error adding {tender_id} to processed set: {e}")
            return False
    
    def is_processed(self, tender_id: str) -> bool:
        """
        Check if a tender ID has already been processed.
        
        Args:
            tender_id: Tender ID to check
            
        Returns:
            True if already processed, False otherwise
        """
        try:
            processed_set = self.load_processed()
            return str(tender_id) in processed_set
        except Exception as e:
            logger.error(f"Error checking if {tender_id} is processed: {e}")
            return False  # Assume not processed on error (safer)
    
    def get_stats(self) -> dict:
        """
        Get statistics about processed state.
        
        Returns:
            Dictionary with state statistics
        """
        try:
            processed_set = self.load_processed()
            stats = {
                "company_id": self.company_id,
                "total_processed": len(processed_set),
                "state_file_exists": self.state_file.exists(),
                "backup_file_exists": self.backup_file.exists(),
                "state_file_path": str(self.state_file)
            }
            
            if self.state_file.exists():
                stats["state_file_size"] = self.state_file.stat().st_size
                stats["last_modified"] = self.state_file.stat().st_mtime
            
            return stats
        except Exception as e:
            logger.error(f"Error getting stats for {self.company_id}: {e}")
            return {"error": str(e)}


def migrate_old_state_files(output_dir: str, company_id: str) -> bool:
    """
    Migrate old state files to new standardized format.
    
    Args:
        output_dir: Base output directory
        company_id: Company identifier
        
    Returns:
        True if migration successful or no migration needed
    """
    try:
        output_path = Path(output_dir)
        state_manager = StateManager(output_dir, company_id)
        
        # Look for old state files in main directory
        old_patterns = [
            f"processed_{company_id.lower()}.json",
            f"processed_{company_id.lower().replace('-', '_')}.json",
            "processed_copasa.json",
            "processed_sanepar.json",
            "processed_compesa.json",
            "processed_compesa_acompanhamento.json"
        ]
        
        for pattern in old_patterns:
            old_file = output_path / pattern
            if old_file.exists():
                logger.info(f"Migrating old state file: {old_file}")
                
                # Load old format
                try:
                    with open(old_file, 'r', encoding='utf-8') as f:
                        old_data = json.load(f)
                        
                    processed_set = set()
                    if isinstance(old_data, list):
                        processed_set.update(str(item) for item in old_data)
                    elif isinstance(old_data, dict):
                        # Look for various key patterns
                        for key in old_data:
                            if 'processed' in key.lower() and isinstance(old_data[key], list):
                                processed_set.update(str(item) for item in old_data[key])
                    
                    # Save in new format
                    if processed_set and state_manager.save_processed(processed_set):
                        logger.info(f"Successfully migrated {len(processed_set)} items from {old_file}")
                        # Rename old file to .migrated
                        old_file.rename(old_file.with_suffix('.migrated'))
                        return True
                        
                except Exception as e:
                    logger.warning(f"Could not migrate {old_file}: {e}")
        
        return True
        
    except Exception as e:
        logger.error(f"Error during state migration for {company_id}: {e}")
        return False


# Convenience functions for backward compatibility
def load_processed_state(output_dir: str, company_id: str) -> Set[str]:
    """Backward compatibility function."""
    state_manager = StateManager(output_dir, company_id)
    migrate_old_state_files(output_dir, company_id)
    return state_manager.load_processed()


def save_processed_state(output_dir: str, processed_set: Set[str], company_id: str) -> bool:
    """Backward compatibility function."""
    state_manager = StateManager(output_dir, company_id)
    return state_manager.save_processed(processed_set)