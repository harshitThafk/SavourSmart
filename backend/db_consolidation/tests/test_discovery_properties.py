"""
Property-based tests for database discovery functionality.

**Feature: database-consolidation, Property 1: Database Discovery Completeness**
"""

import pytest
import sqlite3
import tempfile
import os
from pathlib import Path
from hypothesis import given, strategies as st, assume, settings, HealthCheck
from typing import List, Dict, Any

from ..models import DatabaseInfo, TableInfo, ColumnInfo
from .generators import (
    database_info, database_list, realistic_aifood_databases,
    create_temp_database_with_data
)


class MockDatabaseDiscoveryService:
    """Mock implementation for testing database discovery properties."""
    
    def scan_for_databases(self, root_path: str) -> List[DatabaseInfo]:
        """Scan directory structure for SQLite database files."""
        databases = []
        root = Path(root_path)
        
        # Recursively find all .db files
        for db_file in root.rglob("*.db"):
            if self.validate_database_accessibility(str(db_file)):
                db_info = self.get_database_metadata(str(db_file))
                databases.append(db_info)
        
        return databases
    
    def validate_database_accessibility(self, db_path: str) -> bool:
        """Check if database file is accessible and valid."""
        try:
            if not os.path.exists(db_path):
                return False
            
            # Try to connect and verify it's a valid SQLite database
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            cursor.fetchall()
            conn.close()
            return True
        except Exception:
            return False
    
    def get_database_metadata(self, db_path: str) -> DatabaseInfo:
        """Extract metadata from a database file."""
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        try:
            # Get file size
            size_bytes = os.path.getsize(db_path)
            last_modified = os.path.getmtime(db_path)
            
            # Get tables
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            table_names = [row[0] for row in cursor.fetchall()]
            
            tables = []
            for table_name in table_names:
                # Get table info
                cursor.execute(f"PRAGMA table_info({table_name})")
                columns_info = cursor.fetchall()
                
                schema = []
                for col_info in columns_info:
                    col = ColumnInfo(
                        name=col_info[1],
                        type=col_info[2],
                        is_nullable=not col_info[3],
                        is_primary_key=bool(col_info[5])
                    )
                    schema.append(col)
                
                # Get row count
                cursor.execute(f"SELECT COUNT(*) FROM [{table_name}]")
                row_count = cursor.fetchone()[0]
                
                table_info = TableInfo(
                    name=table_name,
                    row_count=row_count,
                    schema=schema
                )
                tables.append(table_info)
            
            return DatabaseInfo(
                path=db_path,
                size_bytes=size_bytes,
                tables=tables,
                last_modified=last_modified,
                is_accessible=True
            )
        
        finally:
            conn.close()


@pytest.fixture
def discovery_service():
    """Provide mock discovery service for testing."""
    return MockDatabaseDiscoveryService()


