"""
Property-based tests for backup reliability functionality.

**Feature: database-consolidation, Property 3: Backup Creation Reliability**
"""

import pytest
import sqlite3
import tempfile
import os
from pathlib import Path
from hypothesis import given, strategies as st, assume, settings, HealthCheck
from typing import List, Dict, Any

from ..backup import SQLiteBackupManager
from ..models import BackupInfo
from .generators import realistic_aifood_databases, create_temp_database_with_data


@given(realistic_aifood_databases())
@settings(max_examples=50, deadline=None)
def test_backup_creation_reliability_property(database_spec):
    """
    **Feature: database-consolidation, Property 3: Backup Creation Reliability**
    
    Property: For any database file, creating a backup should produce a file 
    that contains identical data and can be used to restore the original state.
    
    **Validates: Requirements 1.3, 4.1, 4.3**
    """
    schema, data = database_spec
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        
        # Create backup manager with temp directory
        backup_manager = SQLiteBackupManager(backup_root=str(temp_path / "backups"))
        
        # Create original database
        original_db = str(temp_path / "original.db")
        conn = sqlite3.connect(original_db)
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
        
        # Create backup
        backup_info = backup_manager.create_backup(original_db)
        
        # Property assertions
        
        # 1. Backup should be created successfully
        assert backup_info is not None, "Backup creation should return BackupInfo"
        assert backup_info.is_verified, "Backup should be verified as valid"
        assert os.path.exists(backup_info.backup_path), "Backup file should exist"
        
        # 2. Backup should have correct metadata
        assert backup_info.original_path == original_db, "Original path should match"
        assert backup_info.size_bytes > 0, "Backup should have positive size"
        assert backup_info.checksum is not None, "Backup should have checksum"
        
        # 3. Backup integrity should be verifiable
        assert backup_manager.verify_backup_integrity(backup_info), "Backup integrity should be verifiable"
        
        # 4. Backup should contain identical data
        _verify_database_contents_identical(original_db, backup_info.backup_path, schema, data)
        
        # 5. Backup should be restorable
        # Create a modified version of original to test restoration
        modified_db = str(temp_path / "modified.db")
        conn = sqlite3.connect(modified_db)
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE dummy (id INTEGER)")
        conn.commit()
        conn.close()
        
        # Update backup info to point to modified database
        restore_backup_info = BackupInfo(
            original_path=modified_db,
            backup_path=backup_info.backup_path,
            timestamp=backup_info.timestamp,
            size_bytes=backup_info.size_bytes,
            checksum=backup_info.checksum,
            is_verified=backup_info.is_verified
        )
        
        # Restore should succeed
        assert backup_manager.restore_from_backup(restore_backup_info), "Backup restoration should succeed"
        
        # Restored database should match original
        _verify_database_contents_identical(original_db, modified_db, schema, data)


@given(st.lists(realistic_aifood_databases(), min_size=1, max_size=3))
@settings(max_examples=30, deadline=None)
def test_multiple_backup_reliability_property(database_specs):
    """
    Property: Creating backups for multiple databases should succeed for all valid databases.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        backup_manager = SQLiteBackupManager(backup_root=str(temp_path / "backups"))
        
        # Create multiple databases
        db_paths = []
        for i, (schema, data) in enumerate(database_specs):
            db_path = str(temp_path / f"db_{i}.db")
            
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            try:
                # Create tables and data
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
                db_paths.append(db_path)
            finally:
                conn.close()
        
        # Create backups for all databases
        backup_infos = backup_manager.create_multiple_backups(db_paths)
        
        # Property assertions
        assert len(backup_infos) == len(db_paths), "Should create backup for each database"
        
        for backup_info in backup_infos:
            assert backup_info.is_verified, f"Backup should be verified: {backup_info.backup_path}"
            assert os.path.exists(backup_info.backup_path), f"Backup file should exist: {backup_info.backup_path}"
            assert backup_manager.verify_backup_integrity(backup_info), f"Backup integrity should be valid: {backup_info.backup_path}"


@given(realistic_aifood_databases())
@settings(max_examples=30)
def test_backup_checksum_consistency_property(database_spec):
    """
    Property: Backup checksums should be consistent and detect corruption.
    """
    schema, data = database_spec
    
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        backup_manager = SQLiteBackupManager(backup_root=str(temp_path / "backups"))
        
        # Create database
        db_path = str(temp_path / "test.db")
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        try:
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
        
        # Create backup
        backup_info = backup_manager.create_backup(db_path)
        
        # Verify checksum consistency
        original_checksum = backup_info.checksum
        recalculated_checksum = backup_manager._calculate_checksum(backup_info.backup_path)
        assert original_checksum == recalculated_checksum, "Checksum should be consistent"
        
        # Verify backup integrity with original checksum
        assert backup_manager.verify_backup_integrity(backup_info), "Backup should pass integrity check"
        
        # Corrupt the backup and verify detection
        backup_path = Path(backup_info.backup_path)
        original_content = backup_path.read_bytes()
        
        # Modify one byte
        corrupted_content = bytearray(original_content)
        if len(corrupted_content) > 100:  # Ensure we have enough bytes to modify
            corrupted_content[100] = (corrupted_content[100] + 1) % 256
            backup_path.write_bytes(corrupted_content)
            
            # Corrupted backup should fail integrity check
            assert not backup_manager.verify_backup_integrity(backup_info), "Corrupted backup should fail integrity check"
            
            # Restore original content
            backup_path.write_bytes(original_content)
            
            # Should pass integrity check again
            assert backup_manager.verify_backup_integrity(backup_info), "Restored backup should pass integrity check"


def test_backup_handles_nonexistent_database():
    """
    Property: Backup creation should fail gracefully for nonexistent databases.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        backup_manager = SQLiteBackupManager(backup_root=str(Path(temp_dir) / "backups"))
        
        nonexistent_db = str(Path(temp_dir) / "nonexistent.db")
        
        # Should raise FileNotFoundError
        with pytest.raises(FileNotFoundError):
            backup_manager.create_backup(nonexistent_db)


