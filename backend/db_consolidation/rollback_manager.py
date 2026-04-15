"""Rollback Manager - uses existing backup manager functionality."""

from .backup import SQLiteBackupManager
from .config_updater import PythonConfigUpdater
from .models import RollbackResult, BackupInfo
from typing import List
import logging

logger = logging.getLogger(__name__)


class RollbackManager:
    """Manages rollback operations for database consolidation."""
    
    def __init__(self, backup_root: str = None):
        self.backup_manager = SQLiteBackupManager(backup_root)
        self.config_updater = PythonConfigUpdater()
    
    def execute_rollback(self, backup_infos: List[BackupInfo], config_backups: dict) -> RollbackResult:
        """Execute complete rollback operation."""
        try:
            # Restore databases
            db_results = self.backup_manager.restore_multiple_backups(backup_infos)
            restored_dbs = [path for path, success in db_results.items() if success]
            
            # Restore config files
            restored_configs = self.config_updater.restore_config_backups(config_backups)
            
            success = len(restored_dbs) == len(backup_infos)
            
            return RollbackResult(
                success=success,
                restored_databases=restored_dbs,
                config_files_restored=restored_configs
            )
            
        except Exception as e:
            logger.error(f"Rollback failed: {e}")
            return RollbackResult(
                success=False,
                restored_databases=[],
                config_files_restored=[],
                error_message=str(e)
            )