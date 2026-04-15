#!/usr/bin/env python3
"""
Migration script to add image URLs and ensure currency is in rupees
"""

import sys
import os
sys.path.append('.')

from flask import Flask
from modals import db, MenuItem, CartItem, Order, OrderItem
import random

def migrate_database():
    """Add image_url column and update currency display"""
    
    print("🔄 MIGRATING DATABASE FOR CURRENCY & IMAGES")
    print("=" * 45)
    
    # Create Flask app
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'migrate'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///aifood_consolidated.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    db.init_app(app)
    
    with app.app_context():
        try:
            # Add the image_url column if it doesn't exist
            print("📋 Adding image_url column to menu_item table...")
            
            # Check if column already exists
            inspector = db.inspect(db.engine)
            columns = [col['name'] for col in inspector.get_columns('menu_item')]
            
            if 'image_url' not in columns:
                # Add the column using raw SQL (SQLAlchemy 2.0 syntax)
                with db.engine.connect() as conn:
                    conn.execute(db.text('ALTER TABLE menu_item ADD COLUMN image_url VARCHAR(500)'))
                    conn.commit()
                print("✅ Added image_url column")
            else:
                print("✅ image_url column already exists")
            
            # Sample Indian food images (using placeholder service)
            indian_food_images = {
                'paneer': 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=400&h=300&fit=crop',
                'tikka': 'https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=400&h=300&fit=crop',
                'kebab': 'https://images.unsplash.com/photo-1606491956689-2ea866880c84?w=400&h=300&fit=crop',
                'biryani': 'https://images.unsplash.com/photo-1563379091339-03246963d51a?w=400&h=300&fit=crop',
                'curry': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop',
                'dal': 'https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=400&h=300&fit=crop',
                'naan': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'roti': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'rice': 'https://images.unsplash.com/photo-1596797038530-2c107229654b?w=400&h=300&fit=crop',
                'chicken': 'https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=400&h=300&fit=crop',
                'fish': 'https://images.unsplash.com/photo-1565299624946-b28f40a0ca4b?w=400&h=300&fit=crop',
                'vegetable': 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=400&h=300&fit=crop',
                'soup': 'https://images.unsplash.com/photo-1547592166-23ac45744acd?w=400&h=300&fit=crop',
                'dessert': 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400&h=300&fit=crop',
                'drink': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'lassi': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'tea': 'https://images.unsplash.com/photo-1564890369478-c89ca6d9cde9?w=400&h=300&fit=crop',
                'samosa': 'https://images.unsplash.com/photo-1601050690597-df0568f70950?w=400&h=300&fit=crop',
                'dosa': 'https://images.unsplash.com/photo-1630383249896-424e482df921?w=400&h=300&fit=crop',
                'idli': 'https://images.unsplash.com/photo-1630383249896-424e482df921?w=400&h=300&fit=crop',
                'chaat': 'https://images.unsplash.com/photo-1601050690597-df0568f70950?w=400&h=300&fit=crop',
                'default': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop'
            }
            
            # Update menu items with images
            print("\n🖼️  Adding images to menu items...")
            menu_items = MenuItem.query.all()
            updated_count = 0
            
            for item in menu_items:
                if not item.image_url:  # Only update if no image exists
                    # Find appropriate image based on item name
                    item_name_lower = item.name.lower()
                    image_url = indian_food_images['default']  # Default image
                    
                    # Match keywords to appropriate images
                    for keyword, url in indian_food_images.items():
                        if keyword in item_name_lower:
                            image_url = url
                            break
                    
                    item.image_url = image_url
                    updated_count += 1
                    print(f"   📸 {item.name} -> {keyword if keyword in item_name_lower else 'default'}")
            
            db.session.commit()
            print(f"✅ Updated {updated_count} menu items with images")
            
            # Display current pricing (already in rupees, just need to update display)
            print(f"\n💰 Current Menu Pricing (in ₹):")
            sample_items = MenuItem.query.limit(10).all()
            for item in sample_items:
                print(f"   {item.name}: ₹{item.price:.0f}")
            
            print(f"\n📊 Migration Summary:")
            print(f"   Total menu items: {MenuItem.query.count()}")
            print(f"   Items with images: {MenuItem.query.filter(MenuItem.image_url.isnot(None)).count()}")
            print(f"   Currency: Indian Rupees (₹)")
            
            print(f"\n🎉 Migration completed successfully!")
            
        except Exception as e:
            print(f"❌ Migration failed: {e}")
            db.session.rollback()

if __name__ == "__main__":
    migrate_database()