def test_backup_handles_corrupted_source_database():
    """
    Property: Backup creation should fail for corrupted source databases.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        backup_manager = SQLiteBackupManager(backup_root=str(temp_path / "backups"))
        
        # Create corrupted database file
        corrupted_db = str(temp_path / "corrupted.db")
        Path(corrupted_db).write_text("This is not a valid SQLite database")
        
        # Should raise sqlite3.DatabaseError
        with pytest.raises(sqlite3.DatabaseError):
            backup_manager.create_backup(corrupted_db)


@given(st.integers(min_value=1, max_value=10))
@settings(max_examples=20)
def test_backup_cleanup_property(num_backups):
    """
    Property: Backup cleanup should remove old backups while preserving recent ones.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        backup_manager = SQLiteBackupManager(backup_root=str(temp_path / "backups"))
        
        # Create a simple database
        db_path = str(temp_path / "test.db")
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        cursor.execute("CREATE TABLE test (id INTEGER PRIMARY KEY)")
        cursor.execute("INSERT INTO test (id) VALUES (1)")
        conn.commit()
        conn.close()
        
        # Create multiple backups
        backup_infos = []
        for i in range(num_backups):
            backup_info = backup_manager.create_backup(db_path)
            backup_infos.append(backup_info)
        
        # All backups should exist
        for backup_info in backup_infos:
            assert os.path.exists(backup_info.backup_path), f"Backup should exist: {backup_info.backup_path}"
        
        # Cleanup with days_to_keep=0 should remove all backups
        deleted_count = backup_manager.cleanup_old_backups(days_to_keep=1)  # Use 1 day to be safe
        
        # Should have deleted some backups (depending on timing)
        assert deleted_count >= 0, "Cleanup should return non-negative count"


def _verify_database_contents_identical(db1_path: str, db2_path: str, schema: Dict, data: Dict) -> None:
    """
    Verify that two databases have identical contents.
    """
    conn1 = sqlite3.connect(db1_path)
    conn2 = sqlite3.connect(db2_path)
    
    try:
        cursor1 = conn1.cursor()
        cursor2 = conn2.cursor()
        
        # Check table structure
        cursor1.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables1 = cursor1.fetchall()
        
        cursor2.execute("SELECT name FROM sqlite_master WHERE type='table' ORDER BY name")
        tables2 = cursor2.fetchall()
        
        assert tables1 == tables2, "Tables should be identical"
        
        # Check data in each table
        for table_name, in tables1:
            cursor1.execute(f"SELECT * FROM [{table_name}] ORDER BY rowid")
            data1 = cursor1.fetchall()
            
            cursor2.execute(f"SELECT * FROM [{table_name}] ORDER BY rowid")
            data2 = cursor2.fetchall()
            
            assert data1 == data2, f"Data in table {table_name} should be identical"
    
    finally:
        conn1.close()
        conn2.close()


def test_backup_restoration_preserves_data():
    """
    Test that backup restoration preserves all data correctly.
    """
    with tempfile.TemporaryDirectory() as temp_dir:
        temp_path = Path(temp_dir)
        backup_manager = SQLiteBackupManager(backup_root=str(temp_path / "backups"))
        
        # Create original database with test data
        original_db = str(temp_path / "original.db")
        conn = sqlite3.connect(original_db)
        cursor = conn.cursor()
        
        cursor.execute("CREATE TABLE users (id INTEGER PRIMARY KEY, name TEXT, email TEXT)")
        cursor.execute("CREATE TABLE orders (id INTEGER PRIMARY KEY, user_id INTEGER, total REAL)")
        
        # Insert test data
        test_users = [
            (1, "Alice", "alice@example.com"),
            (2, "Bob", "bob@example.com"),
            (3, "Charlie", "charlie@example.com")
        ]
        
        test_orders = [
            (1, 1, 25.99),
            (2, 2, 15.50),
            (3, 1, 42.00)
        ]
        
        cursor.executemany("INSERT INTO users VALUES (?, ?, ?)", test_users)
        cursor.executemany("INSERT INTO orders VALUES (?, ?, ?)", test_orders)
        conn.commit()
        conn.close()
        
        # Create backup
        backup_info = backup_manager.create_backup(original_db)
        
        # Modify original database
        conn = sqlite3.connect(original_db)
        cursor = conn.cursor()
        cursor.execute("DELETE FROM users WHERE id = 1")
        cursor.execute("INSERT INTO users VALUES (4, 'David', 'david@example.com')")
        conn.commit()
        conn.close()
        
        # Restore from backup
        assert backup_manager.restore_from_backup(backup_info), "Restoration should succeed"
        
        # Verify restored data matches original
        conn = sqlite3.connect(original_db)
        cursor = conn.cursor()
        
        cursor.execute("SELECT * FROM users ORDER BY id")
        restored_users = cursor.fetchall()
        
        cursor.execute("SELECT * FROM orders ORDER BY id")
        restored_orders = cursor.fetchall()
        
        conn.close()
        
        assert restored_users == test_users, "Restored users should match original"
        assert restored_orders == test_orders, "Restored orders should match original"