"""
Property-based tests for the actual Database Discovery Service implementation.

**Feature: database-consolidation, Property 1: Database Discovery Completeness**
"""

import pytest
import sqlite3
import tempfile
import os
from pathlib import Path
from hypothesis import given, strategies as st, assume, settings, HealthCheck
from typing import List, Dict, Any

from ..discovery import SQLiteDatabaseDiscoveryService
from ..models import DatabaseInfo, TableInfo, ColumnInfo
from .generators import realistic_aifood_databases, create_temp_database_with_data


@given(st.lists(realistic_aifood_databases(), min_size=1, max_size=3))
@settings(max_examples=50, deadline=None)
def test_discovery_service_completeness_property(database_specs):
    """
    **Feature: database-consolidation, Property 1: Database Discovery Completeness**
    
    Property: For any directory structure containing database files, 
    the discovery service should find all SQLite database files and 
    return accurate metadata for each.
    
    **Validates: Requirements 1.1**
    """
    discovery_service = SQLiteDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create databases based on generated specs
        created_databases = []
        expected_db_paths = set()
        
        for i, (schema, data) in enumerate(database_specs):
            db_path = str(temp_path / f"test_db_{i}.db")
            
            # Create the database
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            try:
                # Create tables
                for table_name, columns in schema.items():
                    column_defs = []
                    for col in columns:
                        col_def = f"[{col.name}] {col.type}"
                        if col.is_primary_key:
                            col_def += " PRIMARY KEY"
                        if not col.is_nullable:
                            col_def += " NOT NULL"
                        if col.default_value is not None:
                            col_def += f" DEFAULT {col.default_value}"
                        column_defs.append(col_def)
                    
                    create_sql = f"CREATE TABLE [{table_name}] ({', '.join(column_defs)})"
                    cursor.execute(create_sql)
                
                # Insert data
                for table_name, rows in data.items():
                    if rows:
                        columns = list(rows[0].keys())
                        placeholders = ', '.join(['?' for _ in columns])
                        insert_sql = f"INSERT INTO [{table_name}] ({', '.join(f'[{col}]' for col in columns)}) VALUES ({placeholders})"
                        
                        for row in rows:
                            values = [row[col] for col in columns]
                            cursor.execute(insert_sql, values)
                
                conn.commit()
                created_databases.append((db_path, schema, data))
                expected_db_paths.add(db_path)
            
            finally:
                conn.close()
        
        # Run discovery
        discovered_databases = discovery_service.scan_for_databases(str(temp_path))
        
        # Property assertions
        discovered_paths = {db.path for db in discovered_databases}
        
        # 1. All created databases should be discovered
        assert expected_db_paths.issubset(discovered_paths), \
            f"Missing databases: {expected_db_paths - discovered_paths}"
        
        # 2. No extra databases should be discovered
        assert discovered_paths.issubset(expected_db_paths), \
            f"Extra databases found: {discovered_paths - expected_db_paths}"
        
        # 3. Metadata should be accurate for each discovered database
        for db_info in discovered_databases:
            # Find corresponding created database
            created_db = next((db for db in created_databases if db[0] == db_info.path), None)
            assert created_db is not None, f"Discovered database {db_info.path} not in created list"
            
            _, expected_schema, expected_data = created_db
            
            # Verify database is marked as accessible
            assert db_info.is_accessible, f"Database {db_info.path} should be accessible"
            
            # Verify file size is positive
            assert db_info.size_bytes > 0, f"Database {db_info.path} should have positive size"
            
            # Verify SQLite version is present
            assert db_info.sqlite_version is not None, f"Database {db_info.path} should have SQLite version"
            
            # Verify table count matches
            assert len(db_info.tables) == len(expected_schema), \
                f"Table count mismatch for {db_info.path}: expected {len(expected_schema)}, got {len(db_info.tables)}"
            
            # Verify each table
            for table in db_info.tables:
                assert table.name in expected_schema, \
                    f"Unexpected table {table.name} in {db_info.path}"
                
                expected_columns = expected_schema[table.name]
                
                # Verify column count
                assert len(table.schema) == len(expected_columns), \
                    f"Column count mismatch for table {table.name}: expected {len(expected_columns)}, got {len(table.schema)}"
                
                # Verify row count matches expected data
                expected_row_count = len(expected_data.get(table.name, []))
                assert table.row_count == expected_row_count, \
                    f"Row count mismatch for table {table.name}: expected {expected_row_count}, got {table.row_count}"
                
                # Verify primary key columns are correctly identified
                expected_pk_columns = [col.name for col in expected_columns if col.is_primary_key]
                actual_pk_columns = [col.name for col in table.schema if col.is_primary_key]
                assert set(expected_pk_columns) == set(actual_pk_columns), \
                    f"Primary key mismatch for table {table.name}: expected {expected_pk_columns}, got {actual_pk_columns}"


