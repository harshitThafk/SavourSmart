"""
Pytest configuration and fixtures for database consolidation tests.
"""

import pytest
import sqlite3
import tempfile
import os
from pathlib import Path
from typing import List, Dict, Any
from datetime import datetime

from ..models import DatabaseInfo, TableInfo, ColumnInfo


@pytest.fixture
def temp_dir():
    """Create a temporary directory for test files."""
    with tempfile.TemporaryDirectory() as tmpdir:
        yield Path(tmpdir)


@pytest.fixture
def sample_database_schema():
    """Sample database schema for testing."""
    return {
        'user': [
            ColumnInfo('id', 'INTEGER', is_primary_key=True, is_nullable=False),
            ColumnInfo('username', 'VARCHAR(150)', is_nullable=False),
            ColumnInfo('email', 'VARCHAR(255)', is_nullable=False),
            ColumnInfo('created_at', 'DATETIME', is_nullable=False)
        ],
        'menu_item': [
            ColumnInfo('id', 'INTEGER', is_primary_key=True, is_nullable=False),
            ColumnInfo('name', 'VARCHAR(250)', is_nullable=False),
            ColumnInfo('price', 'FLOAT', is_nullable=False),
            ColumnInfo('category', 'VARCHAR(100)')
        ],
        'order': [
            ColumnInfo('id', 'INTEGER', is_primary_key=True, is_nullable=False),
            ColumnInfo('user_id', 'INTEGER', is_nullable=False, is_foreign_key=True, 
                      foreign_table='user', foreign_column='id'),
            ColumnInfo('total_price', 'FLOAT', is_nullable=False),
            ColumnInfo('timestamp', 'DATETIME', is_nullable=False)
        ]
    }


def create_test_database(db_path: str, schema: Dict[str, List[ColumnInfo]], 
                        data: Dict[str, List[Dict[str, Any]]] = None) -> None:
    """Create a test SQLite database with given schema and data."""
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
                if col.default_value is not None:
                    col_def += f" DEFAULT {col.default_value}"
                column_defs.append(col_def)
            
            create_sql = f"CREATE TABLE {table_name} ({', '.join(column_defs)})"
            cursor.execute(create_sql)
        
        # Insert data if provided
        if data:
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


@pytest.fixture
def create_test_db(temp_dir, sample_database_schema):
    """Factory fixture to create test databases."""
    def _create_db(name: str, data: Dict[str, List[Dict[str, Any]]] = None) -> str:
        db_path = str(temp_dir / f"{name}.db")
        create_test_database(db_path, sample_database_schema, data)
        return db_path
    
    return _create_db


@pytest.fixture
def sample_user_data():
    """Sample user data for testing."""
    return [
        {'id': 1, 'username': 'alice', 'email': 'alice@example.com', 'created_at': '2023-01-01 10:00:00'},
        {'id': 2, 'username': 'bob', 'email': 'bob@example.com', 'created_at': '2023-01-02 11:00:00'},
        {'id': 3, 'username': 'charlie', 'email': 'charlie@example.com', 'created_at': '2023-01-03 12:00:00'}
    ]


@pytest.fixture
def sample_menu_data():
    """Sample menu item data for testing."""
    return [
        {'id': 1, 'name': 'Burger', 'price': 12.99, 'category': 'Main'},
        {'id': 2, 'name': 'Pizza', 'price': 15.99, 'category': 'Main'},
        {'id': 3, 'name': 'Salad', 'price': 8.99, 'category': 'Appetizer'}
    ]


@pytest.fixture
def sample_order_data():
    """Sample order data for testing."""
    return [
        {'id': 1, 'user_id': 1, 'total_price': 12.99, 'timestamp': '2023-01-01 12:00:00'},
        {'id': 2, 'user_id': 2, 'total_price': 15.99, 'timestamp': '2023-01-02 13:00:00'}
    ]