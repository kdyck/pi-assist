# VoiceBot Architecture

This document describes the technical architecture and design decisions behind VoiceBot.

## Overview

VoiceBot is designed as a modular, production-ready voice assistant system with the following key principles:

- **Modularity**: Each component (wake word, STT, TTS, etc.) is independently replaceable
- **Resilience**: Circuit breakers, exponential backoff, and graceful error handling
- **Performance**: Optimized for Raspberry Pi hardware constraints
- **Privacy**: Local processing by default, network access only when configured
- **Maintainability**: Clear separation of concerns and comprehensive logging

## System Architecture

```
    ┌──────────────────────────────────────────────────────────────────────┐
    │                              VoiceBot Core                           │
    ├──────────────────────────────────────────────────────────────────────┤
    │                             Main Event Loop                          │
    │  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  ┌─────────────┐  │
    │  │ Wake Word   │  │ Audio I/O   │  │ Speech Rec  │  │ Chat & TTS  │  │
    │  │ Monitoring  │  │ Processing  │  │ Processing  │  │ Processing  │  │
    │  └─────────────┘  └─────────────┘  └─────────────┘  └─────────────┘  │
    └──────────────────────────────────────────────────────────────────────┘
                                       │
            ┌─────────────────────────────────────────────────────┐
            │                    Component Layer                  │
            ├─────────────────────────────────────────────────────┤
┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│   Audio     │ │ Wake Word   │ │     STT     │ │    Chat     │ │     TTS     │
│  Manager    │ │  Detector   │ │ Transcriber │ │  Backend    │ │ Synthesizer │
├─────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤
│• Device Mgmt│ │• OpenWakeWrd│ │• Vosk       │ │• OpenAI     │ │• Piper      │
│• I/O Streams│ │• Keyword Det│ │• Whisper.cpp│ │• Llama.cpp  │ │• eSpeak     │
│• Bluetooth  │ │• VAD        │ │• Model Mgmt │ │• Echo Test  │ │• Audio Out  │
│• Auto-detect│ │• Thresholds │ │• File I/O   │ │• Retry Logic│ │• Voice Sel  │
└─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
                                       │
            ┌─────────────────────────────────────────────────────┐
            │                   Infrastructure Layer              │
            ├─────────────────────────────────────────────────────┤
┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐ ┌─────────────┐
│Configuration│ │   Logging   │ │Error Handle │ │ Circuit     │ │  Utils &    │
│ Management  │ │  & Metrics  │ │& Exceptions │ │ Breakers    │ │ Helpers     │
├─────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤ ├─────────────┤
│• TOML Files │ │• Loguru     │ │• Custom Exc │ │• Fault Tol  │ │• Audio Proc │
│• Env Vars   │ │• Structured │ │• Graceful   │ │• Auto Reset │ │• File Utils │
│• Validation │ │• Rotation   │ │• User Friend│ │• Backoff    │ │• Type Hints │
│• Hierarchy  │ │• Filtering  │ │• Retry Logic│ │• Statistics │ │• Testing    │
└─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘ └─────────────┘
```

## Component Details

### 1. Audio Manager (`src/voicebot/audio/manager.py`)

**Responsibilities:**
- Audio device discovery and selection
- USB microphone and speaker management
- Bluetooth device connection and auto-reconnection
- Audio stream management with error recovery

**Key Features:**
- Device auto-detection with fallbacks
- Circuit breaker protection for audio failures
- Bluetooth connection management with MAC address support
- Real-time audio I/O with configurable parameters

**Design Patterns:**
- Factory pattern for device selection
- Circuit breaker for resilience
- Context manager for resource cleanup

### 2. Wake Word Detection (`src/voicebot/wake_word/detector.py`)

**Responsibilities:**
- Continuous audio monitoring for wake phrases
- Multiple detection backends (OpenWakeWord, simple keyword)
- Configurable sensitivity and timeout handling

