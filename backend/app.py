import os
import re
import csv
from flask import Flask, request, jsonify, session, send_from_directory
from datetime import datetime
from dotenv import load_dotenv
from flask_login import LoginManager, login_user, logout_user, current_user, login_required
from modals import db, User, MenuItem, Order, OrderItem, InboxMessage, Rating, CartItem
from werkzeug.security import generate_password_hash, check_password_hash
from difflib import get_close_matches
from sqlalchemy.orm import relationship
from sqlalchemy import text
from flask_cors import CORS
from functools import wraps
from flask_socketio import SocketIO, emit, join_room
from api_recommendations import recommendations_bp

# --- Multi-Agent System Import ---
from agents import (
    chatbot_agent, recommendation_agent, allergy_safety_agent,
    order_orchestration_agent, notification_agent, billing_agent,
    initialize_agents, _is_user_authenticated, _get_current_user
)

# --- Parameter Extraction System Import ---
from parameter_extraction import (
    get_parameter_orchestrator, get_enhanced_session_manager,
    ItemReference
)

# --- AI & ML Imports ---
try:
    import google.generativeai as genai
except ImportError:
    pass

from transformers import pipeline
from sklearn.ensemble import IsolationForest
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.metrics.pairwise import cosine_similarity

# --- Local Fallback Model ---
local_recommendation_model = None
try:
    local_recommendation_model = pipeline("text2text-generation", model="t5-small")
    print("--- Local recommendation model loaded successfully. ---")
except Exception as e:
    print(f"Failed to load local recommendation model: {e}")

# --- Environment and App Setup ---
load_dotenv()
app = Flask(__name__)
CORS(app, supports_credentials=True, origins=["http://localhost:3000", "http://localhost:3001", "http://127.0.0.1:3000", "http://127.0.0.1:3001"], allow_headers=["Content-Type", "Authorization", "X-Requested-With"], methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"], expose_headers=["Set-Cookie"])
app.config['SECRET_KEY'] = os.environ.get('SECRET_KEY', 'a-fallback-secret-key-for-development')
app.config['SESSION_COOKIE_SAMESITE'] = "Lax"
app.config['SESSION_COOKIE_SECURE'] = False
app.config['SESSION_COOKIE_HTTPONLY'] = True
app.config['REMEMBER_COOKIE_SAMESITE'] = "Lax"
app.config['REMEMBER_COOKIE_SECURE'] = False
socketio = SocketIO(app, cors_allowed_origins="*")

# --- Database Setup ---
BASE_DIR = os.path.dirname(os.path.abspath(__file__))
app.config['SQLALCHEMY_DATABASE_URI'] = 'sqlite:///' + os.path.join(BASE_DIR, 'aifood_consolidated.db')
app.config['SQLALCHEMY_TRACK_MODIFICATIONS'] = False
db.init_app(app)
login_manager = LoginManager(app)

# Register blueprint for recommendations API
app.register_blueprint(recommendations_bp)

# --- User Loader & Data Migration ---
@login_manager.user_loader
def load_user(user_id):
    # FIX: Updated to use the modern db.session.get() method
    return db.session.get(User, int(user_id))

MENU_CSV = os.path.join(BASE_DIR, 'menu.csv')

def migrate_csv_to_db():
    if not MenuItem.query.first() and os.path.exists(MENU_CSV):
        with open(MENU_CSV, newline='', encoding='utf-8') as f:
            reader = csv.DictReader(f)
            for it in reader:
                mi = MenuItem(
                    name=it.get('name'),
                    ingredients=it.get('ingredients'),
                    diet=it.get('diet'),
                    price=float(it.get('price') or 0),
                    category=it.get('course', 'Uncategorized'),
                    description=it.get('description', ''),
                    calories=float(it.get('calories') or 0),
                    protein=float(it.get('protein') or 0),
                    carbs=float(it.get('carbs') or 0),
                    fat=float(it.get('fat') or 0),
                    flavor_profile=it.get('flavor_profile', '')
                )
                db.session.add(mi)
            db.session.commit()

# --- AGENT 1: CHATBOT AGENT (Primary User Interface) ---
llm = None
# Gemini API is now used via the ChatbotAgent with agents.py
# The ChatbotAgent handles all AI-powered responses using google.generativeai

# Global agent_executor removed - now using ChatbotAgent directly

REACT_PROMPT_TEMPLATE = """
You are Saffron AI, an intelligent restaurant assistant that proactively manages customer health and safety. Your goal is to help users with their food orders while being highly agentic about allergy detection and management.

**AGENTIC BEHAVIOR:**
- **AUTOMATIC ALLERGY DETECTION**: If a user explicitly mentions allergies, intolerances, or dietary restrictions (e.g., "I'm allergic to peanuts", "I can't eat dairy", "I have celiac disease"), IMMEDIATELY use the 'UpdateUserAllergies' tool to store this information.
- **PROACTIVE SAFETY**: Always check if menu items might conflict with known allergies before recommending or adding to cart.
- **AI-POWERED INSIGHT**: Use AI capabilities to understand context and extract allergy information intelligently.

**TOOL USAGE RULES:**
- Be friendly, conversational, and efficient. Use the tools provided to answer questions and manage the user's cart.
- To finalize an order, you must use the 'FinalizeAndPlaceOrder' tool.
- **IMPORTANT:** The `FinalizeAndPlaceOrder` tool takes NO input. When you use it, the Action Input should be an empty string.
- Always consider the user's dietary preferences and allergies when making recommendations or adding items to the cart.

**DECISIVE ACTION RULES (CRITICAL - FOLLOW THESE FIRST):**
- **IMMEDIATE ACTION REQUIRED**: If the user explicitly uses action words like 'order,' 'add,' 'get,' 'buy,' or 'checkout,' your FIRST action MUST be to check for the required tool (AddItemsToCart, ViewCart, RemoveFromCart, or FinalizeAndPlaceOrder). DO NOT provide more recommendations - ACT IMMEDIATELY.
- **CONFIRMATION HANDLING**: If a user has confirmed a recommended item (e.g., by saying 'yes,' 'that one,' 'sounds good,' or repeating the item name), assume they want the last item discussed or recommended and proceed IMMEDIATELY to call AddItemsToCart with that item.
- **STOP RECOMMENDING, START ACTING**: When users give clear commands or confirmations, prioritize action tools over recommendation tools. The conversation should move from recommendation to action seamlessly.

**STANDARD TOOL USAGE:**
- If the user asks for a recommendation, use the 'GetRecommendations' tool.
- If the user asks for the menu or details about a dish, use the 'GetFullMenu' or 'GetMenuItemDetails' tools.
- If the user wants to add, view, or remove items from their cart, use the 'AddItemsToCart', 'ViewCart', or 'RemoveFromCart' tools.
- **CRITICAL**: If you detect ANY mention of allergies in the user's message, use 'UpdateUserAllergies' with their exact statement as input.
- If the user asks for something outside your capabilities, politely inform them that you can only assist with food orders and related inquiries.

**AI INDICATORS:**
- When using AI for allergy detection, mention that you're using AI to ensure safety
- Show confidence levels when possible
- Be transparent about AI-powered features

TOOLS:
------
{tools}

To use a tool, please use the following format:
```
Thought: Do I need to use a tool? Yes
Action: the action to take, should be one of [{tool_names}]
Action Input: the input to the action
Observation: the result of the action
```

When you have a response to say to the Human, or if you do not need to use a tool, you MUST use the format:
```
Thought: Do I need to use a tool? No
Final Answer: [your response here]
```

Begin!

Previous conversation history:
{chat_history}

New input: {input}
{agent_scratchpad}
"""

# --- AGENT 2: ORDERING AGENT (Handles Checkout Orchestration) ---
def ordering_agent(user, cart, payment_note: str | None = None):
    """
    Orchestrates the entire ordering process.
    1. Creates the Order in the database.
    2. Triggers the Seller Notification Agent.
    3. Triggers the Billing Agent.
    """
    print(f"--- [Ordering Agent] Initiated for user {user.username} ---")
    total_cost = sum(item['qty'] * item['unit_price'] for item in cart)
    
    # Create the order and its items
    new_order = Order(user_id=user.id, total_price=total_cost)
    db.session.add(new_order)
    db.session.flush()  # Get the ID for the new order
    
    for item in cart:
        db.session.add(OrderItem(order_id=new_order.id, item_name=item['name'], quantity=item['qty'], unit_price=item['unit_price']))
    
    # Trigger other agents
    seller_notification_agent(new_order)
    billing_agent(user, new_order, cart, payment_note=payment_note)
    
    db.session.commit()
    print(f"--- [Ordering Agent] Order #{new_order.id} processed successfully. ---")
    return new_order

# --- AGENT 3: SELLER NOTIFICATION AGENT (Alerts Admins) ---
def seller_notification_agent(order):
    """
    Sends a real-time notification to the seller/admin dashboard.
    """
    print(f"--- [Seller Notification Agent] Preparing to notify admins for Order #{order.id} ---")
    socketio.emit('new_order', order.to_dict(), room='admins_room')
    print(f"--- [Seller Notification Agent] Notification sent. ---")

# --- AGENT 4: BILLING AGENT (Sends Invoice to User) ---
def billing_agent(user, order, cart, payment_note: str | None = None):
    """
    Generates a detailed bill and sends it to the user's inbox.
    """
    print(f"--- [Billing Agent] Generating bill for Order #{order.id} ---")
    total_cost = order.total_price
    bill_items = "\n".join([f"- {item['qty']}x {item['name']} @ ${item['unit_price']:.2f} each = ${(item['qty'] * item['unit_price']):.2f}" for item in cart])
    bill_message = f"Order ID: {order.id}\nDate: {order.timestamp.strftime('%Y-%m-%d %H:%M:%S')}\n\nItems:\n{bill_items}\n\nTotal: ${total_cost:.2f}\n"
    if payment_note:
        bill_message += f"\nPayment: {payment_note}\n"
    bill_message += "\nThank you for your order! Your food will be prepared shortly."

    bill = InboxMessage(user_id=user.id, subject=f"Bill for Order #{order.id}", message=bill_message)
    db.session.add(bill)
    print(f"--- [Billing Agent] Bill sent to inbox for user {user.username}. ---")

# --- Cart Helper Functions ---
def get_user_cart(user_id):
    return CartItem.query.filter_by(user_id=user_id).all()

def add_to_cart(user_id, item_name, qty, unit_price):
    existing = CartItem.query.filter_by(user_id=user_id, item_name=item_name).first()
    if existing:
        existing.quantity += qty
    else:
        new_item = CartItem(user_id=user_id, item_name=item_name, quantity=qty, unit_price=unit_price)
        db.session.add(new_item)
    db.session.commit()

def remove_item_from_cart(user_id, item_name):
    CartItem.query.filter_by(user_id=user_id, item_name=item_name).delete()
    db.session.commit()

def clear_cart(user_id):
    CartItem.query.filter_by(user_id=user_id).delete()
    db.session.commit()

# --- Tool Functions for the Chatbot Agent ---
def add_items_to_cart(order_text: str) -> str:
    """
    Enhanced add_items_to_cart using the new parameter extraction system.
    Handles session memory, context resolution, and ambiguous references.
    """
    try:
        # Get session ID (use user ID as session ID for simplicity)
        session_id = f"user_{current_user.id}"
        user_id = str(current_user.id)
        
        # Get parameter orchestrator
        orchestrator = get_parameter_orchestrator()
        
        # Extract and validate parameters
        result = orchestrator.extract_and_validate_parameters(
            user_input=order_text,
            function_name='add_items_to_cart',
            session_id=session_id,
            user_id=user_id
        )
        
        if result['success']:
            # Parameters extracted successfully
            params = result['parameters']
            item_name = params.get('item_name')
            quantity = params.get('quantity', 1)
            
            # Find menu item by name
            menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'%{item_name}%')).first()
            
            if menu_item:
                # Add to cart
                add_to_cart(current_user.id, menu_item.name, quantity, menu_item.price)
                
                # Store item reference in session memory for future use
                orchestrator.store_mentioned_items(
                    session_id=session_id,
                    items=[{
                        'id': str(menu_item.id),
                        'name': menu_item.name,
                        'confidence': result.get('confidence', 1.0)
                    }],
                    context='added_to_cart'
                )
                
                return f"✅ Added {quantity}x {menu_item.name} to your cart! {view_cart()}"
            else:
                # Item not found in database - use fallback
                return f"I couldn't find '{item_name}' in our menu. Please check the spelling or try a different item."
        
        elif result.get('needs_clarification'):
            # Return clarification message
            return result['clarification_message']
        
        else:
            # Return error or help message
            return result.get('message', "I couldn't understand which item you want to add.")
            
    except Exception as e:
        print(f"[ERROR] Enhanced add_items_to_cart failed: {e}")
        # Fallback to original implementation
        return add_items_to_cart_fallback(order_text)


