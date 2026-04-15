#!/usr/bin/env python3
"""
Update all menu items with proper prices and images
"""

import sys
import os
sys.path.append('.')

from flask import Flask
from modals import db, MenuItem

def update_all_items():
    """Update all menu items with proper prices and images"""
    
    print("🔄 UPDATING ALL MENU ITEMS")
    print("=" * 30)
    
    # Create Flask app
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'update'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///aifood_consolidated.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    db.init_app(app)
    
    with app.app_context():
        try:
            # Get all menu items
            menu_items = MenuItem.query.all()
            print(f"📋 Found {len(menu_items)} menu items")
            
            # Indian food images mapping
            image_mapping = {
                'paneer': 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=400&h=300&fit=crop',
                'tikka': 'https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=400&h=300&fit=crop',
                'kebab': 'https://images.unsplash.com/photo-1606491956689-2ea866880c84?w=400&h=300&fit=crop',
                'biryani': 'https://images.unsplash.com/photo-1563379091339-03246963d51a?w=400&h=300&fit=crop',
                'curry': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop',
                'dal': 'https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=400&h=300&fit=crop',
                'naan': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'rice': 'https://images.unsplash.com/photo-1596797038530-2c107229654b?w=400&h=300&fit=crop',
                'chicken': 'https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=400&h=300&fit=crop',
                'fish': 'https://images.unsplash.com/photo-1565299624946-b28f40a0ca4b?w=400&h=300&fit=crop',
                'dosa': 'https://images.unsplash.com/photo-1630383249896-424e482df921?w=400&h=300&fit=crop',
                'samosa': 'https://images.unsplash.com/photo-1601050690597-df0568f70950?w=400&h=300&fit=crop',
                'lassi': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'tea': 'https://images.unsplash.com/photo-1564890369478-c89ca6d9cde9?w=400&h=300&fit=crop',
                'dessert': 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400&h=300&fit=crop',
                'default': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop'
            }
            
            updated_images = 0
            
            for item in menu_items:
                # Update image if not present
                if not item.image_url:
                    item_name_lower = item.name.lower()
                    image_url = image_mapping['default']
                    
                    # Find best matching image
                    for keyword, url in image_mapping.items():
                        if keyword != 'default' and keyword in item_name_lower:
                            image_url = url
                            break
                    
                    item.image_url = image_url
                    updated_images += 1
                    print(f"   🖼️  {item.name} -> image added")
            
            db.session.commit()
            
            print(f"\n📊 Update Summary:")
            print(f"   Total menu items: {len(menu_items)}")
            print(f"   Images added: {updated_images}")
            
            # Show all items with their prices and images
            print(f"\n💰 Complete Menu (₹):")
            for item in menu_items:
                has_image = "🖼️" if item.image_url else "❌"
                print(f"   {has_image} {item.name}: ₹{item.price:.0f}")
            
            print(f"\n🎉 Update completed successfully!")
            
        except Exception as e:
            print(f"❌ Update failed: {e}")
            db.session.rollback()

if __name__ == "__main__":
    update_all_items()