**Key Features:**
- OpenWakeWord integration for high-accuracy detection
- Fallback simple detector for testing
- Threaded processing to avoid blocking main loop
- Configurable thresholds and wake words

**Design Patterns:**
- Strategy pattern for detector backends
- Observer pattern for detection callbacks
- Producer-consumer for audio processing

### 3. Voice Activity Detection (`src/voicebot/audio/vad.py`)

**Responsibilities:**
- Speech segmentation using WebRTC VAD
- Intelligent start/stop detection
- Audio buffering and preprocessing

**Key Features:**
- WebRTC VAD integration for robust detection
- Configurable aggressiveness levels
- Pre/post speech buffering
- Timeout and duration limits

### 4. Speech-to-Text (`src/voicebot/stt/transcriber.py`)

**Responsibilities:**
- Audio transcription using multiple backends
- Model management and downloading
- Error handling and graceful degradation

**Supported Backends:**
- **Vosk**: Offline, fast, good for Pi 4
- **Whisper.cpp**: Higher accuracy, more resource intensive

**Design Patterns:**
- Strategy pattern for STT backends
- Template method for common transcription flow
- Factory for model loading

### 5. Chat Backends (`src/voicebot/chat/backends.py`)

**Responsibilities:**
- Text processing through various AI models
- Conversation context management
- Rate limiting and error handling

**Supported Backends:**
- **OpenAI**: Cloud-based, high quality
- **Llama.cpp**: Local LLM server integration
- **Echo**: Testing backend for development

**Features:**
- Rate limiting and quota management
- Circuit breaker protection
- Conversation history tracking
- Retry logic with exponential backoff

### 6. Text-to-Speech (`src/voicebot/tts/synthesizer.py`)

**Responsibilities:**
- Text synthesis to natural-sounding speech
- Voice selection and audio quality management
- Real-time audio generation

**Supported Backends:**
- **Piper**: High-quality offline synthesis
- **eSpeak**: Lightweight fallback option

## Data Flow

### Normal Operation Sequence

```mermaid
sequenceDiagram
    participant User
    participant Audio as Audio Manager
    participant Wake as Wake Word
    participant VAD as Voice Activity Detection
    participant STT as Speech-to-Text
    participant Chat as Chat Backend
    participant TTS as Text-to-Speech

    User->>Audio: Speaks "Hey Jarvis, what time is it?"
    Audio->>Wake: Audio chunk
    Wake->>Wake: Detects wake word
    Wake-->>Audio: Wake word detected!
    
    Audio->>VAD: Begin speech recording
    VAD->>VAD: Segment speech
    VAD-->>Audio: Speech segment ready
    
    Audio->>STT: Audio segment
    STT->>STT: Transcribe to text
    STT-->>Audio: "what time is it?"
    
    Audio->>Chat: Text query
    Chat->>Chat: Generate response
    Chat-->>Audio: "It's 3:30 PM"
    
    Audio->>TTS: Response text
    TTS->>TTS: Synthesize speech
    TTS-->>Audio: Audio data
    
    Audio->>User: Plays "It's 3:30 PM"
```

### Error Handling Flow

```mermaid
flowchart TD
    A[Audio Input] --> B{Device Available?}
    B -->|No| C[Try Fallback Device]
    B -->|Yes| D[Process Audio]
    C --> E{Fallback Success?}
    E -->|No| F[Circuit Breaker Open]
    E -->|Yes| D
    D --> G{Processing Error?}
    G -->|Yes| H[Retry with Backoff]
    G -->|No| I[Continue Processing]
    H --> J{Max Retries?}
    J -->|Yes| K[Log Error & Continue]
    J -->|No| D
    F --> L[Wait for Reset]
    L --> B
    K --> I
    I --> A
```

## Configuration Management

VoiceBot uses a hierarchical configuration system:

1. **Default Values**: Hardcoded in Pydantic models
2. **config/default.toml**: Project defaults
3. **config/local.toml**: Local overrides
4. **Environment Variables**: Runtime overrides (format: `SECTION__KEY`)
5. **.env File**: Local environment variables

### Configuration Hierarchy Example

```python
# 1. Default in code
input_sample_rate: int = 16000

# 2. config/default.toml
[audio]
input_sample_rate = 16000

# 3. config/local.toml
[audio]
input_sample_rate = 22050  # Override

# 4. Environment variable
AUDIO__INPUT_SAMPLE_RATE=44100  # Final override
```

## Error Handling Strategy

### Circuit Breaker Pattern

Components use circuit breakers to prevent cascade failures:

```python
class CircuitBreaker:
    states = [CLOSED, OPEN, HALF_OPEN]
    
    # CLOSED: Normal operation
    # OPEN: Failing, reject requests
    # HALF_OPEN: Testing recovery
```

### Retry Logic

Exponential backoff for transient failures:
- Initial delay: 1 second
- Max delay: 60 seconds  
- Max retries: 3
- Jitter to prevent thundering herd

### Graceful Degradation

- Audio failure → Continue with last working device
- STT failure → Return empty string (no crash)
- Chat failure → Return friendly error message
- TTS failure → Log error but continue listening

## Performance Considerations

### Raspberry Pi Optimization

1. **Memory Management**
   - Stream processing to avoid large buffers
   - Model lazy loading
   - Garbage collection tuning

2. **CPU Efficiency**
   - Threaded audio processing
   - Efficient numpy operations
   - Minimal busy waiting

3. **Storage Optimization**
   - Model caching and compression
   - Log rotation and cleanup
   - Temporary file management

### Real-time Requirements

- Audio processing: <50ms latency
- Wake word detection: <100ms response
- STT processing: <2s for 5s audio
- TTS synthesis: <1s for short responses

## Security Architecture

### Principle of Least Privilege

- Service runs as non-root user (`pi`)
- Restricted filesystem access
- Minimal network permissions
- No shell access from service

### Data Protection

- API keys stored in protected env files
- Audio processing local by default
- No persistent audio storage
- Encrypted configuration options

### Network Security

- Outbound connections only to configured endpoints
- Certificate validation for HTTPS
- Rate limiting to prevent abuse
- Optional local-only mode

## Testing Strategy

### Test Pyramid

1. **Unit Tests** (70%)
   - Individual component testing
   - Mock external dependencies
   - Fast execution (<1s per test)

2. **Integration Tests** (20%)
   - Component interaction testing
   - Real dependencies where possible
   - Hardware mocking for CI/CD

3. **System Tests** (10%)
   - End-to-end workflow testing
   - Real hardware testing
   - Performance benchmarks

### Test Categories

- **Hardware Tests**: Require real Raspberry Pi
- **Network Tests**: Require internet connection
- **Audio Tests**: Require audio devices
- **Model Tests**: Require ML models downloaded

## Monitoring and Observability

### Logging Strategy

```python
# Structured logging with context
logger.info("Wake word detected", 
    wake_word="hey_jarvis", 
    confidence=0.85,
    processing_time_ms=45)
```

### Metrics Collection

- Audio device health
- Wake word detection rates
- STT accuracy and latency
- Chat API response times
- TTS synthesis performance
- System resource usage

### Health Checks

- Audio device connectivity
- Model loading status
- Network connectivity (if needed)
- Disk space and memory usage
- Service process health

## Future Architecture Considerations

### Scalability

- Multi-room support with device coordination
- Cloud backend option for processing
- Multiple simultaneous conversations
- Plugin architecture for new capabilities

### Extensibility

- Custom wake word training
- Additional STT/TTS backends
- Voice biometrics and user recognition
- Integration with home automation systems

### Performance

- GPU acceleration on Pi 5
- Edge TPU support for ML models
- Optimized ARM64 binaries
- Memory-mapped model loading