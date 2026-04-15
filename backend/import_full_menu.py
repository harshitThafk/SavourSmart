#!/usr/bin/env python3
"""
Import full menu from CSV with proper images and rupee pricing
"""

import sys
import os
import csv
sys.path.append('.')

from flask import Flask
from modals import db, MenuItem

def import_full_menu():
    """Import complete menu from CSV with images"""
    
    print("📋 IMPORTING FULL MENU FROM CSV")
    print("=" * 35)
    
    # Create Flask app
    app = Flask(__name__)
    app.config['SECRET_KEY'] = 'import'
    app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///aifood_consolidated.db'
    app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
    
    db.init_app(app)
    
    with app.app_context():
        try:
            # Clear existing menu items
            print("🗑️  Clearing existing menu items...")
            MenuItem.query.delete()
            db.session.commit()
            
            # Indian food images mapping (high-quality food images)
            image_mapping = {
                'paneer tikka': 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=400&h=300&fit=crop',
                'fish fry': 'https://images.unsplash.com/photo-1565299624946-b28f40a0ca4b?w=400&h=300&fit=crop',
                'hara bhara kebab': 'https://images.unsplash.com/photo-1606491956689-2ea866880c84?w=400&h=300&fit=crop',
                'chicken malai tikka': 'https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=400&h=300&fit=crop',
                'dahi bhalla': 'https://images.unsplash.com/photo-1601050690597-df0568f70950?w=400&h=300&fit=crop',
                'samosa': 'https://images.unsplash.com/photo-1601050690597-df0568f70950?w=400&h=300&fit=crop',
                'tandoori gobi': 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=400&h=300&fit=crop',
                'seekh kebab': 'https://images.unsplash.com/photo-1606491956689-2ea866880c84?w=400&h=300&fit=crop',
                'butter chicken': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop',
                'dal makhani': 'https://images.unsplash.com/photo-1546833999-b9f581a1996d?w=400&h=300&fit=crop',
                'chole bhature': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop',
                'malai kofta': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop',
                'mutton rogan josh': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop',
                'shahi paneer': 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=400&h=300&fit=crop',
                'kadai chicken': 'https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=400&h=300&fit=crop',
                'palak paneer': 'https://images.unsplash.com/photo-1631452180519-c014fe946bc7?w=400&h=300&fit=crop',
                'sarson da saag': 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=400&h=300&fit=crop',
                'baingan bharta': 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=400&h=300&fit=crop',
                'chicken biryani': 'https://images.unsplash.com/photo-1563379091339-03246963d51a?w=400&h=300&fit=crop',
                'vegetable biryani': 'https://images.unsplash.com/photo-1563379091339-03246963d51a?w=400&h=300&fit=crop',
                'jeera rice': 'https://images.unsplash.com/photo-1596797038530-2c107229654b?w=400&h=300&fit=crop',
                'steamed rice': 'https://images.unsplash.com/photo-1596797038530-2c107229654b?w=400&h=300&fit=crop',
                'garlic naan': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'butter naan': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'tandoori roti': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'makki di roti': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'lachha paratha': 'https://images.unsplash.com/photo-1628294895950-9805252327bc?w=400&h=300&fit=crop',
                'green salad': 'https://images.unsplash.com/photo-1512621776951-a57141f2eefd?w=400&h=300&fit=crop',
                'boondi raita': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'papadum': 'https://images.unsplash.com/photo-1601050690597-df0568f70950?w=400&h=300&fit=crop',
                'gulab jamun': 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400&h=300&fit=crop',
                'gajar ka halwa': 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400&h=300&fit=crop',
                'ras malai': 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400&h=300&fit=crop',
                'kulfi': 'https://images.unsplash.com/photo-1488477181946-6428a0291777?w=400&h=300&fit=crop',
                'mango lassi': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'sweet lassi': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'salted lassi': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'masala chai': 'https://images.unsplash.com/photo-1564890369478-c89ca6d9cde9?w=400&h=300&fit=crop',
                'fresh lime soda': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                'soft drink': 'https://images.unsplash.com/photo-1544145945-f90425340c7e?w=400&h=300&fit=crop',
                # Generic fallbacks
                'default': 'https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=400&h=300&fit=crop'
            }
            
            # Read CSV and import items
            csv_path = 'menu.csv'
            if not os.path.exists(csv_path):
                print(f"❌ CSV file not found: {csv_path}")
                return
            
            imported_count = 0
            
            with open(csv_path, 'r', encoding='utf-8') as file:
                reader = csv.DictReader(file)
                
                for row in reader:
                    # Get image URL
                    item_name_lower = row['name'].lower()
                    image_url = image_mapping.get(item_name_lower, image_mapping['default'])
                    
                    # Create menu item
                    menu_item = MenuItem(
                        name=row['name'],
                        ingredients=row['ingredients'],
                        diet=row['diet'],
                        price=float(row['price']),  # Already in rupees
                        category=row['course'],
                        description=f"Delicious {row['name']} from {row.get('region', 'India')}",
                        calories=float(row.get('calories', 0)),
                        protein=float(row.get('protein', 0)),
                        carbs=float(row.get('carbs', 0)),
                        fat=float(row.get('fat', 0)),
                        flavor_profile=row.get('flavor_profile', ''),
                        image_url=image_url
                    )
                    
                    db.session.add(menu_item)
                    imported_count += 1
                    
                    print(f"   📋 {row['name']}: ₹{row['price']} ({row['course']})")
            
            db.session.commit()
            
            print(f"\n📊 Import Summary:")
            print(f"   Total items imported: {imported_count}")
            print(f"   Currency: Indian Rupees (₹)")
            print(f"   All items have images: ✅")
            
            # Show categories
            categories = db.session.query(MenuItem.category).distinct().all()
            print(f"\n🏷️  Categories:")
            for cat in categories:
                count = MenuItem.query.filter_by(category=cat[0]).count()
                print(f"   {cat[0]}: {count} items")
            
            print(f"\n🎉 Full menu import completed successfully!")
            
        except Exception as e:
            print(f"❌ Import failed: {e}")
            db.session.rollback()

if __name__ == "__main__":
    import_full_menu()