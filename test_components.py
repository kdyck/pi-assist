#!/usr/bin/env python3
"""
Component testing script for local development.
Test individual VoiceBot components in isolation.
"""

import sys
import asyncio
import numpy as np
from pathlib import Path

# Add src to path
sys.path.insert(0, str(Path(__file__).parent / "src"))

from voicebot.config import get_config
from loguru import logger


async def test_audio_manager():
    """Test audio manager functionality."""
    print("\n🎤 Testing Audio Manager...")
    
    try:
        from voicebot.audio.manager import AudioManager
        
        config = get_config()
        audio_manager = AudioManager(config.audio)
        
        # List devices
        devices = audio_manager.list_devices()
        print(f"✓ Found {len(devices['input_devices'])} input devices")
        print(f"✓ Found {len(devices['output_devices'])} output devices")
        
        # Test device selection
        if audio_manager.start():
            print("✓ Audio streams started successfully")
            audio_manager.stop()
            print("✓ Audio streams stopped successfully")
        else:
            print("✗ Failed to start audio streams")
            
    except Exception as e:
        print(f"✗ Audio manager test failed: {e}")


async def test_wake_word():
    """Test wake word detection."""
    print("\n👂 Testing Wake Word Detection...")
    
    try:
        from voicebot.wake_word.detector import WakeWordManager
        
        config = get_config()
        wake_word = WakeWordManager(config.wake_word)
        
        print(f"✓ Wake word detector initialized: {config.wake_word.provider}")
        
        # Test with fake audio
        fake_audio = np.random.randint(-1000, 1000, 1024, dtype=np.int16)
        wake_word.add_audio_chunk(fake_audio)
        
        print("✓ Audio processing test completed")
        
        wake_word.close()
        
    except Exception as e:
        print(f"✗ Wake word test failed: {e}")


async def test_stt():
    """Test speech-to-text."""
    print("\n🗣️ Testing Speech-to-Text...")
    
    try:
        from voicebot.stt.transcriber import STTManager
        
        config = get_config()
        stt = STTManager(config.stt)
        
        print(f"✓ STT manager initialized: {config.stt.provider}")
        
        # Test with silence (should return empty)
        silence = np.zeros(16000, dtype=np.int16)  # 1 second of silence
        result = stt.transcribe(silence, 16000)
        
        print(f"✓ Transcription test completed: '{result}'")
        
        stt.close()
        
    except Exception as e:
        print(f"✗ STT test failed: {e}")


async def test_chat():
    """Test chat backend."""
    print("\n💬 Testing Chat Backend...")
    
    try:
        from voicebot.chat.backends import ChatManager
        
        config = get_config()
        chat = ChatManager(config.chat)
        
        print(f"✓ Chat manager initialized: {config.chat.provider}")
        
        # Test with simple message
        response = await chat.chat("Hello, this is a test message.")
        print(f"✓ Chat response: '{response[:100]}...'")
        
        await chat.close()
        
    except Exception as e:
        print(f"✗ Chat test failed: {e}")


async def test_tts():
    """Test text-to-speech."""
    print("\n🔊 Testing Text-to-Speech...")
    
    try:
        from voicebot.tts.synthesizer import TTSManager
        
        config = get_config()
        tts = TTSManager(config.tts)
        
        print(f"✓ TTS manager initialized: {config.tts.provider}")
        
        # Test synthesis
        audio_data = tts.synthesize("Hello, this is a test message.")
        
        if audio_data is not None and len(audio_data) > 0:
            print(f"✓ TTS synthesis completed: {len(audio_data)} samples")
        else:
            print("⚠ TTS synthesis returned empty audio")
        
        tts.close()
        
    except Exception as e:
        print(f"✗ TTS test failed: {e}")


async def main():
    """Run all component tests."""
    print("🧪 VoiceBot Component Testing")
    print("=============================")
    
    # Setup basic logging
    logger.remove()
    logger.add(sys.stderr, level="WARNING")  # Only show warnings/errors
    
    # Run component tests
    await test_audio_manager()
    await test_wake_word()
    await test_stt()
    await test_chat()
    await test_tts()
    
    print("\n✅ Component testing completed!")
    print("\nNext steps:")
    print("1. Run 'python debug_run.py' for full system test")
    print("2. Run 'python -m voicebot.main run' for normal operation")


if __name__ == "__main__":
    asyncio.run(main())