"""
Circuit breaker pattern implementation for resilient error handling.

Prevents cascading failures by temporarily disabling failing components.
"""

import time
from enum import Enum
from typing import Callable, Any, Optional
from dataclasses import dataclass
from loguru import logger


class CircuitState(Enum):
    """Circuit breaker states."""
    CLOSED = "closed"      # Normal operation
    OPEN = "open"          # Circuit is open, calls are blocked
    HALF_OPEN = "half_open"  # Testing if service has recovered


@dataclass
class CircuitBreakerConfig:
    """Configuration for circuit breaker."""
    failure_threshold: int = 5
    timeout: float = 60.0
    half_open_max_calls: int = 3


class CircuitBreaker:
    """Circuit breaker implementation for fault tolerance."""
    
    def __init__(
        self,
        failure_threshold: int = 5,
        timeout: float = 60.0,
        half_open_max_calls: int = 3,
        name: str = "circuit_breaker"
    ):
        self.failure_threshold = failure_threshold
        self.timeout = timeout
        self.half_open_max_calls = half_open_max_calls
        self.name = name
        
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._last_failure_time = 0.0
        self._half_open_calls = 0
        
        logger.info(f"Initialized circuit breaker '{name}' with threshold {failure_threshold}")
    
    @property
    def state(self) -> CircuitState:
        """Get current circuit state."""
        return self._state
    
    @property
    def is_open(self) -> bool:
        """Check if circuit is open."""
        self._update_state()
        return self._state == CircuitState.OPEN
    
    @property
    def is_closed(self) -> bool:
        """Check if circuit is closed."""
        self._update_state()
        return self._state == CircuitState.CLOSED
    
    @property
    def is_half_open(self) -> bool:
        """Check if circuit is half-open."""
        self._update_state()
        return self._state == CircuitState.HALF_OPEN
    
    def _update_state(self):
        """Update circuit state based on current conditions."""
        current_time = time.time()
        
        if self._state == CircuitState.OPEN:
            # Check if timeout has passed to transition to half-open
            if current_time - self._last_failure_time >= self.timeout:
                self._state = CircuitState.HALF_OPEN
                self._half_open_calls = 0
                logger.info(f"Circuit breaker '{self.name}' transitioned to HALF_OPEN")
    
    def record_success(self):
        """Record a successful operation."""
        if self._state == CircuitState.HALF_OPEN:
            self._half_open_calls += 1
            
            # If we've had enough successful calls, close the circuit
            if self._half_open_calls >= self.half_open_max_calls:
                self._state = CircuitState.CLOSED
                self._failure_count = 0
                logger.info(f"Circuit breaker '{self.name}' transitioned to CLOSED")
        
        elif self._state == CircuitState.CLOSED:
            # Reset failure count on success
            self._failure_count = 0
    
    def record_failure(self):
        """Record a failed operation."""
        self._failure_count += 1
        self._last_failure_time = time.time()
        
        if self._state == CircuitState.HALF_OPEN:
            # Any failure in half-open state transitions back to open
            self._state = CircuitState.OPEN
            logger.warning(f"Circuit breaker '{self.name}' transitioned back to OPEN")
        
        elif self._state == CircuitState.CLOSED:
            # Check if we've exceeded the failure threshold
            if self._failure_count >= self.failure_threshold:
                self._state = CircuitState.OPEN
                logger.warning(
                    f"Circuit breaker '{self.name}' OPENED after {self._failure_count} failures"
                )
    
    def reset(self):
        """Manually reset the circuit breaker to closed state."""
        self._state = CircuitState.CLOSED
        self._failure_count = 0
        self._half_open_calls = 0
        logger.info(f"Circuit breaker '{self.name}' manually reset to CLOSED")
    
    def __call__(self, func: Callable) -> Callable:
        """Decorator for protecting functions with circuit breaker."""
        def wrapper(*args, **kwargs):
            if self.is_open:
                logger.warning(f"Circuit breaker '{self.name}' is OPEN, blocking call")
                raise CircuitBreakerOpenError(f"Circuit breaker '{self.name}' is open")
            
            try:
                result = func(*args, **kwargs)
                self.record_success()
                return result
            except Exception as e:
                self.record_failure()
                raise e
        
        return wrapper
    
    def call(self, func: Callable, *args, **kwargs) -> Any:
        """Execute function through circuit breaker."""
        if self.is_open:
            logger.warning(f"Circuit breaker '{self.name}' is OPEN, blocking call")
            raise CircuitBreakerOpenError(f"Circuit breaker '{self.name}' is open")
        
        try:
            result = func(*args, **kwargs)
            self.record_success()
            return result
        except Exception as e:
            self.record_failure()
            raise e
    
    def get_stats(self) -> dict:
        """Get circuit breaker statistics."""
        return {
            'name': self.name,
            'state': self._state.value,
            'failure_count': self._failure_count,
            'failure_threshold': self.failure_threshold,
            'timeout': self.timeout,
            'last_failure_time': self._last_failure_time,
            'half_open_calls': self._half_open_calls if self._state == CircuitState.HALF_OPEN else None
        }


class CircuitBreakerOpenError(Exception):
    """Exception raised when circuit breaker is open."""
    pass