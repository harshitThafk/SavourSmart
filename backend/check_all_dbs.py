#!/usr/bin/env python3
"""
Check all database files in the system
"""

import sqlite3
import os

def check_all_databases():
    databases = [
        'aifood_consolidated.db',
        'aifood_consolidated.db', 
        'aifood_consolidated.db'
    ]
    
    for db_path in databases:
        print(f'\n=== CHECKING {db_path} ===')
        if not os.path.exists(db_path):
            print(f'❌ {db_path} does not exist')
            continue
            
        print(f'✅ File size: {os.path.getsize(db_path)} bytes')
            
        try:
            conn = sqlite3.connect(db_path)
            cursor = conn.cursor()
            
            # Get all tables
            cursor.execute("SELECT name FROM sqlite_master WHERE type='table'")
            tables = cursor.fetchall()
            
            print(f'📋 Tables: {[t[0] for t in tables]}')
            
            for table in tables:
                table_name = table[0]
                try:
                    cursor.execute(f'SELECT COUNT(*) FROM [{table_name}]')
                    count = cursor.fetchone()[0]
                    print(f'   {table_name}: {count} rows')
                except Exception as e:
                    print(f'   {table_name}: Error - {e}')
            
            conn.close()
            
        except Exception as e:
            print(f'❌ Error: {e}')

if __name__ == "__main__":
    check_all_databases()