#!/usr/bin/env python3
"""
Check cart_item table specifically
"""

import sqlite3
import os

def check_cart_table():
    """Check the cart_item table specifically"""
    
    print("🛒 CHECKING CART_ITEM TABLE")
    print("=" * 30)
    
    db_path = 'aifood_consolidated.db'
    
    try:
        conn = sqlite3.connect(db_path)
        cursor = conn.cursor()
        
        # Check cart_item table structure
        print("📋 Cart Item Table Structure:")
        cursor.execute("PRAGMA table_info(cart_item);")
        columns = cursor.fetchall()
        
        for col in columns:
            col_id, col_name, col_type, not_null, default_val, pk = col
            print(f"   - {col_name}: {col_type} {'(PK)' if pk else ''} {'NOT NULL' if not_null else ''}")
        
        # Check cart_item data
        cursor.execute("SELECT COUNT(*) FROM cart_item;")
        count = cursor.fetchone()[0]
        print(f"\n📊 Cart Items Count: {count}")
        
        if count > 0:
            print("\n🛒 Cart Items:")
            cursor.execute("SELECT * FROM cart_item;")
            rows = cursor.fetchall()
            
            for row in rows:
                print(f"   ID: {row[0]}, User: {row[1]}, Item: {row[2]}, Qty: {row[3]}, Price: ${row[4]}")
        
        # Check users table
        print(f"\n👤 Users in database:")
        cursor.execute("SELECT id, username FROM user;")
        users = cursor.fetchall()
        
        for user in users:
            print(f"   ID: {user[0]}, Username: {user[1]}")
        
        # Check menu items
        print(f"\n🍽️  Menu Items (first 5):")
        cursor.execute("SELECT id, name, price FROM menu_item LIMIT 5;")
        items = cursor.fetchall()
        
        for item in items:
            print(f"   ID: {item[0]}, Name: {item[1]}, Price: ${item[2]}")
        
        conn.close()
        
    except Exception as e:
        print(f"❌ Error: {e}")

if __name__ == "__main__":
    check_cart_table()