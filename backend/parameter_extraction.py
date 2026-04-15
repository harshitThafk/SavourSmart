"""
Strict Parameter Extraction System for AIFood Restaurant
========================================================
Provides session memory, parameter extraction, and context resolution
to ensure reliable function calls from natural language input.
"""

import re
import logging
from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Optional, List, Dict, Any, Type, Union
from difflib import get_close_matches
from enum import Enum

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


@dataclass
class ItemReference:
    """Represents a menu item mentioned in conversation"""
    item_id: str
    item_name: str
    mentioned_at: datetime
    context: str  # How it was mentioned
    confidence: float  # Confidence in the reference (0.0 to 1.0)
    
    def is_recent(self, minutes: int = 30) -> bool:
        """Check if this reference is recent enough to be relevant"""
        return (datetime.now() - self.mentioned_at).total_seconds() < (minutes * 60)


@dataclass
class ConversationTurn:
    """Represents a single turn in the conversation"""
    user_message: str
    agent_response: str
    timestamp: datetime
    extracted_items: List[ItemReference] = field(default_factory=list)


@dataclass
class SessionContext:
    """Maintains conversation context and session state"""
    session_id: str
    user_id: str
    conversation_history: List[ConversationTurn] = field(default_factory=list)
    item_references: List[ItemReference] = field(default_factory=list)
    last_recommendation: Optional[ItemReference] = None
    created_at: datetime = field(default_factory=datetime.now)
    updated_at: datetime = field(default_factory=datetime.now)
    
    def update_timestamp(self):
        """Update the last modified timestamp"""
        self.updated_at = datetime.now()


@dataclass
class Parameter:
    """Represents a function parameter with metadata"""
    name: str
    type: Type
    default_value: Optional[Any] = None
    description: str = ""
    is_required: bool = True


@dataclass
class FunctionSignature:
    """Represents a function signature with parameter metadata"""
    name: str
    required_params: List[Parameter]
    optional_params: List[Parameter]
    return_type: Type = str
    
    def get_all_params(self) -> List[Parameter]:
        """Get all parameters (required + optional)"""
        return self.required_params + self.optional_params
    
    def get_param_by_name(self, name: str) -> Optional[Parameter]:
        """Get parameter by name"""
        for param in self.get_all_params():
            if param.name == name:
                return param
        return None


class ExtractionStatus(Enum):
    """Status of parameter extraction"""
    SUCCESS = "success"
    MISSING_PARAMS = "missing_params"
    AMBIGUOUS = "ambiguous"
    VALIDATION_ERROR = "validation_error"
    NO_MATCH = "no_match"


@dataclass
class ParameterExtractionResult:
    """Result of parameter extraction from user input"""
    status: ExtractionStatus
    extracted_params: Dict[str, Any] = field(default_factory=dict)
    missing_params: List[str] = field(default_factory=list)
    confidence: float = 0.0
    ambiguous_references: List[str] = field(default_factory=list)
    needs_clarification: bool = False
    error_message: Optional[str] = None
    suggested_items: List[str] = field(default_factory=list)


@dataclass
class ValidationResult:
    """Result of parameter validation"""
    is_valid: bool
    errors: List[str] = field(default_factory=list)
    converted_params: Dict[str, Any] = field(default_factory=dict)
    applied_defaults: Dict[str, Any] = field(default_factory=dict)


