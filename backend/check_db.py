#!/usr/bin/env python3
"""
Check existing database structure
"""

import sqlite3
import os

def check_database():
    """Check the existing database structure"""
    
    print("🔍 CHECKING EXISTING DATABASE")
    print("=" * 35)
    
    db_path = 'aifood_consolidated.db'
    
    if not os.path.exists(db_path):
        print(f"❌ Database file {db_path} does not exist")
        return
    
    print(f"✅ Database file {db_path} exists")
    print(f"📊 File size: {os.path.getsize(db_path)} bytes")
    
    try:
        # Connect to database
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Get all tables
        cursor.execute("SELECT name FROM sqlite_master WHERE type='table';")
        tables = cursor.fetchall()
        
        print(f"\n📋 Tables in database: {len(tables)}")
        
        for table in tables:
            table_name = table[0]
            print(f"\n🔧 Table: {table_name}")
            
            # Get table schema
            cursor.execute(f"PRAGMA table_info({table_name});")
            columns = cursor.fetchall()
            
            print(f"   Columns: {len(columns)}")
            for col in columns:
                col_id, col_name, col_type, not_null, default_val, pk = col
                print(f"   - {col_name}: {col_type} {'(PK)' if pk else ''} {'NOT NULL' if not_null else ''}")
            
            # Get row count (handle reserved keywords)
            try:
                # Use square brackets for reserved keywords
                cursor.execute(f"SELECT COUNT(*) FROM [{table_name}];")
                count = cursor.fetchone()[0]
                print(f"   Rows: {count}")
                
                # Show sample data if exists
                if count > 0 and count <= 5:
                    cursor.execute(f"SELECT * FROM [{table_name}] LIMIT 3;")
                    rows = cursor.fetchall()
                    print(f"   Sample data:")
                    for row in rows:
                        print(f"     {row}")
            except Exception as e:
                print(f"   ❌ Error querying table: {e}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ Error checking database: {e}")

if __name__ == "__main__":
    check_database()