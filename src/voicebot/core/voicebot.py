"""
Core VoiceBot implementation that orchestrates all components.

Coordinates wake word detection, speech processing, chat, and TTS.
"""

import asyncio
import time
from typing import Optional
import numpy as np
from loguru import logger

from ..config import VoiceBotConfig
from ..audio.manager import AudioManager
from ..audio.vad import SpeechRecorder
from ..wake_word.detector import WakeWordManager
from ..stt.transcriber import STTManager
from ..chat.backends import ChatManager
from ..tts.synthesizer import TTSManager
from ..utils.exceptions import VoiceBotError


class VoiceBotCore:
    """Core VoiceBot application that coordinates all components."""
    
    def __init__(self, config: VoiceBotConfig):
        self.config = config
        self.running = False
        
        # Initialize components
        self.audio_manager: Optional[AudioManager] = None
        self.speech_recorder: Optional[SpeechRecorder] = None
        self.wake_word_manager: Optional[WakeWordManager] = None
        self.stt_manager: Optional[STTManager] = None
        self.chat_manager: Optional[ChatManager] = None
        self.tts_manager: Optional[TTSManager] = None
        
        # State
        self._listening_for_wake_word = False
        self._processing_speech = False
        self._conversation_active = False
        
        logger.info("VoiceBot initialized")
    
    async def run(self):
        """Main run loop for VoiceBot."""
        try:
            await self._initialize_components()
            await self._start_services()
            
            self.running = True
            logger.info("VoiceBot started and ready")
            
            if self.config.system.startup_sound:
                await self._play_startup_sound()
            
            # Main processing loop
            await self._main_loop()
            
        except Exception as e:
            logger.error(f"VoiceBot run error: {e}")
            raise VoiceBotError(f"VoiceBot failed to run: {e}")
        finally:
            await self.stop()
    
    async def stop(self):
        """Stop VoiceBot and cleanup resources."""
        if not self.running:
            return
        
        self.running = False
        logger.info("Stopping VoiceBot...")
        
        if self.config.system.shutdown_sound:
            await self._play_shutdown_sound()
        
        # Stop components in reverse order
        if self.wake_word_manager:
            self.wake_word_manager.stop_listening()
        
        await self._stop_services()
        await self._cleanup_components()
        
        logger.info("VoiceBot stopped")
    
    async def _initialize_components(self):
        """Initialize all VoiceBot components."""
        try:
            # Audio management
            logger.info("Initializing audio manager...")
            self.audio_manager = AudioManager(self.config.audio)
            
            # Speech recording with VAD
            logger.info("Initializing speech recorder...")
            self.speech_recorder = SpeechRecorder(
                self.config.vad,
                self.config.audio.input_sample_rate
            )
            
            # Wake word detection
            logger.info("Initializing wake word detector...")
            self.wake_word_manager = WakeWordManager(self.config.wake_word)
            self.wake_word_manager.add_detection_callback(self._on_wake_word_detected)
            
            # Speech-to-Text
            logger.info("Initializing STT...")
            self.stt_manager = STTManager(self.config.stt)
            
            # Chat backend
            logger.info("Initializing chat backend...")
            self.chat_manager = ChatManager(self.config.chat)
            
            # Text-to-Speech
            logger.info("Initializing TTS...")
            self.tts_manager = TTSManager(self.config.tts)
            
            logger.info("All components initialized successfully")
            
        except Exception as e:
            logger.error(f"Component initialization failed: {e}")
            raise VoiceBotError(f"Failed to initialize components: {e}")
    
    async def _start_services(self):
        """Start all services."""
        try:
            # Start audio I/O
            if not self.audio_manager.start():
                raise VoiceBotError("Failed to start audio manager")
            
            # Start wake word detection
            self.wake_word_manager.start_listening()
            self._listening_for_wake_word = True
            
            logger.info("All services started")
            
        except Exception as e:
            logger.error(f"Service startup failed: {e}")
            raise VoiceBotError(f"Failed to start services: {e}")
    
    async def _stop_services(self):
        """Stop all services."""
        try:
            if self.wake_word_manager:
                self.wake_word_manager.stop_listening()
            
            if self.audio_manager:
                self.audio_manager.stop()
            
        except Exception as e:
            logger.warning(f"Error stopping services: {e}")
    
    async def _cleanup_components(self):
        """Cleanup all components."""
        try:
            components = [
                (self.tts_manager, "TTS"),
                (self.stt_manager, "STT"),
                (self.wake_word_manager, "Wake Word"),
            ]
            
            for component, name in components:
                if component:
                    try:
                        if hasattr(component, 'close'):
                            if asyncio.iscoroutinefunction(component.close):
                                await component.close()
                            else:
                                component.close()
                    except Exception as e:
                        logger.warning(f"Error closing {name} component: {e}")
            
            # Close chat manager separately due to async
            if self.chat_manager:
                try:
                    await self.chat_manager.close()
                except Exception as e:
                    logger.warning(f"Error closing chat manager: {e}")
            
        except Exception as e:
            logger.warning(f"Error during cleanup: {e}")
    
    async def _main_loop(self):
        """Main processing loop."""
        logger.info("Starting main processing loop")
        
        while self.running:
            try:
                await self._process_audio_frame()
                await asyncio.sleep(0.01)  # Small delay to prevent high CPU usage
                
            except Exception as e:
                logger.error(f"Error in main loop: {e}")
                await asyncio.sleep(0.1)  # Longer delay on error
    
    async def _process_audio_frame(self):
        """Process a single frame of audio."""
        if not self.audio_manager or not self.audio_manager.input_stream:
            return
        
        # Read audio data
        audio_chunk = self.audio_manager.input_stream.read()
        if audio_chunk is None:
            return
        
        # Feed audio to wake word detector
        if self._listening_for_wake_word and self.wake_word_manager:
            self.wake_word_manager.add_audio_chunk(audio_chunk)
        
        # Feed audio to speech recorder if we're recording speech
        if self._processing_speech and self.speech_recorder:
            segments, continue_recording = self.speech_recorder.add_audio(audio_chunk)
            
            # Process completed speech segments
            for segment in segments:
                await self._process_speech_segment(segment)
            
            # Check if recording should stop
            if not continue_recording:
                await self._stop_speech_recording()
    
    def _on_wake_word_detected(self):
        """Callback for when wake word is detected."""
        if not self._processing_speech:
            logger.info("Wake word detected! Starting speech recording...")
            asyncio.create_task(self._start_speech_recording())
    
    async def _start_speech_recording(self):
        """Start recording speech after wake word detection."""
        try:
            self._listening_for_wake_word = False
            self._processing_speech = True
            self._conversation_active = True
            
            # Start speech recording with timeout
            if self.speech_recorder:
                self.speech_recorder.start_recording(
                    timeout=self.config.wake_word.detection_timeout
                )
            
            logger.info("Started speech recording")
            
        except Exception as e:
            logger.error(f"Failed to start speech recording: {e}")
            await self._reset_to_wake_word_listening()
    
    async def _stop_speech_recording(self):
        """Stop recording speech and process final segments."""
        try:
            if self.speech_recorder and self.speech_recorder.is_recording():
                final_segments = self.speech_recorder.stop_recording()
                
                # Process final segments
                for segment in final_segments:
                    await self._process_speech_segment(segment)
            
            # Return to wake word listening
            await self._reset_to_wake_word_listening()
            
        except Exception as e:
            logger.error(f"Error stopping speech recording: {e}")
            await self._reset_to_wake_word_listening()
    
    async def _process_speech_segment(self, audio_segment: np.ndarray):
        """Process a speech segment through STT, chat, and TTS."""
        try:
            logger.info(f"Processing speech segment ({len(audio_segment)} samples)")
            
            # Transcribe speech to text
            if not self.stt_manager:
                logger.error("No STT manager available")
                return
            
            text = await asyncio.get_event_loop().run_in_executor(
                None, 
                self.stt_manager.transcribe, 
                audio_segment, 
                self.config.audio.input_sample_rate
            )
            
            if not text or not text.strip():
                logger.info("No speech recognized")
                return
            
            logger.info(f"Recognized speech: '{text}'")
            
            # Get chat response
            if not self.chat_manager:
                logger.error("No chat manager available")
                return
            
            response = await self.chat_manager.chat(text)
            
            if not response or not response.strip():
                logger.warning("Empty response from chat backend")
                return
            
            logger.info(f"Chat response: '{response}'")
            
            # Synthesize and play response
            await self._speak_response(response)
            
        except Exception as e:
            logger.error(f"Error processing speech segment: {e}")
    
    async def _speak_response(self, text: str):
        """Synthesize and play a text response."""
        try:
            if not self.tts_manager:
                logger.error("No TTS manager available")
                return
            
            if not self.audio_manager or not self.audio_manager.output_stream:
                logger.error("No audio output available")
                return
            
            # Synthesize speech
            audio_data = await self.tts_manager.synthesize_async(text)
            
            if audio_data is None or len(audio_data) == 0:
                logger.warning("TTS produced no audio")
                return
            
            # Convert float32 to int16 for playback
            if audio_data.dtype == np.float32:
                audio_data = (audio_data * 32767).astype(np.int16)
            
            # Play audio
            success = self.audio_manager.output_stream.write(audio_data)
            
            if success:
                logger.info("Response played successfully")
            else:
                logger.error("Failed to play response")
            
        except Exception as e:
            logger.error(f"Error speaking response: {e}")
    
    async def _reset_to_wake_word_listening(self):
        """Reset state to listen for wake word again."""
        try:
            self._processing_speech = False
            self._conversation_active = False
            
            # Reset components
            if self.wake_word_manager:
                self.wake_word_manager.reset()
            
            if self.speech_recorder:
                self.speech_recorder.reset()
            
            # Resume wake word listening
            self._listening_for_wake_word = True
            
            logger.info("Resumed wake word listening")
            
        except Exception as e:
            logger.error(f"Error resetting to wake word listening: {e}")
    
    async def _play_startup_sound(self):
        """Play startup sound."""
        try:
            startup_text = "VoiceBot is ready"
            await self._speak_response(startup_text)
        except Exception as e:
            logger.warning(f"Failed to play startup sound: {e}")
    
    async def _play_shutdown_sound(self):
        """Play shutdown sound."""
        try:
            shutdown_text = "VoiceBot shutting down"
            await self._speak_response(shutdown_text)
            # Give time for audio to play
            await asyncio.sleep(2.0)
        except Exception as e:
            logger.warning(f"Failed to play shutdown sound: {e}")
    
    def get_status(self) -> dict:
        """Get current VoiceBot status."""
        return {
            'running': self.running,
            'listening_for_wake_word': self._listening_for_wake_word,
            'processing_speech': self._processing_speech,
            'conversation_active': self._conversation_active,
            'audio_running': self.audio_manager.is_running() if self.audio_manager else False,
        }