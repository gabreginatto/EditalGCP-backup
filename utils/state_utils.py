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
from google.cloud import storage

logger = logging.getLogger(__name__)

class StateManager:
    """
    Centralized state management for tracking processed tenders using Cloud Storage.
    
    Features:
    - Standardized file naming and structure
    - Atomic writes to prevent corruption
    - Cloud Storage persistence across container restarts
    - Automatic backup and recovery
    - Organized storage in Cloud Storage bucket
    """
    
    def __init__(self, output_dir: str, company_id: str):
        """
        Initialize state manager for a specific company/handler.
        
        Args:
            output_dir: Base output directory (unused for Cloud Storage)
            company_id: Company identifier (e.g., "COPASA-TUBOS", "SANEPAR-MEDIDORES")
        """
        self.company_id = company_id
        
        # Initialize Cloud Storage client
        self.storage_client = storage.Client()
        self.bucket_name = "edital-state-bucket"
        self.bucket = self.storage_client.bucket(self.bucket_name)
        
        # Standardized file naming: processed_{company_id}.json
        company_folder = company_id.lower().replace('-', '_')
        self.state_file_path = f"{company_folder}/processed_{company_folder}.json"
        self.backup_file_path = f"{company_folder}/processed_{company_folder}.backup.json"
        
        logger.debug(f"StateManager initialized for {company_id}")
        logger.debug(f"State file: gs://{self.bucket_name}/{self.state_file_path}")
    
    def load_processed(self) -> Set[str]:
        """
        Load set of processed tender IDs from Cloud Storage.
        
        Returns:
            Set of processed tender ID strings
        """
        processed_set = set()
        
        # Try main state file first
        if self._load_from_blob(self.state_file_path, processed_set):
            return processed_set
            
        # Fall back to backup file
        if self._load_from_blob(self.backup_file_path, processed_set):
            logger.warning(f"Loaded state from backup file for {self.company_id}")
            # Restore main file from backup
            self._copy_blob(self.backup_file_path, self.state_file_path)
            return processed_set
            
        logger.info(f"No existing state found for {self.company_id}, starting fresh")
        return processed_set
    
    def _load_from_blob(self, blob_path: str, processed_set: Set[str]) -> bool:
        """
        Attempt to load processed set from a specific Cloud Storage blob.
        
        Args:
            blob_path: Path to state blob in Cloud Storage
            processed_set: Set to populate with loaded data
            
        Returns:
            True if successful, False otherwise
        """
        try:
            blob = self.bucket.blob(blob_path)
            if not blob.exists():
                return False
                
            # Download blob content as text
            blob_content = blob.download_as_text()
            data = json.loads(blob_content)
            
            # Handle both old and new formats
            if isinstance(data, list):
                # Old simple array format
                processed_set.update(str(item) for item in data)
            elif isinstance(data, dict) and 'processed_items' in data:
                # New standardized format
                processed_set.update(str(item) for item in data['processed_items'])
            else:
                logger.warning(f"Unknown state file format in gs://{self.bucket_name}/{blob_path}")
                return False
                
            logger.info(f"Loaded {len(processed_set)} processed items for {self.company_id}")
            return True
                    
        except json.JSONDecodeError as e:
            logger.error(f"Corrupted state file gs://{self.bucket_name}/{blob_path}: {e}")
            return False
        except Exception as e:
            logger.error(f"Error loading state from gs://{self.bucket_name}/{blob_path}: {e}")
            return False
    
    def save_processed(self, processed_set: Set[str]) -> bool:
        """
        Save set of processed tender IDs to Cloud Storage atomically.
        
        Args:
            processed_set: Set of processed tender ID strings
            
        Returns:
            True if successful, False otherwise
        """
        try:
            # Create backup of current state file
            main_blob = self.bucket.blob(self.state_file_path)
            if main_blob.exists():
                self._copy_blob(self.state_file_path, self.backup_file_path)
            
            # Prepare standardized data structure
            state_data = {
                "company_id": self.company_id,
                "last_updated": time.time(),
                "total_processed": len(processed_set),
                "processed_items": sorted(list(processed_set))  # Sort for consistency
            }
            
            # Upload to Cloud Storage
            json_content = json.dumps(state_data, indent=2, ensure_ascii=False)
            main_blob.upload_from_string(json_content, content_type='application/json')
            
            logger.info(f"Saved state for {self.company_id}: {len(processed_set)} processed items")
            return True
            
        except Exception as e:
            logger.error(f"Error saving state for {self.company_id}: {e}")
            return False
    
    def _copy_blob(self, source_path: str, destination_path: str) -> bool:
        """
        Copy blob safely within Cloud Storage.
        
        Args:
            source_path: Source blob path
            destination_path: Destination blob path
            
        Returns:
            True if successful, False otherwise
        """
        try:
            source_blob = self.bucket.blob(source_path)
            if source_blob.exists():
                self.bucket.copy_blob(source_blob, self.bucket, destination_path)
                return True
        except Exception as e:
            logger.warning(f"Could not copy gs://{self.bucket_name}/{source_path} to gs://{self.bucket_name}/{destination_path}: {e}")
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
            main_blob = self.bucket.blob(self.state_file_path)
            backup_blob = self.bucket.blob(self.backup_file_path)
            
            stats = {
                "company_id": self.company_id,
                "total_processed": len(processed_set),
                "state_file_exists": main_blob.exists(),
                "backup_file_exists": backup_blob.exists(),
                "state_file_path": f"gs://{self.bucket_name}/{self.state_file_path}"
            }
            
            if main_blob.exists():
                main_blob.reload()
                stats["state_file_size"] = main_blob.size
                stats["last_modified"] = main_blob.time_created.timestamp()
            
            return stats
        except Exception as e:
            logger.error(f"Error getting stats for {self.company_id}: {e}")
            return {"error": str(e)}


def migrate_old_state_files(output_dir: str, company_id: str) -> bool:
    """
    Migrate old local state files to Cloud Storage.
    
    Args:
        output_dir: Base output directory containing old state files
        company_id: Company identifier
        
    Returns:
        True if migration successful or no migration needed
    """
    try:
        output_path = Path(output_dir)
        state_manager = StateManager(output_dir, company_id)
        
        # Look for old state files in local directories
        old_patterns = [
            f"processed_{company_id.lower()}.json",
            f"processed_{company_id.lower().replace('-', '_')}.json",
            "processed_copasa.json",
            "processed_sanepar.json",
            "processed_compesa.json",
            "processed_compesa_acompanhamento.json"
        ]
        
        # Check both main directory and state subdirectory
        search_paths = [output_path, output_path / "state"]
        
        for search_path in search_paths:
            if not search_path.exists():
                continue
                
            for pattern in old_patterns:
                old_file = search_path / pattern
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
                        
                        # Save to Cloud Storage
                        if processed_set and state_manager.save_processed(processed_set):
                            logger.info(f"Successfully migrated {len(processed_set)} items from {old_file} to Cloud Storage")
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