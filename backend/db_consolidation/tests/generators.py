"""
Hypothesis generators for property-based testing of database consolidation.
"""

from hypothesis import strategies as st
from hypothesis.strategies import composite
from typing import List, Dict, Any
import string
import sqlite3
import tempfile
import os
from datetime import datetime, timedelta

from ..models import DatabaseInfo, TableInfo, ColumnInfo, ConflictType, ResolutionStrategy


# Basic data type generators
@st.composite
def column_names(draw):
    """Generate valid SQL column names."""
    first_char = draw(st.sampled_from(string.ascii_lowercase + '_'))
    rest_chars = draw(st.text(
        alphabet=string.ascii_lowercase + string.digits + '_',
        min_size=0,
        max_size=20
    ))
    return first_char + rest_chars


@st.composite
def table_names(draw):
    """Generate valid SQL table names."""
    return draw(column_names())


@st.composite
def sql_types(draw):
    """Generate valid SQLite data types."""
    return draw(st.sampled_from([
        'INTEGER', 'TEXT', 'REAL', 'BLOB', 'NUMERIC',
        'VARCHAR(50)', 'VARCHAR(100)', 'VARCHAR(255)',
        'DATETIME', 'BOOLEAN', 'FLOAT'
    ]))


@st.composite
def column_info(draw, name=None):
    """Generate ColumnInfo objects."""
    col_name = name if name else draw(column_names())
    col_type = draw(sql_types())
    is_pk = draw(st.booleans())
    is_nullable = draw(st.booleans()) if not is_pk else False  # PK can't be nullable
    
    return ColumnInfo(
        name=col_name,
        type=col_type,
        is_primary_key=is_pk,
        is_nullable=is_nullable
    )


@st.composite
def table_info(draw, name=None, min_columns=1, max_columns=10):
    """Generate TableInfo objects with valid schemas."""
    table_name = name if name else draw(table_names())
    
    # Generate columns, ensuring at least one primary key
    num_columns = draw(st.integers(min_value=min_columns, max_value=max_columns))
    columns = []
    
    # First column is always primary key
    pk_column = draw(column_info(name='id'))
    pk_column.is_primary_key = True
    pk_column.is_nullable = False
    columns.append(pk_column)
    
    # Generate remaining columns
    for i in range(1, num_columns):
        col_name = f"col_{i}"
        col = draw(column_info(name=col_name))
        col.is_primary_key = False  # Only one PK per table
        columns.append(col)
    
    row_count = draw(st.integers(min_value=0, max_value=1000))
    
    return TableInfo(
        name=table_name,
        row_count=row_count,
        schema=columns
    )


@st.composite
def database_info(draw, path=None, min_tables=1, max_tables=5):
    """Generate DatabaseInfo objects."""
    db_path = path if path else f"/tmp/test_{draw(st.integers(min_value=1000, max_value=9999))}.db"
    
    num_tables = draw(st.integers(min_value=min_tables, max_value=max_tables))
    tables = []
    
    # Generate standard tables that might exist in AIFood
    standard_tables = ['user', 'menu_item', 'order', 'cart_item', 'inbox_message']
    
    for i in range(num_tables):
        if i < len(standard_tables):
            table_name = standard_tables[i]
        else:
            table_name = f"table_{i}"
        
        table = draw(table_info(name=table_name))
        tables.append(table)
    
    size_bytes = draw(st.integers(min_value=1024, max_value=1024*1024))  # 1KB to 1MB
    last_modified = draw(st.datetimes(
        min_value=datetime(2020, 1, 1),
        max_value=datetime.now()
    ))
    
    return DatabaseInfo(
        path=db_path,
        size_bytes=size_bytes,
        tables=tables,
        last_modified=last_modified,
        is_accessible=True
    )


@st.composite
def database_list(draw, min_dbs=2, max_dbs=5):
    """Generate a list of DatabaseInfo objects representing multiple databases."""
    num_dbs = draw(st.integers(min_value=min_dbs, max_value=max_dbs))
    databases = []
    
    for i in range(num_dbs):
        db_path = f"/tmp/db_{i}.db"
        db = draw(database_info(path=db_path))
        databases.append(db)
    
    return databases


