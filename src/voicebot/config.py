"""
Configuration management for VoiceBot using Pydantic Settings.

Supports hierarchical configuration from:
1. Environment variables
2. .env file
3. config/default.toml
4. config/local.toml (optional, overrides defaults)
"""

from pathlib import Path
from typing import Optional, Literal, Dict, Any
from pydantic import Field, validator
from pydantic_settings import BaseSettings
import tomli


class AudioConfig(BaseSettings):
    """Audio input/output configuration."""
    
    # Input device (microphone)
    input_device_name: Optional[str] = Field(default=None, description="USB microphone device name")
    input_device_index: Optional[int] = Field(default=None, description="Audio input device index")
    input_channels: int = Field(default=1, description="Number of input channels")
    input_sample_rate: int = Field(default=16000, description="Input sample rate in Hz")
    input_chunk_size: int = Field(default=1024, description="Audio input chunk size")
    input_gain: float = Field(default=1.0, ge=0.1, le=10.0, description="Input gain multiplier")
    
    # Output device (speaker)
    output_device_name: Optional[str] = Field(default=None, description="Speaker device name")
    output_device_index: Optional[int] = Field(default=None, description="Audio output device index")
    output_channels: int = Field(default=1, description="Number of output channels")
    output_sample_rate: int = Field(default=22050, description="Output sample rate in Hz")
    output_volume: float = Field(default=0.8, ge=0.0, le=1.0, description="Output volume level")
    
    # Bluetooth settings
    bluetooth_enabled: bool = Field(default=True, description="Enable Bluetooth audio support")
    bluetooth_mac_address: Optional[str] = Field(default=None, description="Bluetooth device MAC address")
    bluetooth_reconnect_attempts: int = Field(default=3, description="Bluetooth reconnection attempts")
    bluetooth_reconnect_delay: float = Field(default=2.0, description="Delay between reconnection attempts")
    
    # Audio processing
    normalize_audio: bool = Field(default=True, description="Normalize audio levels")
    noise_reduction: bool = Field(default=True, description="Apply noise reduction")


class WakeWordConfig(BaseSettings):
    """Wake word detection configuration."""
    
    provider: Literal["openwakeword", "keyword"] = Field(default="openwakeword", description="Wake word provider")
    
    # OpenWakeWord settings
    model_path: Optional[str] = Field(default=None, description="Path to wake word model")
    wake_word: str = Field(default="hey_jarvis", description="Wake word to detect")
    threshold: float = Field(default=0.5, ge=0.0, le=1.0, description="Detection threshold")
    
    # Alternative keyword detector settings
    keywords: list[str] = Field(default_factory=lambda: ["hey", "jarvis"], description="Keywords for simple detector")
    
    # Detection parameters
    chunk_duration: float = Field(default=1.0, description="Audio chunk duration for processing")
    detection_timeout: float = Field(default=30.0, description="Timeout for wake word detection")


class VADConfig(BaseSettings):
    """Voice Activity Detection configuration."""
    
    enabled: bool = Field(default=True, description="Enable voice activity detection")
    aggressiveness: int = Field(default=2, ge=0, le=3, description="VAD aggressiveness level (0-3)")
    frame_duration: int = Field(default=30, description="Frame duration in ms (10, 20, or 30)")
    
    # Speech segmentation
    min_speech_duration: float = Field(default=0.5, description="Minimum speech duration in seconds")
    max_speech_duration: float = Field(default=10.0, description="Maximum speech duration in seconds")
    silence_timeout: float = Field(default=2.0, description="Silence timeout to end speech")
    pre_speech_buffer: float = Field(default=0.3, description="Pre-speech buffer duration")
    post_speech_buffer: float = Field(default=0.3, description="Post-speech buffer duration")


class STTConfig(BaseSettings):
    """Speech-to-Text configuration."""
    
    provider: Literal["vosk", "whisper"] = Field(default="vosk", description="STT provider")
    
    # Vosk settings
    vosk_model_path: Optional[str] = Field(default=None, description="Path to Vosk model")
    vosk_model_url: str = Field(
        default="https://alphacephei.com/vosk/models/vosk-model-en-us-0.22.zip",
        description="Vosk model download URL"
    )
    
    # Whisper.cpp settings
    whisper_model_path: Optional[str] = Field(default=None, description="Path to Whisper model")
    whisper_model_size: str = Field(default="base.en", description="Whisper model size")
    
    # General settings
    language: str = Field(default="en-US", description="Recognition language")
    timeout: float = Field(default=10.0, description="STT processing timeout")


