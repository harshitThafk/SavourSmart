#!/usr/bin/env python3
"""
Initialize database tables
"""

import sys
import os
sys.path.append('.')

from flask import Flask
from modals import db, User, MenuItem, CartItem, Order, OrderItem, InboxMessage, Rating

def init_database():
    """Initialize the database with all tables"""
    
    print("🔧 INITIALIZING DATABASE")
    print("=" * 30)
    
    # Create minimal Flask app
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'init'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///aifood_consolidated.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    db.init_app(app)
    
    with app.app_context():
        try:
            # Create all tables
            print("📋 Creating database tables...")
            db.create_all()
            print("✅ All tables created successfully")
            
            # Check what tables were created
            inspector = db.inspect(db.engine)
            tables = inspector.get_table_names()
            print(f"\n📊 Created tables: {len(tables)}")
            for table in tables:
                print(f"   - {table}")
            
            # Add some sample data if tables are empty
            if User.query.count() == 0:
                print(f"\n👤 Creating sample user...")
                sample_user = User(
                    username='testuser',
                    password_hash='test_hash',
                    role='customer'
                )
                db.session.add(sample_user)
                db.session.commit()
                print(f"✅ Created user: {sample_user.username} (ID: {sample_user.id})")
            
            if MenuItem.query.count() == 0:
                print(f"\n🍽️  Creating sample menu items...")
                sample_items = [
                    MenuItem(
                        name='Hara Bhara Kebab',
                        description='Delicious green vegetable kebabs',
                        ingredients='spinach, green peas, potatoes, spices',
                        diet='vegetarian',
                        price=8.99,
                        category='Appetizers',
                        calories=180,
                        protein=8,
                        carbs=15,
                        fat=6
                    ),
                    MenuItem(
                        name='Paneer Tikka',
                        description='Grilled cottage cheese with spices',
                        ingredients='paneer, yogurt, spices',
                        diet='vegetarian',
                        price=12.99,
                        category='Main Course',
                        calories=250,
                        protein=15,
                        carbs=10,
                        fat=18
                    )
                ]
                
                for item in sample_items:
                    db.session.add(item)
                
                db.session.commit()
                print(f"✅ Created {len(sample_items)} sample menu items")
            
            # Final status
            print(f"\n📊 Final Database Status:")
            print(f"   Users: {User.query.count()}")
            print(f"   Menu Items: {MenuItem.query.count()}")
            print(f"   Cart Items: {CartItem.query.count()}")
            
            print(f"\n🎉 Database initialization complete!")
            
        except Exception as e:
            print(f"❌ Error initializing database: {e}")

if __name__ == "__main__":
    init_database()