class SessionMemoryManager:
    """
    Manages conversation context and item references across user interactions.
    Provides session lifecycle management and memory operations.
    """
    
    def __init__(self, max_history_size: int = 50, max_references: int = 100):
        self.sessions: Dict[str, SessionContext] = {}
        self.max_history_size = max_history_size
        self.max_references = max_references
        logger.info("SessionMemoryManager initialized")
    
    def create_session(self, session_id: str, user_id: str) -> SessionContext:
        """Create a new session with empty memory"""
        session = SessionContext(
            session_id=session_id,
            user_id=user_id
        )
        self.sessions[session_id] = session
        logger.info(f"Created new session: {session_id} for user: {user_id}")
        return session
    
    def get_session(self, session_id: str) -> Optional[SessionContext]:
        """Get existing session or None if not found"""
        return self.sessions.get(session_id)
    
    def get_or_create_session(self, session_id: str, user_id: str) -> SessionContext:
        """Get existing session or create new one"""
        session = self.get_session(session_id)
        if session is None:
            session = self.create_session(session_id, user_id)
        return session
    
    def store_item_reference(self, session_id: str, item_name: str, item_id: str, 
                           context: str, confidence: float = 1.0) -> None:
        """Store an item reference in session memory"""
        session = self.sessions.get(session_id)
        if not session:
            logger.warning(f"Session {session_id} not found for storing item reference")
            return
        
        # Create new item reference
        item_ref = ItemReference(
            item_id=item_id,
            item_name=item_name,
            mentioned_at=datetime.now(),
            context=context,
            confidence=confidence
        )
        
        # Add to session
        session.item_references.append(item_ref)
        session.update_timestamp()
        
        # Maintain memory size limits
        self._cleanup_old_references(session)
        
        logger.info(f"Stored item reference: {item_name} (ID: {item_id}) in session {session_id}")
    
    def resolve_item_reference(self, session_id: str, reference: str) -> Optional[ItemReference]:
        """Resolve an item reference using session memory"""
        session = self.sessions.get(session_id)
        if not session:
            return None
        
        reference_lower = reference.lower().strip()
        
        # Check for exact matches first
        for item_ref in reversed(session.item_references):  # Most recent first
            if item_ref.item_name.lower() == reference_lower:
                logger.info(f"Exact match found for '{reference}': {item_ref.item_name}")
                return item_ref
        
        # Check for partial matches
        candidates = []
        for item_ref in session.item_references:
            if reference_lower in item_ref.item_name.lower():
                candidates.append(item_ref)
        
        if len(candidates) == 1:
            logger.info(f"Partial match found for '{reference}': {candidates[0].item_name}")
            return candidates[0]
        elif len(candidates) > 1:
            # Return most recent if multiple matches
            most_recent = max(candidates, key=lambda x: x.mentioned_at)
            logger.info(f"Multiple matches for '{reference}', returning most recent: {most_recent.item_name}")
            return most_recent
        
        # Try fuzzy matching
        item_names = [ref.item_name for ref in session.item_references]
        matches = get_close_matches(reference, item_names, n=1, cutoff=0.6)
        
        if matches:
            # Find the ItemReference for the matched name
            for item_ref in reversed(session.item_references):
                if item_ref.item_name == matches[0]:
                    logger.info(f"Fuzzy match found for '{reference}': {item_ref.item_name}")
                    return item_ref
        
        logger.info(f"No match found for reference: '{reference}'")
        return None
    
    def get_recent_items(self, session_id: str, limit: int = 5, minutes: int = 30) -> List[ItemReference]:
        """Get recently mentioned items from session memory"""
        session = self.sessions.get(session_id)
        if not session:
            return []
        
        # Filter recent items and sort by recency
        recent_items = [
            ref for ref in session.item_references 
            if ref.is_recent(minutes)
        ]
        
        # Sort by mention time (most recent first) and limit
        recent_items.sort(key=lambda x: x.mentioned_at, reverse=True)
        return recent_items[:limit]
    
    def update_conversation_context(self, session_id: str, user_message: str, 
                                  agent_response: str, extracted_items: List[ItemReference] = None) -> None:
        """Update conversation history with new turn"""
        session = self.sessions.get(session_id)
        if not session:
            logger.warning(f"Session {session_id} not found for conversation update")
            return
        
        turn = ConversationTurn(
            user_message=user_message,
            agent_response=agent_response,
            timestamp=datetime.now(),
            extracted_items=extracted_items or []
        )
        
        session.conversation_history.append(turn)
        session.update_timestamp()
        
        # Maintain history size limits
        if len(session.conversation_history) > self.max_history_size:
            session.conversation_history = session.conversation_history[-self.max_history_size:]
        
        logger.info(f"Updated conversation context for session {session_id}")
    
    def set_last_recommendation(self, session_id: str, item_ref: ItemReference) -> None:
        """Set the last recommended item for context resolution"""
        session = self.sessions.get(session_id)
        if session:
            session.last_recommendation = item_ref
            session.update_timestamp()
            logger.info(f"Set last recommendation: {item_ref.item_name} for session {session_id}")
    
    def get_last_recommendation(self, session_id: str) -> Optional[ItemReference]:
        """Get the last recommended item"""
        session = self.sessions.get(session_id)
        if session and session.last_recommendation:
            # Check if recommendation is still recent (within 10 minutes)
            if session.last_recommendation.is_recent(10):
                return session.last_recommendation
        return None
    
    def clear_session(self, session_id: str) -> None:
        """Clear session memory"""
        if session_id in self.sessions:
            del self.sessions[session_id]
            logger.info(f"Cleared session: {session_id}")
    
    def cleanup_expired_sessions(self, hours: int = 24) -> int:
        """Clean up sessions older than specified hours"""
        cutoff_time = datetime.now() - timedelta(hours=hours)
        expired_sessions = [
            sid for sid, session in self.sessions.items()
            if session.updated_at < cutoff_time
        ]
        
        for session_id in expired_sessions:
            self.clear_session(session_id)
        
        logger.info(f"Cleaned up {len(expired_sessions)} expired sessions")
        return len(expired_sessions)
    
    def _cleanup_old_references(self, session: SessionContext) -> None:
        """Remove old item references to maintain memory limits"""
        if len(session.item_references) > self.max_references:
            # Keep most recent references
            session.item_references.sort(key=lambda x: x.mentioned_at, reverse=True)
            session.item_references = session.item_references[:self.max_references]
            logger.info(f"Cleaned up old item references for session {session.session_id}")


# Global session manager instance
session_manager = SessionMemoryManager()


def get_session_manager() -> SessionMemoryManager:
    """Get the global session manager instance"""
    return session_manager


