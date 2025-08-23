"""
Wake word detection implementation.

Supports OpenWakeWord for advanced detection and a simple keyword detector as fallback.
"""

import threading
import time
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, List, Callable
import numpy as np
from loguru import logger

try:
    import openwakeword
    from openwakeword import Model as OpenWakeWordModel
    OPENWAKEWORD_AVAILABLE = True
except ImportError:
    OPENWAKEWORD_AVAILABLE = False
    logger.warning("OpenWakeWord not available, falling back to simple keyword detector")

from ..config import WakeWordConfig
from ..utils.exceptions import WakeWordError, ModelError


class WakeWordDetector(ABC):
    """Abstract base class for wake word detectors."""
    
    @abstractmethod
    def detect(self, audio_chunk: np.ndarray) -> bool:
        """Detect wake word in audio chunk."""
        pass
    
    @abstractmethod
    def reset(self):
        """Reset detector state."""
        pass
    
    @abstractmethod
    def close(self):
        """Cleanup detector resources."""
        pass


class OpenWakeWordDetector(WakeWordDetector):
    """OpenWakeWord-based wake word detector."""
    
    def __init__(self, config: WakeWordConfig):
        if not OPENWAKEWORD_AVAILABLE:
            raise WakeWordError("OpenWakeWord is not available")
        
        self.config = config
        self.model: Optional[OpenWakeWordModel] = None
        self._load_model()
    
    def _load_model(self):
        """Load the OpenWakeWord model."""
        try:
            # If model path is specified, use custom model
            if self.config.model_path:
                model_path = Path(self.config.model_path)
                if not model_path.exists():
                    raise ModelError(f"Wake word model not found: {model_path}")
                
                logger.info(f"Loading custom wake word model: {model_path}")
                self.model = OpenWakeWordModel(
                    wakeword_models=[str(model_path)],
                    inference_framework="onnx"
                )
            else:
                # Use default model for the specified wake word
                logger.info(f"Loading default wake word model for: {self.config.wake_word}")
                self.model = OpenWakeWordModel(
                    wakeword_models=[self.config.wake_word],
                    inference_framework="onnx"
                )
            
            logger.info("Wake word model loaded successfully")
            
        except Exception as e:
            logger.error(f"Failed to load wake word model: {e}")
            raise WakeWordError(f"Failed to load wake word model: {e}")
    
    def detect(self, audio_chunk: np.ndarray) -> bool:
        """Detect wake word in audio chunk."""
        if self.model is None:
            return False
        
        try:
            # Ensure audio is in the correct format (float32, normalized)
            if audio_chunk.dtype != np.float32:
                audio_chunk = audio_chunk.astype(np.float32) / 32768.0
            
            # Get prediction scores
            prediction = self.model.predict(audio_chunk)
            
            # Check if any wake word exceeded threshold
            for wake_word, score in prediction.items():
                if score >= self.config.threshold:
                    logger.info(f"Wake word detected: {wake_word} (score: {score:.3f})")
                    return True
            
            return False
            
        except Exception as e:
            logger.error(f"Error during wake word detection: {e}")
            return False
    
    def reset(self):
        """Reset detector state."""
        if self.model:
            try:
                self.model.reset()
            except Exception as e:
                logger.warning(f"Error resetting wake word model: {e}")
    
    def close(self):
        """Cleanup detector resources."""
        self.model = None


class SimpleKeywordDetector(WakeWordDetector):
    """Simple keyword detector using basic string matching on transcribed audio."""
    
    def __init__(self, config: WakeWordConfig):
        self.config = config
        self.keywords = [kw.lower() for kw in config.keywords]
        self._audio_buffer: List[np.ndarray] = []
        self._buffer_duration = 0.0
        self._sample_rate = 16000  # Assumed sample rate
        
        logger.info(f"Initialized simple keyword detector with keywords: {self.keywords}")
    
    def detect(self, audio_chunk: np.ndarray) -> bool:
        """
        Simple detection by accumulating audio and checking for energy patterns.
        
        Note: This is a basic implementation. In practice, you would need
        speech recognition to transcribe the audio and then search for keywords.
        """
        # Add audio chunk to buffer
        self._audio_buffer.append(audio_chunk)
        chunk_duration = len(audio_chunk) / self._sample_rate
        self._buffer_duration += chunk_duration
        
        # Keep buffer to reasonable size (e.g., 3 seconds)
        max_buffer_duration = 3.0
        while self._buffer_duration > max_buffer_duration and self._audio_buffer:
            removed_chunk = self._audio_buffer.pop(0)
            removed_duration = len(removed_chunk) / self._sample_rate
            self._buffer_duration -= removed_duration
        
        # Simple energy-based detection (very basic)
        # In a real implementation, this would use speech recognition
        if len(self._audio_buffer) > 0:
            combined_audio = np.concatenate(self._audio_buffer)
            energy = np.mean(np.abs(combined_audio))
            
            # Arbitrary threshold for speech-like energy
            if energy > 1000:  # Adjust threshold as needed
                logger.debug(f"Energy spike detected: {energy}")
                # In practice, transcribe this audio and check for keywords
                # For now, return a random detection for demo purposes
                import random
                if random.random() < 0.01:  # 1% chance for demo
                    logger.info("Wake word detected (simple detector - demo mode)")
                    self.reset()
                    return True
        
        return False
    
    def reset(self):
        """Reset detector state."""
        self._audio_buffer.clear()
        self._buffer_duration = 0.0
    
    def close(self):
        """Cleanup detector resources."""
        self.reset()