@given(st.lists(realistic_aifood_databases(), min_size=1, max_size=5))
@settings(max_examples=100, deadline=None, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_database_discovery_completeness_property(temp_dir, discovery_service, database_specs):
    """
    **Feature: database-consolidation, Property 1: Database Discovery Completeness**
    
    Property: For any directory structure containing database files, 
    the discovery service should find all SQLite database files and 
    return accurate metadata for each.
    
    **Validates: Requirements 1.1**
    """
    # Create temporary databases based on generated specs
    created_databases = []
    expected_db_paths = set()
    
    for i, (schema, data) in enumerate(database_specs):
        db_path = str(temp_dir / f"test_db_{i}.db")
        create_temp_database_with_data(schema, data)
        
        # Actually create the database file
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        try:
            # Create tables
            for table_name, columns in schema.items():
                column_defs = []
                for col in columns:
                    col_def = f"{col.name} {col.type}"
                    if col.is_primary_key:
                        col_def += " PRIMARY KEY"
                    if not col.is_nullable:
                        col_def += " NOT NULL"
                    column_defs.append(col_def)
                
                create_sql = f"CREATE TABLE {table_name} ({', '.join(column_defs)})"
                cursor.execute(create_sql)
            
            # Insert data
            for table_name, rows in data.items():
                if rows:
                    columns = list(rows[0].keys())
                    placeholders = ', '.join(['?' for _ in columns])
                    insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
                    
                    for row in rows:
                        values = [row[col] for col in columns]
                        cursor.execute(insert_sql, values)
            
            conn.commit()
            created_databases.append((db_path, schema, data))
            expected_db_paths.add(db_path)
        
        finally:
            conn.close()
    
    # Run discovery
    discovered_databases = discovery_service.scan_for_databases(str(temp_dir))
    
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
        
        # Verify database is marked as accessible
        assert db_info.is_accessible, f"Database {db_info.path} should be accessible"
        
        # Verify file size is positive
        assert db_info.size_bytes > 0, f"Database {db_info.path} should have positive size"


@given(st.integers(min_value=1, max_value=10))
@settings(max_examples=50)
def test_discovery_handles_empty_directories(num_subdirs):
    """
    Property: Discovery should handle empty directories gracefully.
    """
    discovery_service = MockDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create empty subdirectories
        for i in range(num_subdirs):
            subdir = temp_path / f"empty_dir_{i}"
            subdir.mkdir()
        
        # Run discovery
        discovered_databases = discovery_service.scan_for_databases(str(temp_path))
        
        # Should find no databases
        assert len(discovered_databases) == 0, "Should find no databases in empty directories"


@given(st.lists(st.text(min_size=1, max_size=20), min_size=1, max_size=5))
@settings(max_examples=50)
def test_discovery_ignores_non_database_files(filenames):
    """
    Property: Discovery should ignore non-database files.
    """
    discovery_service = MockDatabaseDiscoveryService()
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create non-database files
        for filename in filenames:
            # Ensure filename doesn't end with .db
            if filename.endswith('.db'):
                filename = filename[:-3] + '.txt'
            
            file_path = temp_path / filename
            file_path.write_text("This is not a database file")
        
        # Run discovery
        discovered_databases = discovery_service.scan_for_databases(str(temp_path))
        
        # Should find no databases
        assert len(discovered_databases) == 0, "Should ignore non-database files"


def test_discovery_handles_corrupted_database_files(temp_dir, discovery_service):
    """
    Property: Discovery should handle corrupted database files gracefully.
    """
    # Create a corrupted database file
    corrupted_db = temp_dir / "corrupted.db"
    corrupted_db.write_text("This is not a valid SQLite database")
    
    # Run discovery
    discovered_databases = discovery_service.scan_for_databases(str(temp_dir))
    
    # Should find no databases (corrupted file should be ignored)
    assert len(discovered_databases) == 0, "Should ignore corrupted database files"


@given(realistic_aifood_databases())
@settings(max_examples=50, suppress_health_check=[HealthCheck.function_scoped_fixture])
def test_discovery_metadata_accuracy(temp_dir, discovery_service, database_spec):
    """
    Property: Discovered metadata should accurately reflect database contents.
    """
    schema, data = database_spec
    
    # Create database
    db_path = str(temp_dir / "test.db")
    conn = sqlite3.connect(db_path)
    cursor = conn.cursor()
    
    try:
        # Create tables and insert data
        for table_name, columns in schema.items():
            column_defs = []
            for col in columns:
                col_def = f"{col.name} {col.type}"
                if col.is_primary_key:
                    col_def += " PRIMARY KEY"
                if not col.is_nullable:
                    col_def += " NOT NULL"
                column_defs.append(col_def)
            
            create_sql = f"CREATE TABLE {table_name} ({', '.join(column_defs)})"
            cursor.execute(create_sql)
        
        for table_name, rows in data.items():
            if rows:
                columns = list(rows[0].keys())
                placeholders = ', '.join(['?' for _ in columns])
                insert_sql = f"INSERT INTO {table_name} ({', '.join(columns)}) VALUES ({placeholders})"
                
                for row in rows:
                    values = [row[col] for col in columns]
                    cursor.execute(insert_sql, values)
        
        conn.commit()
    finally:
        conn.close()
    
    # Discover database
    discovered_databases = discovery_service.scan_for_databases(str(temp_dir))
    
    assert len(discovered_databases) == 1, "Should discover exactly one database"
    
    db_info = discovered_databases[0]
    
    # Verify metadata accuracy
    assert db_info.path == db_path
    assert db_info.is_accessible
    assert db_info.size_bytes > 0
    
    # Verify table metadata
    for table in db_info.tables:
        assert table.name in schema, f"Table {table.name} not in expected schema"
        
        expected_columns = schema[table.name]
        assert len(table.schema) == len(expected_columns), \
            f"Column count mismatch for {table.name}"
        
        expected_row_count = len(data.get(table.name, []))
        assert table.row_count == expected_row_count, \
            f"Row count mismatch for {table.name}"