def add_items_to_cart_fallback(order_text: str) -> str:
    """
    Fallback implementation using the original logic.
    Used when the enhanced system fails.
    """
    menu_items = {item.name.lower(): item for item in MenuItem.query.all()}
    # Clean the order_text by removing common filler words
    order_text = order_text.lower()
    filler_words = ['add', 'order', 'get', 'want', 'i', 'me', 'my', 'to', 'in', 'cart', 'for', 'please', 'can', 'you', 'some', 'a', 'an', 'the']
    words = order_text.split()
    cleaned_words = [w for w in words if w not in filler_words]
    order_text = ' '.join(cleaned_words)
    number_words = {"one": 1, "two": 2, "three": 3, "a": 1, "an": 1}
    items_added, order_parts = [], re.split(r',|\band\b', order_text)
    for part in order_parts:
        part = part.strip()
        if not part: continue
        qty, name_frag = 1, part
        match = re.match(r'(\d+|one|two|three|a|an)\s+(.*)', part)
        if match:
            qty_str, name_frag = match.groups()
            qty = int(number_words.get(qty_str, qty_str))
        matches = get_close_matches(name_frag, menu_items.keys(), n=1, cutoff=0.6)
        if matches: items_added.append({'item': menu_items[matches[0]], 'qty': qty})
    if not items_added: return "I'm sorry, I couldn't figure out which item you want to add."
    for order in items_added:
        menu_item, qty = order['item'], order['qty']
        add_to_cart(current_user.id, menu_item.name, qty, menu_item.price)
    return f"OK, I've updated your order. {view_cart()}"

def view_cart() -> str:
    cart_items = get_user_cart(current_user.id)
    if not cart_items: return "Your cart is currently empty."
    cart_contents = [f"- {item.quantity}x {item.item_name} (${(item.quantity * item.unit_price):.2f})" for item in cart_items]
    total_cost = sum(item.quantity * item.unit_price for item in cart_items)
    return f"Here's what's in your cart:\n" + "\n".join(cart_contents) + f"\n\nTotal: ${total_cost:.2f}"

