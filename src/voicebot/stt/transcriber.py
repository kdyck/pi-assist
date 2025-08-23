"""
Speech-to-Text (STT) implementation with multiple backend support.

Supports Vosk (offline) and Whisper.cpp for speech recognition.
"""

import json
import tempfile
import wave
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional, Dict, Any
import numpy as np
from loguru import logger

try:
    import vosk
    VOSK_AVAILABLE = True
except ImportError:
    VOSK_AVAILABLE = False
    logger.warning("Vosk not available")

try:
    import whisper_cpp
    WHISPER_AVAILABLE = True
except ImportError:
    WHISPER_AVAILABLE = False
    logger.warning("Whisper.cpp not available")

from ..config import STTConfig
from ..utils.exceptions import STTError, ModelError


class STTBackend(ABC):
    """Abstract base class for STT backends."""
    
    @abstractmethod
    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> str:
        """Transcribe audio data to text."""
        pass
    
    @abstractmethod
    def close(self):
        """Cleanup backend resources."""
        pass


class VoskSTT(STTBackend):
    """Vosk-based offline speech recognition."""
    
    def __init__(self, config: STTConfig):
        if not VOSK_AVAILABLE:
            raise STTError("Vosk is not available")
        
        self.config = config
        self.model: Optional[vosk.Model] = None
        self.recognizer: Optional[vosk.KaldiRecognizer] = None
        self._load_model()
    
    def _load_model(self):
        """Load the Vosk model."""
        try:
            model_path = self._get_model_path()
            
            if not model_path.exists():
                logger.info(f"Vosk model not found at {model_path}, downloading...")
                self._download_model(model_path)
            
            logger.info(f"Loading Vosk model from: {model_path}")
            self.model = vosk.Model(str(model_path))
            
            # Create recognizer with 16kHz sample rate
            self.recognizer = vosk.KaldiRecognizer(self.model, 16000)
            
            logger.info("Vosk model loaded successfully")
            
        except Exception as e:
            logger.error(f"Failed to load Vosk model: {e}")
            raise ModelError(f"Failed to load Vosk model: {e}")
    
    def _get_model_path(self) -> Path:
        """Get the path to the Vosk model."""
        if self.config.vosk_model_path:
            return Path(self.config.vosk_model_path)
        
        # Default model path
        model_name = "vosk-model-en-us-0.22"
        return Path("models") / model_name
    
    def _download_model(self, model_path: Path):
        """Download Vosk model if not present."""
        import urllib.request
        import zipfile
        
        model_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Download model
        url = self.config.vosk_model_url
        zip_path = model_path.parent / f"{model_path.name}.zip"
        
        logger.info(f"Downloading Vosk model from: {url}")
        urllib.request.urlretrieve(url, zip_path)
        
        # Extract model
        with zipfile.ZipFile(zip_path, 'r') as zip_ref:
            zip_ref.extractall(model_path.parent)
        
        # Clean up zip file
        zip_path.unlink()
        
        logger.info(f"Vosk model downloaded and extracted to: {model_path}")
    
    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> str:
        """Transcribe audio data using Vosk."""
        if not self.recognizer:
            raise STTError("Vosk recognizer not initialized")
        
        try:
            # Ensure audio is 16-bit PCM
            if audio_data.dtype != np.int16:
                audio_data = audio_data.astype(np.int16)
            
            # Resample if needed (Vosk expects 16kHz)
            if sample_rate != 16000:
                audio_data = self._resample_audio(audio_data, sample_rate, 16000)
            
            # Reset recognizer state
            self.recognizer.Reset()
            
            # Process audio in chunks
            chunk_size = 4000  # Process in 4000 sample chunks
            for i in range(0, len(audio_data), chunk_size):
                chunk = audio_data[i:i + chunk_size]
                self.recognizer.AcceptWaveform(chunk.tobytes())
            
            # Get final result
            result = self.recognizer.FinalResult()
            result_dict = json.loads(result)
            
            text = result_dict.get('text', '').strip()
            confidence = result_dict.get('confidence', 0.0)
            
            logger.debug(f"Vosk transcription: '{text}' (confidence: {confidence:.3f})")
            
            return text
            
        except Exception as e:
            logger.error(f"Vosk transcription error: {e}")
            raise STTError(f"Vosk transcription failed: {e}")
    
    def _resample_audio(self, audio: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
        """Simple audio resampling using scipy if available."""
        try:
            from scipy import signal
            return signal.resample(
                audio, 
                int(len(audio) * to_rate / from_rate)
            ).astype(np.int16)
        except ImportError:
            logger.warning("scipy not available for resampling, using original audio")
            return audio
    
    def close(self):
        """Cleanup Vosk resources."""
        self.recognizer = None
        self.model = None


class WhisperSTT(STTBackend):
    """Whisper.cpp-based speech recognition."""
    
    def __init__(self, config: STTConfig):
        if not WHISPER_AVAILABLE:
            raise STTError("Whisper.cpp is not available")
        
        self.config = config
        self.model: Optional[whisper_cpp.Whisper] = None
        self._load_model()
    
    def _load_model(self):
        """Load the Whisper model."""
        try:
            model_path = self._get_model_path()
            
            if not model_path.exists():
                logger.info(f"Whisper model not found at {model_path}, downloading...")
                self._download_model(model_path)
            
            logger.info(f"Loading Whisper model from: {model_path}")
            self.model = whisper_cpp.Whisper(str(model_path))
            
            logger.info("Whisper model loaded successfully")
            
        except Exception as e:
            logger.error(f"Failed to load Whisper model: {e}")
            raise ModelError(f"Failed to load Whisper model: {e}")
    
    def _get_model_path(self) -> Path:
        """Get the path to the Whisper model."""
        if self.config.whisper_model_path:
            return Path(self.config.whisper_model_path)
        
        # Default model path
        model_name = f"ggml-{self.config.whisper_model_size}.bin"
        return Path("models") / model_name
    
    def _download_model(self, model_path: Path):
        """Download Whisper model if not present."""
        import urllib.request
        
        model_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Whisper model URLs
        base_url = "https://huggingface.co/ggerganov/whisper.cpp/resolve/main"
        model_filename = model_path.name
        url = f"{base_url}/{model_filename}"
        
        logger.info(f"Downloading Whisper model from: {url}")
        urllib.request.urlretrieve(url, model_path)
        
        logger.info(f"Whisper model downloaded to: {model_path}")
    
    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> str:
        """Transcribe audio data using Whisper."""
        if not self.model:
            raise STTError("Whisper model not initialized")
        
        try:
            # Convert audio to the format Whisper expects (float32, normalized)
            if audio_data.dtype == np.int16:
                audio_float = audio_data.astype(np.float32) / 32768.0
            else:
                audio_float = audio_data.astype(np.float32)
            
            # Resample to 16kHz if needed
            if sample_rate != 16000:
                audio_float = self._resample_audio(audio_float, sample_rate, 16000)
            
            # Transcribe using Whisper
            segments = self.model.transcribe(audio_float)
            
            # Combine all segments
            text = " ".join(segment.text.strip() for segment in segments)
            text = text.strip()
            
            logger.debug(f"Whisper transcription: '{text}'")
            
            return text
            
        except Exception as e:
            logger.error(f"Whisper transcription error: {e}")
            raise STTError(f"Whisper transcription failed: {e}")
    
    def _resample_audio(self, audio: np.ndarray, from_rate: int, to_rate: int) -> np.ndarray:
        """Simple audio resampling."""
        try:
            from scipy import signal
            return signal.resample(
                audio, 
                int(len(audio) * to_rate / from_rate)
            ).astype(np.float32)
        except ImportError:
            logger.warning("scipy not available for resampling, using original audio")
            return audio
    
    def close(self):
        """Cleanup Whisper resources."""
        self.model = None


class STTManager:
    """High-level STT manager that handles backend selection and fallbacks."""
    
    def __init__(self, config: STTConfig):
        self.config = config
        self.backend: Optional[STTBackend] = None
        self._initialize_backend()
    
    def _initialize_backend(self):
        """Initialize the appropriate STT backend."""
        try:
            if self.config.provider == "vosk" and VOSK_AVAILABLE:
                self.backend = VoskSTT(self.config)
                logger.info("Initialized Vosk STT backend")
            elif self.config.provider == "whisper" and WHISPER_AVAILABLE:
                self.backend = WhisperSTT(self.config)
                logger.info("Initialized Whisper STT backend")
            else:
                # Try fallbacks
                if VOSK_AVAILABLE:
                    logger.warning(f"Requested STT provider '{self.config.provider}' not available, using Vosk")
                    self.backend = VoskSTT(self.config)
                elif WHISPER_AVAILABLE:
                    logger.warning(f"Requested STT provider '{self.config.provider}' not available, using Whisper")
                    self.backend = WhisperSTT(self.config)
                else:
                    raise STTError("No STT backends available")
        
        except Exception as e:
            logger.error(f"Failed to initialize STT backend: {e}")
            raise STTError(f"Failed to initialize STT backend: {e}")
    
    def transcribe(self, audio_data: np.ndarray, sample_rate: int = 16000) -> str:
        """Transcribe audio data to text."""
        if not self.backend:
            raise STTError("No STT backend available")
        
        try:
            # Validate input
            if len(audio_data) == 0:
                return ""
            
            # Check minimum audio length (e.g., 0.1 seconds)
            min_samples = int(0.1 * sample_rate)
            if len(audio_data) < min_samples:
                logger.debug("Audio too short for transcription")
                return ""
            
            # Transcribe
            text = self.backend.transcribe(audio_data, sample_rate)
            
            # Basic text cleaning
            text = text.strip()
            if len(text) > self.config.timeout * 10:  # Rough sanity check
                text = text[:self.config.timeout * 10]
            
            return text
            
        except Exception as e:
            logger.error(f"Transcription failed: {e}")
            return ""  # Return empty string on failure rather than raising
    
    def transcribe_file(self, audio_file: Path) -> str:
        """Transcribe audio from a file."""
        try:
            # Read audio file
            with wave.open(str(audio_file), 'rb') as wav_file:
                frames = wav_file.readframes(wav_file.getnframes())
                sample_rate = wav_file.getframerate()
                
                # Convert to numpy array
                audio_data = np.frombuffer(frames, dtype=np.int16)
                
                return self.transcribe(audio_data, sample_rate)
                
        except Exception as e:
            logger.error(f"Failed to transcribe file {audio_file}: {e}")
            return ""
    
    def save_audio_for_transcription(self, audio_data: np.ndarray, sample_rate: int = 16000) -> Path:
        """Save audio data to a temporary file for debugging/analysis."""
        try:
            # Create temporary file
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp_file:
                tmp_path = Path(tmp_file.name)
            
            # Write audio to WAV file
            with wave.open(str(tmp_path), 'wb') as wav_file:
                wav_file.setnchannels(1)  # Mono
                wav_file.setsampwidth(2)  # 16-bit
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_data.tobytes())
            
            logger.debug(f"Saved audio for transcription: {tmp_path}")
            return tmp_path
            
        except Exception as e:
            logger.error(f"Failed to save audio for transcription: {e}")
            raise STTError(f"Failed to save audio: {e}")
    
    def close(self):
        """Cleanup STT resources."""
        if self.backend:
            self.backend.close()
            self.backend = None
    
    def __del__(self):
        """Cleanup on destruction."""
        self.close()