#!/usr/bin/env python3
"""
Test cart API endpoints
"""

import sys
import os
sys.path.append('.')

import json
from flask import Flask
from modals import db, User, MenuItem, CartItem

def test_cart_api():
    """Test cart API functionality"""
    
    print("🧪 TESTING CART API")
    print("=" * 25)
    
    # Create minimal Flask app for testing
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'test'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///aifood_consolidated.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    app.config['TESTING'] = True
    
    db.init_app(app)
    
    with app.app_context():
        # Test the helper functions directly
        from app import add_to_cart, get_user_cart
        
        # Get test user and menu item
        test_user = User.query.first()
        test_item = MenuItem.query.first()
        
        if not test_user or not test_item:
            print("❌ No test user or menu item found")
            return
        
        print(f"👤 Test User: {test_user.username} (ID: {test_user.id})")
        print(f"🍽️  Test Item: {test_item.name} (ID: {test_item.id}, Price: ${test_item.price})")
        
        # Clear any existing cart items for this user
        CartItem.query.filter_by(user_id=test_user.id).delete()
        db.session.commit()
        
        # Test 1: Check empty cart
        print(f"\n📋 Test 1: Empty Cart")
        cart_items = get_user_cart(test_user.id)
        print(f"   Cart items: {len(cart_items)}")
        
        # Test 2: Add item to cart
        print(f"\n📋 Test 2: Add Item to Cart")
        try:
            add_to_cart(test_user.id, test_item.name, 2, test_item.price)
            print(f"   ✅ Added 2x {test_item.name}")
            
            # Check cart
            cart_items = get_user_cart(test_user.id)
            print(f"   Cart items: {len(cart_items)}")
            
            for item in cart_items:
                print(f"   - {item.quantity}x {item.item_name} @ ${item.unit_price}")
                
        except Exception as e:
            print(f"   ❌ Error: {e}")
        
        # Test 3: Add same item again (should increase quantity)
        print(f"\n📋 Test 3: Add Same Item Again")
        try:
            add_to_cart(test_user.id, test_item.name, 1, test_item.price)
            print(f"   ✅ Added 1 more {test_item.name}")
            
            # Check cart
            cart_items = get_user_cart(test_user.id)
            print(f"   Cart items: {len(cart_items)}")
            
            for item in cart_items:
                print(f"   - {item.quantity}x {item.item_name} @ ${item.unit_price}")
                
        except Exception as e:
            print(f"   ❌ Error: {e}")
        
        # Test 4: Test cart API response format
        print(f"\n📋 Test 4: API Response Format")
        try:
            cart_items = get_user_cart(test_user.id)
            cart = [{"name": item.item_name, "qty": item.quantity, "unit_price": item.unit_price} for item in cart_items]
            total = sum(item['qty'] * item['unit_price'] for item in cart)
            
            api_response = {"cart": cart, "total": total}
            print(f"   API Response: {json.dumps(api_response, indent=2)}")
            
        except Exception as e:
            print(f"   ❌ Error: {e}")
        
        print(f"\n🎉 Cart API tests complete!")

if __name__ == "__main__":
    test_cart_api()