@given(st.integers(min_value=1, max_value=5))
@settings(max_examples=30)
def test_discovery_service_handles_nested_directories(num_levels):
    """
    Property: Discovery service should find databases in nested directory structures.
    """
    discovery_service = SQLiteDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create nested directory structure with databases
        current_path = temp_path
        created_dbs = []
        
        for level in range(num_levels):
            # Create subdirectory
            subdir = current_path / f"level_{level}"
            subdir.mkdir()
            
            # Create a database in this directory
            db_path = str(subdir / f"db_level_{level}.db")
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            try:
                # Create a simple table
                cursor.execute("CREATE TABLE test_table (id INTEGER PRIMARY KEY, name TEXT)")
                cursor.execute("INSERT INTO test_table (name) VALUES (?)", (f"test_data_{level}",))
                conn.commit()
                created_dbs.append(db_path)
            finally:
                conn.close()
            
            current_path = subdir
        
        # Run discovery
        discovered_databases = discovery_service.scan_for_databases(str(temp_path))
        
        # Should find all databases
        discovered_paths = {db.path for db in discovered_databases}
        expected_paths = set(created_dbs)
        
        assert discovered_paths == expected_paths, \
            f"Expected {expected_paths}, but found {discovered_paths}"
        
        # Each database should have correct metadata
        for db_info in discovered_databases:
            assert db_info.is_accessible
            assert len(db_info.tables) == 1
            assert db_info.tables[0].name == "test_table"
            assert db_info.tables[0].row_count == 1


@given(st.lists(st.text(alphabet="abcdefghijklmnopqrstuvwxyz0123456789", min_size=1, max_size=10), min_size=1, max_size=5))
@settings(max_examples=30)
def test_discovery_service_ignores_non_database_files(filenames):
    """
    Property: Discovery service should ignore files that are not SQLite databases.
    """
    discovery_service = SQLiteDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create non-database files with various extensions
        for filename in filenames:
            # Ensure filename doesn't end with database extensions
            if any(filename.endswith(ext) for ext in ['.db', '.sqlite', '.sqlite3']):
                filename = filename + '.txt'
            
            file_path = temp_path / filename
            file_path.write_text("This is not a database file")
        
        # Run discovery
        discovered_databases = discovery_service.scan_for_databases(str(temp_path))
        
        # Should find no databases
        assert len(discovered_databases) == 0, \
            f"Should ignore non-database files, but found: {[db.path for db in discovered_databases]}"


def test_discovery_service_handles_corrupted_database_files():
    """
    Property: Discovery service should handle corrupted database files gracefully.
    """
    discovery_service = SQLiteDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create a corrupted database file
        corrupted_db = temp_path / "corrupted.db"
        corrupted_db.write_text("This is not a valid SQLite database")
        
        # Create a valid database for comparison
        valid_db = temp_path / "valid.db"
        conn = sqlite3.connect(str(valid_db))
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()
        
        # Run discovery
        discovered_databases = discovery_service.scan_for_databases(str(temp_path))
        
        # Should find only the valid database
        assert len(discovered_databases) == 1, \
            f"Should find only valid database, but found: {len(discovered_databases)}"
        
        assert discovered_databases[0].path == str(valid_db), \
            "Should find the valid database"


