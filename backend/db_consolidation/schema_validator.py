"""
Schema Validator implementation for database consolidation.

This module provides functionality to compare table structures across databases,
detect schema conflicts, and recommend resolution strategies.
"""

import sqlite3
from typing import List, Dict, Set, Optional, Tuple, Any
from dataclasses import dataclass, field
from enum import Enum
import logging

from .models import DatabaseInfo, TableInfo, ColumnInfo

logger = logging.getLogger(__name__)


class SchemaConflictType(Enum):
    """Types of schema conflicts that can occur between databases."""
    MISSING_TABLE = "missing_table"
    MISSING_COLUMN = "missing_column"
    COLUMN_TYPE_MISMATCH = "column_type_mismatch"
    PRIMARY_KEY_MISMATCH = "primary_key_mismatch"
    NULLABLE_MISMATCH = "nullable_mismatch"
    FOREIGN_KEY_MISMATCH = "foreign_key_mismatch"
    DEFAULT_VALUE_MISMATCH = "default_value_mismatch"


class SchemaResolutionStrategy(Enum):
    """Strategies for resolving schema conflicts."""
    ADD_MISSING_COLUMN = "add_missing_column"
    ADD_MISSING_TABLE = "add_missing_table"
    USE_MOST_COMMON_TYPE = "use_most_common_type"
    USE_MOST_PERMISSIVE = "use_most_permissive"
    MANUAL_REVIEW = "manual_review"
    IGNORE_CONFLICT = "ignore_conflict"


@dataclass
class SchemaConflict:
    """Information about a schema conflict between databases."""
    conflict_type: SchemaConflictType
    table_name: str
    column_name: Optional[str] = None
    databases_affected: List[str] = field(default_factory=list)
    details: Dict[str, Any] = field(default_factory=dict)
    recommended_strategy: Optional[SchemaResolutionStrategy] = None
    resolution_sql: Optional[str] = None


@dataclass
class SchemaCompatibilityReport:
    """Report on schema compatibility between databases."""
    databases_analyzed: List[str]
    conflicts: List[SchemaConflict]
    compatible_tables: List[str]
    total_tables: int
    compatibility_score: float  # 0.0 to 1.0
    
    def get_conflicts_by_type(self, conflict_type: SchemaConflictType) -> List[SchemaConflict]:
        """Get all conflicts of a specific type."""
        return [c for c in self.conflicts if c.conflict_type == conflict_type]
    
    def get_conflicts_by_table(self, table_name: str) -> List[SchemaConflict]:
        """Get all conflicts for a specific table."""
        return [c for c in self.conflicts if c.table_name == table_name]
    
    def has_critical_conflicts(self) -> bool:
        """Check if there are any critical conflicts that prevent consolidation."""
        critical_types = {
            SchemaConflictType.PRIMARY_KEY_MISMATCH,
            SchemaConflictType.COLUMN_TYPE_MISMATCH
        }
        return any(c.conflict_type in critical_types for c in self.conflicts)