class ParameterExtractor:
    """
    Extracts and validates function parameters from natural language input.
    Handles quantity extraction, item name matching, and parameter mapping.
    """
    
    def __init__(self, session_manager: SessionMemoryManager):
        self.session_manager = session_manager
        
        # Number word mappings
        self.number_words = {
            "zero": 0, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
            "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
            "a": 1, "an": 1, "single": 1, "double": 2, "triple": 3,
            "couple": 2, "pair": 2, "dozen": 12, "half": 0.5
        }
        
        # Common filler words to ignore
        self.filler_words = {
            'add', 'order', 'get', 'want', 'i', 'me', 'my', 'to', 'in', 'cart', 
            'for', 'please', 'can', 'you', 'some', 'a', 'an', 'the', 'and',
            'with', 'of', 'from', 'would', 'like', 'have', 'give', 'bring'
        }
        
        logger.info("ParameterExtractor initialized")
    
    def extract_parameters(self, user_input: str, function_signature: FunctionSignature, 
                         session_id: str) -> ParameterExtractionResult:
        """
        Extract parameters from user input for a specific function signature.
        Uses session memory for context resolution.
        """
        logger.info(f"Extracting parameters from: '{user_input}' for function: {function_signature.name}")
        
        # Initialize result
        result = ParameterExtractionResult(status=ExtractionStatus.SUCCESS)
        
        try:
            # Clean and tokenize input
            cleaned_input = self._clean_input(user_input)
            tokens = self._tokenize_input(cleaned_input)
            
            # Extract quantity if present
            quantity, remaining_tokens = self._extract_quantity(tokens)
            
            # Extract item references
            item_matches = self._extract_item_references(remaining_tokens, session_id)
            
            # Map to function parameters
            self._map_to_parameters(result, function_signature, quantity, item_matches, session_id)
            
            # Validate completeness
            self._validate_parameter_completeness(result, function_signature)
            
            logger.info(f"Parameter extraction result: {result.status.value}")
            return result
            
        except Exception as e:
            logger.error(f"Error during parameter extraction: {e}")
            result.status = ExtractionStatus.VALIDATION_ERROR
            result.error_message = f"Extraction failed: {str(e)}"
            return result
    
    def _clean_input(self, user_input: str) -> str:
        """Clean user input by removing extra whitespace and normalizing"""
        # Convert to lowercase and strip
        cleaned = user_input.lower().strip()
        
        # Remove extra whitespace
        cleaned = re.sub(r'\s+', ' ', cleaned)
        
        # Remove common punctuation that doesn't affect meaning
        cleaned = re.sub(r'[.,!?;]', '', cleaned)
        
        return cleaned
    
    def _tokenize_input(self, cleaned_input: str) -> List[str]:
        """Tokenize input into words, filtering out filler words"""
        words = cleaned_input.split()
        
        # Filter out filler words but keep them for context if needed
        meaningful_words = [word for word in words if word not in self.filler_words]
        
        return meaningful_words if meaningful_words else words  # Fallback to all words
    
    def _extract_quantity(self, tokens: List[str]) -> tuple[int, List[str]]:
        """
        Extract quantity from tokens and return remaining tokens.
        Returns (quantity, remaining_tokens)
        """
        quantity = 1  # Default quantity
        remaining_tokens = tokens.copy()
        
        # Look for numeric quantities
        for i, token in enumerate(tokens):
            # Check for direct numbers
            if token.isdigit():
                quantity = int(token)
                remaining_tokens.pop(i)
                logger.info(f"Extracted numeric quantity: {quantity}")
                break
            
            # Check for number words
            elif token in self.number_words:
                quantity = self.number_words[token]
                remaining_tokens.pop(i)
                logger.info(f"Extracted word quantity: {quantity} from '{token}'")
                break
            
            # Check for patterns like "2x", "3 of"
            elif re.match(r'(\d+)x?', token):
                match = re.match(r'(\d+)x?', token)
                quantity = int(match.group(1))
                remaining_tokens.pop(i)
                logger.info(f"Extracted pattern quantity: {quantity}")
                break
        
        return quantity, remaining_tokens
    
    def _extract_item_references(self, tokens: List[str], session_id: str) -> List[Dict[str, Any]]:
        """
        Extract item references from tokens using session memory and menu database.
        Returns list of potential item matches with confidence scores.
        """
        item_matches = []
        
        # Try different token combinations (single words, bigrams, trigrams)
        token_combinations = self._generate_token_combinations(tokens)
        
        for combination in token_combinations:
            reference_text = ' '.join(combination)
            
            # First try session memory
            session_match = self.session_manager.resolve_item_reference(session_id, reference_text)
            if session_match:
                item_matches.append({
                    'item_id': session_match.item_id,
                    'item_name': session_match.item_name,
                    'confidence': session_match.confidence * 0.9,  # Slight penalty for memory lookup
                    'source': 'session_memory',
                    'reference_text': reference_text
                })
                continue
            
            # Then try menu database (this will be implemented when we integrate)
            menu_matches = self._search_menu_database(reference_text)
            item_matches.extend(menu_matches)
        
        # Sort by confidence and remove duplicates
        item_matches = self._deduplicate_matches(item_matches)
        
        logger.info(f"Found {len(item_matches)} item matches for tokens: {tokens}")
        return item_matches
    
    def _generate_token_combinations(self, tokens: List[str]) -> List[List[str]]:
        """Generate different combinations of tokens to try for matching"""
        combinations = []
        
        # Single tokens
        for token in tokens:
            combinations.append([token])
        
        # Bigrams
        for i in range(len(tokens) - 1):
            combinations.append([tokens[i], tokens[i + 1]])
        
        # Trigrams
        for i in range(len(tokens) - 2):
            combinations.append([tokens[i], tokens[i + 1], tokens[i + 2]])
        
        # Full phrase
        if len(tokens) > 1:
            combinations.append(tokens)
        
        return combinations
    
    def _search_menu_database(self, reference_text: str) -> List[Dict[str, Any]]:
        """
        Search menu database for item matches using the MenuItem model.
        """
        try:
            # Import MenuItem here to avoid circular imports
            from modals import MenuItem
            
            matches = []
            search_lower = reference_text.lower()
            
            # Get all menu items
            menu_items = MenuItem.query.all()
            
            for item in menu_items:
                item_name = (item.name or '').lower()
                item_desc = (item.description or '').lower()
                item_ingredients = (item.ingredients or '').lower()
                
                confidence = 0.0
                
                # Exact name match
                if search_lower == item_name:
                    confidence = 1.0
                # Substring match in name
                elif search_lower in item_name:
                    confidence = 0.8
                # Word match in name
                elif any(word in item_name for word in search_lower.split()):
                    confidence = 0.7
                # Fuzzy match in name
                elif get_close_matches(search_lower, [item_name], n=1, cutoff=0.6):
                    confidence = 0.6
                # Match in description
                elif search_lower in item_desc:
                    confidence = 0.5
                # Match in ingredients
                elif search_lower in item_ingredients:
                    confidence = 0.4
                
                if confidence > 0:
                    matches.append({
                        'item_id': str(item.id),
                        'item_name': item.name,
                        'confidence': confidence,
                        'source': 'menu_database',
                        'description': item.description or '',
                        'price': float(item.price or 0)
                    })
            
            # Sort by confidence
            matches.sort(key=lambda x: x['confidence'], reverse=True)
            return matches[:5]  # Return top 5 matches
            
        except Exception as e:
            logger.error(f"Error searching menu database: {e}")
            return []
    
    def _deduplicate_matches(self, matches: List[Dict[str, Any]]) -> List[Dict[str, Any]]:
        """Remove duplicate matches and sort by confidence"""
        seen_items = set()
        unique_matches = []
        
        # Sort by confidence first
        matches.sort(key=lambda x: x['confidence'], reverse=True)
        
        for match in matches:
            item_key = (match['item_id'], match['item_name'])
            if item_key not in seen_items:
                seen_items.add(item_key)
                unique_matches.append(match)
        
        return unique_matches
    
    def _map_to_parameters(self, result: ParameterExtractionResult, signature: FunctionSignature,
                          quantity: int, item_matches: List[Dict[str, Any]], session_id: str) -> None:
        """Map extracted data to function parameters"""
        
        # Handle quantity parameter
        qty_param = signature.get_param_by_name('quantity')
        if qty_param:
            result.extracted_params['quantity'] = quantity
        
        # Handle item_id parameter
        item_id_param = signature.get_param_by_name('item_id')
        if item_id_param:
            if len(item_matches) == 1:
                result.extracted_params['item_id'] = item_matches[0]['item_id']
                result.confidence = item_matches[0]['confidence']
            elif len(item_matches) > 1:
                result.status = ExtractionStatus.AMBIGUOUS
                result.ambiguous_references = [match['item_name'] for match in item_matches]
                result.needs_clarification = True
            else:
                # Try to use last recommendation if available
                last_rec = self.session_manager.get_last_recommendation(session_id)
                if last_rec:
                    result.extracted_params['item_id'] = last_rec.item_id
                    result.confidence = 0.7  # Lower confidence for assumed reference
                    logger.info(f"Using last recommendation: {last_rec.item_name}")
                else:
                    result.status = ExtractionStatus.NO_MATCH
        
        # Handle item_name parameter (alternative to item_id)
        item_name_param = signature.get_param_by_name('item_name')
        if item_name_param and len(item_matches) == 1:
            result.extracted_params['item_name'] = item_matches[0]['item_name']
        
        # Handle user_id parameter (should come from session context)
        user_id_param = signature.get_param_by_name('user_id')
        if user_id_param:
            session = self.session_manager.get_session(session_id)
            if session:
                result.extracted_params['user_id'] = session.user_id
            else:
                result.extracted_params['user_id'] = 'guest'  # Default fallback
    
    def _validate_parameter_completeness(self, result: ParameterExtractionResult, 
                                       signature: FunctionSignature) -> None:
        """Validate that all required parameters are present"""
        missing_params = []
        
        for param in signature.required_params:
            if param.name not in result.extracted_params:
                missing_params.append(param.name)
        
        if missing_params:
            result.missing_params = missing_params
            if result.status == ExtractionStatus.SUCCESS:
                result.status = ExtractionStatus.MISSING_PARAMS
            result.needs_clarification = True
        
        logger.info(f"Parameter validation - Missing: {missing_params}")