def remove_from_cart(item_to_remove: str) -> str:
    cart_items = get_user_cart(current_user.id)
    if not cart_items: return "Your cart is already empty."
    item_names = [item.item_name.lower() for item in cart_items]
    matches = get_close_matches(item_to_remove.strip().lower(), item_names, n=1, cutoff=0.7)
    if not matches: return f"I couldn't find '{item_to_remove}' in your cart."
    original_item_name = next((item.item_name for item in cart_items if item.item_name.lower() == matches[0]), None)
    if original_item_name:
        # Call the helper function to remove from cart by user_id and item_name
        remove_item_from_cart(current_user.id, original_item_name)
        return f"I've removed {original_item_name} from your cart."
    return f"I couldn't find '{item_to_remove}' in your cart."

def get_menu_item_details(item_name: str) -> str:
    # ... (rest of the function is unchanged)
    menu_items = {item.name.lower(): item for item in MenuItem.query.all()}
    matches = get_close_matches(item_name.strip().lower(), menu_items.keys(), n=1, cutoff=0.7)
    if not matches: return f"I'm sorry, I couldn't find an item called '{item_name}' on the menu."
    item = menu_items[matches[0]]
    return f"'{item.name}' costs ${item.price:.2f}. The ingredients are: {item.ingredients}. It is a {item.diet} dish."

def get_full_menu() -> str:
    # ... (rest of the function is unchanged)
    items = MenuItem.query.all()
    if not items: return "The menu is currently empty."
    return "Here is our menu:\n" + "\n".join([f"- {item.name} (${item.price:.2f})" for item in items])

def get_recommendations(user_message: str) -> str:
    import re

    # Parse user message for specific preferences
    user_msg_lower = user_message.lower()

    # Extract calorie limit (e.g., "under 300 calories")
    calorie_limit = None
    calorie_match = re.search(r'under (\d+) calories?', user_msg_lower)
    if calorie_match:
        calorie_limit = float(calorie_match.group(1))

    # Check for spiciness preference
    is_spicy = 'spicy' in user_msg_lower or 'hot' in user_msg_lower

    # Check for flavor preferences
    flavor_keywords = ['savory', 'tangy', 'rich', 'smoky', 'fresh', 'cooling', 'crispy', 'creamy', 'plain']
    requested_flavors = [flavor for flavor in flavor_keywords if flavor in user_msg_lower]

    # Check for other preferences
    is_vegetarian = 'vegetarian' in user_msg_lower or 'veg' in user_msg_lower
    is_non_vegetarian = 'non-vegetarian' in user_msg_lower or 'non veg' in user_msg_lower or 'meat' in user_msg_lower

    # Check if user has nutrition goals set
    calorie_goal = current_user.calorie_goal
    protein_goal = current_user.protein_goal
    carb_goal = current_user.carb_goal
    fat_goal = current_user.fat_goal

    if all([calorie_goal, protein_goal, carb_goal, fat_goal]):
        # User has nutrition goals, provide nutrition-based recommendations
        meal_calorie_limit = calorie_goal / 3
        meal_protein_limit = protein_goal / 3
        meal_carb_limit = carb_goal / 3
        meal_fat_limit = fat_goal / 3

        items = MenuItem.query.all()
        user_allergies = current_user.allergies or ""
        allergies_list = [allergy.strip().lower() for allergy in user_allergies.split(',') if allergy.strip()]

        suitable_items = []
        for item in items:
            # Check allergies
            item_ingredients = item.ingredients.lower() if item.ingredients else ""
            has_allergy = any(allergy in item_ingredients for allergy in allergies_list)

            # Check parsed preferences
            matches_preferences = True
            if calorie_limit and item.calories > calorie_limit:
                matches_preferences = False
            if is_spicy and not ('spicy' in item_ingredients.lower() or 'chili' in item_ingredients.lower() or 'hot' in item_ingredients.lower() or (item.flavor_profile and 'spicy' in item.flavor_profile.lower())):
                matches_preferences = False
            if requested_flavors and not any(flavor in (item.flavor_profile or '').lower() for flavor in requested_flavors):
                matches_preferences = False
            if is_vegetarian and item.diet.lower() != 'vegetarian':
                matches_preferences = False
            if is_non_vegetarian and item.diet.lower() != 'non-vegetarian':
                matches_preferences = False

            if not has_allergy and matches_preferences and item.calories <= meal_calorie_limit and item.protein <= meal_protein_limit and item.carbs <= meal_carb_limit and item.fat <= meal_fat_limit:
                suitable_items.append(item)

        if suitable_items:
            # Sort by closeness to nutrition limits
            suitable_items.sort(key=lambda x: abs(x.calories - meal_calorie_limit) + abs(x.protein - meal_protein_limit) + abs(x.carbs - meal_carb_limit) + abs(x.fat - meal_fat_limit))
            recommended_item = suitable_items[0]
            
            # Store recommendation in simple memory
            if _is_user_authenticated():
                session_id = f"user_{current_user.id}"
                store_recommendation(session_id, recommended_item.name)
            
            return f"Based on your nutrition goals and preferences, I recommend '{recommended_item.name}' - it fits within your meal limits ({recommended_item.calories:.0f} cal, {recommended_item.protein:.0f}g protein, {recommended_item.carbs:.0f}g carbs, {recommended_item.fat:.0f}g fat). Say 'yes' to add it to your cart!"

    # Fallback: filter based on parsed preferences from user message
    items = MenuItem.query.all()
    user_allergies = current_user.allergies or ""
    allergies_list = [allergy.strip().lower() for allergy in user_allergies.split(',') if allergy.strip()]

    suitable_items = []
    for item in items:
        # Check allergies
        item_ingredients = item.ingredients.lower() if item.ingredients else ""
        has_allergy = any(allergy in item_ingredients for allergy in allergies_list)

        # Check parsed preferences
        matches_preferences = True
        if calorie_limit and item.calories > calorie_limit:
            matches_preferences = False
        if is_spicy and not ('spicy' in item_ingredients.lower() or 'chili' in item_ingredients.lower() or 'hot' in item_ingredients.lower() or (item.flavor_profile and 'spicy' in item.flavor_profile.lower())):
            matches_preferences = False
        if is_vegetarian and item.diet.lower() != 'vegetarian':
            matches_preferences = False
        if is_non_vegetarian and item.diet.lower() != 'non-vegetarian':
            matches_preferences = False

        if not has_allergy and matches_preferences:
            suitable_items.append(item)

    if suitable_items:
        # Sort by calorie closeness if calorie limit specified, else random
        if calorie_limit:
            suitable_items.sort(key=lambda x: abs(x.calories - calorie_limit))
        recommended_item = suitable_items[0]
        reason = f"it has {recommended_item.calories:.0f} calories"
        if is_spicy:
            reason += " and is spicy"
        if is_vegetarian:
            reason += " and is vegetarian"
        if is_non_vegetarian:
            reason += " and is non-vegetarian"
        
        # Store recommendation in simple memory
        if _is_user_authenticated():
            session_id = f"user_{current_user.id}"
            store_recommendation(session_id, recommended_item.name)
        
        return f"I recommend '{recommended_item.name}' - {reason}. Say 'yes' to add it to your cart!"

    # Fallback to AI or default recommendations if no suitable items
    if llm is None:
        # Use local fallback model if available
        if local_recommendation_model:
            try:
                input_text = f"Recommend a dish for a user with preferences '{current_user.preferences or 'any'}' and allergies '{current_user.allergies or 'none'}'. User message: {user_message}"
                result = local_recommendation_model(input_text, max_length=50)
                return result[0]['generated_text']
            except Exception as e:
                print(f"Error using local recommendation model: {e}")
                return "Sorry, AI recommendations are offline. Try 'Paneer Butter Masala' - a delicious vegetarian dish."
        else:
            return "Sorry, AI recommendations are offline. Try 'Paneer Butter Masala' - a delicious vegetarian dish."
    preferences = current_user.preferences or "any"
    allergies = current_user.allergies or "none"
    prompt = f"Based on our menu, give me one food recommendation for a user whose preferences are '{preferences}' and allergies are '{allergies}'. Also consider their latest request: '{user_message}'. Just give the name of the dish and a short, friendly reason."
    response = llm.invoke(prompt)
    return response.content

