#!/usr/bin/env python3
"""
Setup script to add image URLs to menu items and create favorites/bookmarks tables
"""

import sqlite3
import os
from datetime import datetime

# Database path
DB_PATH = 'aifood_consolidated.db'

def setup_database():
    """Setup image URLs and create missing tables"""
    conn = sqlite3.connect(DB_PATH)
    cursor = conn.cursor()
    
    print("🔧 Setting up database for profile enhancements...")
    
    # Create user_favorites table
    print("📋 Creating user_favorites table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_favorites (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            dish_id INTEGER NOT NULL,
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES user(id),
            FOREIGN KEY (dish_id) REFERENCES menu_item(id),
            UNIQUE(user_id, dish_id)
        )
    ''')
    
    # Create user_bookmarks table
    print("📋 Creating user_bookmarks table...")
    cursor.execute('''
        CREATE TABLE IF NOT EXISTS user_bookmarks (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL,
            content_id INTEGER NOT NULL,
            content_type VARCHAR(50) NOT NULL DEFAULT 'dish',
            title VARCHAR(255),
            created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
            FOREIGN KEY (user_id) REFERENCES user(id)
        )
    ''')
    
    # Get all menu items
    cursor.execute("SELECT id, name, category, diet FROM menu_item")
    menu_items = cursor.fetchall()
    
    print(f"🍽️ Found {len(menu_items)} menu items to update with images...")
    
    # High-quality food images from Unsplash with proper food photography
    food_images = {
        # Indian dishes
        'paneer': 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=400&h=300&fit=crop',
        'butter chicken': 'https://images.unsplash.com/photo-1588166524941-3bf61a9c41db?w=400&h=300&fit=crop',
        'biryani': 'https://images.unsplash.com/photo-1563379091339-03246963d51a?w=400&h=300&fit=crop',
        'dal': 'https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=400&h=300&fit=crop',
        'naan': 'https://images.unsplash.com/photo-1574894709920-11b28e7367e3?w=400&h=300&fit=crop',
        'samosa': 'https://images.unsplash.com/photo-1601050690597-df0568f70950?w=400&h=300&fit=crop',
        'curry': 'https://images.unsplash.com/photo-1565557623262-b51c2513a641?w=400&h=300&fit=crop',
        'tandoori': 'https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=400&h=300&fit=crop',
        'masala': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop',
        'rice': 'https://images.unsplash.com/photo-1596797038530-2c107229654b?w=400&h=300&fit=crop',
        
        # Generic food categories
        'chicken': 'https://images.unsplash.com/photo-1532550907401-a500c9a57435?w=400&h=300&fit=crop',
        'fish': 'https://images.unsplash.com/photo-1544943910-4c1dc44aab44?w=400&h=300&fit=crop',
        'vegetable': 'https://images.unsplash.com/photo-1540420773420-3366772f4999?w=400&h=300&fit=crop',
        'soup': 'https://images.unsplash.com/photo-1547592180-85f173990554?w=400&h=300&fit=crop',
        'salad': 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=400&h=300&fit=crop',
        'bread': 'https://images.unsplash.com/photo-1509440159596-0249088772ff?w=400&h=300&fit=crop',
        'dessert': 'https://images.unsplash.com/photo-1551024506-0bccd828d307?w=400&h=300&fit=crop',
        'drink': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
        'pasta': 'https://images.unsplash.com/photo-1621996346565-e3dbc353d2e5?w=400&h=300&fit=crop',
        'pizza': 'https://images.unsplash.com/photo-1513104890138-7c749659a591?w=400&h=300&fit=crop',
        'burger': 'https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=400&h=300&fit=crop',
        'sandwich': 'https://images.unsplash.com/photo-1539252554453-80ab65ce3586?w=400&h=300&fit=crop'
    }
    
    # Default fallback image
    default_image = 'https://images.unsplash.com/photo-1546069901-ba9599a7e63c?w=400&h=300&fit=crop'
    
    # Update each menu item with appropriate image
    updated_count = 0
    for item_id, name, category, diet in menu_items:
        name_lower = name.lower()
        
        # Find best matching image
        image_url = default_image
        for keyword, url in food_images.items():
            if keyword in name_lower:
                image_url = url
                break
        
        # Update the menu item with image URL
        cursor.execute(
            "UPDATE menu_item SET image_url = ? WHERE id = ?",
            (image_url, item_id)
        )
        updated_count += 1
        print(f"  ✅ Updated {name} with image")
    
    # Commit all changes
    conn.commit()
    conn.close()
    
    print(f"🎉 Successfully updated {updated_count} menu items with images!")
    print("✅ Created user_favorites and user_bookmarks tables")
    print("🚀 Database setup complete!")

if __name__ == "__main__":
    setup_database()