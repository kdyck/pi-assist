"""
Chat backend implementations for VoiceBot.

Provides pluggable backends for different LLM services including OpenAI, Llama.cpp, and echo.
"""

import asyncio
import time
from abc import ABC, abstractmethod
from typing import Optional, Dict, Any, List
import httpx
from loguru import logger

try:
    import openai
    OPENAI_AVAILABLE = True
except ImportError:
    OPENAI_AVAILABLE = False
    logger.warning("OpenAI library not available")

from ..config import ChatConfig
from ..utils.exceptions import ChatError
from ..utils.circuit_breaker import CircuitBreaker


class ChatBackend(ABC):
    """Abstract base class for chat backends."""
    
    @abstractmethod
    async def chat(self, message: str, context: Optional[List[Dict[str, str]]] = None) -> str:
        """Send a message and get a response."""
        pass
    
    @abstractmethod
    def close(self):
        """Cleanup backend resources."""
        pass


class OpenAIBackend(ChatBackend):
    """OpenAI API backend for chat."""
    
    def __init__(self, config: ChatConfig):
        if not OPENAI_AVAILABLE:
            raise ChatError("OpenAI library is not available")
        
        if not config.openai_api_key:
            raise ChatError("OpenAI API key is required")
        
        self.config = config
        self.client = openai.AsyncOpenAI(api_key=config.openai_api_key)
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=3,
            timeout=60.0,
            name="openai_chat"
        )
        
        # Rate limiting
        self._request_times: List[float] = []
        
        logger.info(f"Initialized OpenAI backend with model: {config.openai_model}")
    
    async def chat(self, message: str, context: Optional[List[Dict[str, str]]] = None) -> str:
        """Send a message to OpenAI and get a response."""
        try:
            # Check rate limiting
            if not self._check_rate_limit():
                raise ChatError("Rate limit exceeded")
            
            # Check circuit breaker
            if self.circuit_breaker.is_open:
                raise ChatError("OpenAI circuit breaker is open")
            
            # Prepare messages
            messages = self._prepare_messages(message, context)
            
            # Make API call with retries
            response_text = await self._make_api_call(messages)
            
            # Record success
            self.circuit_breaker.record_success()
            self._record_request()
            
            return response_text
            
        except Exception as e:
            self.circuit_breaker.record_failure()
            logger.error(f"OpenAI chat error: {e}")
            raise ChatError(f"OpenAI chat failed: {e}")
    
    def _prepare_messages(self, message: str, context: Optional[List[Dict[str, str]]] = None) -> List[Dict[str, str]]:
        """Prepare messages for OpenAI API."""
        messages = []
        
        # Add system message
        if self.config.system_prompt:
            messages.append({
                "role": "system",
                "content": self.config.system_prompt
            })
        
        # Add context messages if provided
        if context:
            messages.extend(context)
        
        # Add user message
        messages.append({
            "role": "user",
            "content": message
        })
        
        return messages
    
    async def _make_api_call(self, messages: List[Dict[str, str]]) -> str:
        """Make the actual API call with retries."""
        for attempt in range(self.config.max_retries):
            try:
                response = await self.client.chat.completions.create(
                    model=self.config.openai_model,
                    messages=messages,
                    max_tokens=self.config.openai_max_tokens,
                    temperature=self.config.openai_temperature,
                    timeout=30.0
                )
                
                if response.choices and len(response.choices) > 0:
                    content = response.choices[0].message.content
                    if content:
                        return content.strip()
                
                raise ChatError("Empty response from OpenAI")
                
            except Exception as e:
                logger.warning(f"OpenAI API attempt {attempt + 1} failed: {e}")
                
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_delay * (2 ** attempt))
                else:
                    raise e
    
    def _check_rate_limit(self) -> bool:
        """Check if request is within rate limits."""
        current_time = time.time()
        
        # Remove old requests outside the window
        cutoff_time = current_time - self.config.rate_limit_window
        self._request_times = [t for t in self._request_times if t > cutoff_time]
        
        # Check if we're under the limit
        return len(self._request_times) < self.config.rate_limit_requests
    
    def _record_request(self):
        """Record a request for rate limiting."""
        self._request_times.append(time.time())
    
    def close(self):
        """Cleanup OpenAI backend resources."""
        pass  # OpenAI client doesn't need explicit cleanup