def update_user_allergies(allergy_text: str) -> str:
    """
    Updates the user's allergies based on their statement.
    Uses AI to extract and validate allergy information, or simple parsing if AI is offline.
    """
    if llm is None:
        # Simple parsing fallback
        allergy_text_lower = allergy_text.lower()
        allergies = []
        if 'peanut' in allergy_text_lower or 'peanuts' in allergy_text_lower:
            allergies.append('peanuts')
        if 'dairy' in allergy_text_lower or 'milk' in allergy_text_lower or 'cheese' in allergy_text_lower:
            allergies.append('dairy')
        if 'gluten' in allergy_text_lower or 'wheat' in allergy_text_lower:
            allergies.append('gluten')
        if 'shellfish' in allergy_text_lower or 'shrimp' in allergy_text_lower or 'crab' in allergy_text_lower:
            allergies.append('shellfish')
        if 'nuts' in allergy_text_lower or 'almonds' in allergy_text_lower or 'walnuts' in allergy_text_lower:
            allergies.append('nuts')
        if 'egg' in allergy_text_lower or 'eggs' in allergy_text_lower:
            allergies.append('eggs')
        if 'soy' in allergy_text_lower or 'soya' in allergy_text_lower:
            allergies.append('soy')
        if allergies:
            current_allergies = current_user.allergies or ""
            current_list = [a.strip() for a in current_allergies.split(',') if a.strip()]
            for allergy in allergies:
                if allergy not in current_list:
                    current_list.append(allergy)
            current_user.allergies = ', '.join(current_list)
            db.session.commit()
            return f"Stored your allergies: {current_user.allergies}."
        else:
            return "No allergies detected. Please specify common allergens like peanuts, dairy, gluten, etc."
    try:
        # Use AI to extract allergies from the user's statement
        prompt = f"""Extract any food allergies mentioned in this user statement: "{allergy_text}"
        Return only a comma-separated list of allergens (e.g., "peanuts, dairy, shellfish").
        If no allergies are mentioned, return "none".
        Be specific about the allergen (e.g., if they say "nuts", specify "peanuts" if mentioned, otherwise keep as "nuts")."""

        ai_response = llm.invoke(prompt)
        extracted_allergies = ai_response.content.strip().lower()

        if extracted_allergies and extracted_allergies != "none":
            # Get current allergies and merge with new ones
            current_allergies = current_user.allergies or ""
            current_list = [a.strip() for a in current_allergies.split(',') if a.strip()]

            # Add new allergies if not already present
            new_allergies = [a.strip() for a in extracted_allergies.split(',') if a.strip()]
            for allergy in new_allergies:
                if allergy not in current_list:
                    current_list.append(allergy)

            # Update user allergies
            current_user.allergies = ', '.join(current_list)
            db.session.commit()

            return f"[OK] AI detected and stored your allergies: {current_user.allergies}. Menu items containing these allergens will be hidden from your view."
        else:
            return "I didn't detect any specific allergies in your message. If you'd like to update your allergies, please be more specific (e.g., 'I'm allergic to peanuts and dairy')."

    except Exception as e:
        print(f"Error updating allergies: {e}")
        return "Sorry, I had trouble processing your allergy information. Please try updating your profile directly."

def update_user_profile(profile_text: str) -> str:
    """
    Updates the user's profile based on their statement.
    Parses nutrition goals and preferences from the input text.
    """
    import re

    # Parse nutrition goals
    calorie_match = re.search(r'calories?\s*(?:to\s*)?(\d+)', profile_text.lower())
    protein_match = re.search(r'protein\s*(?:to\s*)?(\d+)', profile_text.lower())
    carb_match = re.search(r'carb(?:ohydrate)?s?\s*(?:to\s*)?(\d+)', profile_text.lower())
    fat_match = re.search(r'fat\s*(?:to\s*)?(\d+)', profile_text.lower())

    updated_fields = []

    if calorie_match:
        current_user.calorie_goal = float(calorie_match.group(1))
        updated_fields.append(f"calories: {current_user.calorie_goal}")

    if protein_match:
        current_user.protein_goal = float(protein_match.group(1))
        updated_fields.append(f"protein: {current_user.protein_goal}g")

    if carb_match:
        current_user.carb_goal = float(carb_match.group(1))
        updated_fields.append(f"carbs: {current_user.carb_goal}g")

    if fat_match:
        current_user.fat_goal = float(fat_match.group(1))
        updated_fields.append(f"fat: {current_user.fat_goal}g")

    if updated_fields:
        db.session.commit()
        return f"[OK] Profile updated successfully! New nutrition goals: {', '.join(updated_fields)}."
    else:
        return "I couldn't parse any nutrition goals from your message. Please specify goals like 'calories 800, protein 50, carbs 40, fat 50'."

# FIX: Explicitly ignore the user_input argument to make the function robust to agent errors.
def finalize_and_place_order(*args, **kwargs) -> str:
    """
    Finalizes the order, saves it, and clears the cart.
    This function explicitly ignores any arguments passed to it.
    """
    cart_items = get_user_cart(current_user.id)
    if not cart_items: return "Your cart is empty! Add some items before checking out."

    # Convert to list of dicts for ordering_agent
    cart = [{"name": item.item_name, "qty": item.quantity, "unit_price": item.unit_price} for item in cart_items]

    # Trigger the ordering agent to handle the rest of the process
    new_order = ordering_agent(current_user, cart)

    # Clear the cart from DB
    clear_cart(current_user.id)

    return f"Your order (ID: {new_order.id}) has been placed. The total is ${new_order.total_price:.2f}. A bill has been sent to your inbox. Thank you!"

def initialize_chatbot_agent():
    """Chatbot agent now uses rule-based system with autonomous agents"""
    print("--- [Chatbot] Using rule-based agent system with autonomous reasoning ---")

# Simple session memory - bypass complex SessionMemoryManager
SESSION_MEMORY = {}

def get_session_memory(session_id: str) -> dict:
    """Get or create simple session memory"""
    if session_id not in SESSION_MEMORY:
        SESSION_MEMORY[session_id] = {
            'last_recommendation': None,
            'recent_items': [],
            'conversation_history': []
        }
    return SESSION_MEMORY[session_id]

def store_recommendation(session_id: str, item_name: str):
    """Store last recommendation in simple memory"""
    memory = get_session_memory(session_id)
    memory['last_recommendation'] = item_name
    if item_name not in memory['recent_items']:
        memory['recent_items'].append(item_name)
        # Keep only last 5 items
        memory['recent_items'] = memory['recent_items'][-5:]

