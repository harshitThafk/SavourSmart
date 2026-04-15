# Design Document: Strict Parameter Extraction

## Overview

The Strict Parameter Extraction feature addresses critical failures in the AI Food chatbot where the agent cannot confidently extract required function arguments from user requests. Currently, when users make natural requests like "add 2 kebab for me", the system fails because it cannot extract the required `item_id` parameter for cart operations. This design implements a comprehensive solution using session memory, intelligent context resolution, and strict parameter validation to ensure reliable function calls.

## Architecture

The system follows a layered architecture with clear separation of concerns:

```
┌─────────────────────────────────────────────────────────────┐
│                    User Interface Layer                     │
├─────────────────────────────────────────────────────────────┤
│                 Natural Language Processing                 │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐ │
│  │ Intent Detection│  │Parameter Extract│  │Context Resol│ │
│  └─────────────────┘  └─────────────────┘  └─────────────┘ │
├─────────────────────────────────────────────────────────────┤
│                    Session Memory Layer                     │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐ │
│  │ Conversation    │  │ Item References │  │ Context     │ │
│  │ History         │  │ Cache           │  │ Tracking    │ │
│  └─────────────────┘  └─────────────────┘  └─────────────┘ │
├─────────────────────────────────────────────────────────────┤
│                 Parameter Validation Layer                  │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐ │
│  │ Type Validation │  │ Required Params │  │ Default     │ │
│  │                 │  │ Check           │  │ Values      │ │
│  └─────────────────┘  └─────────────────┘  └─────────────┘ │
├─────────────────────────────────────────────────────────────┤
│                    Function Execution Layer                 │
│  ┌─────────────────┐  ┌─────────────────┐  ┌─────────────┐ │
│  │ Cart Operations │  │ Menu Queries    │  │ Order       │ │
│  │                 │  │                 │  │ Processing  │ │
│  └─────────────────┘  └─────────────────┘  └─────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

## Components and Interfaces

### SessionMemoryManager
Manages conversation context and item references across user interactions.

**Interface:**
```python
class SessionMemoryManager:
    def store_item_reference(self, item_name: str, item_id: str, timestamp: datetime) -> None
    def resolve_item_reference(self, reference: str) -> Optional[ItemReference]
    def get_recent_items(self, limit: int = 5) -> List[ItemReference]
    def clear_session(self) -> None
    def update_conversation_context(self, message: str, response: str) -> None
```

### ParameterExtractor
Extracts and validates function parameters from natural language input.

**Interface:**
```python
class ParameterExtractor:
    def extract_parameters(self, user_input: str, function_signature: FunctionSignature) -> ParameterExtractionResult
    def validate_parameters(self, params: Dict[str, Any], signature: FunctionSignature) -> ValidationResult
    def resolve_missing_parameters(self, params: Dict[str, Any], context: SessionContext) -> Dict[str, Any]
```

### ContextResolver
Resolves ambiguous references using conversation history and session memory.

**Interface:**
```python
class ContextResolver:
    def resolve_item_reference(self, reference: str, session_memory: SessionMemoryManager) -> Optional[str]
    def handle_ambiguous_reference(self, reference: str, candidates: List[str]) -> str
    def generate_clarification_prompt(self, ambiguous_items: List[str]) -> str
```

### FunctionCallValidator
Ensures all function calls have complete and valid parameters before execution.

**Interface:**
```python
class FunctionCallValidator:
    def validate_call(self, function_name: str, parameters: Dict[str, Any]) -> ValidationResult
    def apply_defaults(self, parameters: Dict[str, Any], signature: FunctionSignature) -> Dict[str, Any]
    def convert_types(self, parameters: Dict[str, Any], signature: FunctionSignature) -> Dict[str, Any]
```

## Data Models

### ItemReference
```python
@dataclass
class ItemReference:
    item_id: str
    item_name: str
    mentioned_at: datetime
    context: str  # How it was mentioned
    confidence: float  # Confidence in the reference
```

### SessionContext
```python
@dataclass
class SessionContext:
    session_id: str
    user_id: str
    conversation_history: List[ConversationTurn]
    item_references: List[ItemReference]
    last_recommendation: Optional[ItemReference]
    created_at: datetime
    updated_at: datetime
```

### ParameterExtractionResult
```python
@dataclass
class ParameterExtractionResult:
    extracted_params: Dict[str, Any]
    missing_params: List[str]
    confidence: float
    ambiguous_references: List[str]
    needs_clarification: bool
