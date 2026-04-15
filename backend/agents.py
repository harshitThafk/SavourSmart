"""
Multi-Agent AI System for AIFood Restaurant
============================================
Agents work autonomously with their own reasoning to provide intelligent food recommendations,
allergy management, order processing, and customer service.

Agents in this system:
1. CHATBOT_AGENT - Main conversational interface with agentic allergy detection
2. RECOMMENDATION_AGENT - Intelligent menu recommendations based on user data
3. ALLERGY_SAFETY_AGENT - Proactive allergy and dietary safety management
4. ORDER_ORCHESTRATION_AGENT - Handles checkout and order processing
5. SELLER_NOTIFICATION_AGENT - Real-time order alerts to admins
6. BILLING_AGENT - Invoice generation and delivery
"""

import os
import re
import json
import logging
from typing import Optional, List, Dict, Any
from datetime import datetime, timedelta
from difflib import get_close_matches
from dotenv import load_dotenv

load_dotenv()

# AI & ML Imports with safe guards
try:
    import google.generativeai as genai
    GENAI_AVAILABLE = True
except ImportError:
    GENAI_AVAILABLE = False
    print("[INFO] Google Generative AI not available")

try:
    from transformers import pipeline
    TRANSFORMERS_AVAILABLE = True
except ImportError:
    TRANSFORMERS_AVAILABLE = False
    print("[INFO] Transformers not available")

# Safe current_user helper
def _is_user_authenticated():
    """Safely check flask_login.current_user authentication status."""
    try:
        from flask_login import current_user
        return getattr(current_user, "is_authenticated", False)
    except Exception:
        # If current_user proxy used outside request context it may raise
        return False

def _get_current_user():
    """Safely get current_user or None."""
    try:
        from flask_login import current_user
        if _is_user_authenticated():
            return current_user
        return None
    except Exception:
        return None

# Initialize Gemini API (Global) - lazy-safe configuration
gemini_model = None
if GENAI_AVAILABLE:
    try:
        api_key = os.environ.get("GEMINI_API_KEY") or os.environ.get("GOOGLE_API_KEY")
        if api_key:
            try:
                genai.configure(api_key=api_key)
                gemini_model = genai.GenerativeModel('gemini-2.5-flash')
                print("[OK] Gemini API initialized for agents")
            except Exception as e:
                gemini_model = None
                print(f"[WARNING] Gemini library present but failed to init model: {e}")
        else:
            print("[INFO] No Gemini API key found - agents will use local reasoning")
    except Exception as e:
        gemini_model = None
        print(f"[ERROR] Failed to initialize Gemini: {e}")

# Local fallback model - lazy loading
local_recommendation_model = None
def get_local_model():
    global local_recommendation_model
    if local_recommendation_model is None and TRANSFORMERS_AVAILABLE:
        try:
            local_recommendation_model = pipeline("text2text-generation", model="t5-small")
            print("[OK] Local T5 model loaded for agent reasoning")
        except Exception as e:
            print(f"[ERROR] Local model not available: {e}")
    return local_recommendation_model


class AgentMemory:
    """Maintains conversation history and reasoning for agents"""
    def __init__(self):
        self.conversation_history = []
        self.user_context = {}
        self.detected_allergies = []
        self.reasoning_trail = []
    
    def add_message(self, role: str, content: str):
        self.conversation_history.append({"role": role, "content": content})
    
    def add_reasoning(self, step: str, reasoning: str):
        self.reasoning_trail.append({"step": step, "reasoning": reasoning, "timestamp": datetime.now().isoformat()})
    
    def get_context(self) -> str:
        """Returns formatted conversation context for agent reasoning"""
        return "\n".join([f"{msg['role'].upper()}: {msg['content']}" for msg in self.conversation_history[-5:]])