class WakeWordManager:
    """Manages wake word detection with threading support."""
    
    def __init__(self, config: WakeWordConfig):
        self.config = config
        self.detector: Optional[WakeWordDetector] = None
        self.is_running = False
        self.detection_callbacks: List[Callable[[], None]] = []
        self._detection_thread: Optional[threading.Thread] = None
        self._audio_queue: List[np.ndarray] = []
        self._queue_lock = threading.Lock()
        
        self._initialize_detector()
    
    def _initialize_detector(self):
        """Initialize the appropriate wake word detector."""
        try:
            if self.config.provider == "openwakeword" and OPENWAKEWORD_AVAILABLE:
                self.detector = OpenWakeWordDetector(self.config)
                logger.info("Initialized OpenWakeWord detector")
            else:
                if self.config.provider == "openwakeword":
                    logger.warning("OpenWakeWord not available, falling back to simple detector")
                self.detector = SimpleKeywordDetector(self.config)
                logger.info("Initialized simple keyword detector")
                
        except Exception as e:
            logger.error(f"Failed to initialize wake word detector: {e}")
            # Fall back to simple detector
            try:
                self.detector = SimpleKeywordDetector(self.config)
                logger.info("Fell back to simple keyword detector")
            except Exception as fallback_e:
                logger.error(f"Failed to initialize fallback detector: {fallback_e}")
                raise WakeWordError(f"Failed to initialize any wake word detector: {e}")
    
    def add_detection_callback(self, callback: Callable[[], None]):
        """Add a callback to be called when wake word is detected."""
        self.detection_callbacks.append(callback)
    
    def remove_detection_callback(self, callback: Callable[[], None]):
        """Remove a detection callback."""
        if callback in self.detection_callbacks:
            self.detection_callbacks.remove(callback)
    
    def start_listening(self):
        """Start wake word detection in a separate thread."""
        if self.is_running:
            logger.warning("Wake word detection is already running")
            return
        
        if not self.detector:
            raise WakeWordError("No wake word detector available")
        
        self.is_running = True
        self._detection_thread = threading.Thread(target=self._detection_loop, daemon=True)
        self._detection_thread.start()
        
        logger.info("Started wake word detection")
    
    def stop_listening(self):
        """Stop wake word detection."""
        if not self.is_running:
            return
        
        self.is_running = False
        
        if self._detection_thread:
            self._detection_thread.join(timeout=5.0)
            if self._detection_thread.is_alive():
                logger.warning("Wake word detection thread did not stop gracefully")
        
        logger.info("Stopped wake word detection")
    
    def add_audio_chunk(self, audio_chunk: np.ndarray):
        """Add audio chunk to the detection queue."""
        if not self.is_running:
            return
        
        with self._queue_lock:
            self._audio_queue.append(audio_chunk)
            
            # Limit queue size to prevent memory issues
            max_queue_size = 100
            if len(self._audio_queue) > max_queue_size:
                self._audio_queue.pop(0)
    
    def _detection_loop(self):
        """Main detection loop running in separate thread."""
        logger.info("Wake word detection loop started")
        
        while self.is_running:
            try:
                # Get audio chunks from queue
                audio_chunks = []
                with self._queue_lock:
                    if self._audio_queue:
                        audio_chunks = self._audio_queue.copy()
                        self._audio_queue.clear()
                
                # Process audio chunks
                for chunk in audio_chunks:
                    if not self.is_running:
                        break
                    
                    try:
                        if self.detector and self.detector.detect(chunk):
                            logger.info("Wake word detected!")
                            self._trigger_callbacks()
                            # Reset detector after detection
                            self.detector.reset()
                            break
                    except Exception as e:
                        logger.error(f"Error in wake word detection: {e}")
                
                # Sleep briefly to prevent high CPU usage
                time.sleep(0.01)
                
            except Exception as e:
                logger.error(f"Error in wake word detection loop: {e}")
                time.sleep(0.1)
        
        logger.info("Wake word detection loop stopped")
    
    def _trigger_callbacks(self):
        """Trigger all registered detection callbacks."""
        for callback in self.detection_callbacks:
            try:
                callback()
            except Exception as e:
                logger.error(f"Error in wake word detection callback: {e}")
    
    def reset(self):
        """Reset the wake word detector state."""
        if self.detector:
            self.detector.reset()
        
        with self._queue_lock:
            self._audio_queue.clear()
    
    def close(self):
        """Cleanup resources."""
        self.stop_listening()
        
        if self.detector:
            self.detector.close()
            self.detector = None
        
        self.detection_callbacks.clear()
    
    def __del__(self):
        """Cleanup on destruction."""
        self.close()