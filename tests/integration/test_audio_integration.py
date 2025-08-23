"""Integration tests for audio components."""

import pytest
import numpy as np
from unittest.mock import patch, MagicMock

from voicebot.config import AudioConfig
from voicebot.audio.manager import AudioDeviceManager


@pytest.mark.integration
def test_audio_device_listing():
    """Test audio device listing (requires mock for CI)."""
    with patch('pyaudio.PyAudio') as mock_pyaudio:
        # Mock PyAudio to return some test devices
        mock_pa_instance = MagicMock()
        mock_pyaudio.return_value = mock_pa_instance
        mock_pa_instance.get_device_count.return_value = 2
        
        # Mock device info
        mock_pa_instance.get_device_info_by_index.side_effect = [
            {
                'name': 'Test Input Device',
                'maxInputChannels': 2,
                'maxOutputChannels': 0,
                'defaultSampleRate': 44100,
                'hostApi': 0
            },
            {
                'name': 'Test Output Device',
                'maxInputChannels': 0,
                'maxOutputChannels': 2,
                'defaultSampleRate': 44100,
                'hostApi': 0
            }
        ]
        
        # Mock host API info
        mock_pa_instance.get_host_api_info_by_index.return_value = {
            'name': 'ALSA'
        }
        
        config = AudioConfig()
        device_manager = AudioDeviceManager(config)
        devices = device_manager.list_devices()
        
        assert len(devices) == 2
        assert devices[0].name == 'Test Input Device'
        assert devices[0].is_input is True
        assert devices[1].name == 'Test Output Device'
        assert devices[1].is_output is True


@pytest.mark.integration
def test_vad_processing():
    """Test voice activity detection with sample audio."""
    from voicebot.config import VADConfig
    from voicebot.audio.vad import VoiceActivityDetector
    
    config = VADConfig(enabled=True, aggressiveness=1)
    vad = VoiceActivityDetector(config, sample_rate=16000)
    
    # Generate test audio (1 second of silence)
    silence = np.zeros(16000, dtype=np.int16)
    
    # Process in chunks
    chunk_size = 320  # 20ms at 16kHz
    for i in range(0, len(silence), chunk_size):
        chunk = silence[i:i + chunk_size]
        if len(chunk) == chunk_size:
            segments = vad.process_audio(chunk)
            # Should detect no speech in silence
            assert all(not is_speech for _, is_speech in segments)