class FunctionCallValidator:
    """
    Validates function parameters and applies type conversions and defaults.
    Ensures all function calls have complete and valid parameters.
    """
    
    def __init__(self):
        logger.info("FunctionCallValidator initialized")
    
    def validate_call(self, function_name: str, parameters: Dict[str, Any], 
                     signature: FunctionSignature) -> ValidationResult:
        """Validate a function call with its parameters"""
        logger.info(f"Validating function call: {function_name} with params: {parameters}")
        
        result = ValidationResult(is_valid=True)
        
        try:
            # Apply default values for missing optional parameters
            params_with_defaults = self.apply_defaults(parameters, signature)
            
            # Convert parameter types
            converted_params = self.convert_types(params_with_defaults, signature)
            
            # Validate required parameters are present
            self._validate_required_params(converted_params, signature, result)
            
            # Validate parameter types
            self._validate_parameter_types(converted_params, signature, result)
            
            if result.is_valid:
                result.converted_params = converted_params
                logger.info("Function call validation successful")
            else:
                logger.warning(f"Function call validation failed: {result.errors}")
            
            return result
            
        except Exception as e:
            logger.error(f"Error during function call validation: {e}")
            result.is_valid = False
            result.errors.append(f"Validation error: {str(e)}")
            return result
    
    def apply_defaults(self, parameters: Dict[str, Any], signature: FunctionSignature) -> Dict[str, Any]:
        """Apply default values for missing optional parameters"""
        params_with_defaults = parameters.copy()
        applied_defaults = {}
        
        for param in signature.optional_params:
            if param.name not in params_with_defaults and param.default_value is not None:
                params_with_defaults[param.name] = param.default_value
                applied_defaults[param.name] = param.default_value
        
        if applied_defaults:
            logger.info(f"Applied default values: {applied_defaults}")
        
        return params_with_defaults
    
    def convert_types(self, parameters: Dict[str, Any], signature: FunctionSignature) -> Dict[str, Any]:
        """Convert parameter types to match function signature"""
        converted_params = {}
        
        for param in signature.get_all_params():
            if param.name in parameters:
                value = parameters[param.name]
                
                try:
                    # Convert to target type
                    if param.type == int:
                        converted_params[param.name] = int(float(value))  # Handle "2.0" -> 2
                    elif param.type == float:
                        converted_params[param.name] = float(value)
                    elif param.type == str:
                        converted_params[param.name] = str(value)
                    elif param.type == bool:
                        converted_params[param.name] = bool(value)
                    else:
                        # For other types, keep as-is
                        converted_params[param.name] = value
                        
                except (ValueError, TypeError) as e:
                    logger.warning(f"Type conversion failed for {param.name}: {e}")
                    converted_params[param.name] = value  # Keep original value
        
        return converted_params
    
    def _validate_required_params(self, parameters: Dict[str, Any], signature: FunctionSignature,
                                result: ValidationResult) -> None:
        """Validate that all required parameters are present"""
        for param in signature.required_params:
            if param.name not in parameters:
                result.is_valid = False
                result.errors.append(f"Missing required parameter: {param.name}")
    
    def _validate_parameter_types(self, parameters: Dict[str, Any], signature: FunctionSignature,
                                result: ValidationResult) -> None:
        """Validate parameter types match signature"""
        for param in signature.get_all_params():
            if param.name in parameters:
                value = parameters[param.name]
                
                # Check type compatibility
                if not isinstance(value, param.type):
                    # Try to see if it's convertible
                    try:
                        if param.type == int:
                            int(float(value))
                        elif param.type == float:
                            float(value)
                        elif param.type == str:
                            str(value)
                        # If conversion succeeds, it's acceptable
                    except (ValueError, TypeError):
                        result.is_valid = False
                        result.errors.append(
                            f"Parameter {param.name} has invalid type. "
                            f"Expected {param.type.__name__}, got {type(value).__name__}"
                        )


