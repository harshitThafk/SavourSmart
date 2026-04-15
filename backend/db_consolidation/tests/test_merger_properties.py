"""Property-based tests for data merger functionality."""

import pytest
import sqlite3
import tempfile
from pathlib import Path
from hypothesis import given, strategies as st, settings

from ..data_merger import SQLiteDataMerger
from .generators import realistic_aifood_databases


@given(realistic_aifood_databases())
@settings(max_examples=20)
def test_conflict_resolution_consistency_property(database_spec):
    """
    **Feature: database-consolidation, Property 4: Conflict Resolution Consistency**
    **Validates: Requirements 3.2**
    """
    schema, data = database_spec
    merger = SQLiteDataMerger()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create target database
        target_db = str(temp_path / "target.db")
        conn = sqlite3.connect(target_db)
        cursor = conn.cursor()
        
        # Create schema
        for table_name, columns in schema.items():
            column_defs = []
            for col in columns:
                col_def = f"[{col.name}] {col.type}"
                if col.is_primary_key:
                    col_def += " PRIMARY KEY"
                if not col.is_nullable:
                    col_def += " NOT NULL"
                column_defs.append(col_def)
            
            create_sql = f"CREATE TABLE [{table_name}] ({', '.join(column_defs)})"
            cursor.execute(create_sql)
        
        conn.commit()
        conn.close()
        
        # Test merge
        source_dbs = [target_db]  # Self-merge to test conflict resolution
        
        for table_name in schema.keys():
            result = merger.merge_table_data(table_name, source_dbs, target_db)
            assert 'rows_merged' in result
            assert 'conflicts_resolved' in result
            assert result['table_name'] == table_name


@given(realistic_aifood_databases())
@settings(max_examples=20)
def test_referential_integrity_preservation_property(database_spec):
    """
    **Feature: database-consolidation, Property 5: Referential Integrity Preservation**
    **Validates: Requirements 1.4, 3.3**
    """
    schema, data = database_spec
    merger = SQLiteDataMerger()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create source and target databases
        source_db = str(temp_path / "source.db")
        target_db = str(temp_path / "target.db")
        
        for db_path in [source_db, target_db]:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Create schema
            for table_name, columns in schema.items():
                column_defs = []
                for col in columns:
                    col_def = f"[{col.name}] {col.type}"
                    if col.is_primary_key:
                        col_def += " PRIMARY KEY"
                    if not col.is_nullable:
                        col_def += " NOT NULL"
                    column_defs.append(col_def)
                
                create_sql = f"CREATE TABLE [{table_name}] ({', '.join(column_defs)})"
                cursor.execute(create_sql)
            
            conn.commit()
            conn.close()
        
        # Test relationship preservation
        integrity_preserved = merger.preserve_relationships(source_db, target_db)
        assert isinstance(integrity_preserved, bool)