"""
Text-to-Speech (TTS) implementation with multiple backend support.

Supports Piper (offline) and eSpeak for speech synthesis.
"""

import subprocess
import tempfile
import asyncio
from abc import ABC, abstractmethod
from pathlib import Path
from typing import Optional
import numpy as np
from loguru import logger

try:
    import piper
    PIPER_AVAILABLE = True
except ImportError:
    PIPER_AVAILABLE = False
    logger.warning("Piper TTS not available")

from ..config import TTSConfig
from ..utils.exceptions import TTSError, ModelError


class TTSBackend(ABC):
    """Abstract base class for TTS backends."""
    
    @abstractmethod
    def synthesize(self, text: str) -> np.ndarray:
        """Synthesize text to speech audio."""
        pass
    
    @abstractmethod
    def close(self):
        """Cleanup backend resources."""
        pass


class PiperTTS(TTSBackend):
    """Piper-based offline text-to-speech."""
    
    def __init__(self, config: TTSConfig):
        if not PIPER_AVAILABLE:
            raise TTSError("Piper TTS is not available")
        
        self.config = config
        self.voice: Optional[piper.PiperVoice] = None
        self._load_voice()
    
    def _load_voice(self):
        """Load the Piper voice model."""
        try:
            voice_path = self._get_voice_path()
            
            if not voice_path.exists():
                logger.info(f"Piper voice not found at {voice_path}, downloading...")
                self._download_voice(voice_path)
            
            logger.info(f"Loading Piper voice from: {voice_path}")
            self.voice = piper.PiperVoice.load(str(voice_path))
            
            logger.info("Piper voice loaded successfully")
            
        except Exception as e:
            logger.error(f"Failed to load Piper voice: {e}")
            raise ModelError(f"Failed to load Piper voice: {e}")
    
    def _get_voice_path(self) -> Path:
        """Get the path to the Piper voice model."""
        if self.config.piper_model_path:
            return Path(self.config.piper_model_path)
        
        # Default voice path
        voice_name = self.config.piper_voice
        return Path("models") / "piper" / voice_name
    
    def _download_voice(self, voice_path: Path):
        """Download Piper voice if not present."""
        voice_path.parent.mkdir(parents=True, exist_ok=True)
        
        # Piper voices are typically distributed as .onnx and .onnx.json files
        # This is a placeholder - in practice, you'd download from the appropriate source
        logger.info(f"Please manually download Piper voice '{self.config.piper_voice}' to {voice_path}")
        raise ModelError(f"Piper voice not found and auto-download not implemented: {voice_path}")
    
    def synthesize(self, text: str) -> np.ndarray:
        """Synthesize text using Piper."""
        if not self.voice:
            raise TTSError("Piper voice not loaded")
        
        try:
            # Limit text length
            if len(text) > self.config.max_response_length:
                text = text[:self.config.max_response_length] + "..."
            
            # Synthesize speech
            audio_stream = self.voice.synthesize_stream(text)
            
            # Collect audio data
            audio_data = []
            for audio_chunk in audio_stream:
                audio_data.append(audio_chunk)
            
            if not audio_data:
                return np.array([], dtype=np.float32)
            
            # Combine chunks
            audio = np.concatenate(audio_data)
            
            # Apply speed adjustment if needed
            if self.config.piper_speed != 1.0:
                audio = self._adjust_speed(audio, self.config.piper_speed)
            
            logger.debug(f"Piper synthesized {len(text)} chars to {len(audio)} samples")
            
            return audio
            
        except Exception as e:
            logger.error(f"Piper synthesis error: {e}")
            raise TTSError(f"Piper synthesis failed: {e}")
    
    def _adjust_speed(self, audio: np.ndarray, speed: float) -> np.ndarray:
        """Adjust audio playback speed."""
        try:
            from scipy import signal
            # Simple speed adjustment by resampling
            new_length = int(len(audio) / speed)
            return signal.resample(audio, new_length).astype(np.float32)
        except ImportError:
            logger.warning("scipy not available for speed adjustment")
            return audio
    
    def close(self):
        """Cleanup Piper resources."""
        self.voice = None