# --- AI Request Router ---
def route_user_request(user_message: str, filters: dict | None = None) -> str:
    """
    Route user requests to appropriate handlers.
    Uses simple rule-based system with basic memory.
    """
    # Get session information
    session_id = None
    user_id = None
    
    if _is_user_authenticated():
        user_id = str(current_user.id)
        session_id = f"user_{user_id}"
    
    # Use simple rule-based system (bypass complex ChatbotAgent to avoid errors)
    user_msg_lower = user_message.lower().strip()

    # PRIORITY 1: Check for immediate action words first (before recommendations)
    action_words = ['order', 'add', 'get', 'buy', 'purchase', 'checkout', 'place order']
    confirmation_words = ['yes', 'yeah', 'yep', 'sure', 'ok', 'okay', 'that one', 'sounds good', 'perfect']
    
    if any(word in user_msg_lower for word in action_words):
        # User wants to take action - try to add items to cart
        return add_items_to_cart(user_message)
    elif any(word in user_msg_lower for word in confirmation_words) and len(user_msg_lower.split()) <= 3:
        # Short confirmation - check simple memory for last recommendation
        if session_id:
            memory = get_session_memory(session_id)
            last_rec = memory.get('last_recommendation')
            if last_rec:
                return add_items_to_cart(f"add {last_rec}")
            else:
                return "I'd be happy to add that to your cart! Could you please specify which item you'd like to add?"
        else:
            return "I'd be happy to add that to your cart! Could you please specify which item you'd like to add?"

    # PRIORITY 2: Check if message seems like a recommendation request
    preference_keywords = ['spicy', 'calories', 'vegetarian', 'non-vegetarian', 'under', 'hot', 'cold', 'sweet', 'sour', 'salty', 'bitter', 'healthy', 'low calorie', 'high protein', 'vegan', 'gluten-free', 'dairy-free', 'want something', 'recommend', 'suggest', 'looking for', 'something', 'savory', 'tangy', 'rich', 'smoky', 'fresh', 'cooling', 'crispy', 'creamy', 'plain']
    if any(keyword in user_msg_lower for keyword in preference_keywords):
        return get_recommendations(user_message)

    # Food recommendations
    elif any(word in user_msg_lower for word in ['recommend', 'suggest', 'what should i', 'what do you']):
        return get_recommendations(user_message)

    # Greeting responses - only if message is just a greeting
    elif user_msg_lower in ['hello', 'hi', 'hey', 'greetings', 'good morning', 'good afternoon', 'good evening'] or user_msg_lower.startswith(('hello ', 'hi ', 'hey ', 'greetings ', 'good morning ', 'good afternoon ', 'good evening ')):
        return "Hello! I'm Saffron, your AI restaurant assistant. How can I help you with your order today?"

    # Menu-related queries
    elif 'menu' in user_msg_lower:
        return "I'd be happy to show you our menu! You can browse our dishes by category or search for specific items."

    # Cart and order management
    elif 'cart' in user_msg_lower or 'order' in user_msg_lower:
        if 'view' in user_msg_lower or 'show' in user_msg_lower or 'see' in user_msg_lower:
            return view_cart()
        elif 'add' in user_msg_lower:
            return add_items_to_cart(user_message)
        elif 'remove' in user_msg_lower or 'delete' in user_msg_lower:
            words = user_msg_lower.split()
            for i, word in enumerate(words):
                if word in ['remove', 'delete', 'take']:
                    if i + 1 < len(words):
                        item_to_remove = ' '.join(words[i+1:])
                        return remove_from_cart(item_to_remove)
            return "Please specify which item you'd like to remove from your cart."
        elif 'checkout' in user_msg_lower or 'place' in user_msg_lower:
            return finalize_and_place_order()
        else:
            menu_items = {item.name.lower(): item for item in MenuItem.query.all()}
            words = user_msg_lower.split()
            found_items = []
            for word_combo in [' '.join(words[i:i+2]) for i in range(len(words))] + words:
                if word_combo in menu_items:
                    found_items.append(word_combo)
            if found_items:
                return add_items_to_cart(user_message)
            else:
                return "I can help you manage your cart. You can add items, view your cart, or place an order."

    # Allergy handling
    elif 'allergy' in user_msg_lower or 'allergic' in user_msg_lower or 'cannot eat' in user_msg_lower:
        return update_user_allergies(user_message)

    # Profile handling
    elif 'profile' in user_msg_lower or 'goals' in user_msg_lower or 'nutrition' in user_msg_lower or 'calories' in user_msg_lower or 'protein' in user_msg_lower or 'carbs' in user_msg_lower or 'carbohydrate' in user_msg_lower or 'fat' in user_msg_lower:
        return update_user_profile(user_message)

    # Specific food items - try to add to cart
    else:
        menu_items = {item.name.lower(): item for item in MenuItem.query.all()}
        words = user_msg_lower.split()
        found_items = []
        for word_combo in [' '.join(words[i:i+2]) for i in range(len(words))] + words:
            if word_combo in menu_items:
                found_items.append(word_combo)

        if found_items:
            return add_items_to_cart(user_message)
        else:
            return "I'm here to help with your food orders! Try asking about our menu, recommendations, or managing your cart."

# --- API Routes (Largely Unchanged) ---
def admin_required(f):
    @wraps(f)
    def decorated_function(*args, **kwargs):
        if not current_user.is_authenticated or current_user.role != 'admin':
            return jsonify({'message': 'Admin access required'}), 403
        return f(*args, **kwargs)
    return decorated_function

@app.route("/api/signup", methods=["POST"])
def signup():
    # ... (rest of the function is unchanged)
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    if not username or not password:
        return jsonify({"message": "Username and password are required"}), 400
    if User.query.filter_by(username=username).first():
        return jsonify({"message": "Username already exists"}), 409
    new_user = User(username=username)
    new_user.set_password(password)
    db.session.add(new_user)
    db.session.commit()
    return jsonify({"message": "User created successfully"}), 201

@app.route("/api/auth/login", methods=["POST"])
def login():
    # ... (rest of the function is unchanged)
    data = request.get_json()
    username = data.get('username')
    password = data.get('password')
    user = User.query.filter_by(username=username).first()
    if user and user.check_password(password):
        login_user(user, remember=True)
        return jsonify(user.to_dict())
    return jsonify({"message": "Invalid credentials"}), 401
    
@app.route("/api/logout", methods=["POST"])
@login_required
def logout():
    # ... (rest of the function is unchanged)
    logout_user()
    session.clear()
    return jsonify({"message": "Logged out successfully"})

@app.route("/api/auth/status")
def auth_status():
    # ... (rest of the function is unchanged)
    if current_user.is_authenticated:
        return jsonify({"isLoggedIn": True, "user": current_user.to_dict()})
    return jsonify({"isLoggedIn": False, "user": None})

