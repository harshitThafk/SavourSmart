#!/usr/bin/env python3
"""
Test script for the parameter extraction system.
Tests the "add 2 kebab for me" scenario that was failing before.
"""

import sys
import os
sys.path.append('.')

from parameter_extraction import get_parameter_orchestrator, get_enhanced_session_manager

def test_parameter_extraction():
    """Test the parameter extraction system with the failing scenario"""
    
    print("🧪 Testing Parameter Extraction System")
    print("=" * 50)
    
    # Initialize components
    orchestrator = get_parameter_orchestrator()
    session_manager = get_enhanced_session_manager()
    
    # Test scenario: "add 2 kebab for me"
    test_cases = [
        "add 2 kebab for me",
        "I want 3 paneer tikka",
        "get me some biryani", 
        "order chicken curry",
        "add that to my cart",  # contextual reference
        "I'll take the recommended one"  # contextual reference
    ]
    
    session_id = "test_session_123"
    user_id = "test_user_456"
    
    # Create test session
    session = session_manager.create_session(session_id, user_id)
    print(f"✅ Created test session: {session_id}")
    
    # Add some sample items to session memory for contextual tests
    session_manager.store_item_reference(
        session_id, "Hara Bhara Kebab", "kebab_001", "recommendation", 0.9
    )
    session_manager.store_item_reference(
        session_id, "Paneer Tikka", "paneer_001", "recommendation", 0.8
    )
    
    print(f"✅ Stored sample items in session memory")
    print()
    
    # Test each case
    for i, test_input in enumerate(test_cases, 1):
        print(f"Test {i}: '{test_input}'")
        print("-" * 30)
        
        try:
            # Extract parameters
            result = orchestrator.extract_and_validate_parameters(
                user_input=test_input,
                function_name='add_items_to_cart',
                session_id=session_id,
                user_id=user_id
            )
            
            print(f"Status: {result.get('success', False)}")
            
            if result['success']:
                params = result['parameters']
                print(f"✅ Extracted parameters: {params}")
                print(f"   Confidence: {result.get('confidence', 'N/A')}")
                
            elif result.get('needs_clarification'):
                print(f"❓ Needs clarification:")
                print(f"   {result['clarification_message']}")
                
            elif result.get('no_match'):
                print(f"❌ No match found:")
                print(f"   {result['message']}")
                
            else:
                print(f"⚠️  Other result:")
                print(f"   {result.get('message', 'Unknown error')}")
                
        except Exception as e:
            print(f"❌ Error: {e}")
        
        print()
    
    # Test contextual reference resolution
    print("🔗 Testing Contextual Reference Resolution")
    print("-" * 40)
    
    # Simulate a clarification response
    clarification_tests = [
        "1",  # numeric selection
        "kebab",  # name selection
        "the first one"  # descriptive selection
    ]
    
    for clarification in clarification_tests:
        print(f"Clarification: '{clarification}'")
        try:
            result = orchestrator.handle_clarification_response(clarification, session_id)
            print(f"Result: {result}")
        except Exception as e:
            print(f"Error: {e}")
        print()
    
    # Test session state
    print("📊 Session State Debug")
    print("-" * 25)
    debug_info = session_manager.debug_session_state(session_id)
    for key, value in debug_info.items():
        print(f"{key}: {value}")
    
    print("\n🎉 Parameter extraction test completed!")

if __name__ == "__main__":
    test_parameter_extraction()