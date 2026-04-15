"""
Migration Engine implementation for database consolidation.
"""

import sqlite3
import time
from typing import List, Dict, Optional
from pathlib import Path
import logging

from .models import (
    MigrationResult, ValidationReport, RollbackResult, BackupInfo,
    DatabaseInfo, MigrationEngine
)
from .discovery import SQLiteDatabaseDiscoveryService
from .backup import SQLiteBackupManager
from .schema_validator import SchemaValidator
from .data_merger import SQLiteDataMerger

logger = logging.getLogger(__name__)


class SQLiteMigrationEngine(MigrationEngine):
    """Orchestrates the complete database consolidation process."""
    
    def __init__(self, backup_root: Optional[str] = None):
        self.discovery_service = SQLiteDatabaseDiscoveryService()
        self.backup_manager = SQLiteBackupManager(backup_root)
        self.schema_validator = SchemaValidator()
        self.data_merger = SQLiteDataMerger()
    
    def execute_consolidation(self, source_dbs: List[str], target_db: str) -> MigrationResult:
        """Execute complete database consolidation process."""
        start_time = time.time()
        logger.info(f"Starting consolidation of {len(source_dbs)} databases to {target_db}")
        
        try:
            # Phase 1: Discovery and validation
            databases = []
            for db_path in source_dbs:
                if Path(db_path).exists():
                    db_info = self.discovery_service.get_database_metadata(db_path)
                    databases.append(db_info)
            
            if not databases:
                raise ValueError("No valid source databases found")
            
            # Phase 2: Create backups
            logger.info("Creating backups...")
            backup_infos = self.backup_manager.create_multiple_backups(source_dbs)
            
            # Phase 3: Schema analysis and unified schema creation
            logger.info("Analyzing schemas...")
            compatibility_report = self.schema_validator.validate_schema_compatibility(databases)
            unified_schema = self.schema_validator.generate_unified_schema(databases)
            
            # Phase 4: Create target database with unified schema
            logger.info(f"Creating target database: {target_db}")
            self._create_target_database(target_db, unified_schema)
            
            # Phase 5: Data migration
            logger.info("Migrating data...")
            migrated_tables = {}
            conflicts_resolved = []
            
            for table_name in unified_schema.keys():
                result = self.data_merger.merge_table_data(table_name, source_dbs, target_db)
                migrated_tables[table_name] = result['rows_merged']
                conflicts_resolved.extend(result['conflicts_resolved'])
            
            # Phase 6: Validation
            logger.info("Validating migration...")
            validation_report = self.validate_migration(MigrationResult(
                success=True,
                primary_db_path=target_db,
                migrated_tables=migrated_tables,
                conflicts_resolved=conflicts_resolved,
                backup_info=backup_infos,
                duration_seconds=time.time() - start_time
            ))
            
            duration = time.time() - start_time
            
            result = MigrationResult(
                success=validation_report.is_valid,
                primary_db_path=target_db,
                migrated_tables=migrated_tables,
                conflicts_resolved=conflicts_resolved,
                backup_info=backup_infos,
                duration_seconds=duration,
                warnings=validation_report.warnings
            )
            
            if not validation_report.is_valid:
                result.error_message = "; ".join(validation_report.errors)
            
            logger.info(f"Consolidation completed in {duration:.2f}s")
            return result
            
        except Exception as e:
            logger.error(f"Consolidation failed: {e}")
            return MigrationResult(
                success=False,
                primary_db_path=target_db,
                migrated_tables={},
                conflicts_resolved=[],
                backup_info=backup_infos if 'backup_infos' in locals() else [],
                duration_seconds=time.time() - start_time,
                error_message=str(e)
            )
    
    def validate_migration(self, result: MigrationResult) -> ValidationReport:
        """Validate that migration completed successfully."""
        report = ValidationReport(
            is_valid=True,
            checks_performed=[],
            errors=[],
            warnings=[]
        )
        
        try:
            # Check if target database exists and is accessible
            if not Path(result.primary_db_path).exists():
                report.add_error(f"Target database not found: {result.primary_db_path}")
                return report
            
            report.checks_performed.append("Target database existence")
            
            # Check database integrity
            conn = sqlite3.connect(result.primary_db_path)
            cursor = conn.cursor()
            
            try:
                cursor.execute("PRAGMA integrity_check")
                integrity_result = cursor.fetchone()
                if integrity_result[0].lower() != 'ok':
                    report.add_error(f"Database integrity check failed: {integrity_result[0]}")
                else:
                    report.data_integrity_verified = True
                
                report.checks_performed.append("Database integrity check")
                
                # Check that all expected tables exist
                cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
                existing_tables = {row[0] for row in cursor.fetchall()}
                
                expected_tables = set(result.migrated_tables.keys())
                missing_tables = expected_tables - existing_tables
                
                if missing_tables:
                    report.add_error(f"Missing tables: {missing_tables}")
                
                report.checks_performed.append("Table existence check")
                
                # Check foreign key constraints
                cursor.execute("PRAGMA foreign_keys = ON")
                cursor.execute("PRAGMA foreign_key_check")
                fk_violations = cursor.fetchall()
                
                if fk_violations:
                    report.add_warning(f"Foreign key violations: {len(fk_violations)}")
                else:
                    report.referential_integrity_verified = True
                
                report.checks_performed.append("Foreign key integrity check")
                
            finally:
                conn.close()
            
        except Exception as e:
            report.add_error(f"Validation error: {e}")
        
        return report
    
    def rollback_migration(self, backup_info: List[BackupInfo]) -> RollbackResult:
        """Rollback migration to previous state."""
        start_time = time.time()
        logger.info(f"Rolling back migration using {len(backup_info)} backups")
        
        try:
            restored_databases = []
            
            # Restore each database from backup
            restoration_results = self.backup_manager.restore_multiple_backups(backup_info)
            
            for original_path, success in restoration_results.items():
                if success:
                    restored_databases.append(original_path)
                else:
                    logger.error(f"Failed to restore: {original_path}")
            
            success = len(restored_databases) == len(backup_info)
            
            return RollbackResult(
                success=success,
                restored_databases=restored_databases,
                config_files_restored=[],  # Would be implemented by ConfigUpdater
                duration_seconds=time.time() - start_time
            )
            
        except Exception as e:
            logger.error(f"Rollback failed: {e}")
            return RollbackResult(
                success=False,
                restored_databases=[],
                config_files_restored=[],
                error_message=str(e),
                duration_seconds=time.time() - start_time
            )
    
    def _create_target_database(self, target_db: str, unified_schema: Dict) -> None:
        """Create target database with unified schema."""
        conn = sqlite3.connect(target_db)
        cursor = conn.cursor()
        
        try:
            # Enable foreign keys
            cursor.execute("PRAGMA foreign_keys = ON")
            
            # Create tables in dependency order (tables with no foreign keys first)
            created_tables = set()
            remaining_tables = dict(unified_schema)
            
            while remaining_tables:
                progress_made = False
                
                for table_name, table_info in list(remaining_tables.items()):
                    # Check if all referenced tables are created
                    dependencies_met = True
                    for fk in table_info.foreign_keys:
                        referenced_table = fk.get('to_table')
                        if referenced_table and referenced_table not in created_tables and referenced_table in unified_schema:
                            dependencies_met = False
                            break
                    
                    if dependencies_met:
                        self._create_table(cursor, table_name, table_info)
                        created_tables.add(table_name)
                        del remaining_tables[table_name]
                        progress_made = True
                
                if not progress_made and remaining_tables:
                    # Create remaining tables (might have circular dependencies)
                    for table_name, table_info in remaining_tables.items():
                        self._create_table(cursor, table_name, table_info)
                        created_tables.add(table_name)
                    break
            
            conn.commit()
            
        finally:
            conn.close()
    
    def _create_table(self, cursor: sqlite3.Cursor, table_name: str, table_info) -> None:
        """Create a single table with its schema."""
        column_defs = []
        
        for column in table_info.schema:
            col_def = f"[{column.name}] {column.type}"
            
            if column.is_primary_key:
                col_def += " PRIMARY KEY"
            
            if not column.is_nullable:
                col_def += " NOT NULL"
            
            if column.default_value is not None:
                col_def += f" DEFAULT {column.default_value}"
            
            column_defs.append(col_def)
        
        # Add foreign key constraints
        for fk in table_info.foreign_keys:
            fk_def = f"FOREIGN KEY ([{fk['from_column']}]) REFERENCES [{fk['to_table']}]([{fk['to_column']}])"
            column_defs.append(fk_def)
        
        create_sql = f"CREATE TABLE [{table_name}] ({', '.join(column_defs)})"
        cursor.execute(create_sql)
        
        logger.debug(f"Created table: {table_name}")


def create_migration_engine(backup_root: Optional[str] = None) -> MigrationEngine:
    """Factory function to create a migration engine."""
    return SQLiteMigrationEngine(backup_root)