class LlamaCppBackend(ChatBackend):
    """Llama.cpp HTTP server backend for chat."""
    
    def __init__(self, config: ChatConfig):
        self.config = config
        self.client = httpx.AsyncClient(timeout=config.llama_timeout)
        self.circuit_breaker = CircuitBreaker(
            failure_threshold=3,
            timeout=30.0,
            name="llama_cpp_chat"
        )
        
        logger.info(f"Initialized Llama.cpp backend with endpoint: {config.llama_endpoint}")
    
    async def chat(self, message: str, context: Optional[List[Dict[str, str]]] = None) -> str:
        """Send a message to Llama.cpp server and get a response."""
        try:
            # Check circuit breaker
            if self.circuit_breaker.is_open:
                raise ChatError("Llama.cpp circuit breaker is open")
            
            # Prepare the prompt
            prompt = self._prepare_prompt(message, context)
            
            # Make API call with retries
            response_text = await self._make_api_call(prompt)
            
            # Record success
            self.circuit_breaker.record_success()
            
            return response_text
            
        except Exception as e:
            self.circuit_breaker.record_failure()
            logger.error(f"Llama.cpp chat error: {e}")
            raise ChatError(f"Llama.cpp chat failed: {e}")
    
    def _prepare_prompt(self, message: str, context: Optional[List[Dict[str, str]]] = None) -> str:
        """Prepare prompt for Llama.cpp."""
        prompt_parts = []
        
        # Add system prompt
        if self.config.system_prompt:
            prompt_parts.append(f"System: {self.config.system_prompt}")
        
        # Add context if provided
        if context:
            for ctx_message in context:
                role = ctx_message.get("role", "user")
                content = ctx_message.get("content", "")
                prompt_parts.append(f"{role.title()}: {content}")
        
        # Add user message
        prompt_parts.append(f"User: {message}")
        prompt_parts.append("Assistant:")
        
        return "\n".join(prompt_parts)
    
    async def _make_api_call(self, prompt: str) -> str:
        """Make the actual API call to Llama.cpp server."""
        for attempt in range(self.config.max_retries):
            try:
                # Prepare request data
                data = {
                    "prompt": prompt,
                    "n_predict": self.config.openai_max_tokens,  # Reuse this setting
                    "temperature": self.config.openai_temperature,  # Reuse this setting
                    "stop": ["\nUser:", "\nSystem:"],
                    "stream": False
                }
                
                # Make request
                response = await self.client.post(
                    f"{self.config.llama_endpoint}/completion",
                    json=data
                )
                response.raise_for_status()
                
                # Parse response
                result = response.json()
                content = result.get("content", "")
                
                if content:
                    return content.strip()
                
                raise ChatError("Empty response from Llama.cpp")
                
            except httpx.HTTPError as e:
                logger.warning(f"Llama.cpp HTTP error attempt {attempt + 1}: {e}")
                
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_delay * (2 ** attempt))
                else:
                    raise ChatError(f"Llama.cpp HTTP error: {e}")
            
            except Exception as e:
                logger.warning(f"Llama.cpp API attempt {attempt + 1} failed: {e}")
                
                if attempt < self.config.max_retries - 1:
                    await asyncio.sleep(self.config.retry_delay * (2 ** attempt))
                else:
                    raise e
    
    async def close(self):
        """Cleanup Llama.cpp backend resources."""
        await self.client.aclose()