@st.composite
def conflicting_records(draw, table_schema: List[ColumnInfo]):
    """Generate records that would conflict during merge."""
    pk_columns = [col.name for col in table_schema if col.is_primary_key]
    
    # Generate base record
    record1 = {}
    record2 = {}
    
    for col in table_schema:
        if col.is_primary_key:
            # Same primary key for conflict
            pk_value = draw(st.integers(min_value=1, max_value=100))
            record1[col.name] = pk_value
            record2[col.name] = pk_value
        elif col.type.startswith('VARCHAR') or col.type == 'TEXT':
            record1[col.name] = draw(st.text(min_size=1, max_size=50))
            record2[col.name] = draw(st.text(min_size=1, max_size=50))
        elif col.type in ['INTEGER', 'NUMERIC']:
            record1[col.name] = draw(st.integers(min_value=1, max_value=1000))
            record2[col.name] = draw(st.integers(min_value=1, max_value=1000))
        elif col.type in ['REAL', 'FLOAT']:
            record1[col.name] = draw(st.floats(min_value=0.01, max_value=999.99))
            record2[col.name] = draw(st.floats(min_value=0.01, max_value=999.99))
        elif col.type == 'DATETIME':
            dt1 = draw(st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime.now()))
            dt2 = draw(st.datetimes(min_value=datetime(2020, 1, 1), max_value=datetime.now()))
            record1[col.name] = dt1.isoformat()
            record2[col.name] = dt2.isoformat()
    
    return [record1, record2]


def create_temp_database_with_data(schema: Dict[str, List[ColumnInfo]], 
                                 data: Dict[str, List[Dict[str, Any]]]) -> str:
    """Create a temporary SQLite database with given schema and data."""
    fd, db_path = tempfile.mkstemp(suffix='.db')
    os.close(fd)
    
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
    finally:
        conn.close()
    
    return db_path


@st.composite
def realistic_aifood_databases(draw):
    """Generate realistic AIFood database structures for testing."""
    # Define AIFood-like schema
    user_schema = [
        ColumnInfo('id', 'INTEGER', is_primary_key=True, is_nullable=False),
        ColumnInfo('username', 'VARCHAR(150)', is_nullable=False),
        ColumnInfo('password_hash', 'VARCHAR(256)', is_nullable=False),
        ColumnInfo('role', 'VARCHAR(80)', is_nullable=False),
        ColumnInfo('allergies', 'TEXT'),
        ColumnInfo('preferences', 'TEXT')
    ]
    
    menu_item_schema = [
        ColumnInfo('id', 'INTEGER', is_primary_key=True, is_nullable=False),
        ColumnInfo('name', 'VARCHAR(250)', is_nullable=False),
        ColumnInfo('price', 'FLOAT', is_nullable=False),
        ColumnInfo('category', 'VARCHAR(100)'),
        ColumnInfo('ingredients', 'TEXT')
    ]
    
    order_schema = [
        ColumnInfo('id', 'INTEGER', is_primary_key=True, is_nullable=False),
        ColumnInfo('user_id', 'INTEGER', is_nullable=False, is_foreign_key=True,
                  foreign_table='user', foreign_column='id'),
        ColumnInfo('total_price', 'FLOAT', is_nullable=False),
        ColumnInfo('timestamp', 'DATETIME', is_nullable=False)
    ]
    
    schema = {
        'user': user_schema,
        'menu_item': menu_item_schema,
        'order': order_schema
    }
    
    # Generate data
    num_users = draw(st.integers(min_value=1, max_value=10))
    num_menu_items = draw(st.integers(min_value=5, max_value=20))
    num_orders = draw(st.integers(min_value=0, max_value=15))
    
    users = []
    for i in range(1, num_users + 1):
        users.append({
            'id': i,
            'username': f'user_{i}',
            'password_hash': f'hash_{i}',
            'role': draw(st.sampled_from(['customer', 'admin'])),
            'allergies': draw(st.one_of(st.none(), st.text(max_size=100))),
            'preferences': draw(st.one_of(st.none(), st.text(max_size=100)))
        })
    
    menu_items = []
    for i in range(1, num_menu_items + 1):
        menu_items.append({
            'id': i,
            'name': f'Item_{i}',
            'price': draw(st.floats(min_value=5.0, max_value=50.0)),
            'category': draw(st.sampled_from(['Main', 'Appetizer', 'Dessert', 'Beverage'])),
            'ingredients': draw(st.text(min_size=10, max_size=100))
        })
    
    orders = []
    for i in range(1, num_orders + 1):
        orders.append({
            'id': i,
            'user_id': draw(st.integers(min_value=1, max_value=num_users)),
            'total_price': draw(st.floats(min_value=10.0, max_value=100.0)),
            'timestamp': draw(st.datetimes(
                min_value=datetime(2023, 1, 1),
                max_value=datetime.now()
            )).isoformat()
        })
    
    data = {
        'user': users,
        'menu_item': menu_items,
        'order': orders
    }
    
    return schema, data