```

### FunctionSignature
```python
@dataclass
class FunctionSignature:
    name: str
    required_params: List[Parameter]
    optional_params: List[Parameter]
    return_type: Type
```

### Parameter
```python
@dataclass
class Parameter:
    name: str
    type: Type
    default_value: Optional[Any]
    description: str
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*

### Property Reflection

After reviewing all properties identified in the prework, I identified several areas for consolidation:

- Properties 1.1 and 5.2 both deal with storing items in memory - these can be combined into a comprehensive storage property
- Properties 2.2 and 3.2 both deal with context resolution - these can be combined into a single resolution property  
- Properties 4.1 and 4.5 both deal with parameter validation and execution - these can be combined
- Properties 1.3 and 3.1 both deal with handling multiple matches - these can be combined
- Properties 2.3 and 3.4 both deal with asking for clarification - these can be combined

Property 1: Item storage and retrieval consistency
*For any* conversation where items are mentioned or recommended, those items should be stored in session memory and retrievable for later reference
**Validates: Requirements 1.1, 5.2**

Property 2: Context resolution accuracy  
*For any* user reference to items using names, partial names, or contextual phrases ("that item", "the one you recommended"), the system should resolve them to the correct item_id using session memory and conversation history
**Validates: Requirements 1.2, 2.2, 3.2**

Property 3: Ambiguity handling consistency
*For any* ambiguous item reference that matches multiple items, the system should present clarification options rather than guessing
**Validates: Requirements 1.3, 3.1**

Property 4: Parameter extraction completeness
*For any* user request requiring function parameters, all required parameters should be extracted or resolved before function execution
**Validates: Requirements 2.1, 4.1, 4.5**

Property 5: Fallback behavior reliability
*For any* scenario where parameters cannot be resolved through context, the system should request missing information with specific guidance
**Validates: Requirements 2.3, 3.4**

Property 6: Default value application
*For any* function call where optional parameters are not specified, the system should apply correct default values as defined in function signatures
**Validates: Requirements 2.4, 2.5**

Property 7: Type conversion robustness
*For any* parameter with incorrect type, the system should convert to the correct type or request valid input
**Validates: Requirements 4.4**

Property 8: Memory management efficiency
*For any* session with large conversation history, the system should prioritize recent items while maintaining key context for resolution
**Validates: Requirements 5.4**

Property 9: Session lifecycle integrity
*For any* new session, memory should start empty, and for any ended session, memory should be cleared
**Validates: Requirements 5.1, 5.5**

Property 10: Clarification handling completeness
*For any* user clarification provided in response to ambiguous requests, the system should update session memory and proceed with corrected parameters
**Validates: Requirements 3.5**

## Error Handling

The system implements comprehensive error handling at multiple levels:

### Parameter Extraction Errors
- **Missing Parameters**: Attempt context resolution, then request user input
- **Invalid Types**: Convert when possible, otherwise request correct format
- **Ambiguous References**: Present options for user selection
- **No Matches Found**: Suggest alternatives from menu database

### Session Memory Errors
- **Memory Corruption**: Reinitialize session with error logging
- **Storage Failures**: Graceful degradation to stateless operation
- **Retrieval Errors**: Fall back to menu database search

### Context Resolution Errors
- **Multiple Matches**: Present disambiguation options
- **No Context Available**: Request specific item information
- **Stale References**: Update with fresh menu data

### Function Call Errors
- **Validation Failures**: Detailed error messages with correction guidance
- **Execution Errors**: Rollback and inform user of failure
- **Timeout Errors**: Retry with exponential backoff

## Testing Strategy

### Unit Testing
- Test individual components in isolation
- Mock external dependencies (database, session storage)
- Verify error handling paths
- Test edge cases for parameter extraction and validation

### Property-Based Testing
The system will use **Hypothesis** for Python as the property-based testing library. Each property-based test will run a minimum of 100 iterations to ensure comprehensive coverage of the input space.

Property-based tests will be tagged with comments explicitly referencing the correctness properties:
- Format: `**Feature: strict-parameter-extraction, Property {number}: {property_text}**`
- Each correctness property will be implemented by a single property-based test
- Tests will generate random conversation scenarios, item references, and function call parameters

### Integration Testing
- Test complete user interaction flows
- Verify session memory persistence across requests
- Test real-time context resolution with actual menu data
- Validate function call execution with database operations

### Performance Testing
- Memory usage under high conversation volume
- Response time for parameter extraction and validation
- Session memory cleanup efficiency
- Concurrent user session handling