def test_discovery_service_validates_database_accessibility():
    """
    Test that the discovery service properly validates database accessibility.
    """
    discovery_service = SQLiteDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create a valid database
        valid_db = temp_path / "valid.db"
        conn = sqlite3.connect(str(valid_db))
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
        conn.commit()
        conn.close()
        
        # Test validation
        assert discovery_service.validate_database_accessibility(str(valid_db)) == True
        assert discovery_service.validate_database_accessibility("nonexistent.db") == False
        
        # Create corrupted database
        corrupted_db = temp_path / "corrupted.db"
        corrupted_db.write_text("invalid sqlite data")
        assert discovery_service.validate_database_accessibility(str(corrupted_db)) == False


@given(realistic_aifood_databases())
@settings(max_examples=30)
def test_discovery_service_metadata_accuracy(database_spec):
    """
    Property: Discovery service should extract accurate metadata from databases.
    """
    discovery_service = SQLiteDatabaseDiscoveryService()
    schema, data = database_spec
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        db_path = str(temp_path / "test.db")
        
        # Create database
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        try:
            # Create tables and insert data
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
            
            for table_name, rows in data.items():
                if rows:
                    columns = list(rows[0].keys())
                    placeholders = ', '.join(['?' for _ in columns])
                    insert_sql = f"INSERT INTO [{table_name}] ({', '.join(f'[{col}]' for col in columns)}) VALUES ({placeholders})"
                    
                    for row in rows:
                        values = [row[col] for col in columns]
                        cursor.execute(insert_sql, values)
            
            conn.commit()
        finally:
            conn.close()
        
        # Get metadata
        db_info = discovery_service.get_database_metadata(db_path)
        
        # Verify metadata accuracy
        assert db_info.path == db_path
        assert db_info.is_accessible
        assert db_info.size_bytes > 0
        assert db_info.sqlite_version is not None
        
        # Verify table metadata
        assert len(db_info.tables) == len(schema)
        
        for table in db_info.tables:
            assert table.name in schema, f"Table {table.name} not in expected schema"
            
            expected_columns = schema[table.name]
            assert len(table.schema) == len(expected_columns), \
                f"Column count mismatch for {table.name}"
            
            expected_row_count = len(data.get(table.name, []))
            assert table.row_count == expected_row_count, \
                f"Row count mismatch for {table.name}"
            
            # Verify column details
            for col in table.schema:
                expected_col = next((c for c in expected_columns if c.name == col.name), None)
                assert expected_col is not None, f"Column {col.name} not found in expected schema"
                assert col.is_primary_key == expected_col.is_primary_key, \
                    f"Primary key mismatch for column {col.name}"


def test_discovery_service_summary_generation():
    """
    Test that the discovery service generates accurate summaries.
    """
    discovery_service = SQLiteDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create multiple databases
        db_paths = []
        for i in range(3):
            db_path = str(temp_path / f"db_{i}.db")
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Create tables with different amounts of data
            cursor.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT)")
            cursor.execute("CREATE TABLE items (id INTEGER PRIMARY KEY, title TEXT)")
            
            # Insert different amounts of data
            for j in range(i + 1):
                cursor.execute("INSERT INTO users (name) VALUES (?)", (f"user_{j}",))
                cursor.execute("INSERT INTO items (title) VALUES (?)", (f"item_{j}",))
            
            conn.commit()
            conn.close()
            db_paths.append(db_path)
        
        # Discover databases
        databases = discovery_service.scan_for_databases(str(temp_path))
        
        # Generate summary
        summary = discovery_service.get_database_summary(databases)
        
        # Verify summary
        assert summary['total_databases'] == 3
        assert summary['total_tables'] == 6  # 2 tables per database * 3 databases
        assert summary['total_rows'] == 12  # (1+2) + (2+4) + (3+6) = 3 + 6 + 9 = 18... wait let me recalculate
        # db_0: 1 user + 1 item = 2 rows
        # db_1: 2 users + 2 items = 4 rows  
        # db_2: 3 users + 3 items = 6 rows
        # Total: 2 + 4 + 6 = 12 rows
        assert summary['total_rows'] == 12
        assert summary['total_size_bytes'] > 0
        assert len(summary['unique_table_names']) == 2  # users, items
        assert 'users' in summary['unique_table_names']
        assert 'items' in summary['unique_table_names']