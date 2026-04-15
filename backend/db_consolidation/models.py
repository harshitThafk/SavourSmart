"""
Core data models for database consolidation system.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Dict, Optional, Any
from abc import ABC, abstractmethod
from enum import Enum


class ConflictType(Enum):
    """Types of data conflicts that can occur during migration."""
    PRIMARY_KEY_DUPLICATE = "primary_key_duplicate"
    UNIQUE_CONSTRAINT_VIOLATION = "unique_constraint_violation"
    FOREIGN_KEY_VIOLATION = "foreign_key_violation"
    DATA_TYPE_MISMATCH = "data_type_mismatch"


class ResolutionStrategy(Enum):
    """Strategies for resolving data conflicts."""
    KEEP_MOST_RECENT = "keep_most_recent"
    MERGE_NON_CONFLICTING = "merge_non_conflicting"
    SKIP_DUPLICATE = "skip_duplicate"
    MANUAL_REVIEW = "manual_review"


@dataclass
class ColumnInfo:
    """Information about a database column."""
    name: str
    type: str
    is_primary_key: bool = False
    is_nullable: bool = True
    default_value: Optional[Any] = None
    is_foreign_key: bool = False
    foreign_table: Optional[str] = None
    foreign_column: Optional[str] = None


@dataclass
class TableInfo:
    """Information about a database table."""
    name: str
    row_count: int
    schema: List[ColumnInfo]
    foreign_keys: List[Dict[str, str]] = field(default_factory=list)
    
    def get_primary_key_columns(self) -> List[str]:
        """Get list of primary key column names."""
        return [col.name for col in self.schema if col.is_primary_key]
    
    def get_column_by_name(self, name: str) -> Optional[ColumnInfo]:
        """Get column info by name."""
        return next((col for col in self.schema if col.name == name), None)


@dataclass
class DatabaseInfo:
    """Information about a database file."""
    path: str
    size_bytes: int
    tables: List[TableInfo]
    last_modified: datetime
    is_accessible: bool = True
    sqlite_version: Optional[str] = None
    
    def get_table_by_name(self, name: str) -> Optional[TableInfo]:
        """Get table info by name."""
        return next((table for table in self.tables if table.name == name), None)
    
    def get_total_rows(self) -> int:
        """Get total number of rows across all tables."""
        return sum(table.row_count for table in self.tables)


@dataclass
class ConflictResolution:
    """Information about how a data conflict was resolved."""
    table_name: str
    conflict_type: ConflictType
    records_affected: int
    resolution_strategy: ResolutionStrategy
    details: Dict[str, Any] = field(default_factory=dict)
    timestamp: datetime = field(default_factory=datetime.utcnow)


@dataclass
class BackupInfo:
    """Information about a database backup."""
    original_path: str
    backup_path: str
    timestamp: datetime
    size_bytes: int
    checksum: str
    is_verified: bool = False
    
    def get_backup_filename(self) -> str:
        """Get the backup filename."""
        return self.backup_path.split('/')[-1] if '/' in self.backup_path else self.backup_path


@dataclass
class MigrationResult:
    """Result of a database migration operation."""
    success: bool
    primary_db_path: str
    migrated_tables: Dict[str, int]  # table_name -> row_count
    conflicts_resolved: List[ConflictResolution]
    backup_info: List[BackupInfo]
    duration_seconds: float
    error_message: Optional[str] = None
    warnings: List[str] = field(default_factory=list)
    
    def get_total_migrated_rows(self) -> int:
        """Get total number of rows migrated."""
        return sum(self.migrated_tables.values())
    
    def get_total_conflicts(self) -> int:
        """Get total number of conflicts resolved."""
        return len(self.conflicts_resolved)


@dataclass
class ValidationReport:
    """Report from migration validation."""
    is_valid: bool
    checks_performed: List[str]
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)
    data_integrity_verified: bool = False
    referential_integrity_verified: bool = False
    
    def add_error(self, error: str) -> None:
        """Add an error to the report."""
        self.errors.append(error)
        self.is_valid = False
    
    def add_warning(self, warning: str) -> None:
        """Add a warning to the report."""
        self.warnings.append(warning)


@dataclass
class RollbackResult:
    """Result of a rollback operation."""
    success: bool
    restored_databases: List[str]
    config_files_restored: List[str]
    error_message: Optional[str] = None
    duration_seconds: float = 0.0


# Abstract Interfaces

class DatabaseDiscoveryService(ABC):
    """Abstract interface for database discovery operations."""
    
    @abstractmethod
    def scan_for_databases(self, root_path: str) -> List[DatabaseInfo]:
        """Scan directory structure for SQLite database files."""
        pass
    
    @abstractmethod
    def validate_database_accessibility(self, db_path: str) -> bool:
        """Check if database file is accessible and valid."""
        pass
    
    @abstractmethod
    def get_database_metadata(self, db_path: str) -> DatabaseInfo:
        """Extract metadata from a database file."""
        pass


class BackupManager(ABC):
    """Abstract interface for backup operations."""
    
    @abstractmethod
    def create_backup(self, db_path: str) -> BackupInfo:
        """Create a timestamped backup of a database."""
        pass
    
    @abstractmethod
    def verify_backup_integrity(self, backup_info: BackupInfo) -> bool:
        """Verify that backup file is complete and uncorrupted."""
        pass
    
    @abstractmethod
    def restore_from_backup(self, backup_info: BackupInfo) -> bool:
        """Restore database from backup file."""
        pass


class DataMerger(ABC):
    """Abstract interface for data merging operations."""
    
    @abstractmethod
    def merge_table_data(self, table_name: str, source_dbs: List[str], target_db: str) -> Dict[str, Any]:
        """Merge data from multiple source databases into target database."""
        pass
    
    @abstractmethod
    def resolve_conflicts(self, conflicts: List[Dict[str, Any]]) -> List[ConflictResolution]:
        """Resolve data conflicts using configured strategies."""
        pass
    
    @abstractmethod
    def preserve_relationships(self, source_db: str, target_db: str) -> bool:
        """Ensure foreign key relationships are maintained."""
        pass


class MigrationEngine(ABC):
    """Abstract interface for migration orchestration."""
    
    @abstractmethod
    def execute_consolidation(self, source_dbs: List[str], target_db: str) -> MigrationResult:
        """Execute complete database consolidation process."""
        pass
    
    @abstractmethod
    def validate_migration(self, result: MigrationResult) -> ValidationReport:
        """Validate that migration completed successfully."""
        pass
    
    @abstractmethod
    def rollback_migration(self, backup_info: List[BackupInfo]) -> RollbackResult:
        """Rollback migration to previous state."""
        pass


class ConfigUpdater(ABC):
    """Abstract interface for configuration file updates."""
    
    @abstractmethod
    def scan_config_files(self, root_path: str) -> List[str]:
        """Find all configuration files that reference database paths."""
        pass
    
    @abstractmethod
    def update_database_paths(self, config_files: List[str], new_db_path: str) -> List[str]:
        """Update database paths in configuration files."""
        pass
    
    @abstractmethod
    def backup_config_files(self, config_files: List[str]) -> Dict[str, str]:
        """Create backups of configuration files before modification."""
        pass