class ContextResolver:
    """
    Resolves ambiguous references using conversation history and session memory.
    Handles disambiguation and clarification generation.
    """
    
    def __init__(self, session_manager: SessionMemoryManager):
        self.session_manager = session_manager
        logger.info("ContextResolver initialized")
    
    def resolve_item_reference(self, reference: str, session_id: str) -> Optional[str]:
        """
        Resolve an item reference to a specific item_id using context.
        Returns item_id if resolved, None if ambiguous or not found.
        """
        logger.info(f"Resolving item reference: '{reference}' for session: {session_id}")
        
        # Handle contextual references
        if self._is_contextual_reference(reference):
            return self._resolve_contextual_reference(reference, session_id)
        
        # Use session memory for direct resolution
        item_ref = self.session_manager.resolve_item_reference(session_id, reference)
        if item_ref:
            logger.info(f"Resolved '{reference}' to item_id: {item_ref.item_id}")
            return item_ref.item_id
        
        logger.info(f"Could not resolve reference: '{reference}'")
        return None
    
    def handle_ambiguous_reference(self, reference: str, candidates: List[str], 
                                 session_id: str) -> str:
        """
        Handle ambiguous references by generating clarification prompts.
        Returns a clarification message for the user.
        """
        logger.info(f"Handling ambiguous reference: '{reference}' with {len(candidates)} candidates")
        
        if len(candidates) <= 1:
            return self._handle_no_or_single_match(reference, candidates, session_id)
        
        # Generate clarification prompt for multiple matches
        clarification = self.generate_clarification_prompt(candidates)
        
        # Store the ambiguous context for follow-up resolution
        self._store_ambiguous_context(session_id, reference, candidates)
        
        return clarification
    
    def generate_clarification_prompt(self, ambiguous_items: List[str]) -> str:
        """Generate a user-friendly clarification prompt"""
        if len(ambiguous_items) == 0:
            return "I couldn't find any matching items. Could you please be more specific?"
        
        if len(ambiguous_items) == 1:
            return f"Did you mean '{ambiguous_items[0]}'?"
        
        # Multiple items - create numbered list
        prompt = "I found multiple items that match. Which one did you mean?\n\n"
        for i, item in enumerate(ambiguous_items[:5], 1):  # Limit to 5 options
            prompt += f"{i}. {item}\n"
        
        if len(ambiguous_items) > 5:
            prompt += f"\n...and {len(ambiguous_items) - 5} more options."
        
        prompt += "\nPlease tell me the number or name of the item you want."
        
        return prompt
    
    def resolve_clarification_response(self, user_response: str, session_id: str) -> Optional[str]:
        """
        Resolve user's clarification response to a specific item_id.
        Handles both numeric selections and name confirmations.
        """
        logger.info(f"Resolving clarification response: '{user_response}' for session: {session_id}")
        
        session = self.session_manager.get_session(session_id)
        if not session:
            return None
        
        # Check if there's stored ambiguous context
        ambiguous_context = getattr(session, '_ambiguous_context', None)
        if not ambiguous_context:
            logger.warning("No ambiguous context found for clarification")
            return None
        
        candidates = ambiguous_context.get('candidates', [])
        user_response = user_response.strip().lower()
        
        # Try numeric selection first
        if user_response.isdigit():
            selection_num = int(user_response)
            if 1 <= selection_num <= len(candidates):
                selected_item = candidates[selection_num - 1]
                logger.info(f"Numeric selection: {selection_num} -> {selected_item}")
                return self._resolve_item_name_to_id(selected_item, session_id)
        
        # Try name matching
        for candidate in candidates:
            if user_response in candidate.lower() or candidate.lower() in user_response:
                logger.info(f"Name match: '{user_response}' -> {candidate}")
                return self._resolve_item_name_to_id(candidate, session_id)
        
        # Try fuzzy matching on candidates
        matches = get_close_matches(user_response, [c.lower() for c in candidates], n=1, cutoff=0.6)
        if matches:
            # Find original candidate name
            for candidate in candidates:
                if candidate.lower() == matches[0]:
                    logger.info(f"Fuzzy match: '{user_response}' -> {candidate}")
                    return self._resolve_item_name_to_id(candidate, session_id)
        
        logger.warning(f"Could not resolve clarification response: '{user_response}'")
        return None
    
    def _is_contextual_reference(self, reference: str) -> bool:
        """Check if reference is contextual (e.g., 'that', 'the one you recommended')"""
        contextual_phrases = [
            'that', 'that one', 'this', 'this one', 'it',
            'the one you recommended', 'your recommendation', 'the recommended one',
            'the last one', 'previous', 'earlier', 'before',
            'same', 'same one', 'again'
        ]
        
        reference_lower = reference.lower().strip()
        return any(phrase in reference_lower for phrase in contextual_phrases)
    
    def _resolve_contextual_reference(self, reference: str, session_id: str) -> Optional[str]:
        """Resolve contextual references using conversation history"""
        reference_lower = reference.lower().strip()
        
        # Handle recommendation references
        if any(phrase in reference_lower for phrase in ['recommend', 'suggested', 'last one']):
            last_rec = self.session_manager.get_last_recommendation(session_id)
            if last_rec:
                logger.info(f"Resolved contextual reference to last recommendation: {last_rec.item_name}")
                return last_rec.item_id
        
        # Handle "that" or "this" - use most recent item
        if reference_lower in ['that', 'that one', 'this', 'this one', 'it']:
            recent_items = self.session_manager.get_recent_items(session_id, limit=1)
            if recent_items:
                logger.info(f"Resolved 'that' to most recent item: {recent_items[0].item_name}")
                return recent_items[0].item_id
        
        # Handle "same" or "again" - use most recent item
        if any(phrase in reference_lower for phrase in ['same', 'again']):
            recent_items = self.session_manager.get_recent_items(session_id, limit=1)
            if recent_items:
                logger.info(f"Resolved 'same/again' to most recent item: {recent_items[0].item_name}")
                return recent_items[0].item_id
        
        return None
    
    def _handle_no_or_single_match(self, reference: str, candidates: List[str], 
                                 session_id: str) -> str:
        """Handle cases with no matches or single match"""
        if len(candidates) == 0:
            # No matches - suggest alternatives
            recent_items = self.session_manager.get_recent_items(session_id, limit=3)
            if recent_items:
                suggestions = [item.item_name for item in recent_items]
                return (f"I couldn't find '{reference}' on our menu. "
                       f"Did you mean one of these recent items: {', '.join(suggestions)}?")
            else:
                return (f"I couldn't find '{reference}' on our menu. "
                       f"Could you please check the spelling or try a different item?")
        
        elif len(candidates) == 1:
            # Single match - confirm
            return f"Did you mean '{candidates[0]}'?"
        
        return "I'm not sure what you're looking for. Could you be more specific?"
    
    def _store_ambiguous_context(self, session_id: str, reference: str, candidates: List[str]) -> None:
        """Store ambiguous context for follow-up resolution"""
        session = self.session_manager.get_session(session_id)
        if session:
            # Store in session for later retrieval
            session._ambiguous_context = {
                'reference': reference,
                'candidates': candidates,
                'timestamp': datetime.now()
            }
            logger.info(f"Stored ambiguous context for session {session_id}")
    
    def _resolve_item_name_to_id(self, item_name: str, session_id: str) -> Optional[str]:
        """Resolve item name to item_id using session memory and database fallback"""
        # First try session memory
        item_ref = self.session_manager.resolve_item_reference(session_id, item_name)
        if item_ref:
            return item_ref.item_id
        
        # Fallback to menu database lookup
        try:
            from modals import MenuItem
            
            # Try exact match first
            menu_item = MenuItem.query.filter(MenuItem.name.ilike(item_name)).first()
            if menu_item:
                logger.info(f"Resolved '{item_name}' to database item_id: {menu_item.id}")
                return str(menu_item.id)
            
            # Try partial match
            menu_item = MenuItem.query.filter(MenuItem.name.ilike(f'%{item_name}%')).first()
            if menu_item:
                logger.info(f"Partial match: '{item_name}' -> {menu_item.name} (ID: {menu_item.id})")
                return str(menu_item.id)
            
        except Exception as e:
            logger.error(f"Error resolving item name to ID: {e}")
        
        logger.warning(f"Could not resolve item name to ID: {item_name}")
        return None


