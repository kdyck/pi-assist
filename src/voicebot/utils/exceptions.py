"""
Custom exceptions for VoiceBot.
"""


class VoiceBotError(Exception):
    """Base exception for VoiceBot errors."""
    pass


class ConfigurationError(VoiceBotError):
    """Configuration-related errors."""
    pass


class AudioError(VoiceBotError):
    """Audio-related errors."""
    pass


class DeviceNotFoundError(AudioError):
    """Audio device not found error."""
    pass


class WakeWordError(VoiceBotError):
    """Wake word detection errors."""
    pass


class STTError(VoiceBotError):
    """Speech-to-text errors."""
    pass


class TTSError(VoiceBotError):
    """Text-to-speech errors."""
    pass


class ChatError(VoiceBotError):
    """Chat backend errors."""
    pass


class ModelError(VoiceBotError):
    """Model loading/initialization errors."""
    pass


class ServiceError(VoiceBotError):
    """Service-level errors."""
    pass