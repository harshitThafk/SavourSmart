#!/usr/bin/env python3
"""
Test cart for a specific user to debug the issue
"""

import sys
import os
sys.path.append('.')

from flask import Flask
from flask_login import LoginManager
from modals import db, User, MenuItem, CartItem

def test_user_cart():
    """Test cart for specific users"""
    
    print("🧪 TESTING SPECIFIC USER CART")
    print("=" * 35)
    
    # Create minimal Flask app
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'test'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///aifood_consolidated.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    db.init_app(app)
    login_manager = LoginManager(app)
    
    with app.app_context():
        # Import cart functions
        from app import get_user_cart, add_to_cart
        
        # Check each user's cart
        users = User.query.all()
        
        for user in users:
            print(f"\n👤 User: {user.username} (ID: {user.id})")
            
            # Get cart using the app function
            cart_items = get_user_cart(user.id)
            print(f"   Cart items: {len(cart_items)}")
            
            total = 0
            for item in cart_items:
                item_total = item.quantity * item.unit_price
                total += item_total
                print(f"   - {item.quantity}x {item.item_name} @ ${item.unit_price} = ${item_total}")
            
            if cart_items:
                print(f"   💰 Total: ${total:.2f}")
            
            # Simulate API response
            if cart_items:
                cart_api = [{"name": item.item_name, "qty": item.quantity, "unit_price": item.unit_price} for item in cart_items]
                api_total = sum(item['qty'] * item['unit_price'] for item in cart_api)
                print(f"   📡 API Response would be: {len(cart_api)} items, total ${api_total:.2f}")
        
        # Test adding an item to a specific user
        print(f"\n🧪 Testing Add to Cart for User ID 1:")
        test_user = User.query.get(1)
        test_item = MenuItem.query.first()
        
        if test_user and test_item:
            print(f"   Adding {test_item.name} to {test_user.username}'s cart")
            
            # Check cart before
            before_cart = get_user_cart(test_user.id)
            print(f"   Cart before: {len(before_cart)} items")
            
            # Add item
            add_to_cart(test_user.id, test_item.name, 1, test_item.price)
            
            # Check cart after
            after_cart = get_user_cart(test_user.id)
            print(f"   Cart after: {len(after_cart)} items")
            
            # Show the difference
            for item in after_cart:
                print(f"   - {item.quantity}x {item.item_name} @ ${item.unit_price}")

if __name__ == "__main__":
    test_user_cart()