# Enhanced SessionMemoryManager with additional context methods
class EnhancedSessionMemoryManager(SessionMemoryManager):
    """
    Extended SessionMemoryManager with additional context resolution capabilities.
    """
    
    def store_recommendation_context(self, session_id: str, recommended_items: List[ItemReference]) -> None:
        """Store multiple recommended items for context resolution"""
        session = self.get_session(session_id)
        if not session:
            return
        
        # Store all recommended items
        for item_ref in recommended_items:
            self.store_item_reference(
                session_id, item_ref.item_name, item_ref.item_id,
                "recommendation", item_ref.confidence
            )
        
        # Set the first/best recommendation as the last recommendation
        if recommended_items:
            self.set_last_recommendation(session_id, recommended_items[0])
        
        logger.info(f"Stored recommendation context with {len(recommended_items)} items")
    
    def get_conversation_context(self, session_id: str, turns: int = 3) -> str:
        """Get formatted conversation context for debugging/logging"""
        session = self.get_session(session_id)
        if not session:
            return "No session context available"
        
        recent_turns = session.conversation_history[-turns:] if session.conversation_history else []
        
        context_lines = []
        for turn in recent_turns:
            context_lines.append(f"User: {turn.user_message}")
            context_lines.append(f"Agent: {turn.agent_response}")
            context_lines.append("---")
        
        return "\n".join(context_lines) if context_lines else "No conversation history"
    
    def debug_session_state(self, session_id: str) -> Dict[str, Any]:
        """Get debug information about session state"""
        session = self.get_session(session_id)
        if not session:
            return {"error": "Session not found"}
        
        return {
            "session_id": session.session_id,
            "user_id": session.user_id,
            "created_at": session.created_at.isoformat(),
            "updated_at": session.updated_at.isoformat(),
            "conversation_turns": len(session.conversation_history),
            "item_references": len(session.item_references),
            "recent_items": [
                {"name": ref.item_name, "mentioned_at": ref.mentioned_at.isoformat()}
                for ref in self.get_recent_items(session_id, limit=5)
            ],
            "last_recommendation": (
                session.last_recommendation.item_name 
                if session.last_recommendation else None
            )
        }


# Create enhanced global session manager
enhanced_session_manager = EnhancedSessionMemoryManager()


def get_enhanced_session_manager() -> EnhancedSessionMemoryManager:
    """Get the enhanced global session manager instance"""
    return enhanced_session_manager

