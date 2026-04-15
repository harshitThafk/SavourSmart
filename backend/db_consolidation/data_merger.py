"""
Data Merger implementation for database consolidation.
"""

import sqlite3
from typing import List, Dict, Set, Optional, Tuple, Any
from datetime import datetime
import logging

from .models import (
    DatabaseInfo, TableInfo, ColumnInfo, ConflictResolution, 
    ConflictType, ResolutionStrategy, DataMerger
)
from .schema_validator import SchemaValidator

logger = logging.getLogger(__name__)


class SQLiteDataMerger(DataMerger):
    """Concrete implementation of data merging for SQLite databases."""
    
    def __init__(self):
        self.schema_validator = SchemaValidator()
    
    def merge_table_data(self, table_name: str, source_dbs: List[str], target_db: str) -> Dict[str, Any]:
        """Merge data from multiple source databases into target database."""
        logger.info(f"Merging table {table_name} from {len(source_dbs)} databases")
        
        target_conn = sqlite3.connect(target_db)
        target_cursor = target_conn.cursor()
        
        total_rows_merged = 0
        conflicts_resolved = []
        
        try:
            for source_db in source_dbs:
                if source_db == target_db:
                    continue
                    
                source_conn = sqlite3.connect(source_db)
                source_cursor = source_conn.cursor()
                
                try:
                    # Check if table exists in source
                    source_cursor.execute("SELECT name FROM sqlite_master WHERE type='table' AND name=?", (table_name,))
                    if not source_cursor.fetchone():
                        continue
                    
                    # Get all data from source table
                    source_cursor.execute(f"SELECT * FROM [{table_name}]")
                    rows = source_cursor.fetchall()
                    
                    if not rows:
                        continue
                    
                    # Get column names
                    source_cursor.execute(f"PRAGMA table_info([{table_name}])")
                    columns = [col[1] for col in source_cursor.fetchall()]
                    
                    # Insert rows with conflict resolution
                    for row in rows:
                        try:
                            placeholders = ', '.join(['?' for _ in columns])
                            insert_sql = f"INSERT INTO [{table_name}] ({', '.join(f'[{col}]' for col in columns)}) VALUES ({placeholders})"
                            target_cursor.execute(insert_sql, row)
                            total_rows_merged += 1
                        except sqlite3.IntegrityError as e:
                            # Handle primary key conflicts
                            conflict = self._resolve_primary_key_conflict(
                                table_name, columns, row, target_cursor, source_db
                            )
                            if conflict:
                                conflicts_resolved.append(conflict)
                
                finally:
                    source_conn.close()
            
            target_conn.commit()
            
        finally:
            target_conn.close()
        
        return {
            'rows_merged': total_rows_merged,
            'conflicts_resolved': conflicts_resolved,
            'table_name': table_name
        }
    
    def resolve_conflicts(self, conflicts: List[Dict[str, Any]]) -> List[ConflictResolution]:
        """Resolve data conflicts using configured strategies."""
        resolutions = []
        
        for conflict in conflicts:
            resolution = ConflictResolution(
                table_name=conflict.get('table_name', ''),
                conflict_type=ConflictType.PRIMARY_KEY_DUPLICATE,
                records_affected=1,
                resolution_strategy=ResolutionStrategy.KEEP_MOST_RECENT,
                details=conflict
            )
            resolutions.append(resolution)
        
        return resolutions
    
    def preserve_relationships(self, source_db: str, target_db: str) -> bool:
        """Ensure foreign key relationships are maintained."""
        try:
            target_conn = sqlite3.connect(target_db)
            target_cursor = target_conn.cursor()
            
            # Enable foreign key constraints
            target_cursor.execute("PRAGMA foreign_keys = ON")
            
            # Check foreign key integrity
            target_cursor.execute("PRAGMA foreign_key_check")
            violations = target_cursor.fetchall()
            
            target_conn.close()
            
            if violations:
                logger.warning(f"Foreign key violations found: {violations}")
                return False
            
            return True
            
        except Exception as e:
            logger.error(f"Error checking foreign key integrity: {e}")
            return False
    
    def _resolve_primary_key_conflict(self, table_name: str, columns: List[str], 
                                    new_row: Tuple, target_cursor: sqlite3.Cursor,
                                    source_db: str) -> Optional[Dict[str, Any]]:
        """Resolve primary key conflicts by keeping most recent data."""
        try:
            # Get primary key columns
            target_cursor.execute(f"PRAGMA table_info([{table_name}])")
            table_info = target_cursor.fetchall()
            pk_columns = [col[1] for col in table_info if col[5]]  # col[5] is pk flag
            
            if not pk_columns:
                return None
            
            # Build WHERE clause for primary key
            pk_values = []
            pk_conditions = []
            for i, col_name in enumerate(columns):
                if col_name in pk_columns:
                    pk_conditions.append(f"[{col_name}] = ?")
                    pk_values.append(new_row[i])
            
            if not pk_conditions:
                return None
            
            where_clause = " AND ".join(pk_conditions)
            
            # Check if record exists
            target_cursor.execute(f"SELECT * FROM [{table_name}] WHERE {where_clause}", pk_values)
            existing_row = target_cursor.fetchone()
            
            if existing_row:
                # Update existing record (keep most recent)
                set_clauses = []
                update_values = []
                for i, col_name in enumerate(columns):
                    if col_name not in pk_columns:  # Don't update primary key columns
                        set_clauses.append(f"[{col_name}] = ?")
                        update_values.append(new_row[i])
                
                if set_clauses:
                    update_sql = f"UPDATE [{table_name}] SET {', '.join(set_clauses)} WHERE {where_clause}"
                    target_cursor.execute(update_sql, update_values + pk_values)
                
                return {
                    'table_name': table_name,
                    'conflict_type': 'primary_key_duplicate',
                    'resolution': 'updated_existing',
                    'source_db': source_db,
                    'pk_values': pk_values
                }
            
        except Exception as e:
            logger.error(f"Error resolving primary key conflict: {e}")
        
        return None


def create_data_merger() -> DataMerger:
    """Factory function to create a data merger."""
    return SQLiteDataMerger()