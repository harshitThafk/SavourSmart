"""
Configuration Updater implementation for database consolidation.
"""

import os
import re
import shutil
from pathlib import Path
from typing import List, Dict, Set
import logging

from .models import ConfigUpdater

logger = logging.getLogger(__name__)


class PythonConfigUpdater(ConfigUpdater):
    """Updates Python configuration files to use consolidated database."""
    
    def __init__(self):
        self.db_path_patterns = [
            r"['\"]sqlite:///([^'\"]+\.db)['\"]",  # SQLAlchemy URI
            r"['\"]([^'\"]*\.db)['\"]",  # Direct file paths
            r"DATABASE_URI\s*=\s*['\"]([^'\"]+)['\"]",  # Config variables
            r"connect\s*\(\s*['\"]([^'\"]+\.db)['\"]",  # sqlite3.connect()
        ]
    
    def scan_config_files(self, root_path: str) -> List[str]:
        """Find all configuration files that reference database paths."""
        config_files = []
        root = Path(root_path)
        
        # Python files that might contain database configurations
        python_files = list(root.rglob("*.py"))
        
        for file_path in python_files:
            try:
                content = file_path.read_text(encoding='utf-8')
                
                # Check if file contains database references
                if self._contains_database_references(content):
                    config_files.append(str(file_path))
                    logger.debug(f"Found config file: {file_path}")
                    
            except Exception as e:
                logger.warning(f"Could not read file {file_path}: {e}")
        
        logger.info(f"Found {len(config_files)} configuration files")
        return config_files
    
    def update_database_paths(self, config_files: List[str], new_db_path: str) -> List[str]:
        """Update database paths in configuration files."""
        updated_files = []
        
        for file_path in config_files:
            try:
                if self._update_file_database_paths(file_path, new_db_path):
                    updated_files.append(file_path)
                    logger.info(f"Updated database paths in: {file_path}")
                    
            except Exception as e:
                logger.error(f"Failed to update {file_path}: {e}")
        
        logger.info(f"Updated {len(updated_files)} configuration files")
        return updated_files
    
    def backup_config_files(self, config_files: List[str]) -> Dict[str, str]:
        """Create backups of configuration files before modification."""
        backups = {}
        
        for file_path in config_files:
            try:
                backup_path = f"{file_path}.consolidation_backup"
                shutil.copy2(file_path, backup_path)
                backups[file_path] = backup_path
                logger.debug(f"Backed up config file: {file_path} -> {backup_path}")
                
            except Exception as e:
                logger.error(f"Failed to backup {file_path}: {e}")
        
        logger.info(f"Created {len(backups)} configuration backups")
        return backups
    
    def restore_config_backups(self, backups: Dict[str, str]) -> List[str]:
        """Restore configuration files from backups."""
        restored_files = []
        
        for original_path, backup_path in backups.items():
            try:
                if os.path.exists(backup_path):
                    shutil.copy2(backup_path, original_path)
                    os.remove(backup_path)
                    restored_files.append(original_path)
                    logger.debug(f"Restored config file: {original_path}")
                    
            except Exception as e:
                logger.error(f"Failed to restore {original_path}: {e}")
        
        logger.info(f"Restored {len(restored_files)} configuration files")
        return restored_files
    
    def _contains_database_references(self, content: str) -> bool:
        """Check if file content contains database path references."""
        for pattern in self.db_path_patterns:
            if re.search(pattern, content, re.IGNORECASE):
                return True
        
        # Also check for common database-related keywords
        db_keywords = [
            'sqlite', 'database', 'db_path', 'DATABASE_URI', 
            'SQLALCHEMY_DATABASE_URI', '.db', 'aifood_consolidated.db'
        ]
        
        content_lower = content.lower()
        return any(keyword.lower() in content_lower for keyword in db_keywords)
    
    def _update_file_database_paths(self, file_path: str, new_db_path: str) -> bool:
        """Update database paths in a single file."""
        try:
            with open(file_path, 'r', encoding='utf-8') as f:
                content = f.read()
            
            original_content = content
            
            # Update SQLAlchemy URIs
            content = re.sub(
                r"(['\"])sqlite:///([^'\"]*\.db)(['\"])",
                rf"\1sqlite:///{new_db_path}\3",
                content
            )
            
            # Update direct database file paths (be more specific to avoid false positives)
            content = re.sub(
                r"(['\"])([^'\"]*saffron[^'\"]*\.db)(['\"])",
                rf"\1{new_db_path}\3",
                content
            )
            
            content = re.sub(
                r"(['\"])([^'\"]*app\.db)(['\"])",
                rf"\1{new_db_path}\3",
                content
            )
            
            # Update sqlite3.connect() calls
            content = re.sub(
                r"(sqlite3\.connect\s*\(\s*['\"])([^'\"]*\.db)(['\"])",
                rf"\1{new_db_path}\3",
                content
            )
            
            # Update os.path.join calls for database paths
            content = re.sub(
                r"(os\.path\.join\s*\([^)]*,\s*['\"])([^'\"]*\.db)(['\"])",
                rf"\1{new_db_path}\3",
                content
            )
            
            # Write back if changes were made
            if content != original_content:
                with open(file_path, 'w', encoding='utf-8') as f:
                    f.write(content)
                return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error updating file {file_path}: {e}")
            return False
    
    def generate_update_report(self, config_files: List[str], updated_files: List[str]) -> Dict:
        """Generate a report of configuration updates."""
        return {
            'total_config_files': len(config_files),
            'updated_files': len(updated_files),
            'success_rate': len(updated_files) / len(config_files) if config_files else 1.0,
            'updated_file_paths': updated_files,
            'skipped_files': [f for f in config_files if f not in updated_files]
        }


def create_config_updater() -> ConfigUpdater:
    """Factory function to create a configuration updater."""
    return PythonConfigUpdater()