class SchemaValidator:
    """
    Validates and compares database schemas for consolidation compatibility.
    """
    
    def __init__(self):
        """Initialize the schema validator."""
        self.type_compatibility_map = self._build_type_compatibility_map()
    
    def validate_schema_compatibility(self, databases: List[DatabaseInfo]) -> SchemaCompatibilityReport:
        """
        Analyze schema compatibility between multiple databases.
        
        Args:
            databases: List of database information objects
            
        Returns:
            SchemaCompatibilityReport with detailed analysis
        """
        if len(databases) < 2:
            return SchemaCompatibilityReport(
                databases_analyzed=[db.path for db in databases],
                conflicts=[],
                compatible_tables=[],
                total_tables=0,
                compatibility_score=1.0
            )
        
        logger.info(f"Analyzing schema compatibility for {len(databases)} databases")
        
        # Build unified table catalog
        all_tables = self._build_table_catalog(databases)
        
        # Detect conflicts
        conflicts = []
        compatible_tables = []
        
        for table_name, table_instances in all_tables.items():
            table_conflicts = self._analyze_table_compatibility(table_name, table_instances, databases)
            
            if table_conflicts:
                conflicts.extend(table_conflicts)
            else:
                compatible_tables.append(table_name)
        
        # Calculate compatibility score
        total_tables = len(all_tables)
        compatibility_score = len(compatible_tables) / total_tables if total_tables > 0 else 1.0
        
        # Generate resolution strategies
        for conflict in conflicts:
            conflict.recommended_strategy = self._recommend_resolution_strategy(conflict)
            conflict.resolution_sql = self._generate_resolution_sql(conflict)
        
        report = SchemaCompatibilityReport(
            databases_analyzed=[db.path for db in databases],
            conflicts=conflicts,
            compatible_tables=compatible_tables,
            total_tables=total_tables,
            compatibility_score=compatibility_score
        )
        
        logger.info(f"Schema analysis complete: {len(conflicts)} conflicts found, "
                   f"compatibility score: {compatibility_score:.2f}")
        
        return report
    
    def generate_unified_schema(self, databases: List[DatabaseInfo]) -> Dict[str, TableInfo]:
        """
        Generate a unified schema that accommodates all databases.
        
        Args:
            databases: List of database information objects
            
        Returns:
            Dictionary mapping table names to unified TableInfo objects
        """
        logger.info("Generating unified schema")
        
        all_tables = self._build_table_catalog(databases)
        unified_schema = {}
        
        for table_name, table_instances in all_tables.items():
            unified_table = self._create_unified_table_schema(table_name, table_instances)
            unified_schema[table_name] = unified_table
        
        logger.info(f"Generated unified schema with {len(unified_schema)} tables")
        return unified_schema
    
    def validate_foreign_key_integrity(self, databases: List[DatabaseInfo]) -> List[SchemaConflict]:
        """
        Validate foreign key relationships across databases.
        
        Args:
            databases: List of database information objects
            
        Returns:
            List of foreign key conflicts
        """
        logger.info("Validating foreign key integrity")
        
        conflicts = []
        all_tables = self._build_table_catalog(databases)
        
        for table_name, table_instances in all_tables.items():
            for db_path, table_info in table_instances.items():
                for fk in table_info.foreign_keys:
                    # Check if referenced table exists in all databases
                    referenced_table = fk.get('to_table')
                    if referenced_table not in all_tables:
                        conflict = SchemaConflict(
                            conflict_type=SchemaConflictType.FOREIGN_KEY_MISMATCH,
                            table_name=table_name,
                            column_name=fk.get('from_column'),
                            databases_affected=[db_path],
                            details={
                                'foreign_key': fk,
                                'missing_referenced_table': referenced_table
                            }
                        )
                        conflicts.append(conflict)
        
        logger.info(f"Found {len(conflicts)} foreign key conflicts")
        return conflicts
    
    def _build_table_catalog(self, databases: List[DatabaseInfo]) -> Dict[str, Dict[str, TableInfo]]:
        """
        Build a catalog of all tables across databases.
        
        Returns:
            Dictionary mapping table_name -> {db_path: TableInfo}
        """
        catalog = {}
        
        for db in databases:
            for table in db.tables:
                if table.name not in catalog:
                    catalog[table.name] = {}
                catalog[table.name][db.path] = table
        
        return catalog
    
    def _analyze_table_compatibility(self, table_name: str, 
                                   table_instances: Dict[str, TableInfo],
                                   databases: List[DatabaseInfo]) -> List[SchemaConflict]:
        """
        Analyze compatibility for a specific table across databases.
        """
        conflicts = []
        
        # Check if table exists in all databases
        db_paths = [db.path for db in databases]
        missing_in_dbs = set(db_paths) - set(table_instances.keys())
        
        if missing_in_dbs:
            conflict = SchemaConflict(
                conflict_type=SchemaConflictType.MISSING_TABLE,
                table_name=table_name,
                databases_affected=list(missing_in_dbs),
                details={'existing_in': list(table_instances.keys())}
            )
            conflicts.append(conflict)
        
        # If table exists in multiple databases, check column compatibility
        if len(table_instances) > 1:
            column_conflicts = self._analyze_column_compatibility(table_name, table_instances)
            conflicts.extend(column_conflicts)
        
        return conflicts
    
    def _analyze_column_compatibility(self, table_name: str, 
                                    table_instances: Dict[str, TableInfo]) -> List[SchemaConflict]:
        """
        Analyze column compatibility for a table across databases.
        """
        conflicts = []
        
        # Build column catalog for this table
        all_columns = {}
        for db_path, table_info in table_instances.items():
            for column in table_info.schema:
                if column.name not in all_columns:
                    all_columns[column.name] = {}
                all_columns[column.name][db_path] = column
        
        # Check each column for conflicts
        for column_name, column_instances in all_columns.items():
            # Check if column exists in all instances of this table
            missing_in_dbs = set(table_instances.keys()) - set(column_instances.keys())
            
            if missing_in_dbs:
                conflict = SchemaConflict(
                    conflict_type=SchemaConflictType.MISSING_COLUMN,
                    table_name=table_name,
                    column_name=column_name,
                    databases_affected=list(missing_in_dbs),
                    details={'existing_in': list(column_instances.keys())}
                )
                conflicts.append(conflict)
            
            # Check for type mismatches
            if len(column_instances) > 1:
                type_conflicts = self._check_column_type_compatibility(
                    table_name, column_name, column_instances
                )
                conflicts.extend(type_conflicts)
        
        return conflicts
    
    def _check_column_type_compatibility(self, table_name: str, column_name: str,
                                       column_instances: Dict[str, ColumnInfo]) -> List[SchemaConflict]:
        """
        Check for type compatibility issues in a column across databases.
        """
        conflicts = []
        
        # Group by type
        types_by_db = {db_path: col.type for db_path, col in column_instances.items()}
        unique_types = set(types_by_db.values())
        
        if len(unique_types) > 1:
            # Check if types are compatible
            if not self._are_types_compatible(unique_types):
                conflict = SchemaConflict(
                    conflict_type=SchemaConflictType.COLUMN_TYPE_MISMATCH,
                    table_name=table_name,
                    column_name=column_name,
                    databases_affected=list(column_instances.keys()),
                    details={'types_by_db': types_by_db}
                )
                conflicts.append(conflict)
        
        # Check primary key consistency
        pk_by_db = {db_path: col.is_primary_key for db_path, col in column_instances.items()}
        unique_pk_values = set(pk_by_db.values())
        
        if len(unique_pk_values) > 1:
            conflict = SchemaConflict(
                conflict_type=SchemaConflictType.PRIMARY_KEY_MISMATCH,
                table_name=table_name,
                column_name=column_name,
                databases_affected=list(column_instances.keys()),
                details={'primary_key_by_db': pk_by_db}
            )
            conflicts.append(conflict)
        
        # Check nullable consistency
        nullable_by_db = {db_path: col.is_nullable for db_path, col in column_instances.items()}
        unique_nullable_values = set(nullable_by_db.values())
        
        if len(unique_nullable_values) > 1:
            conflict = SchemaConflict(
                conflict_type=SchemaConflictType.NULLABLE_MISMATCH,
                table_name=table_name,
                column_name=column_name,
                databases_affected=list(column_instances.keys()),
                details={'nullable_by_db': nullable_by_db}
            )
            conflicts.append(conflict)
        
        return conflicts
    
    def _create_unified_table_schema(self, table_name: str, 
                                   table_instances: Dict[str, TableInfo]) -> TableInfo:
        """
        Create a unified table schema that accommodates all instances.
        """
        # Collect all columns from all instances
        all_columns = {}
        total_rows = 0
        all_foreign_keys = []
        
        for db_path, table_info in table_instances.items():
            total_rows += table_info.row_count
            all_foreign_keys.extend(table_info.foreign_keys)
            
            for column in table_info.schema:
                if column.name not in all_columns:
                    all_columns[column.name] = []
                all_columns[column.name].append(column)
        
        # Create unified columns
        unified_columns = []
        for column_name, column_instances in all_columns.items():
            unified_column = self._create_unified_column(column_name, column_instances)
            unified_columns.append(unified_column)
        
        # Remove duplicate foreign keys
        unique_foreign_keys = []
        seen_fks = set()
        for fk in all_foreign_keys:
            fk_key = (fk.get('from_column'), fk.get('to_table'), fk.get('to_column'))
            if fk_key not in seen_fks:
                unique_foreign_keys.append(fk)
                seen_fks.add(fk_key)
        
        return TableInfo(
            name=table_name,
            row_count=total_rows,
            schema=unified_columns,
            foreign_keys=unique_foreign_keys
        )
    
    def _create_unified_column(self, column_name: str, column_instances: List[ColumnInfo]) -> ColumnInfo:
        """
        Create a unified column definition from multiple instances.
        """
        # Use the most permissive settings
        is_nullable = any(col.is_nullable for col in column_instances)
        is_primary_key = any(col.is_primary_key for col in column_instances)
        is_foreign_key = any(col.is_foreign_key for col in column_instances)
        
        # Use the most common type, or most permissive if tied
        types = [col.type for col in column_instances]
        unified_type = self._choose_unified_type(types)
        
        # Use first non-None default value
        default_value = None
        for col in column_instances:
            if col.default_value is not None:
                default_value = col.default_value
                break
        
        # Use foreign key info from first instance that has it
        foreign_table = None
        foreign_column = None
        for col in column_instances:
            if col.is_foreign_key:
                foreign_table = col.foreign_table
                foreign_column = col.foreign_column
                break
        
        return ColumnInfo(
            name=column_name,
            type=unified_type,
            is_primary_key=is_primary_key,
            is_nullable=is_nullable,
            default_value=default_value,
            is_foreign_key=is_foreign_key,
            foreign_table=foreign_table,
            foreign_column=foreign_column
        )
    
    def _choose_unified_type(self, types: List[str]) -> str:
        """
        Choose the most appropriate unified type from a list of types.
        """
        if len(set(types)) == 1:
            return types[0]
        
        # Count occurrences
        type_counts = {}
        for type_name in types:
            type_counts[type_name] = type_counts.get(type_name, 0) + 1
        
        # Return most common type
        return max(type_counts.items(), key=lambda x: x[1])[0]
    
    def _are_types_compatible(self, types: Set[str]) -> bool:
        """
        Check if a set of types are compatible for consolidation.
        """
        # Normalize types for comparison
        normalized_types = {self._normalize_type(t) for t in types}
        
        # Check if all types map to the same normalized type
        return len(normalized_types) == 1
    
    def _normalize_type(self, type_name: str) -> str:
        """
        Normalize a type name for compatibility checking.
        """
        type_name = type_name.upper().strip()
        
        # Map common variations to standard types
        if any(t in type_name for t in ['INT', 'SERIAL', 'AUTOINCREMENT']):
            return 'INTEGER'
        elif any(t in type_name for t in ['TEXT', 'VARCHAR', 'CHAR', 'STRING']):
            return 'TEXT'
        elif any(t in type_name for t in ['REAL', 'FLOAT', 'DOUBLE', 'NUMERIC', 'DECIMAL']):
            return 'REAL'
        elif 'BLOB' in type_name:
            return 'BLOB'
        elif any(t in type_name for t in ['BOOL', 'BOOLEAN']):
            return 'INTEGER'  # SQLite stores booleans as integers
        elif 'DATE' in type_name or 'TIME' in type_name:
            return 'TEXT'  # SQLite stores dates as text
        else:
            return type_name
    
    def _recommend_resolution_strategy(self, conflict: SchemaConflict) -> SchemaResolutionStrategy:
        """
        Recommend a resolution strategy for a schema conflict.
        """
        if conflict.conflict_type == SchemaConflictType.MISSING_TABLE:
            return SchemaResolutionStrategy.ADD_MISSING_TABLE
        
        elif conflict.conflict_type == SchemaConflictType.MISSING_COLUMN:
            return SchemaResolutionStrategy.ADD_MISSING_COLUMN
        
        elif conflict.conflict_type == SchemaConflictType.COLUMN_TYPE_MISMATCH:
            return SchemaResolutionStrategy.USE_MOST_COMMON_TYPE
        
        elif conflict.conflict_type == SchemaConflictType.NULLABLE_MISMATCH:
            return SchemaResolutionStrategy.USE_MOST_PERMISSIVE
        
        elif conflict.conflict_type == SchemaConflictType.PRIMARY_KEY_MISMATCH:
            return SchemaResolutionStrategy.MANUAL_REVIEW
        
        else:
            return SchemaResolutionStrategy.MANUAL_REVIEW
    
    def _generate_resolution_sql(self, conflict: SchemaConflict) -> Optional[str]:
        """
        Generate SQL to resolve a schema conflict.
        """
        if conflict.conflict_type == SchemaConflictType.MISSING_COLUMN:
            # Generate ALTER TABLE ADD COLUMN statement
            return f"ALTER TABLE [{conflict.table_name}] ADD COLUMN [{conflict.column_name}] TEXT"
        
        elif conflict.conflict_type == SchemaConflictType.MISSING_TABLE:
            # Would need full table definition - return placeholder
            return f"-- CREATE TABLE [{conflict.table_name}] (...)"
        
        else:
            return None
    
    def _build_type_compatibility_map(self) -> Dict[str, Set[str]]:
        """
        Build a map of compatible type groups.
        """
        return {
            'INTEGER': {'INTEGER', 'INT', 'SERIAL', 'AUTOINCREMENT'},
            'TEXT': {'TEXT', 'VARCHAR', 'CHAR', 'STRING'},
            'REAL': {'REAL', 'FLOAT', 'DOUBLE', 'NUMERIC', 'DECIMAL'},
            'BLOB': {'BLOB'},
        }


def create_schema_validator() -> SchemaValidator:
    """
    Factory function to create a schema validator.
    
    Returns:
        Configured SchemaValidator instance
    """
    return SchemaValidator()