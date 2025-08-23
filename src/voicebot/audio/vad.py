"""
Voice Activity Detection (VAD) using WebRTC VAD.

Segments audio into speech and non-speech regions for reliable speech processing.
"""

import time
from collections import deque
from typing import Optional, List, Tuple, Iterator
import numpy as np
import webrtcvad
from loguru import logger

from ..config import VADConfig
from ..utils.exceptions import AudioError


class VoiceActivityDetector:
    """Voice Activity Detection using WebRTC VAD."""
    
    def __init__(self, config: VADConfig, sample_rate: int = 16000):
        self.config = config
        self.sample_rate = sample_rate
        self.vad = webrtcvad.Vad(config.aggressiveness)
        
        # Validate sample rate
        if sample_rate not in (8000, 16000, 32000, 48000):
            raise AudioError(f"Unsupported sample rate for VAD: {sample_rate}")
        
        # Validate frame duration
        if config.frame_duration not in (10, 20, 30):
            raise AudioError(f"Unsupported frame duration: {config.frame_duration}ms")
        
        # Calculate frame size in samples
        self.frame_samples = int(sample_rate * config.frame_duration / 1000)
        self.frame_bytes = self.frame_samples * 2  # 16-bit audio
        
        # Speech detection state
        self._is_speech_active = False
        self._speech_start_time = 0.0
        self._last_speech_time = 0.0
        self._silence_start_time = 0.0
        
        # Audio buffers
        self._pre_speech_buffer = deque(maxlen=self._buffer_frames(config.pre_speech_buffer))
        self._speech_buffer: List[np.ndarray] = []
        self._current_frame_buffer = np.array([], dtype=np.int16)
        
        logger.info(
            f"Initialized VAD: rate={sample_rate}Hz, frame={config.frame_duration}ms, "
            f"aggressiveness={config.aggressiveness}, frame_size={self.frame_samples} samples"
        )
    
    def _buffer_frames(self, duration: float) -> int:
        """Calculate number of frames for given duration."""
        return max(1, int(duration * 1000 / self.config.frame_duration))
    
    def _is_speech_frame(self, frame: np.ndarray) -> bool:
        """Check if a frame contains speech."""
        if len(frame) != self.frame_samples:
            return False
        
        try:
            # Convert to bytes for WebRTC VAD
            frame_bytes = frame.astype(np.int16).tobytes()
            return self.vad.is_speech(frame_bytes, self.sample_rate)
        except Exception as e:
            logger.warning(f"VAD error: {e}")
            return False
    
    def process_audio(self, audio_chunk: np.ndarray) -> List[Tuple[np.ndarray, bool]]:
        """
        Process audio chunk and return segments with speech activity labels.
        
        Returns:
            List of (audio_segment, is_speech) tuples
        """
        if not self.config.enabled:
            return [(audio_chunk, True)]
        
        # Add new audio to frame buffer
        self._current_frame_buffer = np.concatenate([self._current_frame_buffer, audio_chunk])
        
        results = []
        current_time = time.time()
        
        # Process complete frames
        while len(self._current_frame_buffer) >= self.frame_samples:
            # Extract one frame
            frame = self._current_frame_buffer[:self.frame_samples]
            self._current_frame_buffer = self._current_frame_buffer[self.frame_samples:]
            
            # Check if frame contains speech
            is_speech = self._is_speech_frame(frame)
            
            # Update speech detection state
            segment = self._update_speech_state(frame, is_speech, current_time)
            if segment is not None:
                results.append(segment)
        
        return results
    
    def _update_speech_state(
        self, 
        frame: np.ndarray, 
        is_speech: bool, 
        current_time: float
    ) -> Optional[Tuple[np.ndarray, bool]]:
        """Update speech detection state machine and return completed segments."""
        
        if not self._is_speech_active:
            # Currently in silence
            self._pre_speech_buffer.append(frame)
            
            if is_speech:
                # Speech detected - start new speech segment
                self._is_speech_active = True
                self._speech_start_time = current_time
                self._last_speech_time = current_time
                
                # Start speech buffer with pre-speech context
                self._speech_buffer = list(self._pre_speech_buffer)
                self._speech_buffer.append(frame)
                
                logger.debug("Speech started")
                
        else:
            # Currently in speech
            self._speech_buffer.append(frame)
            
            if is_speech:
                # Continue speech
                self._last_speech_time = current_time
            else:
                # Silence during speech
                silence_duration = current_time - self._last_speech_time
                speech_duration = current_time - self._speech_start_time
                
                # Check if speech should end
                should_end_speech = (
                    silence_duration >= self.config.silence_timeout or
                    speech_duration >= self.config.max_speech_duration
                )
                
                if should_end_speech:
                    # End speech segment
                    speech_segment = np.concatenate(self._speech_buffer) if self._speech_buffer else frame
                    
                    # Validate speech duration
                    segment_duration = len(speech_segment) / self.sample_rate
                    if segment_duration >= self.config.min_speech_duration:
                        logger.debug(f"Speech ended: {segment_duration:.2f}s")
                        
                        # Reset state
                        self._is_speech_active = False
                        self._speech_buffer.clear()
                        self._pre_speech_buffer.clear()
                        
                        return (speech_segment, True)
                    else:
                        logger.debug(f"Speech too short: {segment_duration:.2f}s, continuing...")
                        # Reset to silence but keep some context
                        self._is_speech_active = False
                        self._speech_buffer.clear()
                        # Keep some frames in pre-speech buffer
                        recent_frames = list(self._pre_speech_buffer)[-5:]
                        self._pre_speech_buffer.clear()
                        self._pre_speech_buffer.extend(recent_frames)
        
        return None
    
    def finalize_speech(self) -> Optional[np.ndarray]:
        """Finalize any pending speech segment."""
        if self._is_speech_active and self._speech_buffer:
            speech_segment = np.concatenate(self._speech_buffer)
            segment_duration = len(speech_segment) / self.sample_rate
            
            if segment_duration >= self.config.min_speech_duration:
                logger.debug(f"Finalized speech segment: {segment_duration:.2f}s")
                self._is_speech_active = False
                self._speech_buffer.clear()
                return speech_segment
        
        return None
    
    def reset(self):
        """Reset VAD state."""
        self._is_speech_active = False
        self._speech_start_time = 0.0
        self._last_speech_time = 0.0
        self._silence_start_time = 0.0
        self._pre_speech_buffer.clear()
        self._speech_buffer.clear()
        self._current_frame_buffer = np.array([], dtype=np.int16)
        
        logger.debug("VAD state reset")
    
    def is_speech_active(self) -> bool:
        """Check if speech is currently active."""
        return self._is_speech_active
    
    def get_stats(self) -> dict:
        """Get VAD statistics."""
        return {
            'is_speech_active': self._is_speech_active,
            'speech_buffer_size': len(self._speech_buffer),
            'pre_speech_buffer_size': len(self._pre_speech_buffer),
            'current_buffer_size': len(self._current_frame_buffer),
            'aggressiveness': self.config.aggressiveness,
            'frame_duration_ms': self.config.frame_duration,
        }