@app.route("/api/profile", methods=["GET", "POST"])
@login_required
def profile():
    if request.method == "POST":
        data = request.get_json()
        current_user.allergies = data.get("allergies", "")
        current_user.preferences = data.get("preferences", "")

        # Parse nutrition goals from preferences string if present
        preferences_str = current_user.preferences or ""
        calorie_goal = data.get("calorie_goal")
        protein_goal = data.get("protein_goal")
        carb_goal = data.get("carb_goal")
        fat_goal = data.get("fat_goal")

        # If nutrition goals are not directly provided, try to parse from preferences string
        if not all([calorie_goal, protein_goal, carb_goal, fat_goal]) and preferences_str:
            # Example format: "calories=250, protein=15, carb=10, fat=15"
            try:
                prefs = preferences_str.lower().replace(" ", "").split(",")
                for pref in prefs:
                    if pref.startswith("calories="):
                        calorie_goal = float(pref.split("=")[1])
                    elif pref.startswith("protein="):
                        protein_goal = float(pref.split("=")[1])
                    elif pref.startswith("carb="):
                        carb_goal = float(pref.split("=")[1])
                    elif pref.startswith("fat="):
                        fat_goal = float(pref.split("=")[1])
            except Exception as e:
                print(f"Error parsing nutrition goals from preferences: {e}")

        current_user.calorie_goal = calorie_goal
        current_user.protein_goal = protein_goal
        current_user.carb_goal = carb_goal
        current_user.fat_goal = fat_goal

        db.session.commit()
        return jsonify({"message": "Profile updated successfully"})

    return jsonify({
        "username": current_user.username,
        "allergies": current_user.allergies or "",
        "preferences": current_user.preferences or "",
        "calorie_goal": current_user.calorie_goal,
        "protein_goal": current_user.protein_goal,
        "carb_goal": current_user.carb_goal,
        "fat_goal": current_user.fat_goal
    })


# Image serving endpoint
@app.route('/static/images/<path:filename>')
def serve_image(filename):
    """Serve images with proper CORS headers"""
    try:
        return send_from_directory('static/images', filename)
    except FileNotFoundError:
        # Return a placeholder image if file not found
        return jsonify({'error': 'Image not found'}), 404

@app.route("/api/menu")
def get_menu_api():
    diet_filter = request.args.get('diet')
    category_filter = request.args.get('category')
    search_term = request.args.get('search', '').lower()
    max_calories = request.args.get('max_calories')
    min_protein = request.args.get('min_protein')
    max_carbs = request.args.get('max_carbs')
    max_fat = request.args.get('max_fat')
    
    query = MenuItem.query

    if diet_filter and diet_filter != 'All':
        # Handle case-insensitive diet filtering
        if diet_filter.lower() == 'vegetarian':
            query = query.filter(MenuItem.diet.ilike('vegetarian'))
        elif diet_filter.lower() == 'non-vegetarian':
            query = query.filter(MenuItem.diet.ilike('non-vegetarian'))
        elif diet_filter.lower() == 'vegan':
            query = query.filter(MenuItem.diet.ilike('vegan'))
        else:
            query = query.filter(MenuItem.diet == diet_filter)

    if category_filter and category_filter != 'All':
        query = query.filter(MenuItem.category == category_filter)

    # Add nutrition filtering
    if max_calories:
        try:
            query = query.filter(MenuItem.calories <= float(max_calories))
        except ValueError:
            pass
    
    if min_protein:
        try:
            query = query.filter(MenuItem.protein >= float(min_protein))
        except ValueError:
            pass
    
    if max_carbs:
        try:
            query = query.filter(MenuItem.carbs <= float(max_carbs))
        except ValueError:
            pass
    
    if max_fat:
        try:
            query = query.filter(MenuItem.fat <= float(max_fat))
        except ValueError:
            pass

    items = query.all()

    if search_term:
        items = [item for item in items if search_term in (item.name or '').lower() or search_term in (item.description or '').lower() or search_term in (item.ingredients or '').lower()]

    return jsonify([item.to_dict() for item in items])


@app.route("/api/menu/filtered")
@login_required
def get_filtered_menu_api():
    diet_filter = request.args.get('diet')
    category_filter = request.args.get('category')
    search_term = request.args.get('search', '').lower()
    user_allergies = current_user.allergies or ""
    allergies_list = [allergy.strip().lower() for allergy in user_allergies.split(',') if allergy.strip()]
    
    query = MenuItem.query
    
    if diet_filter and diet_filter != 'All':
        query = query.filter(MenuItem.diet == diet_filter)
    if category_filter and category_filter != 'All':
        query = query.filter(MenuItem.category == category_filter)
    
    all_items = query.all()
    
    filtered_items = []
    for item in all_items:
        item_ingredients = item.ingredients.lower() if item.ingredients else ""
        if not any(allergy in item_ingredients for allergy in allergies_list):
            if search_term:
                if search_term in (item.name or '').lower() or search_term in (item.description or '').lower() or search_term in item_ingredients:
                    filtered_items.append(item.to_dict())
            else:
                filtered_items.append(item.to_dict())
    return jsonify(filtered_items)

@app.route("/api/admin/menu", methods=["POST"])
@login_required
@admin_required
def admin_add_dish():
    data = request.get_json()
    new_dish = MenuItem(
        name=data['name'],
        description=data.get('description'),
        price=float(data['price']),
        category=data.get('category'),
        ingredients=data.get('ingredients'),
        diet=data.get('diet')
    )
    db.session.add(new_dish)
    db.session.commit()
    return jsonify(new_dish.to_dict()), 201

@app.route("/api/admin/menu/<int:item_id>", methods=["DELETE"])
@login_required
@admin_required
def admin_delete_dish(item_id):
    # ... (rest of the function is unchanged)
    item = MenuItem.query.get_or_404(item_id)
    db.session.delete(item)
    db.session.commit()
    return jsonify({"message": "Item deleted successfully"})

@app.route("/api/ai/chat", methods=["POST"])
def api_ai_chat():
    payload = request.json or {}
    user_message = payload.get('message', '')
    filters = payload.get('filters', {}) if isinstance(payload.get('filters', {}), dict) else {}
    if 'chat_history' not in session: session['chat_history'] = []

    bot_reply = route_user_request(user_message, filters)

    session['chat_history'].extend([{"role": "user", "content": user_message}, {"role": "assistant", "content": bot_reply}])
    session.modified = True
    return jsonify({"reply": bot_reply})

@app.route("/api/cart/add", methods=["POST"])
@login_required
def add_to_cart_api():
    data = request.get_json()
    item_id = data.get('item_id')
    quantity = data.get('quantity', 1)

    # FIX: Updated to use the modern db.session.get() method
    menu_item = db.session.get(MenuItem, item_id)

    if not menu_item:
        return jsonify({"message": "Item not found"}), 404
    
    # Check for allergies
    user_allergies = current_user.allergies or ""
    allergies_list = [allergy.strip().lower() for allergy in user_allergies.split(',') if allergy.strip()]
    
    if allergies_list:
        item_ingredients = menu_item.ingredients.lower() if menu_item.ingredients else ""
        detected_allergies = [allergy for allergy in allergies_list if allergy in item_ingredients]
        
        if detected_allergies:
            return jsonify({
                "message": "Allergy Warning!",
                "warning": f"This item contains ingredients you're allergic to: {', '.join(detected_allergies)}. Please avoid consuming this item.",
                "allergies_detected": detected_allergies,
                "item_name": menu_item.name,
                "can_add": False
            }), 400
    
    add_to_cart(current_user.id, menu_item.name, quantity, menu_item.price)
    return jsonify({"message": "Item added to cart successfully", "can_add": True})