class ChatConfig(BaseSettings):
    """Chat backend configuration."""
    
    provider: Literal["openai", "llama_cpp", "echo"] = Field(default="openai", description="Chat provider")
    
    # OpenAI settings
    openai_api_key: Optional[str] = Field(default=None, description="OpenAI API key")
    openai_model: str = Field(default="gpt-3.5-turbo", description="OpenAI model name")
    openai_max_tokens: int = Field(default=150, description="Maximum response tokens")
    openai_temperature: float = Field(default=0.7, ge=0.0, le=2.0, description="Response temperature")
    
    # Llama.cpp settings
    llama_endpoint: str = Field(default="http://localhost:8080", description="Llama.cpp server endpoint")
    llama_timeout: float = Field(default=30.0, description="Llama.cpp request timeout")
    
    # General settings
    max_retries: int = Field(default=3, description="Maximum retry attempts")
    retry_delay: float = Field(default=1.0, description="Delay between retries")
    system_prompt: str = Field(
        default="You are a helpful AI assistant running on a Raspberry Pi. Keep responses concise and friendly.",
        description="System prompt for the chat model"
    )
    
    # Rate limiting
    rate_limit_requests: int = Field(default=10, description="Requests per minute limit")
    rate_limit_window: int = Field(default=60, description="Rate limit window in seconds")


class TTSConfig(BaseSettings):
    """Text-to-Speech configuration."""
    
    provider: Literal["piper", "espeak"] = Field(default="piper", description="TTS provider")
    
    # Piper settings
    piper_model_path: Optional[str] = Field(default=None, description="Path to Piper model")
    piper_voice: str = Field(default="en_US-lessac-medium", description="Piper voice model")
    piper_speed: float = Field(default=1.0, ge=0.5, le=2.0, description="Speech speed multiplier")
    
    # eSpeak settings
    espeak_voice: str = Field(default="en-us", description="eSpeak voice")
    espeak_speed: int = Field(default=175, ge=80, le=450, description="eSpeak words per minute")
    espeak_pitch: int = Field(default=50, ge=0, le=99, description="eSpeak pitch")
    
    # General settings
    max_response_length: int = Field(default=500, description="Maximum response length in characters")
    timeout: float = Field(default=30.0, description="TTS processing timeout")


class SystemConfig(BaseSettings):
    """System and service configuration."""
    
    # Logging
    log_level: str = Field(default="INFO", description="Logging level")
    log_file: Optional[str] = Field(default=None, description="Log file path")
    log_rotation: str = Field(default="10 MB", description="Log rotation size")
    log_retention: int = Field(default=7, description="Log retention in days")
    
    # Service behavior
    startup_sound: bool = Field(default=True, description="Play startup sound")
    shutdown_sound: bool = Field(default=True, description="Play shutdown sound")
    status_led_enabled: bool = Field(default=True, description="Enable status LED indicators")
    
    # Performance
    max_concurrent_requests: int = Field(default=1, description="Maximum concurrent chat requests")
    circuit_breaker_threshold: int = Field(default=5, description="Circuit breaker failure threshold")
    circuit_breaker_timeout: float = Field(default=60.0, description="Circuit breaker timeout")
    
    # Hotkeys and interaction
    hotkey_enabled: bool = Field(default=True, description="Enable keyboard hotkeys")
    push_to_talk_key: str = Field(default="space", description="Push-to-talk key")
    mute_key: str = Field(default="m", description="Mute toggle key")
    
    # Model paths
    models_directory: str = Field(default="./models", description="Directory for downloaded models")
    cache_directory: str = Field(default="./cache", description="Cache directory")


class VoiceBotConfig(BaseSettings):
    """Main VoiceBot configuration."""
    
    # Component configurations
    audio: AudioConfig = Field(default_factory=AudioConfig)
    wake_word: WakeWordConfig = Field(default_factory=WakeWordConfig)
    vad: VADConfig = Field(default_factory=VADConfig)
    stt: STTConfig = Field(default_factory=STTConfig)
    chat: ChatConfig = Field(default_factory=ChatConfig)
    tts: TTSConfig = Field(default_factory=TTSConfig)
    system: SystemConfig = Field(default_factory=SystemConfig)
    
    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"
        env_nested_delimiter = "__"
        case_sensitive = False


def load_config(config_dir: Path = Path("config")) -> VoiceBotConfig:
    """Load configuration from TOML files and environment variables."""
    
    config_data = {}
    
    # Load default configuration
    default_config_path = config_dir / "default.toml"
    if default_config_path.exists():
        with open(default_config_path, "rb") as f:
            default_config = tomli.load(f)
        config_data.update(default_config)
    
    # Load local configuration (overrides defaults)
    local_config_path = config_dir / "local.toml"
    if local_config_path.exists():
        with open(local_config_path, "rb") as f:
            local_config = tomli.load(f)
        config_data = merge_configs(config_data, local_config)
    
    # Create configuration object (will also read from .env and environment variables)
    return VoiceBotConfig(**config_data)


def merge_configs(base: Dict[Any, Any], override: Dict[Any, Any]) -> Dict[Any, Any]:
    """Recursively merge configuration dictionaries."""
    
    result = base.copy()
    
    for key, value in override.items():
        if key in result and isinstance(result[key], dict) and isinstance(value, dict):
            result[key] = merge_configs(result[key], value)
        else:
            result[key] = value
    
    return result


# Global configuration instance
config: Optional[VoiceBotConfig] = None


def get_config() -> VoiceBotConfig:
    """Get the global configuration instance."""
    global config
    if config is None:
        config = load_config()
    return config


def reload_config(config_dir: Path = Path("config")) -> VoiceBotConfig:
    """Reload configuration from files."""
    global config
    config = load_config(config_dir)
    return config