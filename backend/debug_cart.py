#!/usr/bin/env python3
"""
Debug script to check cart functionality
"""

import sys
import os
sys.path.append('.')

from app import app, add_to_cart, get_user_cart
from modals import db, CartItem, User, MenuItem

def debug_cart():
    """Debug cart functionality"""
    
    print("🔍 DEBUGGING CART FUNCTIONALITY")
    print("=" * 35)
    
    with app.app_context():
        # Ensure database is set up
        db.create_all()
        
        # Check if we have users
        users = User.query.all()
        print(f"📊 Total users in database: {len(users)}")
        
        if users:
            test_user = users[0]
            print(f"👤 Testing with user: {test_user.username} (ID: {test_user.id})")
            
            # Check current cart
            current_cart = get_user_cart(test_user.id)
            print(f"🛒 Current cart items: {len(current_cart)}")
            
            for item in current_cart:
                print(f"   - {item.quantity}x {item.item_name} @ ${item.unit_price}")
            
            # Check if we have menu items
            menu_items = MenuItem.query.all()
            print(f"📋 Total menu items: {len(menu_items)}")
            
            if menu_items:
                test_item = menu_items[0]
                print(f"🍽️  Testing with item: {test_item.name} (ID: {test_item.id}, Price: ${test_item.price})")
                
                # Try adding to cart
                print("\n🔧 Adding item to cart...")
                try:
                    add_to_cart(test_user.id, test_item.name, 1, test_item.price)
                    print("✅ Item added successfully")
                    
                    # Check cart again
                    updated_cart = get_user_cart(test_user.id)
                    print(f"🛒 Updated cart items: {len(updated_cart)}")
                    
                    for item in updated_cart:
                        print(f"   - {item.quantity}x {item.item_name} @ ${item.unit_price}")
                    
                    # Check CartItem table directly
                    all_cart_items = CartItem.query.all()
                    print(f"\n📊 All cart items in database: {len(all_cart_items)}")
                    
                    for item in all_cart_items:
                        print(f"   - User {item.user_id}: {item.quantity}x {item.item_name} @ ${item.unit_price}")
                    
                except Exception as e:
                    print(f"❌ Error adding to cart: {e}")
            
            else:
                print("❌ No menu items found in database")
        
        else:
            print("❌ No users found in database")
            
            # Create a test user
            print("\n🔧 Creating test user...")
            test_user = User(username='debug_user', password_hash='test_hash')
            db.session.add(test_user)
            db.session.commit()
            print(f"✅ Created test user: {test_user.username} (ID: {test_user.id})")

if __name__ == "__main__":
    debug_cart()