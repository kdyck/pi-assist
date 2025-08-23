"""Unit tests for configuration management."""

import pytest
from pathlib import Path
from voicebot.config import VoiceBotConfig, AudioConfig, load_config


def test_audio_config_defaults():
    """Test AudioConfig default values."""
    config = AudioConfig()
    
    assert config.input_device_name is None
    assert config.input_channels == 1
    assert config.input_sample_rate == 16000
    assert config.input_gain == 1.0
    assert config.output_channels == 1
    assert config.bluetooth_enabled is True


def test_voicebot_config_creation():
    """Test VoiceBotConfig creation."""
    config = VoiceBotConfig()
    
    assert config.audio is not None
    assert config.wake_word is not None
    assert config.vad is not None
    assert config.stt is not None
    assert config.chat is not None
    assert config.tts is not None
    assert config.system is not None


def test_config_validation():
    """Test configuration validation."""
    # Test invalid gain value
    with pytest.raises(ValueError):
        AudioConfig(input_gain=0.05)  # Below minimum
    
    with pytest.raises(ValueError):
        AudioConfig(input_gain=15.0)  # Above maximum


def test_load_config_with_missing_files(tmp_path):
    """Test loading config when files don't exist."""
    config_dir = tmp_path / "config"
    config = load_config(config_dir)
    
    # Should still create a valid config with defaults
    assert isinstance(config, VoiceBotConfig)
    assert config.audio.input_sample_rate == 16000