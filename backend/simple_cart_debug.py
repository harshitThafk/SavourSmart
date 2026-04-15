#!/usr/bin/env python3
"""
Simple cart debug script
"""

import sys
import os
sys.path.append('.')

# Import only what we need
from flask import Flask
from modals import db, CartItem, User, MenuItem
from flask_login import LoginManager

def simple_debug():
    """Simple cart debug"""
    
    print("🔍 SIMPLE CART DEBUG")
    print("=" * 25)
    
    # Create minimal Flask app
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'debug'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///aifood_consolidated.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    db.init_app(app)
    login_manager = LoginManager(app)
    
    with app.app_context():
        # Check database tables
        try:
            # Check if tables exist
            users_count = User.query.count()
            menu_count = MenuItem.query.count()
            cart_count = CartItem.query.count()
            
            print(f"📊 Database Status:")
            print(f"   Users: {users_count}")
            print(f"   Menu Items: {menu_count}")
            print(f"   Cart Items: {cart_count}")
            
            # Check cart items details
            if cart_count > 0:
                print(f"\n🛒 Cart Items Details:")
                cart_items = CartItem.query.all()
                for item in cart_items:
                    print(f"   - User {item.user_id}: {item.quantity}x {item.item_name} @ ${item.unit_price}")
            
            # Check if there are any users to test with
            if users_count > 0:
                test_user = User.query.first()
                print(f"\n👤 Test User: {test_user.username} (ID: {test_user.id})")
                
                # Check this user's cart specifically
                user_cart = CartItem.query.filter_by(user_id=test_user.id).all()
                print(f"   User's cart items: {len(user_cart)}")
                
                for item in user_cart:
                    print(f"   - {item.quantity}x {item.item_name} @ ${item.unit_price}")
            
            # Test adding an item manually
            if users_count > 0 and menu_count > 0:
                test_user = User.query.first()
                test_menu_item = MenuItem.query.first()
                
                print(f"\n🧪 Testing Manual Cart Addition:")
                print(f"   User: {test_user.username}")
                print(f"   Item: {test_menu_item.name}")
                
                # Check if item already exists in cart
                existing = CartItem.query.filter_by(
                    user_id=test_user.id, 
                    item_name=test_menu_item.name
                ).first()
                
                if existing:
                    print(f"   Item already in cart: {existing.quantity}x")
                    existing.quantity += 1
                else:
                    print(f"   Adding new item to cart")
                    new_item = CartItem(
                        user_id=test_user.id,
                        item_name=test_menu_item.name,
                        quantity=1,
                        unit_price=test_menu_item.price
                    )
                    db.session.add(new_item)
                
                db.session.commit()
                print(f"   ✅ Cart updated successfully")
                
                # Check cart again
                updated_cart = CartItem.query.filter_by(user_id=test_user.id).all()
                print(f"   Updated cart items: {len(updated_cart)}")
                
        except Exception as e:
            print(f"❌ Database error: {e}")

if __name__ == "__main__":
    simple_debug()