class FallbackHandler:
    """
    Handles fallback behavior when parameters cannot be resolved through context.
    Provides menu database search and alternative suggestions.
    """
    
    def __init__(self, session_manager: SessionMemoryManager):
        self.session_manager = session_manager
        logger.info("FallbackHandler initialized")
    
    def handle_missing_parameters(self, extraction_result: ParameterExtractionResult,
                                signature: FunctionSignature, session_id: str) -> str:
        """
        Handle missing parameters by providing helpful prompts and suggestions.
        Returns a user-friendly message explaining what's needed.
        """
        logger.info(f"Handling missing parameters: {extraction_result.missing_params}")
        
        if not extraction_result.missing_params:
            return "All required parameters are present."
        
        # Handle different types of missing parameters
        if 'item_id' in extraction_result.missing_params or 'item_name' in extraction_result.missing_params:
            return self._handle_missing_item(session_id)
        
        if 'quantity' in extraction_result.missing_params:
            return self._handle_missing_quantity()
        
        # Generic missing parameter message
        missing_params_str = ', '.join(extraction_result.missing_params)
        return f"I need more information. Please specify: {missing_params_str}"
    
    def search_menu_database_fallback(self, search_term: str) -> List[Dict[str, Any]]:
        """
        Search menu database when session memory doesn't have matches.
        This will be implemented during integration with the existing menu system.
        """
        logger.info(f"Performing fallback menu search for: '{search_term}'")
        
        # TODO: Implement actual menu database search during integration
        # For now, return empty list - this will be filled when integrating with existing MenuItem model
        
        # Placeholder implementation
        try:
            # This will be replaced with actual MenuItem.query.all() during integration
            menu_items = self._get_menu_items_placeholder()
            
            matches = []
            search_lower = search_term.lower()
            
            for item in menu_items:
                item_name = item.get('name', '').lower()
                item_desc = item.get('description', '').lower()
                item_ingredients = item.get('ingredients', '').lower()
                
                # Check for matches in name, description, or ingredients
                if (search_lower in item_name or 
                    any(word in item_name for word in search_lower.split()) or
                    search_lower in item_desc or
                    search_lower in item_ingredients):
                    
                    # Calculate confidence based on match quality
                    confidence = self._calculate_match_confidence(search_term, item)
                    
                    matches.append({
                        'item_id': item.get('id', str(hash(item['name']))),
                        'item_name': item['name'],
                        'confidence': confidence,
                        'source': 'menu_database',
                        'description': item.get('description', ''),
                        'price': item.get('price', 0)
                    })
            
            # Sort by confidence and return top matches
            matches.sort(key=lambda x: x['confidence'], reverse=True)
            return matches[:5]  # Return top 5 matches
            
        except Exception as e:
            logger.error(f"Error in fallback menu search: {e}")
            return []
    
    def suggest_alternatives(self, failed_reference: str, session_id: str) -> List[str]:
        """
        Suggest alternative items when no matches are found.
        Uses recent items and popular menu items.
        """
        logger.info(f"Generating alternatives for failed reference: '{failed_reference}'")
        
        suggestions = []
        
        # Get recent items from session
        recent_items = self.session_manager.get_recent_items(session_id, limit=3)
        if recent_items:
            suggestions.extend([item.item_name for item in recent_items])
        
        # Get popular items from menu (placeholder implementation)
        popular_items = self._get_popular_items_placeholder()
        suggestions.extend(popular_items[:3])
        
        # Remove duplicates while preserving order
        seen = set()
        unique_suggestions = []
        for item in suggestions:
            if item not in seen:
                seen.add(item)
                unique_suggestions.append(item)
        
        return unique_suggestions[:5]  # Return top 5 suggestions
    
    def generate_no_match_response(self, reference: str, session_id: str) -> str:
        """Generate a helpful response when no matches are found"""
        alternatives = self.suggest_alternatives(reference, session_id)
        
        if alternatives:
            alt_list = ', '.join(alternatives)
            return (f"I couldn't find '{reference}' on our menu. "
                   f"Here are some alternatives you might like: {alt_list}. "
                   f"Which one interests you?")
        else:
            return (f"I couldn't find '{reference}' on our menu. "
                   f"Could you please check the spelling or try a different item? "
                   f"You can also ask me to show you our full menu.")
    
    def _handle_missing_item(self, session_id: str) -> str:
        """Handle missing item parameter"""
        # Check if there are recent items to suggest
        recent_items = self.session_manager.get_recent_items(session_id, limit=3)
        
        if recent_items:
            item_list = ', '.join([item.item_name for item in recent_items])
            return (f"Which item would you like to add? "
                   f"Recently mentioned: {item_list}. "
                   f"Or tell me a specific dish name.")
        else:
            return ("Which item would you like to add to your cart? "
                   "Please tell me the name of the dish you want.")
    
    def _handle_missing_quantity(self) -> str:
        """Handle missing quantity parameter"""
        return ("How many would you like? Please specify the quantity (e.g., 1, 2, three).")
    
    def _get_menu_items_placeholder(self) -> List[Dict[str, Any]]:
        """
        Get actual menu items from the database.
        """
        try:
            from modals import MenuItem
            
            menu_items = []
            for item in MenuItem.query.all():
                menu_items.append({
                    'id': str(item.id),
                    'name': item.name or '',
                    'description': item.description or '',
                    'ingredients': item.ingredients or '',
                    'price': float(item.price or 0)
                })
            
            return menu_items
            
        except Exception as e:
            logger.error(f"Error getting menu items: {e}")
            # Return sample items as fallback
            return [
                {
                    'id': '1',
                    'name': 'Paneer Butter Masala',
                    'description': 'Creamy tomato-based curry with paneer',
                    'ingredients': 'paneer, tomato, cream, spices',
                    'price': 12.99
                }
            ]
    
    def _get_popular_items_placeholder(self) -> List[str]:
        """
        Get popular items from the database (top 5 by order count or default list).
        """
        try:
            from modals import MenuItem, OrderItem
            
            # Try to get popular items by order count
            popular_items = []
            
            # Get order statistics
            order_stats = {}
            for order_item in OrderItem.query.all():
                item_name = order_item.item_name
                order_stats[item_name] = order_stats.get(item_name, 0) + (order_item.quantity or 0)
            
            # Sort by popularity and get top items
            if order_stats:
                sorted_items = sorted(order_stats.items(), key=lambda x: x[1], reverse=True)
                popular_items = [item[0] for item in sorted_items[:5]]
            
            # Fallback to first few menu items if no order history
            if not popular_items:
                menu_items = MenuItem.query.limit(5).all()
                popular_items = [item.name for item in menu_items if item.name]
            
            return popular_items[:5]
            
        except Exception as e:
            logger.error(f"Error getting popular items: {e}")
            return ['Paneer Butter Masala', 'Chicken Tikka Masala', 'Vegetable Biryani']
    
    def _calculate_match_confidence(self, search_term: str, item: Dict[str, Any]) -> float:
        """Calculate confidence score for menu item match"""
        search_lower = search_term.lower()
        item_name = item.get('name', '').lower()
        
        # Exact match gets highest confidence
        if search_lower == item_name:
            return 1.0
        
        # Substring match in name
        if search_lower in item_name:
            return 0.8
        
        # Word match in name
        search_words = search_lower.split()
        name_words = item_name.split()
        
        matching_words = sum(1 for word in search_words if word in name_words)
        if matching_words > 0:
            return 0.6 + (matching_words / len(search_words)) * 0.2
        
        # Fuzzy match
        matches = get_close_matches(search_lower, [item_name], n=1, cutoff=0.6)
        if matches:
            return 0.5
        
        # Match in description or ingredients
        item_desc = item.get('description', '').lower()
        item_ingredients = item.get('ingredients', '').lower()
        
        if search_lower in item_desc or search_lower in item_ingredients:
            return 0.4
        
        return 0.0