class EchoBackend(ChatBackend):
    """Echo backend for testing - simply echoes back the message."""
    
    def __init__(self, config: ChatConfig):
        self.config = config
        logger.info("Initialized Echo backend for testing")
    
    async def chat(self, message: str, context: Optional[List[Dict[str, str]]] = None) -> str:
        """Echo back the message with some modifications for testing."""
        # Simulate some processing time
        await asyncio.sleep(0.5)
        
        response_parts = []
        
        if self.config.system_prompt:
            response_parts.append(f"[System: {self.config.system_prompt[:50]}...]")
        
        if context:
            response_parts.append(f"[Context: {len(context)} messages]")
        
        response_parts.append(f"You said: {message}")
        
        # Add some variety to responses
        import random
        responses = [
            "I understand what you're saying.",
            "That's interesting, tell me more.",
            "I'm processing your request.",
            "Thanks for sharing that with me.",
            "I'm here to help you with that."
        ]
        
        response_parts.append(random.choice(responses))
        
        return " ".join(response_parts)
    
    def close(self):
        """Cleanup echo backend resources."""
        pass


class ChatManager:
    """High-level chat manager that handles backend selection and conversation context."""
    
    def __init__(self, config: ChatConfig):
        self.config = config
        self.backend: Optional[ChatBackend] = None
        self.conversation_history: List[Dict[str, str]] = []
        self.max_history_length = 10  # Keep last 10 exchanges
        
        self._initialize_backend()
    
    def _initialize_backend(self):
        """Initialize the appropriate chat backend."""
        try:
            if self.config.provider == "openai" and OPENAI_AVAILABLE:
                self.backend = OpenAIBackend(self.config)
            elif self.config.provider == "llama_cpp":
                self.backend = LlamaCppBackend(self.config)
            elif self.config.provider == "echo":
                self.backend = EchoBackend(self.config)
            else:
                # Fallback to echo for testing
                logger.warning(f"Unknown chat provider '{self.config.provider}', falling back to echo")
                self.backend = EchoBackend(self.config)
                
        except Exception as e:
            logger.error(f"Failed to initialize chat backend: {e}")
            # Final fallback to echo
            logger.info("Falling back to echo backend")
            self.backend = EchoBackend(self.config)
    
    async def chat(self, message: str, use_history: bool = True) -> str:
        """Send a message and get a response, optionally using conversation history."""
        if not self.backend:
            raise ChatError("No chat backend available")
        
        try:
            # Prepare context from conversation history
            context = None
            if use_history and self.conversation_history:
                context = self.conversation_history[-self.max_history_length:]
            
            # Get response from backend
            response = await self.backend.chat(message, context)
            
            # Update conversation history
            if use_history:
                self.conversation_history.append({"role": "user", "content": message})
                self.conversation_history.append({"role": "assistant", "content": response})
                
                # Trim history if it gets too long
                if len(self.conversation_history) > self.max_history_length * 2:
                    self.conversation_history = self.conversation_history[-self.max_history_length * 2:]
            
            # Limit response length
            if len(response) > self.config.openai_max_tokens * 4:  # Rough character limit
                response = response[:self.config.openai_max_tokens * 4] + "..."
            
            return response
            
        except Exception as e:
            logger.error(f"Chat failed: {e}")
            return "I'm sorry, I'm having trouble responding right now. Please try again."
    
    def clear_history(self):
        """Clear conversation history."""
        self.conversation_history.clear()
        logger.info("Conversation history cleared")
    
    def get_history_summary(self) -> str:
        """Get a summary of conversation history."""
        if not self.conversation_history:
            return "No conversation history"
        
        exchanges = len(self.conversation_history) // 2
        return f"Conversation history: {exchanges} exchanges"
    
    async def close(self):
        """Cleanup chat manager resources."""
        if self.backend:
            if hasattr(self.backend, 'close'):
                if asyncio.iscoroutinefunction(self.backend.close):
                    await self.backend.close()
                else:
                    self.backend.close()
            self.backend = None
        
        self.conversation_history.clear()
    
    def __del__(self):
        """Cleanup on destruction."""
        if self.backend:
            try:
                # Try to close synchronously if possible
                if hasattr(self.backend, 'close'):
                    if not asyncio.iscoroutinefunction(self.backend.close):
                        self.backend.close()
            except Exception as e:
                logger.warning(f"Error closing chat backend in destructor: {e}")