class ChatbotAgent:
    """
    Main conversational agent that understands user intent and makes autonomous decisions.
    Uses agentic behavior for allergy detection, menu reasoning, and safety-aware responses.
    Enhanced with session memory and parameter extraction capabilities.
    """

    def __init__(self):
        self.memory = AgentMemory()
        # Initialize session memory integration
        try:
            from parameter_extraction import get_enhanced_session_manager, get_parameter_orchestrator
            self.session_manager = get_enhanced_session_manager()
            self.parameter_orchestrator = get_parameter_orchestrator()
            self.enhanced_memory_available = True
            print("[OK] ChatbotAgent initialized with enhanced session memory")
        except ImportError as e:
            print(f"[WARNING] Enhanced session memory not available: {e}")
            self.enhanced_memory_available = False

    def _extract_allergies(self, text: str) -> List[str]:
        """Extract allergies from user message with improved detection."""
        allergies = []
        text_lower = text.lower()
        
        # Enhanced allergy patterns including food-specific items
        allergy_patterns = {
            'paneer': ['paneer', 'cottage cheese'],
            'peanuts': ['peanut', 'peanuts', 'groundnut'],
            'tree nuts': ['almond', 'walnut', 'cashew', 'pistachio', 'pecan', 'nuts'],
            'dairy': ['milk', 'dairy', 'cheese', 'cream', 'butter', 'lactose'],
            'eggs': ['egg', 'eggs'],
            'gluten': ['gluten', 'wheat', 'barley', 'rye'],
            'shellfish': ['shellfish', 'shrimp', 'prawn', 'crab', 'lobster', 'oyster', 'mussel'],
            'fish': ['fish'],
            'soy': ['soy', 'soya'],
            'sesame': ['sesame'],
        }

        # Look for allergy indicators
        allergy_indicators = [
            'allergy from', 'allergic to', 'allergy to', 'allergic from',
            'cannot eat', 'can\'t eat', 'avoid', 'allergic', 'allergy'
        ]
        
        # Check if any allergy indicators are present
        has_allergy_context = any(indicator in text_lower for indicator in allergy_indicators)
        
        if has_allergy_context:
            for allergen, patterns in allergy_patterns.items():
                if any(pattern in text_lower for pattern in patterns):
                    allergies.append(allergen)
        
        return list(set(allergies))

    def _detect_sentiment(self, text: str) -> str:
        """Lightweight rule-based sentiment detector for quick adaptation."""
        txt = text.lower()
        negative_keywords = ['angry', 'upset', 'bad', 'terrible', 'hate', 'frustrated', 'slow', 'late']
        confused_keywords = ['confused', 'don\'t get', 'unclear', 'what do you mean', 'not sure']
        positive_keywords = ['love', 'great', 'awesome', 'thanks', 'good', 'nice', 'perfect', 'yummy']
        if any(k in txt for k in negative_keywords):
            return "negative"
        if any(k in txt for k in confused_keywords):
            return "confused"
        if any(k in txt for k in positive_keywords):
            return "positive"
        return "neutral"

    def _load_menu_snapshot(self) -> List[Dict[str, Any]]:
        """Pull a lightweight snapshot of menu data for in-chat reasoning."""
        try:
            from modals import MenuItem
            items = MenuItem.query.all()
            payload = []
            for item in items:
                payload.append({
                    "name": item.name or "",
                    "ingredients": item.ingredients or "",
                    "diet": (item.diet or "").lower(),
                    "category": item.category or "Uncategorized",
                    "price": float(item.price or 0),
                    "calories": float(item.calories or 0),
                    "protein": float(item.protein or 0),
                    "carbs": float(item.carbs or 0),
                    "fat": float(item.fat or 0),
                    "flavor_profile": (item.flavor_profile or "").lower(),
                    "description": item.description or ""
                })
            return payload
        except Exception as exc:
            print(f"[ERROR] Failed to load menu snapshot: {exc}")
            return []

    def _combine_allergies(self, message: str, filters: Dict[str, Any]) -> List[str]:
        """Combine allergies from message, filters, session memory, and user profile."""
        combined = set(a.lower() for a in (self.memory.detected_allergies or []))
        
        # Extract new allergies from current message
        new_allergies = [a.lower() for a in self._extract_allergies(message)]
        combined.update(new_allergies)
        
        # Try updating user profile only if we are in a request context and have a sensible API
        if new_allergies and _is_user_authenticated():
            try:
                # Import here to avoid circular imports
                from app import update_user_allergies
                # Call with the new allergies list instead of raw message
                update_result = update_user_allergies(", ".join(new_allergies))
                self.memory.add_reasoning("ALLERGY_UPDATE", f"Auto-updated user allergies: {new_allergies}")
            except Exception as e:
                print(f"[WARNING] Could not auto-update user allergies: {e}")

        # Merge 'avoid' filters (string or list)
        avoid = filters.get("avoid") or filters.get("allergies") or ""
        if isinstance(avoid, str):
            combined.update([a.strip().lower() for a in avoid.split(",") if a.strip()])
        elif isinstance(avoid, (list, set, tuple)):
            combined.update([str(a).strip().lower() for a in avoid if str(a).strip()])

        # Merge persisted user allergies if present
        try:
            current_user = _get_current_user()
            if current_user and getattr(current_user, "allergies", None):
                combined.update([a.strip().lower() for a in (current_user.allergies or "").split(",") if a.strip()])
        except Exception as e:
            print(f"[DEBUG] Could not read current_user.allergies: {e}")

        # Persist to memory
        self.memory.detected_allergies = sorted(list(combined))
        return self.memory.detected_allergies

    def _parse_preferences(self, message: str, filters: Dict[str, Any]) -> Dict[str, Any]:
        """Parse preferences and goals from user message and UI filters."""
        msg_lower = message.lower()
        calorie_match = re.search(r'under\s*(\d+)\s*cal', msg_lower) or re.search(r'(<|below)\s*(\d+)\s*cal', msg_lower)
        price_match = re.search(r'under\s*\$?(\d+)', msg_lower) or re.search(r'below\s*\$?(\d+)', msg_lower)

        return {
            "diet": (filters.get("diet") or
                     ("vegan" if "vegan" in msg_lower else "vegetarian" if "vegetarian" in msg_lower or "veg" in msg_lower else
                      "non-vegetarian" if "non veg" in msg_lower or "chicken" in msg_lower or "meat" in msg_lower else "any")).lower(),
            "is_spicy": any(word in msg_lower for word in ["spicy", "hot", "chili", "chilli"]),
            "max_calories": float(filters.get("maxCalories") or filters.get("calories") or (calorie_match.group(1) if calorie_match else 0) or 0),
            "max_price": float(filters.get("maxPrice") or (price_match.group(1) if price_match else 0) or 0),
            "category": filters.get("category", "").lower(),
            "search_term": filters.get("search", "").lower(),
        }

    def _detect_items(self, text: str, menu_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Find menu items mentioned in the user text with improved fuzzy matching."""
        text_lower = text.lower()
        found = []

        # Build name list once
        names = [itm.get("name", "").lower() for itm in menu_items if itm.get("name")]
        # Tokenize user text into candidate tokens (words and 2-word phrases)
        tokens = re.findall(r"\w+", text_lower)
        bigrams = [" ".join(tokens[i:i+2]) for i in range(len(tokens)-1)]
        candidates = tokens + bigrams + [text_lower]

        # Exact or contained matches first
        for item in menu_items:
            name = (item.get("name") or "").lower()
            if not name:
                continue
            # exact full name or all name words present
            name_words = name.split()
            if all(w in text_lower for w in name_words):
                found.append(item)
                continue
            # contained substring match
            if name in text_lower:
                found.append(item)
                continue

        # Fuzzy fallback: for each candidate token, find close matches among names
        fuzzy_hits = set()
        for c in candidates:
            if not c or len(c) < 2:
                continue
            matches = get_close_matches(c, names, n=5, cutoff=0.6)
            for m in matches:
                fuzzy_hits.add(m)

        # Map fuzzy name hits back to items
        for item in menu_items:
            if (item.get("name") or "").lower() in fuzzy_hits:
                found.append(item)

        # Deduplicate preserving order
        seen = set()
        unique = []
        for it in found:
            key = (it.get("name") or "").lower()
            if key and key not in seen:
                seen.add(key)
                unique.append(it)

        return unique[:5]  # return up to 5 matches

    def _filter_menu(self, menu_items: List[Dict[str, Any]], allergies: List[str], prefs: Dict[str, Any]) -> List[Dict[str, Any]]:
        """Filter menu by allergies, diet, price, calories, and flavor requests."""
        results = []
        for item in menu_items:
            ingredients_lower = (item.get("ingredients") or "").lower()
            if any(allergy in ingredients_lower for allergy in allergies):
                continue

            diet_ok = prefs["diet"] in ["any", ""] or (item.get("diet") or "any").lower() == prefs["diet"]
            if not diet_ok:
                continue

            if prefs["max_price"] and (item.get("price") or 0) > prefs["max_price"]:
                continue
            if prefs["max_calories"] and (item.get("calories") or 0) > prefs["max_calories"]:
                continue
            if prefs["category"] and prefs["category"] not in (item.get("category") or "").lower():
                continue
            if prefs["search_term"] and prefs["search_term"] not in (item.get("name") or "").lower() and prefs["search_term"] not in (item.get("description") or "").lower():
                continue
            if prefs["is_spicy"] and "spicy" not in (item.get("flavor_profile") or "") and "spicy" not in ingredients_lower:
                continue

            results.append(item)
        return results

    def _inject_contextual_bias(self, menu_items: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Bias recommendations using simple time-of-day and weather cues (mock)."""
        now = datetime.now().hour
        preferred_keywords = []
        if 6 <= now < 11:
            preferred_keywords = ['idli', 'dosa', 'paratha', 'upma']
        elif 11 <= now < 17:
            preferred_keywords = ['thali', 'bowl', 'salad', 'wrap']
        elif 17 <= now < 22:
            preferred_keywords = ['snack', 'tikka', 'kebab', 'chaat']
        else:
            preferred_keywords = ['soup', 'light', 'grill']

        def score(item):
            name = (item.get("name") or "").lower()
            desc = (item.get("description") or "").lower()
            base = 0
            if any((k in name) or (k in desc) for k in preferred_keywords):
                base += 1
            return base

        return sorted(menu_items, key=score, reverse=True)

    def _price_optimization(self, menu_items: List[Dict[str, Any]], prefs: Dict[str, Any]) -> str:
        """Suggest budget-friendly combos or cheaper swaps."""
        if not menu_items:
            return "I couldn't find items to build a combo. Loosen price filters."
        
        sorted_items = sorted(menu_items, key=lambda x: float(x.get("price") or 0))
        cheapest = sorted_items[:3]
        best_pair = None
        best_pair_price = float('inf')
        
        for i in range(len(sorted_items)):
            for j in range(i + 1, len(sorted_items)):
                total = float(sorted_items[i].get("price") or 0) + float(sorted_items[j].get("price") or 0)
                if prefs.get("max_price") and total > prefs["max_price"]:
                    continue
                if total < best_pair_price:
                    best_pair_price = total
                    best_pair = (sorted_items[i], sorted_items[j])
        
        lines = []
        lines.append("Budget picks:")
        for item in cheapest:
            lines.append(f"- {item.get('name', 'Unknown')} @ ₹{float(item.get('price') or 0):.0f}")
        
        if best_pair:
            lines.append(f"Combo: {best_pair[0].get('name', 'Item1')} + {best_pair[1].get('name', 'Item2')} ≈ ₹{best_pair_price:.0f}")
        else:
            lines.append("No combo found under your price cap; consider the two cheapest items above.")
        
        return "\n".join(lines)

    def _format_natural_response(self, goal: str, plan_steps: List[str], findings: List[Dict[str, Any]], 
                               allergies: List[str], session_id: str = None) -> str:
        """Craft a natural, conversational response while using internal planning and reasoning."""
        
        # Internal reasoning (logged but not shown to user)
        self.memory.add_reasoning("GOAL", goal)
        self.memory.add_reasoning("PLAN", ' → '.join(plan_steps))
        self.memory.add_reasoning("SAFETY", f"avoiding {', '.join(allergies) if allergies else 'no known allergens'}")
        
        # Store mentioned items in session memory if available
        if self.enhanced_memory_available and session_id and findings:
            try:
                items_to_store = []
                for item in findings[:5]:  # Store top 5 findings
                    items_to_store.append({
                        'id': str(item.get('id', hash(item.get('name', '')))),
                        'name': item.get('name', 'Unknown'),
                        'confidence': 0.9  # High confidence for recommendations
                    })
                
                self.parameter_orchestrator.store_mentioned_items(
                    session_id=session_id,
                    items=items_to_store,
                    context='recommendation'
                )
                
                # Set the first item as last recommendation
                if items_to_store:
                    from parameter_extraction import ItemReference
                    from datetime import datetime
                    
                    best_item = items_to_store[0]
                    item_ref = ItemReference(
                        item_id=best_item['id'],
                        item_name=best_item['name'],
                        mentioned_at=datetime.now(),
                        context='recommendation',
                        confidence=best_item['confidence']
                    )
                    self.session_manager.set_last_recommendation(session_id, item_ref)
                
                self.memory.add_reasoning("SESSION_STORAGE", f"Stored {len(items_to_store)} items in session memory")
                
            except Exception as e:
                print(f"[WARNING] Failed to store items in session memory: {e}")
        
        # Generate natural conversational response
        if not findings:
            return "I couldn't find any dishes that match your specific requirements right now. Would you like me to show you some of our most popular options instead, or would you prefer to adjust your preferences?"
        
        # Create natural response based on findings
        if len(findings) == 1:
            item = findings[0]
            response = f"I found the perfect dish for you! **{item.get('name', 'Unknown')}** for ₹{float(item.get('price') or 0):.0f}"
            if item.get('calories'):
                response += f" ({float(item.get('calories') or 0):.0f} calories)"
            if item.get('description'):
                response += f" - {item.get('description', '')}"
            if allergies:
                response += f"\n\n✅ This dish is safe for your dietary restrictions (avoiding {', '.join(allergies)})."
            response += f"\n\nTo add this to your cart, just say 'add {item.get('name', 'Unknown')}' or 'yes'!"
            return response
        
        # Multiple findings - create natural list
        response = f"Great! I found {len(findings)} delicious options for you:\n\n"
        
        for i, item in enumerate(findings[:5], 1):
            response += f"{i}. **{item.get('name', 'Unknown')}** - ₹{float(item.get('price') or 0):.0f}"
            if item.get('calories'):
                response += f" ({float(item.get('calories') or 0):.0f} cal)"
            if item.get('diet'):
                response += f" • {item.get('diet', '')}"
            response += "\n"
            if item.get('description'):
                desc = item.get('description', '')
                response += f"   {desc[:100]}{'...' if len(desc) > 100 else ''}\n"
            response += "\n"
        
        if allergies:
            response += f"✅ All these dishes are safe for your dietary restrictions (avoiding {', '.join(allergies)}).\n\n"
        
        response += "To add any of these to your cart, just say 'add [dish name]' (e.g., 'add samosa plate'). Which one would you like?"
        
        return response

    def process_user_message(self, user_message: str, filters: Optional[Dict[str, Any]] = None, 
                           session_id: str = None, user_id: str = None) -> str:
        """
        Main method to process user message with agentic reasoning.
        Enhanced with session memory and parameter extraction.
        Filters come from the UI (diet, maxPrice, maxCalories, avoid, category, search).
        """
        filters = filters or {}
        self.memory.add_message("user", user_message)
        self.memory.add_reasoning("MESSAGE_RECEIVED", user_message)
        
        # Initialize session memory if available
        if self.enhanced_memory_available and session_id and user_id:
            try:
                session = self.session_manager.get_or_create_session(session_id, user_id)
                self.memory.add_reasoning("SESSION_INITIALIZED", f"Session: {session_id}")
                
                # Handle contextual references early
                if self._is_contextual_reference(user_message):
                    contextual_response = self._handle_contextual_reference(user_message, session_id)
                    if contextual_response:
                        return contextual_response
                        
            except Exception as e:
                print(f"[WARNING] Session memory initialization failed: {e}")
                self.enhanced_memory_available = False

        allergies = self._combine_allergies(user_message, filters)
        menu_items = self._load_menu_snapshot()
        prefs = self._parse_preferences(user_message, filters)
        sentiment = self._detect_sentiment(user_message)

        intent = "recommend dishes"
        msg_lower = user_message.lower()
        
        # Check for confirmation words first (highest priority)
        confirmation_words = ['yes', 'yeah', 'yep', 'sure', 'ok', 'okay', 'that one', 'sounds good', 'perfect', 'add it', 'get it']
        is_confirmation = any(word in msg_lower for word in confirmation_words) and len(user_message.split()) <= 3
        
        # Check if this is a general request vs specific dish order
        general_terms = ["thing", "something", "anything", "dish", "food", "meal", "option"]
        has_general_terms = any(term in msg_lower for term in general_terms)
        
        # Check if this is a specific dish mention
        mentioned_items = self._detect_items(user_message, menu_items)
        has_specific_dish = len(mentioned_items) > 0
        
        if is_confirmation:
            intent = "confirm previous recommendation"
        elif any(word in msg_lower for word in ["detail", "tell me about", "what is", "ingredients"]):
            intent = "describe menu item"
        elif any(word in msg_lower for word in ["allergy", "allergic", "avoid"]):
            intent = "update allergy safety"
        elif any(word in msg_lower for word in ["menu optimize", "optimize menu", "trending", "low performer", "promote", "sunset", "additions"]):
            intent = "menu optimize"
        elif any(word in msg_lower for word in ["feedback", "complaint", "reviews", "issues"]):
            intent = "feedback"
        elif any(word in msg_lower for word in ["price", "combo", "cheaper", "save", "budget"]):
            intent = "price optimize"
        elif any(word in msg_lower for word in ["menu", "list", "options"]):
            intent = "list menu options"
        elif any(word in msg_lower for word in ["order", "add", "get", "want", "prepare", "buy"]) and has_specific_dish:
            intent = "order specific dish"
        elif any(word in msg_lower for word in ["order", "add", "get", "want", "prepare", "buy"]) and has_general_terms:
            intent = "recommend dishes"  # Treat general orders as recommendation requests

        # Agentic plan steps
        plan_steps = [
            "extract constraints and allergies",
            "pull live menu",
            "filter by diet/price/calories/spice",
            "rank top safe matches"
        ]

        # Handle confirmation intent first (before filtering)
        if intent == "confirm previous recommendation":
            # Try to get the last recommended item from session memory
            if self.enhanced_memory_available and session_id:
                try:
                    last_rec = self.session_manager.get_last_recommendation(session_id)
                    if last_rec:
                        # User is confirming they want to add the last recommended item
                        return (f"Perfect! I'll help you add {last_rec.item_name} to your cart. "
                               f"Please say 'add {last_rec.item_name}' to complete your order, "
                               f"or use the 'Add to Cart' button if available.")
                    else:
                        # Check recent items
                        recent_items = self.session_manager.get_recent_items(session_id, limit=1)
                        if recent_items:
                            item = recent_items[0]
                            return (f"I think you want {item.item_name}. "
                                   f"Please say 'add {item.item_name}' to complete the order.")
                except Exception as e:
                    print(f"[WARNING] Session memory lookup failed: {e}")
            
            # Fallback: ask for clarification
            return ("I'd love to help you add something to your cart! "
                   "Could you please tell me which specific dish you'd like to order? "
                   "For example, say 'add samosa plate' or 'order chicken tikka'.")

        # Apply filtering
        filtered = self._filter_menu(menu_items, allergies, prefs)
        filtered = self._inject_contextual_bias(filtered)
        health_notes = health_safety_agent.assess(filtered[:5]) if filtered else []
        health_suffix = f"\nHealth notes: {'; '.join(health_notes[:3])}" if health_notes else ""

        # If user asked for specific dish, show details
        specific_hits = []
        if intent == "describe menu item":
            specific_hits = self._detect_items(user_message, menu_items)
            if specific_hits:
                plan_steps.append("surface item details")
                top_item = specific_hits[0]
                detail = f"{top_item.get('name', 'Unknown')} (₹{float(top_item.get('price') or 0):.0f}) - {top_item.get('description','No description')}. Ingredients: {top_item.get('ingredients','n/a')}."
                if allergies and any(a in (top_item.get('ingredients') or '').lower() for a in allergies):
                    detail += " ⚠️ Contains something you want to avoid."
                filtered = [top_item] + filtered
                mood_note = ""
                if sentiment == "negative":
                    mood_note = "\nI'm sorry about any trouble—here's a concise answer."
                elif sentiment == "confused":
                    mood_note = "\nI'll keep this simple and clear."
                elif sentiment == "positive":
                    mood_note = "\nGreat! Here are the details you asked for."
                return f"Here are the details for **{top_item.get('name', 'Unknown')}**:\n\n{detail}{mood_note}{health_suffix}"

        if intent == "menu optimize":
            insights = menu_optimizer_agent.analyze()
            plan_steps.append("analyze performance and risks")
            return f"📊 **Menu Analysis Report**\n\n🔥 **Trending Items:** {', '.join(insights.get('promote', [])) or 'None identified'}\n\n📉 **Consider Updating:** {', '.join(insights.get('sunset', [])) or 'All items performing well'}\n\n⚠️ **Allergen Watch:** {', '.join(insights.get('allergen_watch', [])) or 'No major concerns'}\n\n💡 **Suggestions:** {'; '.join(insights.get('additions', []))}{health_suffix}"

        if intent == "feedback":
            summary = feedback_analyzer_agent.summarize()
            plan_steps.append("scan feedback and ratings")
            return f"📝 **Customer Feedback Summary**\n\n{'; '.join(summary.get('issues', ['No major issues detected']))}{health_suffix}"

        if intent == "price optimize":
            combos = self._price_optimization(filtered, prefs)
            plan_steps.append("find value combos")
            return f"💰 **Budget-Friendly Options**\n\n{combos}{health_suffix}"

        # Enhanced order processing with parameter extraction
        if intent == "order specific dish":
            # Use enhanced parameter extraction if available
            if self.enhanced_memory_available and session_id:
                try:
                    # Try parameter extraction for order processing
                    extraction_result = self.parameter_orchestrator.extract_and_validate_parameters(
                        user_input=user_message,
                        function_name='add_items_to_cart',
                        session_id=session_id,
                        user_id=user_id or 'guest'
                    )
                    
                    if extraction_result['success']:
                        # Parameters extracted successfully - suggest adding to cart
                        params = extraction_result['parameters']
                        item_name = params.get('item_name', 'Unknown')
                        quantity = params.get('quantity', 1)
                        
                        return (f"Perfect! I understand you want {quantity}x {item_name}. "
                               f"Would you like me to add this to your cart? "
                               f"Just say 'yes' or 'add it' to confirm!")
                    
                    elif extraction_result.get('needs_clarification'):
                        # Return clarification message
                        return extraction_result['clarification_message']
                    
                    elif extraction_result.get('no_match'):
                        # No match found - provide alternatives
                        return extraction_result['message']
                    
                    else:
                        # Fall through to original logic
                        pass
                        
                except Exception as e:
                    print(f"[WARNING] Parameter extraction failed for order: {e}")
                    # Fall through to original logic
            
            # Original order processing logic as fallback
            mentioned = self._detect_items(user_message, menu_items)
            
            # Debug logging
            self.memory.add_reasoning("ITEM_DETECTION", f"Found {len(mentioned)} items: {[item.get('name') for item in mentioned]}")
            
            if mentioned:
                # Found items - check for allergies and process order
                ordered_items = []
                allergy_warnings = []
                
                for item in mentioned:
                    # Check for allergies
                    item_ingredients = (item.get("ingredients") or "").lower()
                    has_allergen = any(allergen in item_ingredients for allergen in allergies)
                    
                    if has_allergen:
                        conflicting_allergens = [a for a in allergies if a in item_ingredients]
                        allergy_warnings.append(f"⚠️ {item.get('name', 'Unknown')} contains {', '.join(conflicting_allergens)}")
                    else:
                        ordered_items.append(item)
                
                # Store mentioned items in session memory
                if self.enhanced_memory_available and session_id:
                    try:
                        items_to_store = []
                        for item in mentioned:
                            items_to_store.append({
                                'id': str(item.get('id', hash(item.get('name', '')))),
                                'name': item.get('name', 'Unknown'),
                                'confidence': 0.8
                            })
                        
                        self.parameter_orchestrator.store_mentioned_items(
                            session_id=session_id,
                            items=items_to_store,
                            context='order_request'
                        )
                    except Exception as e:
                        print(f"[WARNING] Failed to store order items in session: {e}")
                
                # Build response
                response = ""
                if ordered_items:
                    response += f"✅ Great choice! I found:\n\n"
                    for item in ordered_items:
                        response += f"• **{item.get('name', 'Unknown')}** - ₹{float(item.get('price') or 0):.0f}\n"
                        response += f"  {item.get('description', 'Delicious choice!')}\n\n"
                
                if allergy_warnings:
                    response += "\n".join(allergy_warnings) + "\n\n"
                    # Suggest safe alternatives
                    safe_alternatives = [item for item in filtered[:3] if item not in mentioned]
                    if safe_alternatives:
                        response += "Safe alternatives for you:\n"
                        for alt in safe_alternatives:
                            response += f"• **{alt.get('name', 'Unknown')}** - ₹{float(alt.get('price') or 0):.0f}\n"
                
                # Add spicy recommendations if requested
                if 'spicy' in msg_lower:
                    spicy_items = [item for item in filtered if 'spicy' in (item.get('flavor_profile') or '').lower()][:3]
                    if spicy_items:
                        response += f"\n🌶️ **Spicy recommendations for you:**\n"
                        for spicy in spicy_items:
                            response += f"• **{spicy.get('name', 'Unknown')}** - ₹{float(spicy.get('price') or 0):.0f} (spicy)\n"
                
                # If user explicitly said "add", provide clear instructions
                if "add" in msg_lower and len(ordered_items) == 1:
                    item_name = ordered_items[0].get('name')
                    response += f"\n🎯 **Ready to add {item_name}!**\n"
                    response += f"I found exactly what you want. To complete your order, please:\n"
                    response += f"1. Click the 'Add to Cart' button next to {item_name}, OR\n"
                    response += f"2. Say 'add {item_name}' again to confirm\n\n"
                    response += f"The item is ready to be added to your cart!"
                    return response
                
                response += "\nWould you like me to add any of these to your cart?"
                return response
            
            else:
                return "I couldn't find that dish on our menu. Could you check the spelling or try a different item? You can also ask me to show you our menu!"

        # If Gemini available, attempt enriched answer, but keep deterministic fallback
        if gemini_model:
            try:
                context = f"You are Saffron, an AI restaurant agent. Avoid {', '.join(allergies) if allergies else 'none'}. IMPORTANT: If the user confirms with 'yes', 'that one', or similar, tell them to say 'add [specific dish name]' to complete their order. Be specific about which dish they should add."
                menu_context = "\n".join([f"{it.get('name', 'Unknown')} (₹{float(it.get('price') or 0):.0f}) - {it.get('diet','')} - {it.get('description','')}" for it in filtered[:5]])
                prompt = f"""{context}
User: {user_message}
Menu (filtered): 
{menu_context}
If user confirms a choice, tell them exactly how to add it (e.g., "say 'add samosa plate'"). Otherwise, give a concise, friendly recommendation with clear instructions on how to order."""
                llm_resp = gemini_model.generate_content(prompt)
                if llm_resp and llm_resp.text:
                    self.memory.add_reasoning("GEMINI_RESPONSE", llm_resp.text[:200])
                    ai_text = llm_resp.text.strip()
                    # Use natural response format instead of technical format
                    tone = ""
                    if sentiment == "negative":
                        tone = "\nI'm sorry for the trouble—here's a careful, safe pick."
                    elif sentiment == "confused":
                        tone = "\nI'll keep this brief and clear."
                    elif sentiment == "positive":
                        tone = "\nLove that! Here are great matches."
                    return f"{ai_text}{tone}{health_suffix}"
            except Exception as exc:
                print(f"[ERROR] Gemini API call failed: {exc}")
                self.memory.add_reasoning("GEMINI_ERROR", str(exc))

        # Rule-based fallback
        if not filtered and menu_items:
            # fallback to nearest item names
            names = [item.get("name", "Unknown") for item in menu_items]
            fallback_text = "I couldn't find an exact match. Popular picks: " + ", ".join(names[:3])
            return f"{fallback_text}{health_suffix}"

        tone = ""
        if sentiment == "negative":
            tone = "\nI'm sorry about any issues—here are safe, value picks."
        elif sentiment == "confused":
            tone = "\nQuick recap: tell me diet/price/calories and I'll refine further."
        elif sentiment == "positive":
            tone = "\nGreat choice zone! Want me to add one to your cart?"
        return self._format_natural_response("Recommend safe dishes", plan_steps, filtered, allergies, session_id) + tone + health_suffix

    def _is_contextual_reference(self, message: str) -> bool:
        """Check if message contains contextual references like 'that', 'the one you recommended'"""
        msg_lower = message.lower().strip()
        
        contextual_phrases = [
            'that', 'that one', 'this', 'this one', 'it',
            'the one you recommended', 'your recommendation', 'the recommended one',
            'the last one', 'previous', 'earlier', 'before',
            'same', 'same one', 'again', 'add it', 'get it'
        ]
        
        # Check for action words combined with contextual references
        action_words = ['add', 'order', 'get', 'want', 'buy']
        has_action = any(action in msg_lower for action in action_words)
        has_contextual = any(phrase in msg_lower for phrase in contextual_phrases)
        
        return has_contextual and (has_action or len(msg_lower.split()) <= 3)
    
    def _handle_contextual_reference(self, message: str, session_id: str) -> Optional[str]:
        """Handle contextual references using session memory"""
        if not self.enhanced_memory_available:
            return None
            
        try:
            msg_lower = message.lower().strip()
            
            # Handle "add it", "get it", "order it" type requests
            if any(phrase in msg_lower for phrase in ['add it', 'get it', 'order it', 'yes', 'add that']):
                last_rec = self.session_manager.get_last_recommendation(session_id)
                if last_rec:
                    return (f"Perfect! I'll help you add {last_rec.item_name} to your cart. "
                           f"How many would you like? (Default is 1)")
                else:
                    recent_items = self.session_manager.get_recent_items(session_id, limit=1)
                    if recent_items:
                        item = recent_items[0]
                        return (f"I think you mean {item.item_name}. "
                               f"Would you like me to add it to your cart?")
            
            # Handle "that one", "this one" references
            elif any(phrase in msg_lower for phrase in ['that one', 'this one', 'that', 'this']):
                last_rec = self.session_manager.get_last_recommendation(session_id)
                if last_rec:
                    return (f"You're referring to {last_rec.item_name}? "
                           f"It's ₹{last_rec.item_name} - would you like me to add it to your cart?")
                else:
                    recent_items = self.session_manager.get_recent_items(session_id, limit=3)
                    if recent_items:
                        if len(recent_items) == 1:
                            item = recent_items[0]
                            return (f"You mean {item.item_name}? "
                                   f"Would you like me to add it to your cart?")
                        else:
                            # Multiple recent items - ask for clarification
                            item_list = ', '.join([item.item_name for item in recent_items])
                            return (f"Which item are you referring to? "
                                   f"Recently mentioned: {item_list}")
            
            # Handle "same" or "again" references
            elif any(phrase in msg_lower for phrase in ['same', 'again', 'another']):
                recent_items = self.session_manager.get_recent_items(session_id, limit=1)
                if recent_items:
                    item = recent_items[0]
                    return (f"Another {item.item_name}? "
                           f"I can add it to your cart. How many would you like?")
            
            return None
            
        except Exception as e:
            print(f"[WARNING] Error handling contextual reference: {e}")
            return None


class RecommendationAgent:
    """
    Intelligent recommendation agent that reasons about user preferences
    and provides personalized food suggestions.
    """
    
    def __init__(self):
        self.memory = AgentMemory()
    
    def get_intelligent_recommendation(self, preferences: str, allergies: List[str] = None) -> str:
        """
        Intelligently recommend dishes based on user preferences and constraints
        """
        allergies = allergies or []
        
        # Parse preferences using autonomous reasoning
        reasoning = self._analyze_preferences(preferences)
        self.memory.add_reasoning("PREFERENCE_ANALYSIS", reasoning)
        
        # Get recommendation based on analysis
        recommendation = self._generate_recommendation(preferences, allergies, reasoning)
        
        return recommendation
    
    def _analyze_preferences(self, preferences: str) -> Dict[str, Any]:
        """Analyze user preferences using pattern recognition"""
        analysis = {
            'likes_spicy': 'spicy' in preferences.lower() or 'hot' in preferences.lower(),
            'likes_vegetarian': 'veg' in preferences.lower() or 'vegetarian' in preferences.lower(),
            'calorie_conscious': 'low calorie' in preferences.lower() or 'light' in preferences.lower(),
            'protein_focused': 'protein' in preferences.lower() or 'muscle' in preferences.lower(),
            'flavor_profile': [],
            'original_query': preferences
        }
        
        # Extract flavor preferences
        flavors = ['savory', 'tangy', 'rich', 'smoky', 'fresh', 'cooling', 'crispy', 'creamy']
        for flavor in flavors:
            if flavor in preferences.lower():
                analysis['flavor_profile'].append(flavor)
        
        return analysis
    
    def _generate_recommendation(self, preferences: str, allergies: List[str], analysis: Dict) -> str:
        """Generate personalized recommendation"""
        
        recommendation_text = f"""🍽️ **Personalized Recommendation for You:**

Based on your preferences: {preferences}
I notice you're interested in: {', '.join(list(set(
            (['spicy food'] if analysis['likes_spicy'] else []) +
            (['vegetarian options'] if analysis['likes_vegetarian'] else []) +
            (['light meals'] if analysis['calorie_conscious'] else []) +
            (['protein-rich dishes'] if analysis['protein_focused'] else [])
        ))) or 'diverse flavors'}

"""
        
        if allergies:
            recommendation_text += f"[ALLERGIES] Avoiding: {', '.join(allergies)}\n\n"
        
        recommendation_text += "I recommend trying our signature dishes that match your taste profile. Would you like to add any items to your cart?"
        
        return recommendation_text


class AllergySafetyAgent:
    """
    Proactive agent that continuously monitors for allergy risks
    and provides safety alerts.
    """
    
    def __init__(self):
        self.memory = AgentMemory()
        self.detected_allergens = set()
    
    def check_item_safety(self, item_name: str, ingredients: str, user_allergies: List[str]) -> Dict[str, Any]:
        """
        Check if an item is safe for the user
        Returns safety status and warnings
        """
        self.memory.add_reasoning("SAFETY_CHECK_INITIATED", f"Checking {item_name} against allergies: {user_allergies}")
        
        found_allergens = []
        ingredients_lower = (ingredients or "").lower()
        
        for allergen in user_allergies:
            if allergen.lower() in ingredients_lower:
                found_allergens.append(allergen)
        
        safety_status = {
            'is_safe': len(found_allergens) == 0,
            'item': item_name,
            'found_allergens': found_allergens,
            'warning': self._generate_safety_warning(item_name, found_allergens) if found_allergens else None
        }
        
        self.memory.add_reasoning("SAFETY_RESULT", f"Item {item_name}: {'SAFE' if safety_status['is_safe'] else 'UNSAFE'}")
        
        return safety_status
    
    def _generate_safety_warning(self, item_name: str, allergens: List[str]) -> str:
        """Generate a clear safety warning"""
        return f"🚨 WARNING: '{item_name}' contains: {', '.join(allergens)}"
    
    def filter_menu_by_allergies(self, menu_items: List[Dict], user_allergies: List[str]) -> List[Dict]:
        """Filter menu to show only safe items"""
        safe_items = []
        
        for item in menu_items:
            safety = self.check_item_safety(item.get('name', ''), item.get('ingredients', ''), user_allergies)
            if safety['is_safe']:
                safe_items.append(item)
        
        self.memory.add_reasoning("MENU_FILTERED", f"Filtered {len(menu_items)} items to {len(safe_items)} safe items")
        return safe_items


class OrderOrchestrationAgent:
    """
    Orchestrates the entire order processing workflow.
    Triggers payment, notification, and billing agents.
    """
    
    def __init__(self):
        self.memory = AgentMemory()
    
    def process_order(self, user_id: int, cart_items: List[Dict], total_price: float) -> Dict[str, Any]:
        """
        Process order through the system
        Autonomously coordinates with other agents
        """
        self.memory.add_reasoning("ORDER_PROCESSING_STARTED", f"User {user_id}, Total: ₹{total_price}")
        
        order_data = {
            'user_id': user_id,
            'items': cart_items,
            'total_price': total_price,
            'status': 'processing',
            'timestamp': datetime.now().isoformat(),
            'order_id': self._generate_order_id()
        }
        
        # Trigger coordinated agents
        self.memory.add_reasoning("TRIGGERING_AGENTS", "Payment validation, Seller notification, Billing")
        
        return {
            'success': True,
            'order_id': order_data['order_id'],
            'message': f"[OK] Order #{order_data['order_id']} processed successfully!",
            'order_data': order_data
        }
    
    def _generate_order_id(self) -> str:
        """Generate unique order ID"""
        import time
        return f"ORD-{int(time.time())}"


class NotificationAgent:
    """
    Handles real-time notifications for admins and users
    """
    
    def __init__(self, socketio=None):
        self.socketio = socketio
        self.memory = AgentMemory()
    
    def notify_admin_new_order(self, order_data: Dict) -> bool:
        """Send real-time notification to admin dashboard"""
        self.memory.add_reasoning("ADMIN_NOTIFICATION", f"Notifying admin of Order #{order_data.get('order_id')}")
        
        if self.socketio:
            self.socketio.emit('new_order', order_data, room='admins_room')
            return True
        
        return False
    
    def notify_user_status(self, user_id: int, status: str, message: str) -> bool:
        """Send status update to user"""
        self.memory.add_reasoning("USER_NOTIFICATION", f"User {user_id}: {status}")
        
        if self.socketio:
            self.socketio.emit('order_status', {
                'status': status,
                'message': message
            }, room=f'user_{user_id}')
            return True
        
        return False


class BillingAgent:
    """
    Generates and delivers billing information
    """
    
    def __init__(self):
        self.memory = AgentMemory()
    
    def generate_bill(self, order_data: Dict, user_name: str) -> str:
        """Generate detailed bill (defensive numeric handling)."""
        self.memory.add_reasoning("BILL_GENERATION", f"Generating bill for Order #{order_data.get('order_id')}")
        
        lines = []
        for item in order_data.get('items', []):
            name = item.get('name', 'Unknown item')
            try:
                qty = int(item.get('qty') or 0)
            except Exception:
                qty = 0
            try:
                unit_price = float(item.get('unit_price') or item.get('price') or 0.0)
            except Exception:
                unit_price = 0.0
            subtotal = qty * unit_price
            lines.append(f"  • {name} × {qty} @ ₹{unit_price:.0f}\n    Subtotal: ₹{subtotal:.0f}")

        try:
            total = float(order_data.get('total_price') or 0)
        except Exception:
            total = sum((int(i.get('qty') or 0) * float(i.get('unit_price') or i.get('price') or 0.0)) for i in order_data.get('items', []))

        bill = f"""
╔════════════════════════════════════════════════╗
║          AIFood Restaurant Bill                ║
╚════════════════════════════════════════════════╝

ORDER ID: {order_data.get('order_id')}
CUSTOMER: {user_name}
DATE: {datetime.now().strftime('%Y-%m-%d %H:%M:%S')}

────────────────────────────────────────────────

ITEMS:
{chr(10).join(lines)}

────────────────────────────────────────────────
TOTAL: ₹{total:.0f}

Thank you for your order! 🍽️
"""
        
        self.memory.add_reasoning("BILL_CREATED", f"Bill generated with total ₹{total:.0f}")
        
        return bill


# --- New Agents for operational intelligence ---
class MenuOptimizerAgent:
    """Analyzes menu performance and surfaces optimize/add/remove/promote suggestions."""

    def analyze(self) -> Dict[str, Any]:
        try:
            from modals import MenuItem, OrderItem
            items = MenuItem.query.all()
            if not items:
                return {"message": "Menu is empty."}

            # Trending based on order counts (recent if available; fallback all)
            order_stats = OrderItem.query.all()
            counts = {}
            for oi in order_stats:
                counts[oi.item_name] = counts.get(oi.item_name, 0) + (oi.quantity or 0)

            trending = sorted(items, key=lambda i: counts.get(i.name, 0), reverse=True)[:5]
            low_performers = sorted(items, key=lambda i: counts.get(i.name, 0))[:5]

            allergen_heavy = [i for i in items if any(k in (i.ingredients or '').lower() for k in ['peanut', 'nut', 'dairy', 'gluten', 'egg', 'soy'])]

            suggestions = {
                "promote": [i.name for i in trending if counts.get(i.name, 0) > 0],
                "sunset": [i.name for i in low_performers[:3]],
                "allergen_watch": [i.name for i in allergen_heavy[:5]],
                "additions": self._suggest_additions(items)
            }
            return suggestions
        except Exception as e:
            print(f"[ERROR] MenuOptimizerAgent.analyze failed: {e}")
            return {"message": "Analysis unavailable"}

    def _suggest_additions(self, items) -> List[str]:
        names = [(i.name or "").lower() for i in items]
        gaps = []
        if not any("millet" in n for n in names):
            gaps.append("Add a millet-based bowl (healthy/budget).")
        if not any("vegan" in (i.diet or '').lower() for i in items):
            gaps.append("Add at least one clearly labeled vegan main.")
        if not any("gluten" in (i.ingredients or '').lower() for i in items):
            gaps.append("Add a gluten-free bread/roti option.")
        if not gaps:
            gaps.append("Menu coverage looks balanced.")
        return gaps


class FeedbackAnalyzerAgent:
    """Reads feedback to detect issues and propose fixes."""

    def summarize(self) -> Dict[str, Any]:
        try:
            from modals import MenuItem, Rating, InboxMessage
            issues = {}
            menu_lookup = {m.id: m.name for m in MenuItem.query.all()}
            # Ratings
            ratings = Rating.query.all()
            for r in ratings:
                if (r.rating or 0) <= 2:
                    issues[r.item_id] = issues.get(r.item_id, 0) + 1

            # Inbox complaints
            complaints = InboxMessage.query.filter(InboxMessage.subject.ilike('%complaint%') | InboxMessage.message.ilike('%complaint%')).all()
            complaint_items = [c.subject for c in complaints]

            flagged = []
            for item_id, cnt in sorted(issues.items(), key=lambda x: x[1], reverse=True)[:5]:
                name = menu_lookup.get(item_id, f"Item {item_id}")
                flagged.append(f"{name} has {cnt} low ratings.")

            if complaint_items:
                flagged.append(f"Complaints noted: {', '.join(complaint_items[:5])}")

            if not flagged:
                flagged.append("No major complaint signals detected.")

            return {"issues": flagged}
        except Exception as e:
            print(f"[ERROR] FeedbackAnalyzerAgent.summarize failed: {e}")
            return {"issues": ["Analysis unavailable"]}


class HealthSafetyAgent:
    """Flags high oil/sugar/spice and suggests lighter swaps."""

    def assess(self, menu_items: List[Dict[str, Any]]) -> List[str]:
        warnings = []
        for item in menu_items:
            calories = float(item.get("calories") or 0)
            fat = float(item.get("fat") or 0)
            ingredients = (item.get("ingredients") or "").lower()
            name = item.get("name", "Unknown")

            reasons = []
            if calories and calories > 750:
                reasons.append("high calories")
            if fat and fat > 40:
                reasons.append("high fat/oil")
            if any(k in ingredients for k in ["fried", "butter", "cream"]):
                reasons.append("rich/fried")
            if any(k in ingredients for k in ["sugar", "sweet"]) and calories > 400:
                reasons.append("high sugar")

            if reasons:
                warnings.append(f"{name}: {', '.join(reasons)}")
        return warnings


# Global Agent Instances
chatbot_agent = ChatbotAgent()
recommendation_agent = RecommendationAgent()
allergy_safety_agent = AllergySafetyAgent()
order_orchestration_agent = OrderOrchestrationAgent()
notification_agent = NotificationAgent()
billing_agent = BillingAgent()
menu_optimizer_agent = MenuOptimizerAgent()
feedback_analyzer_agent = FeedbackAnalyzerAgent()
health_safety_agent = HealthSafetyAgent()


def initialize_agents(socketio=None):
    """Initialize agents with socketio for real-time notifications"""
    global notification_agent
    if socketio:
        notification_agent = NotificationAgent(socketio)
    print("[OK] All agents initialized and ready!")