class ParameterExtractionOrchestrator:
    """
    Main orchestrator that coordinates all parameter extraction components.
    Provides a unified interface for the chatbot system.
    """
    
    def __init__(self):
        self.session_manager = get_enhanced_session_manager()
        self.parameter_extractor = ParameterExtractor(self.session_manager)
        self.context_resolver = ContextResolver(self.session_manager)
        self.function_validator = FunctionCallValidator()
        self.fallback_handler = FallbackHandler(self.session_manager)
        
        # Define function signatures for cart operations
        self.function_signatures = self._initialize_function_signatures()
        
        logger.info("ParameterExtractionOrchestrator initialized")
    
    def extract_and_validate_parameters(self, user_input: str, function_name: str, 
                                      session_id: str, user_id: str) -> Dict[str, Any]:
        """
        Main entry point for parameter extraction and validation.
        Returns a complete result with extracted parameters or error information.
        """
        logger.info(f"Processing parameter extraction for function: {function_name}")
        
        try:
            # Ensure session exists
            session = self.session_manager.get_or_create_session(session_id, user_id)
            
            # Get function signature
            signature = self.function_signatures.get(function_name)
            if not signature:
                return {
                    'success': False,
                    'error': f"Unknown function: {function_name}",
                    'message': "I'm not sure how to handle that request."
                }
            
            # Extract parameters
            extraction_result = self.parameter_extractor.extract_parameters(
                user_input, signature, session_id
            )
            
            # Handle different extraction statuses
            if extraction_result.status == ExtractionStatus.SUCCESS:
                # Validate parameters
                validation_result = self.function_validator.validate_call(
                    function_name, extraction_result.extracted_params, signature
                )
                
                if validation_result.is_valid:
                    return {
                        'success': True,
                        'parameters': validation_result.converted_params,
                        'confidence': extraction_result.confidence,
                        'message': 'Parameters extracted successfully'
                    }
                else:
                    return {
                        'success': False,
                        'error': 'Parameter validation failed',
                        'validation_errors': validation_result.errors,
                        'message': f"Parameter validation failed: {'; '.join(validation_result.errors)}"
                    }
            
            elif extraction_result.status == ExtractionStatus.AMBIGUOUS:
                # Handle ambiguous references
                clarification = self.context_resolver.handle_ambiguous_reference(
                    user_input, extraction_result.ambiguous_references, session_id
                )
                
                return {
                    'success': False,
                    'needs_clarification': True,
                    'clarification_message': clarification,
                    'message': clarification
                }
            
            elif extraction_result.status == ExtractionStatus.MISSING_PARAMS:
                # Handle missing parameters
                help_message = self.fallback_handler.handle_missing_parameters(
                    extraction_result, signature, session_id
                )
                
                return {
                    'success': False,
                    'missing_parameters': extraction_result.missing_params,
                    'help_message': help_message,
                    'message': help_message
                }
            
            elif extraction_result.status == ExtractionStatus.NO_MATCH:
                # Handle no matches found
                no_match_message = self.fallback_handler.generate_no_match_response(
                    user_input, session_id
                )
                
                return {
                    'success': False,
                    'no_match': True,
                    'message': no_match_message
                }
            
            else:
                # Handle other errors
                error_message = extraction_result.error_message or "Parameter extraction failed"
                return {
                    'success': False,
                    'error': error_message,
                    'message': error_message
                }
                
        except Exception as e:
            logger.error(f"Error in parameter extraction orchestration: {e}")
            return {
                'success': False,
                'error': f"System error: {str(e)}",
                'message': "I encountered an error processing your request. Please try again."
            }
    
    def handle_clarification_response(self, user_response: str, session_id: str) -> Dict[str, Any]:
        """
        Handle user's response to clarification prompts.
        Returns resolved parameters or further clarification needs.
        """
        logger.info(f"Handling clarification response: '{user_response}' for session: {session_id}")
        
        try:
            # Try to resolve the clarification
            resolved_item_id = self.context_resolver.resolve_clarification_response(
                user_response, session_id
            )
            
            if resolved_item_id:
                return {
                    'success': True,
                    'resolved_item_id': resolved_item_id,
                    'message': 'Clarification resolved successfully'
                }
            else:
                return {
                    'success': False,
                    'message': "I couldn't understand your selection. Please try again or be more specific."
                }
                
        except Exception as e:
            logger.error(f"Error handling clarification response: {e}")
            return {
                'success': False,
                'error': f"Error processing clarification: {str(e)}",
                'message': "I had trouble understanding your response. Please try again."
            }
    
    def store_mentioned_items(self, session_id: str, items: List[Dict[str, Any]], 
                            context: str = "mentioned") -> None:
        """
        Store items mentioned in conversation for future reference.
        Used when agent recommends items or user mentions them.
        """
        logger.info(f"Storing {len(items)} mentioned items for session: {session_id}")
        
        try:
            for item in items:
                self.session_manager.store_item_reference(
                    session_id=session_id,
                    item_name=item.get('name', ''),
                    item_id=item.get('id', ''),
                    context=context,
                    confidence=item.get('confidence', 1.0)
                )
        except Exception as e:
            logger.error(f"Error storing mentioned items: {e}")
    
    def _initialize_function_signatures(self) -> Dict[str, FunctionSignature]:
        """Initialize function signatures for cart operations"""
        signatures = {}
        
        # add_items_to_cart signature
        signatures['add_items_to_cart'] = FunctionSignature(
            name='add_items_to_cart',
            required_params=[
                Parameter('item_name', str, description='Name of the menu item to add')
            ],
            optional_params=[
                Parameter('quantity', int, default_value=1, description='Number of items to add'),
                Parameter('user_id', str, default_value='guest', description='User identifier')
            ]
        )
        
        # view_cart signature
        signatures['view_cart'] = FunctionSignature(
            name='view_cart',
            required_params=[],
            optional_params=[
                Parameter('user_id', str, default_value='guest', description='User identifier')
            ]
        )
        
        # remove_from_cart signature
        signatures['remove_from_cart'] = FunctionSignature(
            name='remove_from_cart',
            required_params=[
                Parameter('item_name', str, description='Name of the item to remove')
            ],
            optional_params=[
                Parameter('user_id', str, default_value='guest', description='User identifier')
            ]
        )
        
        return signatures


# Global orchestrator instance
parameter_orchestrator = ParameterExtractionOrchestrator()


def get_parameter_orchestrator() -> ParameterExtractionOrchestrator:
    """Get the global parameter extraction orchestrator"""
    return parameter_orchestrator