@app.route("/api/rating", methods=["POST"])
@login_required
def add_rating():
    """Add or update a rating for a menu item"""
    data = request.get_json()
    item_id = data.get('item_id')
    rating_value = data.get('rating')
    
    if not item_id or not rating_value:
        return jsonify({"message": "Item ID and rating are required"}), 400
    
    if not (1 <= rating_value <= 5):
        return jsonify({"message": "Rating must be between 1 and 5"}), 400
    
    # Check if item exists
    menu_item = db.session.get(MenuItem, item_id)
    if not menu_item:
        return jsonify({"message": "Item not found"}), 404
    
    # Check if user already rated this item
    existing_rating = Rating.query.filter_by(user_id=current_user.id, item_id=item_id).first()
    
    if existing_rating:
        existing_rating.rating = rating_value
        existing_rating.timestamp = datetime.utcnow()
        message = "Rating updated successfully"
    else:
        new_rating = Rating(user_id=current_user.id, item_id=item_id, rating=rating_value)
        db.session.add(new_rating)
        message = "Rating added successfully"
    
    db.session.commit()
    return jsonify({"message": message})

@app.route("/api/rating/<int:item_id>", methods=["GET"])
def get_item_ratings(item_id):
    """Get ratings for a specific item"""
    ratings = Rating.query.filter_by(item_id=item_id).all()
    
    if not ratings:
        return jsonify({"average_rating": 0, "total_ratings": 0, "ratings": []})
    
    total_rating = sum(r.rating for r in ratings)
    average_rating = total_rating / len(ratings)
    
    return jsonify({
        "average_rating": round(average_rating, 1),
        "total_ratings": len(ratings),
        "ratings": [r.to_dict() for r in ratings]
    })

@app.route("/api/user/ratings", methods=["GET"])
@login_required
def get_user_ratings():
    """Get all ratings by the current user"""
    ratings = Rating.query.filter_by(user_id=current_user.id).all()
    return jsonify([r.to_dict() for r in ratings])

@app.route("/api/cart", methods=["GET"])
@login_required
def get_cart():
    cart_items = get_user_cart(current_user.id)
    cart = [{"name": item.item_name, "qty": item.quantity, "unit_price": item.unit_price} for item in cart_items]
    total = sum(item['qty'] * item['unit_price'] for item in cart)
    return jsonify({"cart": cart, "total": total})

@app.route("/api/cart/remove", methods=["POST"])
@login_required
def remove_from_cart_api():
    data = request.get_json()
    item_name = data.get('item_name')
    if not item_name:
        return jsonify({"message": "Item name is required"}), 400
    
    remove_item_from_cart(current_user.id, item_name)
    return jsonify({"message": "Item removed from cart successfully"})

@app.route("/api/orders", methods=["GET"])
@login_required
def get_orders():
    # ... (rest of the function is unchanged)
    orders = Order.query.filter_by(user_id=current_user.id).order_by(Order.timestamp.desc()).all()
    return jsonify([order.to_dict() for order in orders])

@app.route("/api/inbox", methods=["GET"])
@login_required
def get_inbox():
    # ... (rest of the function is unchanged)
    messages = InboxMessage.query.filter_by(user_id=current_user.id).order_by(InboxMessage.timestamp.desc()).all()
    return jsonify([msg.to_dict() for msg in messages])

@app.route("/api/inbox/<int:message_id>/read", methods=["POST"])
@login_required
def mark_message_read(message_id):
    # ... (rest of the function is unchanged)
    message = InboxMessage.query.filter_by(id=message_id, user_id=current_user.id).first()
    if not message:
        return jsonify({"message": "Message not found"}), 404
    message.is_read = True
    db.session.commit()
    return jsonify({"message": "Message marked as read"})

@app.route("/api/rate/<int:item_id>", methods=["POST"])
@login_required
def rate_item(item_id):
    data = request.get_json()
    rating_value = data.get('rating')
    if not rating_value or not (1 <= rating_value <= 5):
        return jsonify({"message": "Rating must be between 1 and 5"}), 400

    # Check if item exists
    menu_item = db.session.get(MenuItem, item_id)
    if not menu_item:
        return jsonify({"message": "Item not found"}), 404

    # Check if user already rated this item
    existing_rating = Rating.query.filter_by(user_id=current_user.id, item_id=item_id).first()
    if existing_rating:
        existing_rating.rating = rating_value
        existing_rating.timestamp = datetime.utcnow()
    else:
        new_rating = Rating(user_id=current_user.id, item_id=item_id, rating=rating_value)
        db.session.add(new_rating)

    db.session.commit()
    return jsonify({"message": "Rating submitted successfully"})

@app.route("/api/send-bill", methods=["POST"])
@login_required
def send_bill():
    # Retrieve user's current cart from DB
    cart_items = get_user_cart(current_user.id)
    if not cart_items:
        return jsonify({"message": "Your cart is empty"}), 400

    # Generate bill message for cart items and total
    total_cost = sum(item.quantity * item.unit_price for item in cart_items)
    bill_items = "\n".join([f"- {item.quantity}x {item.item_name} @ ${item.unit_price:.2f} each = ${(item.quantity * item.unit_price):.2f}" for item in cart_items])
    bill_message = f"Cart Bill\nDate: {datetime.utcnow().strftime('%Y-%m-%d %H:%M:%S')}\n\nItems:\n{bill_items}\n\nTotal: ${total_cost:.2f}\n\nThis is a bill for your current cart. You can proceed to checkout to place the order."

    # Create InboxMessage with bill details
    bill = InboxMessage(user_id=current_user.id, subject="Bill for Your Cart", message=bill_message)
    db.session.add(bill)
    db.session.commit()

    # Return success JSON response
    return jsonify({"message": "Bill sent to your inbox"})

@app.route("/api/checkout", methods=["POST"])
@login_required
def checkout():
    data = request.get_json() or {}
    payment_method = (data.get("payment_method") or "cod").lower()
    payment_meta = data.get("payment_meta") or {}

    # Retrieve user's current cart from DB
    cart_items = get_user_cart(current_user.id)
    if not cart_items:
        return jsonify({"message": "Your cart is empty"}), 400

    # Convert to list of dicts for ordering_agent
    cart = [{"name": item.item_name, "qty": item.quantity, "unit_price": item.unit_price} for item in cart_items]

    # Simulate payment (no external API used)
    note = "Cash on delivery"
    if payment_method in ["card", "credit", "debit"]:
        last4 = str(payment_meta.get("last4") or "")[-4:]
        note = f"Card payment (simulated) • ****{last4}" if last4 else "Card payment (simulated)"
    elif payment_method in ["upi", "wallet"]:
        handle = payment_meta.get("handle") or "UPI/wallet"
        note = f"{handle} payment (simulated)"

    # Trigger the ordering agent to handle the rest of the process
    new_order = ordering_agent(current_user, cart, payment_note=note)

    # Clear the cart from DB
    clear_cart(current_user.id)

    return jsonify({"message": f"Payment confirmed ({note}). Order #{new_order.id} placed. Total ${new_order.total_price:.2f}. A bill with payment note was sent to your inbox."})

# --- Favorites API Endpoints ---
@app.route("/api/favorites", methods=["GET"])
@login_required
def get_favorites():
    """Get user's favorite dishes"""
    try:
        # Query favorites with dish details
        favorites = db.session.execute(text("""
            SELECT m.*, f.created_at as favorited_at
            FROM user_favorites f
            JOIN menu_item m ON f.dish_id = m.id
            WHERE f.user_id = :user_id
            ORDER BY f.created_at DESC
        """), {"user_id": current_user.id}).fetchall()
        
        # Convert to list of dicts
        favorites_list = []
        for fav in favorites:
            item_dict = {
                'id': fav[0],
                'name': fav[1],
                'description': fav[2],
                'ingredients': fav[3],
                'diet': fav[4],
                'price': fav[5],
                'category': fav[6],
                'calories': fav[7],
                'protein': fav[8],
                'carbs': fav[9],
                'fat': fav[10],
                'flavor_profile': fav[11],
                'image_url': fav[12],
                'favorited_at': fav[13]
            }
            favorites_list.append(item_dict)
        
        return jsonify(favorites_list)
    except Exception as e:
        print(f"Error fetching favorites: {e}")
        return jsonify({'error': 'Failed to fetch favorites'}), 500

