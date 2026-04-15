#!/usr/bin/env python3
"""
Integration test for the parameter extraction system with Flask app context.
Tests the complete flow including database integration.
"""

import sys
import os
sys.path.append('.')

from app import app
from modals import db, MenuItem
from parameter_extraction import get_parameter_orchestrator

def test_integration():
    """Test the complete integration with Flask app context"""
    
    print("🔗 Testing Complete Integration")
    print("=" * 40)
    
    with app.app_context():
        # Initialize database if needed
        db.create_all()
        
        # Add a test menu item if it doesn't exist
        test_kebab = MenuItem.query.filter_by(name='Hara Bhara Kebab').first()
        if not test_kebab:
            test_kebab = MenuItem(
                name='Hara Bhara Kebab',
                ingredients='spinach, green peas, potatoes, spices',
                diet='vegetarian',
                price=8.99,
                category='Appetizers',
                description='Delicious green vegetable kebabs',
                calories=180,
                protein=8,
                carbs=15,
                fat=6,
                flavor_profile='spicy, savory'
            )
            db.session.add(test_kebab)
            db.session.commit()
            print("✅ Added test menu item: Hara Bhara Kebab")
        
        # Test the orchestrator with database context
        orchestrator = get_parameter_orchestrator()
        
        test_cases = [
            "add 2 kebab for me",
            "I want some biryani",
            "get me paneer tikka"
        ]
        
        session_id = "integration_test_session"
        user_id = "integration_test_user"
        
        for i, test_input in enumerate(test_cases, 1):
            print(f"\nTest {i}: '{test_input}'")
            print("-" * 25)
            
            try:
                result = orchestrator.extract_and_validate_parameters(
                    user_input=test_input,
                    function_name='add_items_to_cart',
                    session_id=session_id,
                    user_id=user_id
                )
                
                if result['success']:
                    params = result['parameters']
                    print(f"✅ SUCCESS: {params}")
                    
                    # Test if we can find the item in database
                    item_name = params.get('item_name')
                    if item_name:
                        menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'%{item_name}%')).first()
                        if menu_item:
                            print(f"   📋 Found in database: {menu_item.name} (${menu_item.price})")
                        else:
                            print(f"   ⚠️  Not found in database: {item_name}")
                    
                elif result.get('needs_clarification'):
                    print(f"❓ CLARIFICATION NEEDED:")
                    print(f"   {result['clarification_message']}")
                    
                else:
                    print(f"ℹ️  OTHER RESULT:")
                    print(f"   {result.get('message', 'Unknown')}")
                    
            except Exception as e:
                print(f"❌ ERROR: {e}")
        
        print(f"\n🎉 Integration test completed!")
        print(f"📊 Total menu items in database: {MenuItem.query.count()}")

if __name__ == "__main__":
    test_integration()