class EspeakTTS(TTSBackend):
    """eSpeak-based text-to-speech using system command."""
    
    def __init__(self, config: TTSConfig):
        self.config = config
        self._check_espeak_availability()
        logger.info(f"Initialized eSpeak TTS with voice: {config.espeak_voice}")
    
    def _check_espeak_availability(self):
        """Check if eSpeak is available on the system."""
        try:
            result = subprocess.run(
                ["espeak", "--version"],
                capture_output=True,
                text=True,
                timeout=5
            )
            
            if result.returncode != 0:
                raise TTSError("eSpeak not found or not working")
                
        except subprocess.TimeoutExpired:
            raise TTSError("eSpeak command timed out")
        except FileNotFoundError:
            raise TTSError("eSpeak not installed")
        except Exception as e:
            raise TTSError(f"eSpeak availability check failed: {e}")
    
    def synthesize(self, text: str) -> np.ndarray:
        """Synthesize text using eSpeak."""
        try:
            # Limit text length
            if len(text) > self.config.max_response_length:
                text = text[:self.config.max_response_length] + "..."
            
            # Create temporary file for output
            with tempfile.NamedTemporaryFile(suffix='.wav', delete=False) as tmp_file:
                tmp_path = Path(tmp_file.name)
            
            try:
                # Build eSpeak command
                cmd = [
                    "espeak",
                    "-v", self.config.espeak_voice,
                    "-s", str(self.config.espeak_speed),
                    "-p", str(self.config.espeak_pitch),
                    "-w", str(tmp_path),
                    text
                ]
                
                # Run eSpeak
                result = subprocess.run(
                    cmd,
                    capture_output=True,
                    text=True,
                    timeout=self.config.timeout
                )
                
                if result.returncode != 0:
                    raise TTSError(f"eSpeak failed: {result.stderr}")
                
                # Read generated audio file
                audio_data = self._read_wav_file(tmp_path)
                
                logger.debug(f"eSpeak synthesized {len(text)} chars to {len(audio_data)} samples")
                
                return audio_data
                
            finally:
                # Clean up temporary file
                if tmp_path.exists():
                    tmp_path.unlink()
            
        except subprocess.TimeoutExpired:
            raise TTSError(f"eSpeak synthesis timeout ({self.config.timeout}s)")
        except Exception as e:
            logger.error(f"eSpeak synthesis error: {e}")
            raise TTSError(f"eSpeak synthesis failed: {e}")
    
    def _read_wav_file(self, wav_path: Path) -> np.ndarray:
        """Read WAV file and return audio data."""
        try:
            import wave
            
            with wave.open(str(wav_path), 'rb') as wav_file:
                frames = wav_file.readframes(wav_file.getnframes())
                sample_rate = wav_file.getframerate()
                
                # Convert to numpy array
                if wav_file.getsampwidth() == 2:  # 16-bit
                    audio_data = np.frombuffer(frames, dtype=np.int16)
                    # Convert to float32 and normalize
                    audio_data = audio_data.astype(np.float32) / 32768.0
                else:
                    raise TTSError(f"Unsupported sample width: {wav_file.getsampwidth()}")
                
                return audio_data
                
        except Exception as e:
            raise TTSError(f"Failed to read WAV file: {e}")
    
    def close(self):
        """Cleanup eSpeak resources."""
        pass  # No resources to cleanup for eSpeak


class TTSManager:
    """High-level TTS manager that handles backend selection and audio processing."""
    
    def __init__(self, config: TTSConfig):
        self.config = config
        self.backend: Optional[TTSBackend] = None
        self._initialize_backend()
    
    def _initialize_backend(self):
        """Initialize the appropriate TTS backend."""
        try:
            if self.config.provider == "piper" and PIPER_AVAILABLE:
                self.backend = PiperTTS(self.config)
                logger.info("Initialized Piper TTS backend")
            elif self.config.provider == "espeak":
                self.backend = EspeakTTS(self.config)
                logger.info("Initialized eSpeak TTS backend")
            else:
                # Try fallback to eSpeak
                logger.warning(f"TTS provider '{self.config.provider}' not available, trying eSpeak")
                self.backend = EspeakTTS(self.config)
                
        except Exception as e:
            logger.error(f"Failed to initialize TTS backend: {e}")
            # Try final fallback
            try:
                if self.config.provider != "espeak":
                    logger.info("Falling back to eSpeak TTS")
                    self.backend = EspeakTTS(self.config)
                else:
                    raise TTSError("No TTS backends available")
            except Exception as fallback_e:
                logger.error(f"Fallback TTS backend also failed: {fallback_e}")
                raise TTSError("No TTS backends available")
    
    def synthesize(self, text: str) -> Optional[np.ndarray]:
        """Synthesize text to speech audio."""
        if not self.backend:
            raise TTSError("No TTS backend available")
        
        if not text or not text.strip():
            logger.warning("Empty text provided for TTS")
            return None
        
        try:
            # Clean up text
            text = self._clean_text(text.strip())
            
            if not text:
                return None
            
            # Synthesize audio
            audio_data = self.backend.synthesize(text)
            
            if len(audio_data) == 0:
                logger.warning("TTS produced no audio")
                return None
            
            return audio_data
            
        except Exception as e:
            logger.error(f"TTS synthesis failed: {e}")
            return None  # Return None instead of raising to allow graceful handling
    
    def _clean_text(self, text: str) -> str:
        """Clean text for better TTS synthesis."""
        # Remove or replace problematic characters
        replacements = {
            '"': '',
            '"': '',
            '"': '',
            ''': "'",
            ''': "'",
            '…': '...',
            '–': '-',
            '—': '-',
        }
        
        for old, new in replacements.items():
            text = text.replace(old, new)
        
        # Remove excessive whitespace
        text = ' '.join(text.split())
        
        return text
    
    async def synthesize_async(self, text: str) -> Optional[np.ndarray]:
        """Synthesize text asynchronously (runs in thread pool)."""
        loop = asyncio.get_event_loop()
        return await loop.run_in_executor(None, self.synthesize, text)
    
    def save_audio(self, audio_data: np.ndarray, output_path: Path, sample_rate: int = 22050):
        """Save audio data to a WAV file."""
        try:
            import wave
            
            # Convert float32 audio to int16
            if audio_data.dtype == np.float32:
                audio_int16 = (audio_data * 32767).astype(np.int16)
            else:
                audio_int16 = audio_data.astype(np.int16)
            
            # Write WAV file
            with wave.open(str(output_path), 'wb') as wav_file:
                wav_file.setnchannels(1)  # Mono
                wav_file.setsampwidth(2)  # 16-bit
                wav_file.setframerate(sample_rate)
                wav_file.writeframes(audio_int16.tobytes())
            
            logger.debug(f"Saved TTS audio to: {output_path}")
            
        except Exception as e:
            logger.error(f"Failed to save audio: {e}")
            raise TTSError(f"Failed to save audio: {e}")
    
    def close(self):
        """Cleanup TTS resources."""
        if self.backend:
            self.backend.close()
            self.backend = None
    
    def __del__(self):
        """Cleanup on destruction."""
        self.close()