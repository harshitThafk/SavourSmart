"""
Backup Manager implementation for database consolidation.

This module provides functionality to create, verify, and restore database backups
with integrity checking and rollback capabilities.
"""

import os
import shutil
import hashlib
import sqlite3
from pathlib import Path
from datetime import datetime
from typing import List, Optional, Dict
import logging

from .models import BackupInfo, BackupManager

logger = logging.getLogger(__name__)


class SQLiteBackupManager(BackupManager):
    """
    Concrete implementation of backup management for SQLite databases.
    """
    
    def __init__(self, backup_root: Optional[str] = None):
        """
        Initialize the backup manager.
        
        Args:
            backup_root: Root directory for storing backups. If None, uses ./backups
        """
        self.backup_root = Path(backup_root) if backup_root else Path("./backups")
        self.backup_root.mkdir(exist_ok=True)
        logger.info(f"Backup manager initialized with root: {self.backup_root}")
    
    def create_backup(self, db_path: str) -> BackupInfo:
        """
        Create a timestamped backup of a database with integrity verification.
        
        Args:
            db_path: Path to the database file to backup
            
        Returns:
            BackupInfo object with backup details
            
        Raises:
            FileNotFoundError: If source database doesn't exist
            PermissionError: If backup location is not writable
            sqlite3.Error: If database is corrupted or inaccessible
        """
        source_path = Path(db_path)
        
        if not source_path.exists():
            raise FileNotFoundError(f"Database file not found: {db_path}")
        
        if not source_path.is_file():
            raise ValueError(f"Path is not a file: {db_path}")
        
        # Verify source database integrity before backup
        if not self._verify_database_integrity(db_path):
            raise sqlite3.DatabaseError(f"Source database is corrupted: {db_path}")
        
        # Generate timestamped backup filename with path hash to avoid collisions
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S_%f")  # Include microseconds
        original_name = source_path.stem
        
        # Add path hash to handle files with same name in different directories
        path_hash = hashlib.md5(str(source_path.parent).encode()).hexdigest()[:8]
        backup_filename = f"{original_name}_{path_hash}_backup_{timestamp}.db"
        backup_path = self.backup_root / backup_filename
        
        logger.info(f"Creating backup: {db_path} -> {backup_path}")
        
        try:
            # Create backup using SQLite's backup API for consistency
            self._create_sqlite_backup(db_path, str(backup_path))
            
            # Calculate checksums
            source_checksum = self._calculate_checksum(db_path)
            backup_checksum = self._calculate_checksum(str(backup_path))
            
            # Get file size
            backup_size = backup_path.stat().st_size
            
            backup_info = BackupInfo(
                original_path=db_path,
                backup_path=str(backup_path),
                timestamp=datetime.now(),
                size_bytes=backup_size,
                checksum=backup_checksum,
                is_verified=False
            )
            
            # Verify backup integrity
            backup_info.is_verified = self.verify_backup_integrity(backup_info)
            
            if not backup_info.is_verified:
                # Clean up failed backup
                backup_path.unlink(missing_ok=True)
                raise RuntimeError(f"Backup verification failed for {db_path}")
            
            logger.info(f"Backup created successfully: {backup_path}")
            return backup_info
            
        except Exception as e:
            # Clean up partial backup on failure
            backup_path.unlink(missing_ok=True)
            logger.error(f"Backup creation failed for {db_path}: {e}")
            raise
    
    def verify_backup_integrity(self, backup_info: BackupInfo) -> bool:
        """
        Verify that backup file is complete and uncorrupted.
        
        Args:
            backup_info: Backup information to verify
            
        Returns:
            True if backup is valid and complete, False otherwise
        """
        try:
            backup_path = backup_info.backup_path
            
            # Check if backup file exists
            if not os.path.exists(backup_path):
                logger.error(f"Backup file not found: {backup_path}")
                return False
            
            # Verify file size matches
            actual_size = os.path.getsize(backup_path)
            if actual_size != backup_info.size_bytes:
                logger.error(f"Backup size mismatch: expected {backup_info.size_bytes}, got {actual_size}")
                return False
            
            # Verify checksum
            actual_checksum = self._calculate_checksum(backup_path)
            if actual_checksum != backup_info.checksum:
                logger.error(f"Backup checksum mismatch: expected {backup_info.checksum}, got {actual_checksum}")
                return False
            
            # Verify SQLite database integrity
            if not self._verify_database_integrity(backup_path):
                logger.error(f"Backup database integrity check failed: {backup_path}")
                return False
            
            # Verify backup can be opened and basic operations work
            conn = sqlite3.connect(backup_path)
            cursor = conn.cursor()
            
            try:
                # Test basic operations
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                tables = cursor.fetchall()
                
                # Verify we can read from each table
                for table_name, in tables:
                    cursor.execute(f"SELECT COUNT(*) FROM [{table_name}]")
                    cursor.fetchone()
                
                logger.debug(f"Backup verification successful: {backup_path}")
                return True
                
            finally:
                conn.close()
                
        except Exception as e:
            logger.error(f"Backup verification failed for {backup_info.backup_path}: {e}")
            return False
    
    def restore_from_backup(self, backup_info: BackupInfo) -> bool:
        """
        Restore database from backup file.
        
        Args:
            backup_info: Information about the backup to restore
            
        Returns:
            True if restoration was successful, False otherwise
        """
        try:
            backup_path = backup_info.backup_path
            original_path = backup_info.original_path
            
            logger.info(f"Restoring database: {backup_path} -> {original_path}")
            
            # Verify backup integrity before restoration
            if not self.verify_backup_integrity(backup_info):
                logger.error(f"Cannot restore from corrupted backup: {backup_path}")
                return False
            
            # Create backup of current file if it exists
            if os.path.exists(original_path):
                temp_backup = f"{original_path}.restore_backup"
                shutil.copy2(original_path, temp_backup)
                logger.debug(f"Created temporary backup: {temp_backup}")
            
            try:
                # Restore the database
                shutil.copy2(backup_path, original_path)
                
                # Verify restored database
                if not self._verify_database_integrity(original_path):
                    raise RuntimeError("Restored database failed integrity check")
                
                # Clean up temporary backup
                temp_backup_path = f"{original_path}.restore_backup"
                if os.path.exists(temp_backup_path):
                    os.remove(temp_backup_path)
                
                logger.info(f"Database restored successfully: {original_path}")
                return True
                
            except Exception as e:
                # Restore from temporary backup if restoration failed
                temp_backup_path = f"{original_path}.restore_backup"
                if os.path.exists(temp_backup_path):
                    shutil.copy2(temp_backup_path, original_path)
                    os.remove(temp_backup_path)
                    logger.info("Restored original database after failed restoration")
                
                raise e
                
        except Exception as e:
            logger.error(f"Database restoration failed: {e}")
            return False
    
    def create_multiple_backups(self, db_paths: List[str]) -> List[BackupInfo]:
        """
        Create backups for multiple databases.
        
        Args:
            db_paths: List of database file paths to backup
            
        Returns:
            List of BackupInfo objects for successful backups
        """
        backups = []
        failed_backups = []
        
        for db_path in db_paths:
            try:
                backup_info = self.create_backup(db_path)
                backups.append(backup_info)
                logger.info(f"Successfully backed up: {db_path}")
            except Exception as e:
                logger.error(f"Failed to backup {db_path}: {e}")
                failed_backups.append((db_path, str(e)))
        
        if failed_backups:
            logger.warning(f"Failed to backup {len(failed_backups)} databases: {failed_backups}")
        
        logger.info(f"Created {len(backups)} backups out of {len(db_paths)} databases")
        return backups
    
    def restore_multiple_backups(self, backup_infos: List[BackupInfo]) -> Dict[str, bool]:
        """
        Restore multiple databases from backups.
        
        Args:
            backup_infos: List of backup information objects
            
        Returns:
            Dictionary mapping original paths to restoration success status
        """
        results = {}
        
        for backup_info in backup_infos:
            try:
                success = self.restore_from_backup(backup_info)
                results[backup_info.original_path] = success
                
                if success:
                    logger.info(f"Successfully restored: {backup_info.original_path}")
                else:
                    logger.error(f"Failed to restore: {backup_info.original_path}")
                    
            except Exception as e:
                logger.error(f"Error restoring {backup_info.original_path}: {e}")
                results[backup_info.original_path] = False
        
        successful_restorations = sum(1 for success in results.values() if success)
        logger.info(f"Restored {successful_restorations} out of {len(backup_infos)} databases")
        
        return results
    
    def cleanup_old_backups(self, days_to_keep: int = 30) -> int:
        """
        Clean up backup files older than specified days.
        
        Args:
            days_to_keep: Number of days to keep backups (default: 30)
            
        Returns:
            Number of backup files deleted
        """
        if days_to_keep <= 0:
            raise ValueError("days_to_keep must be positive")
        
        cutoff_time = datetime.now().timestamp() - (days_to_keep * 24 * 60 * 60)
        deleted_count = 0
        
        for backup_file in self.backup_root.glob("*_backup_*.db"):
            try:
                file_time = backup_file.stat().st_mtime
                if file_time < cutoff_time:
                    backup_file.unlink()
                    deleted_count += 1
                    logger.debug(f"Deleted old backup: {backup_file}")
            except Exception as e:
                logger.warning(f"Failed to delete backup {backup_file}: {e}")
        
        logger.info(f"Cleaned up {deleted_count} old backup files")
        return deleted_count
    
    def list_backups(self, original_path: Optional[str] = None) -> List[BackupInfo]:
        """
        List available backups, optionally filtered by original database path.
        
        Args:
            original_path: If provided, only return backups for this database
            
        Returns:
            List of BackupInfo objects for available backups
        """
        backups = []
        
        for backup_file in self.backup_root.glob("*_backup_*.db"):
            try:
                # Parse backup filename to extract original name and timestamp
                filename = backup_file.stem
                parts = filename.split('_backup_')
                
                if len(parts) != 2:
                    continue
                
                original_name = parts[0]
                timestamp_str = parts[1]
                
                # Skip if filtering by original path and this doesn't match
                if original_path and not Path(original_path).stem == original_name:
                    continue
                
                # Parse timestamp
                try:
                    timestamp = datetime.strptime(timestamp_str, "%Y%m%d_%H%M%S")
                except ValueError:
                    continue
                
                # Create BackupInfo
                backup_info = BackupInfo(
                    original_path=original_path or f"{original_name}.db",
                    backup_path=str(backup_file),
                    timestamp=timestamp,
                    size_bytes=backup_file.stat().st_size,
                    checksum=self._calculate_checksum(str(backup_file)),
                    is_verified=False
                )
                
                # Verify backup
                backup_info.is_verified = self.verify_backup_integrity(backup_info)
                backups.append(backup_info)
                
            except Exception as e:
                logger.warning(f"Failed to process backup file {backup_file}: {e}")
        
        # Sort by timestamp (newest first)
        backups.sort(key=lambda b: b.timestamp, reverse=True)
        return backups
    
    def _create_sqlite_backup(self, source_path: str, backup_path: str) -> None:
        """
        Create a backup using SQLite's backup API for consistency.
        
        Args:
            source_path: Path to source database
            backup_path: Path for backup database
        """
        source_conn = sqlite3.connect(source_path)
        backup_conn = sqlite3.connect(backup_path)
        
        try:
            # Use SQLite's backup API
            source_conn.backup(backup_conn)
        finally:
            source_conn.close()
            backup_conn.close()
    
    def _calculate_checksum(self, file_path: str) -> str:
        """
        Calculate SHA-256 checksum of a file.
        
        Args:
            file_path: Path to file
            
        Returns:
            Hexadecimal checksum string
        """
        sha256_hash = hashlib.sha256()
        
        with open(file_path, "rb") as f:
            # Read file in chunks to handle large files
            for chunk in iter(lambda: f.read(4096), b""):
                sha256_hash.update(chunk)
        
        return sha256_hash.hexdigest()
    
    def _verify_database_integrity(self, db_path: str) -> bool:
        """
        Verify SQLite database integrity.
        
        Args:
            db_path: Path to database file
            
        Returns:
            True if database is intact, False otherwise
        """
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Run integrity check
            cursor.execute("PRAGMA integrity_check")
            result = cursor.fetchone()
            
            conn.close()
            
            # SQLite returns 'ok' for healthy databases
            return result and result[0].lower() == 'ok'
            
        except Exception as e:
            logger.debug(f"Database integrity check failed for {db_path}: {e}")
            return False


def create_backup_manager(backup_root: Optional[str] = None) -> BackupManager:
    """
    Factory function to create a backup manager.
    
    Args:
        backup_root: Root directory for backups
        
    Returns:
        Configured BackupManager instance
    """
    return SQLiteBackupManager(backup_root)