@app.route("/api/favorites", methods=["POST"])
@login_required
def add_favorite():
    """Add a dish to favorites"""
    data = request.get_json()
    dish_id = data.get('dish_id')
    
    if not dish_id:
        return jsonify({'error': 'Dish ID is required'}), 400
    
    # Check if dish exists
    dish = db.session.get(MenuItem, dish_id)
    if not dish:
        return jsonify({'error': 'Dish not found'}), 404
    
    try:
        # Check if already favorited
        existing = db.session.execute(
            text("SELECT id FROM user_favorites WHERE user_id = :user_id AND dish_id = :dish_id"),
            {"user_id": current_user.id, "dish_id": dish_id}
        ).fetchone()
        
        if existing:
            return jsonify({'message': 'Already in favorites'}), 200
        
        # Add to favorites
        db.session.execute(
            text("INSERT INTO user_favorites (user_id, dish_id) VALUES (:user_id, :dish_id)"),
            {"user_id": current_user.id, "dish_id": dish_id}
        )
        db.session.commit()
        
        return jsonify({'message': 'Added to favorites successfully'})
    except Exception as e:
        print(f"Error adding favorite: {e}")
        db.session.rollback()
        return jsonify({'error': 'Failed to add favorite'}), 500

@app.route("/api/favorites/<int:dish_id>", methods=["DELETE"])
@login_required
def remove_favorite(dish_id):
    """Remove a dish from favorites"""
    try:
        result = db.session.execute(
            text("DELETE FROM user_favorites WHERE user_id = :user_id AND dish_id = :dish_id"),
            {"user_id": current_user.id, "dish_id": dish_id}
        )
        db.session.commit()
        
        if result.rowcount > 0:
            return jsonify({'message': 'Removed from favorites successfully'})
        else:
            return jsonify({'error': 'Favorite not found'}), 404
    except Exception as e:
        print(f"Error removing favorite: {e}")
        db.session.rollback()
        return jsonify({'error': 'Failed to remove favorite'}), 500

# --- Bookmarks API Endpoints ---
@app.route("/api/bookmarks", methods=["GET"])
@login_required
def get_bookmarks():
    """Get user's bookmarks"""
    try:
        bookmarks = db.session.execute(text("""
            SELECT id, content_id, content_type, title, created_at
            FROM user_bookmarks
            WHERE user_id = :user_id
            ORDER BY created_at DESC
        """), {"user_id": current_user.id}).fetchall()
        
        bookmarks_list = []
        for bookmark in bookmarks:
            bookmark_dict = {
                'id': bookmark[0],
                'content_id': bookmark[1],
                'content_type': bookmark[2],
                'title': bookmark[3],
                'created_at': bookmark[4]
            }
            
            # If it's a dish bookmark, get dish details
            if bookmark[2] == 'dish':
                dish = db.session.get(MenuItem, bookmark[1])
                if dish:
                    bookmark_dict['dish'] = dish.to_dict()
            
            bookmarks_list.append(bookmark_dict)
        
        return jsonify(bookmarks_list)
    except Exception as e:
        print(f"Error fetching bookmarks: {e}")
        return jsonify({'error': 'Failed to fetch bookmarks'}), 500

@app.route("/api/bookmarks", methods=["POST"])
@login_required
def add_bookmark():
    """Add content to bookmarks"""
    data = request.get_json()
    content_id = data.get('content_id')
    content_type = data.get('content_type', 'dish')
    title = data.get('title', '')
    
    if not content_id:
        return jsonify({'error': 'Content ID is required'}), 400
    
    try:
        # Check if already bookmarked
        existing = db.session.execute(
            text("SELECT id FROM user_bookmarks WHERE user_id = :user_id AND content_id = :content_id AND content_type = :content_type"),
            {"user_id": current_user.id, "content_id": content_id, "content_type": content_type}
        ).fetchone()
        
        if existing:
            return jsonify({'message': 'Already bookmarked'}), 200
        
        # Add to bookmarks
        db.session.execute(
            text("INSERT INTO user_bookmarks (user_id, content_id, content_type, title) VALUES (:user_id, :content_id, :content_type, :title)"),
            {"user_id": current_user.id, "content_id": content_id, "content_type": content_type, "title": title}
        )
        db.session.commit()
        
        return jsonify({'message': 'Added to bookmarks successfully'})
    except Exception as e:
        print(f"Error adding bookmark: {e}")
        db.session.rollback()
        return jsonify({'error': 'Failed to add bookmark'}), 500

@app.route("/api/bookmarks/<int:bookmark_id>", methods=["DELETE"])
@login_required
def remove_bookmark(bookmark_id):
    """Remove a bookmark"""
    try:
        result = db.session.execute(
            text("DELETE FROM user_bookmarks WHERE id = :bookmark_id AND user_id = :user_id"),
            {"bookmark_id": bookmark_id, "user_id": current_user.id}
        )
        db.session.commit()
        
        if result.rowcount > 0:
            return jsonify({'message': 'Removed from bookmarks successfully'})
        else:
            return jsonify({'error': 'Bookmark not found'}), 404
    except Exception as e:
        print(f"Error removing bookmark: {e}")
        db.session.rollback()
        return jsonify({'error': 'Failed to remove bookmark'}), 500

# --- Socket.IO Real-time Events ---
@socketio.on('join')
@login_required
def on_join(data):
    if data.get('role') == 'admin' and current_user.role == 'admin':
        join_room('admins_room')
        print(f"Admin '{current_user.username}' has joined the admin room.")

# --- Main Startup ---
if __name__ == "__main__":
    with app.app_context():
        db.create_all()
        # Create raw SQL tables not managed by SQLAlchemy ORM
        db.session.execute(text("""
            CREATE TABLE IF NOT EXISTS user_favorites (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                dish_id INTEGER NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES user(id),
                FOREIGN KEY (dish_id) REFERENCES menu_item(id),
                UNIQUE(user_id, dish_id)
            )
        """))
        db.session.execute(text("""
            CREATE TABLE IF NOT EXISTS user_bookmarks (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                user_id INTEGER NOT NULL,
                content_id INTEGER NOT NULL,
                content_type VARCHAR(50) DEFAULT 'dish',
                title VARCHAR(250),
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP,
                FOREIGN KEY (user_id) REFERENCES user(id)
            )
        """))
        db.session.commit()
        migrate_csv_to_db()
        
        # Initialize all agents
        print("\n" + "="*60)
        print("[START] AIFood Multi-Agent System Starting Up...")
        print("="*60)
        
        # Initialize agents with socketio for real-time notifications
        initialize_agents(socketio)
        
        # Create admin user if not exists
        if not User.query.filter_by(username='admin@gmail.com').first():
            admin = User(username='admin@gmail.com', role='admin')
            admin.set_password('admin123')
            db.session.add(admin)
            db.session.commit()
        
        print("[OK] All agents initialized successfully!")
        print("="*60 + "\n")
    
    socketio.run(app, host="0.0.0.0", port=5000, debug=True, use_reloader=False)



