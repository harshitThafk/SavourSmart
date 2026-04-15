# Conversational Memory Design Document

## Overview

The conversational memory feature will enhance the AIFood chatbot by implementing persistent conversation history that enables multi-turn interactions. This system will store complete conversation context including user messages, assistant responses, function calls, and function responses, allowing users to make follow-up requests without repeating context.

## Architecture

The conversational memory system follows a layered architecture:

1. **API Layer**: The `/api/ai/chat` endpoint handles incoming requests and coordinates with the session store
2. **Session Management Layer**: Manages conversation sessions and provides a consistent interface for storing/retrieving conversation history
3. **Storage Layer**: Implements the actual storage mechanism (in-memory dictionary with Redis as future enhancement)
4. **Agent Integration Layer**: Ensures the ChatbotAgent receives complete conversation context for intelligent responses

## Components and Interfaces

### ConversationStore Class

```python
class ConversationStore:
    def __init__(self, storage_type: str = "memory"):
        """Initialize conversation store with specified storage type"""
        
    def get_conversation(self, user_id: str) -> List[Dict]:
        """Retrieve complete conversation history for a user"""
        
    def add_message(self, user_id: str, role: str, content: str, metadata: Dict = None):
        """Add a message to the conversation history"""
        
    def clear_conversation(self, user_id: str):
        """Clear conversation history for a user"""
        
    def cleanup_expired_sessions(self, max_age_hours: int = 24):
        """Remove old conversation sessions"""
```

### Enhanced Chat Endpoint

The `/api/ai/chat` endpoint will be modified to:
- Initialize conversation store on startup
- Retrieve existing conversation history before processing new messages
- Store both user messages and assistant responses
- Pass complete conversation context to the ChatbotAgent

### ChatbotAgent Integration

The ChatbotAgent will be enhanced to:
- Accept conversation history as input parameter
- Use conversation context for resolving ambiguous references
- Maintain conversation state for multi-turn interactions

## Data Models

### Message Structure

```python
{
    "role": str,  # "user", "assistant", "function", "function_response"
    "content": str,  # The actual message content
    "timestamp": str,  # ISO format timestamp
    "metadata": {  # Optional additional data
        "function_name": str,  # For function calls
        "function_args": dict,  # For function calls
        "user_id": str,
        "session_id": str
    }
}
```

### Conversation Session

```python
{
    "user_id": str,
    "session_id": str,
    "created_at": str,
    "last_activity": str,
    "messages": List[Message],
    "context": {  # Persistent context across messages
        "current_cart_items": List[str],
        "mentioned_allergies": List[str],
        "last_recommendation": str,
        "pending_action": str  # e.g., "awaiting_confirmation"
    }
}
```

## Correctness Properties

*A property is a characteristic or behavior that should hold true across all valid executions of a system-essentially, a formal statement about what the system should do. Properties serve as the bridge between human-readable specifications and machine-verifiable correctness guarantees.*
Property 1: Follow-up message history retrieval
*For any* user session with existing conversation history, when a follow-up message is sent, the chat endpoint should retrieve the complete conversation history before processing the message
**Validates: Requirements 1.1**

Property 2: Complete contents array inclusion
*For any* user message being processed, the chat endpoint should include the full conversation history in the request to the Gemini API
**Validates: Requirements 1.2**

Property 3: Context continuity across messages
*For any* conversation session, when multiple messages are sent sequentially, each message should have access to all previous conversation context
**Validates: Requirements 1.4**

Property 4: First message initialization
*For any* new user session, when the first message is sent, the chat endpoint should initialize a new conversation history in the session store
**Validates: Requirements 2.1**

Property 5: Message append completeness
*For any* conversation session, when messages are sent, both user messages and assistant responses should be appended to the conversation history in chronological order
**Validates: Requirements 2.2**

Property 6: All message types storage
*For any* conversation involving different message types (user, assistant, function calls, function responses), all message types should be stored in the conversation history
**Validates: Requirements 2.3**

Property 7: Complete retrieval consistency
*For any* stored conversation history, when retrieved, the complete contents array should match what was originally stored
**Validates: Requirements 2.4**

Property 8: Session cleanup effectiveness
*For any* expired conversation sessions, when cleanup is triggered, the expired sessions should be removed from the session store
**Validates: Requirements 2.5**

Property 9: User ID keying consistency
*For any* conversation history storage operation, the session store should use the user_id as the primary key for storage and retrieval
**Validates: Requirements 3.1**

Property 10: Size limit enforcement
*For any* conversation history that exceeds configured limits, the session store should enforce appropriate size limits to prevent excessive memory usage
**Validates: Requirements 3.3**

Property 11: Concurrent access safety
*For any* simultaneous access by multiple users, the session store should handle concurrent operations without data corruption
**Validates: Requirements 3.4**

Property 12: Structured format consistency
*For any* conversation data being stored, the session store should use a structured format that maintains consistency across all operations
**Validates: Requirements 4.2**

Property 13: Interface abstraction consistency
*For any* storage mechanism implementation, the chat endpoint should use a consistent interface regardless of the underlying storage technology
**Validates: Requirements 4.3**

Property 14: Logging completeness
*For any* session store operation, appropriate log messages should be generated for debugging and troubleshooting purposes
**Validates: Requirements 4.4**

Property 15: Metadata extensibility preservation
*For any* addition of new metadata fields, existing conversation functionality should continue to work without breaking
**Validates: Requirements 4.5**

## Error Handling

### Storage Failures
- If session store is unavailable, fall back to stateless operation with warning
- If conversation retrieval fails, initialize empty conversation and log error
- If storage write fails, continue processing but log error for monitoring

### Memory Management
- Implement conversation history size limits (default: 50 messages per session)
- Automatic cleanup of sessions older than 24 hours
- Graceful degradation when memory limits are reached

### Concurrency Issues
- Use thread-safe operations for session store access
- Implement proper locking for conversation updates
- Handle race conditions in session initialization

## Testing Strategy

### Unit Testing
- Test ConversationStore class methods with various inputs
- Test message serialization and deserialization
- Test session cleanup and expiration logic
- Test concurrent access scenarios

### Property-Based Testing
The testing strategy will use Python's `hypothesis` library for property-based testing. Each correctness property will be implemented as a property-based test that runs a minimum of 100 iterations to verify the property holds across various inputs.

### Integration Testing
- Test complete conversation flows through the chat endpoint
- Test integration with ChatbotAgent and conversation context
- Test storage mechanism switching and configuration
- Test error handling and fallback scenarios

### Performance Testing
- Load testing with multiple concurrent users
- Memory usage testing with large conversation histories
- Response time testing for conversation retrieval operations