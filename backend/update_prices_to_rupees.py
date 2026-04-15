#!/usr/bin/env python3
"""
Update all prices to realistic Indian Rupee values
"""

import sys
import os
sys.path.append('.')

from flask import Flask
from modals import db, MenuItem, CartItem, OrderItem

def update_prices():
    """Update all prices to realistic Indian Rupee values"""
    
    print("💰 UPDATING PRICES TO INDIAN RUPEES")
    print("=" * 40)
    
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
            print(f"📋 Found {len(menu_items)} menu items to update")
            
            # Price mapping for realistic Indian restaurant prices
            price_categories = {
                'appetizer': {'min': 150, 'max': 350},
                'main_course': {'min': 250, 'max': 500},
                'rice_biryani': {'min': 200, 'max': 450},
                'bread': {'min': 40, 'max': 120},
                'dessert': {'min': 80, 'max': 200},
                'beverage': {'min': 50, 'max': 150},
                'snack': {'min': 100, 'max': 250}
            }
            
            # Specific price mappings for common dishes
            specific_prices = {
                'paneer tikka': 280,
                'hara bhara kebab': 220,
                'chicken tikka': 320,
                'fish fry': 400,
                'biryani': 350,
                'dal': 180,
                'naan': 60,
                'roti': 40,
                'rice': 120,
                'lassi': 80,
                'tea': 30,
                'coffee': 50,
                'samosa': 40,
                'dosa': 120,
                'idli': 80,
                'chole bhature': 180,
                'butter chicken': 380,
                'palak paneer': 260,
                'rajma': 200,
                'aloo gobi': 180,
                'malai kofta': 300,
                'tandoori chicken': 350,
                'seekh kebab': 280,
                'mutton curry': 450,
                'fish curry': 380,
                'prawn curry': 420,
                'veg pulao': 180,
                'jeera rice': 120,
                'garlic naan': 80,
                'kulcha': 70,
                'paratha': 60,
                'gulab jamun': 100,
                'rasgulla': 80,
                'kheer': 120,
                'kulfi': 90,
                'mango lassi': 100,
                'fresh lime soda': 80,
                'masala chai': 40,
                'filter coffee': 60
            }
            
            updated_count = 0
            
            for item in menu_items:
                old_price = item.price
                new_price = old_price
                
                # Check for specific price mapping first
                item_name_lower = item.name.lower()
                
                # Find exact or partial matches
                for dish_name, price in specific_prices.items():
                    if dish_name in item_name_lower or any(word in item_name_lower for word in dish_name.split()):
                        new_price = price
                        break
                
                # If no specific match, use category-based pricing
                if new_price == old_price:
                    category_lower = (item.category or '').lower()
                    
                    if any(word in item_name_lower for word in ['appetizer', 'starter', 'kebab', 'tikka']):
                        new_price = price_categories['appetizer']['min'] + (hash(item.name) % 200)
                    elif any(word in item_name_lower for word in ['biryani', 'pulao', 'rice']):
                        new_price = price_categories['rice_biryani']['min'] + (hash(item.name) % 250)
                    elif any(word in item_name_lower for word in ['naan', 'roti', 'bread', 'kulcha', 'paratha']):
                        new_price = price_categories['bread']['min'] + (hash(item.name) % 80)
                    elif any(word in item_name_lower for word in ['dessert', 'sweet', 'kulfi', 'kheer', 'gulab']):
                        new_price = price_categories['dessert']['min'] + (hash(item.name) % 120)
                    elif any(word in item_name_lower for word in ['tea', 'coffee', 'lassi', 'juice', 'soda', 'drink']):
                        new_price = price_categories['beverage']['min'] + (hash(item.name) % 100)
                    else:
                        # Default to main course pricing
                        new_price = price_categories['main_course']['min'] + (hash(item.name) % 250)
                
                # Ensure minimum price
                if new_price < 30:
                    new_price = 40
                
                # Update the item
                item.price = new_price
                
                if new_price != old_price:
                    updated_count += 1
                    print(f"   💰 {item.name}: ₹{old_price:.0f} → ₹{new_price:.0f}")
            
            # Also update cart items and order items to maintain consistency
            print(f"\n🛒 Updating cart items...")
            cart_items = CartItem.query.all()
            cart_updated = 0
            
            for cart_item in cart_items:
                # Find corresponding menu item
                menu_item = MenuItem.query.filter_by(name=cart_item.item_name).first()
                if menu_item and cart_item.unit_price != menu_item.price:
                    old_cart_price = cart_item.unit_price
                    cart_item.unit_price = menu_item.price
                    cart_updated += 1
                    print(f"   🛒 {cart_item.item_name}: ₹{old_cart_price:.0f} → ₹{menu_item.price:.0f}")
            
            # Commit all changes
            db.session.commit()
            
            print(f"\n📊 Update Summary:")
            print(f"   Menu items updated: {updated_count}")
            print(f"   Cart items updated: {cart_updated}")
            print(f"   Currency: Indian Rupees (₹)")
            
            # Show sample of updated prices
            print(f"\n💰 Sample Updated Prices:")
            sample_items = MenuItem.query.limit(10).all()
            for item in sample_items:
                print(f"   {item.name}: ₹{item.price:.0f}")
            
            print(f"\n🎉 Price update completed successfully!")
            
        except Exception as e:
            print(f"❌ Price update failed: {e}")
            db.session.rollback()

if __name__ == "__main__":
    update_prices()