class SpeechSegmenter:
    """Higher-level speech segmenter that uses VAD to extract speech segments."""
    
    def __init__(self, config: VADConfig, sample_rate: int = 16000):
        self.config = config
        self.vad = VoiceActivityDetector(config, sample_rate)
        self._pending_segments: List[np.ndarray] = []
    
    def add_audio(self, audio_chunk: np.ndarray) -> List[np.ndarray]:
        """Add audio and return any completed speech segments."""
        segments = self.vad.process_audio(audio_chunk)
        completed_speech = []
        
        for audio_segment, is_speech in segments:
            if is_speech:
                completed_speech.append(audio_segment)
        
        return completed_speech
    
    def finalize(self) -> List[np.ndarray]:
        """Finalize and return any pending speech segments."""
        final_segments = []
        
        final_segment = self.vad.finalize_speech()
        if final_segment is not None:
            final_segments.append(final_segment)
        
        return final_segments
    
    def reset(self):
        """Reset segmenter state."""
        self.vad.reset()
        self._pending_segments.clear()
    
    def is_speech_active(self) -> bool:
        """Check if speech is currently being detected."""
        return self.vad.is_speech_active()


class SpeechRecorder:
    """Records speech using VAD with timeout handling."""
    
    def __init__(self, config: VADConfig, sample_rate: int = 16000):
        self.config = config
        self.segmenter = SpeechSegmenter(config, sample_rate)
        self._recording = False
        self._start_time = 0.0
        self._timeout = 30.0  # Default timeout
    
    def start_recording(self, timeout: Optional[float] = None):
        """Start recording speech."""
        self._recording = True
        self._start_time = time.time()
        self._timeout = timeout or 30.0
        self.segmenter.reset()
        logger.info(f"Started speech recording (timeout: {self._timeout}s)")
    
    def stop_recording(self) -> List[np.ndarray]:
        """Stop recording and return speech segments."""
        if not self._recording:
            return []
        
        self._recording = False
        segments = self.segmenter.finalize()
        
        duration = time.time() - self._start_time
        logger.info(f"Stopped speech recording after {duration:.2f}s, got {len(segments)} segments")
        
        return segments
    
    def add_audio(self, audio_chunk: np.ndarray) -> Tuple[List[np.ndarray], bool]:
        """
        Add audio chunk to recording.
        
        Returns:
            (completed_segments, continue_recording)
        """
        if not self._recording:
            return [], False
        
        # Check timeout
        if time.time() - self._start_time > self._timeout:
            logger.warning(f"Speech recording timeout ({self._timeout}s)")
            segments = self.stop_recording()
            return segments, False
        
        # Process audio
        segments = self.segmenter.add_audio(audio_chunk)
        
        # Check if we should continue recording
        continue_recording = True
        
        # If we have segments and no active speech, we might be done
        if segments and not self.segmenter.is_speech_active():
            # Wait a bit more for potential continued speech
            time_since_last_speech = time.time() - self._start_time
            if time_since_last_speech > 1.0:  # 1 second grace period
                continue_recording = False
        
        return segments, continue_recording
    
    def is_recording(self) -> bool:
        """Check if currently recording."""
        return self._recording