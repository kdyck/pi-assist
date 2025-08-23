# VoiceBot - Raspberry Pi Voice Assistant

[![Python](https://img.shields.io/badge/python-3.11+-blue.svg)](https://www.python.org/downloads/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)
[![Code style: black](https://img.shields.io/badge/code%20style-black-000000.svg)](https://github.com/psf/black)

A production-ready, offline-capable voice assistant for Raspberry Pi that combines wake word detection, speech recognition, AI chat, and text-to-speech in a robust, self-contained system.

## 🎯 Features

### Core Capabilities
- **🎤 Wake Word Detection** - Uses OpenWakeWord for "Hey Jarvis" or custom wake phrases
- **🗣️ Voice Activity Detection** - Intelligent speech segmentation with WebRTC VAD
- **💭 Speech-to-Text** - Offline Vosk or Whisper.cpp transcription
- **🤖 AI Chat** - Pluggable backends (OpenAI, Llama.cpp, or local models)
- **🔊 Text-to-Speech** - High-quality Piper or eSpeak synthesis
- **📻 Smart Audio I/O** - USB microphone + Bluetooth/USB speaker support

### Hardware Support
- **Microphones**: USB microphones (auto-detected)
- **Speakers**: USB speakers, Bluetooth speakers with auto-reconnection
- **Platform**: Raspberry Pi OS (Bookworm), Python 3.11+

### Production Features
- **🔧 Zero-config Installation** - One-line setup script
- **🛡️ Resilient Operation** - Circuit breakers, auto-recovery, exponential backoff
- **📊 Comprehensive Logging** - Structured logging with rotation
- **⚙️ Flexible Configuration** - TOML + environment variables
- **🔄 Systemd Integration** - Runs as persistent system service
- **🔍 Built-in Diagnostics** - Audio testing, component health checks

## 🚀 Quick Start

### Hardware Requirements

**Minimum Setup:**
- Raspberry Pi 4B (2GB+ recommended)
- USB microphone
- USB or Bluetooth speaker
- 16GB+ microSD card

**Recommended Setup:**
- Raspberry Pi 4B (4GB)
- High-quality USB microphone (e.g., Blue Yeti Nano)
- Bluetooth speaker with good range
- 32GB+ microSD card (Class 10+)

### One-Line Installation

```bash
curl -sSL https://raw.githubusercontent.com/username/pi-assist/main/scripts/install.sh | sudo bash
```

### Manual Installation

1. **Clone and Setup**
   ```bash
   git clone https://github.com/username/pi-assist.git
   cd pi-assist
   sudo chmod +x scripts/install.sh
   sudo ./scripts/install.sh
   ```

2. **Configure API Keys** (if using OpenAI)
   ```bash
   sudo nano /etc/voicebot/.env
   # Add: OPENAI_API_KEY=your_api_key_here
   ```

3. **Test Audio Devices**
   ```bash
   sudo -u pi /opt/voicebot/venv/bin/python -m voicebot.main list-devices
   ```

4. **Start the Service**
   ```bash
   sudo systemctl enable voicebot
   sudo systemctl start voicebot
   ```

5. **Verify Operation**
   ```bash
   sudo systemctl status voicebot
   sudo journalctl -u voicebot -f
   ```

### First Run

After installation, say **"Hey Jarvis"** followed by your question. The system will:
1. 🟢 Detect the wake word
2. 🔴 Start recording (LED indication if available)
3. 🧠 Process your speech
4. 🗨️ Generate AI response  
5. 🔊 Speak the answer back

## 🔧 Configuration

VoiceBot uses hierarchical configuration: `.env` → `config/default.toml` → `config/local.toml`

### Essential Settings

**Audio Device Selection:**
```bash
# List available devices
python -m voicebot.main list-devices

# Set in config/local.toml
[audio]
input_device_name = "USB Audio Device"
output_device_name = "bcm2835 ALSA"
bluetooth_mac_address = "AA:BB:CC:DD:EE:FF"  # Optional
```

**Chat Backend Configuration:**
```toml
[chat]
provider = "openai"  # or "llama_cpp" or "echo"
openai_model = "gpt-3.5-turbo"
system_prompt = "You are a helpful Raspberry Pi assistant."
```

**Wake Word Tuning:**
```toml
[wake_word]
wake_word = "hey_jarvis"
threshold = 0.5  # Lower = more sensitive
```

### Advanced Configuration

**Voice Activity Detection:**
```toml
[vad]
aggressiveness = 2  # 0-3, higher = more aggressive
silence_timeout = 2.0  # Seconds before ending speech
min_speech_duration = 0.5
```

**Speech Recognition:**
```toml
[stt]
provider = "vosk"  # or "whisper"
language = "en-US"
```

**Text-to-Speech:**
```toml
[tts]
provider = "piper"  # or "espeak"
piper_voice = "en_US-lessac-medium"
piper_speed = 1.0
```

## 🛠️ CLI Commands

```bash
# Main operations
voicebot run                    # Start voice assistant
voicebot run --daemon          # Run in background
voicebot diag                  # Run diagnostics

# Testing
voicebot test-audio-in         # Test microphone
voicebot test-audio-out        # Test speakers
voicebot list-devices          # Show audio devices

# Service management
sudo systemctl start voicebot
sudo systemctl stop voicebot
sudo systemctl restart voicebot
sudo systemctl status voicebot
```

## 🔍 Troubleshooting

### No Audio Input Detected
```bash
# Check audio devices
voicebot list-devices

# Test microphone
voicebot test-audio-in

# Check ALSA
arecord -l

# Check permissions
groups $USER  # Should include 'audio'
```

### Microphone Not Found
```bash
# Check USB connection
lsusb | grep -i audio

# Check system recognition
cat /proc/asound/cards

# Manual device configuration
echo 'AUDIO__INPUT_DEVICE_NAME="Your Microphone"' >> /etc/voicebot/.env
```

### Bluetooth Speaker Issues
```bash
# Check Bluetooth status
sudo systemctl status bluetooth

# Manual pairing
bluetoothctl
> scan on
> pair AA:BB:CC:DD:EE:FF
> trust AA:BB:CC:DD:EE:FF
> connect AA:BB:CC:DD:EE:FF

# Set MAC in config
echo 'AUDIO__BLUETOOTH_MAC_ADDRESS="AA:BB:CC:DD:EE:FF"' >> /etc/voicebot/.env
```

### Wake Word Not Detecting
```bash
# Lower threshold for sensitivity
echo 'WAKE_WORD__THRESHOLD=0.3' >> /etc/voicebot/.env

# Check microphone levels
alsamixer  # Adjust input gain

# Test with push-to-talk mode
voicebot run --push-to-talk
```

### OpenAI API Issues
```bash
# Verify API key
echo $OPENAI_API_KEY

# Test connection
curl -H "Authorization: Bearer $OPENAI_API_KEY" \
  https://api.openai.com/v1/models

# Switch to local LLM
echo 'CHAT__PROVIDER=llama_cpp' >> /etc/voicebot/.env
echo 'CHAT__LLAMA_ENDPOINT=http://localhost:8080' >> /etc/voicebot/.env
```

### Service Won't Start
```bash
# Check service logs
sudo journalctl -u voicebot -f

# Check file permissions
sudo chown -R pi:pi /opt/voicebot
sudo chown -R pi:pi /etc/voicebot

# Run diagnostics
sudo -u pi /opt/voicebot/venv/bin/python -m voicebot.main diag
```

### High CPU Usage
```bash
# Check resource usage
htop

# Reduce processing intensity
echo 'VAD__AGGRESSIVENESS=1' >> /etc/voicebot/.env
echo 'AUDIO__INPUT_CHUNK_SIZE=2048' >> /etc/voicebot/.env
```

## 📊 Monitoring

### Service Status
```bash
# Real-time logs
sudo journalctl -u voicebot -f

# Service health
sudo systemctl is-active voicebot
sudo systemctl is-enabled voicebot

# Resource usage
sudo systemctl show voicebot --property=MemoryCurrent,CPUUsageNSec
```

### Performance Metrics
```bash
# Audio device health
voicebot diag

# Response times (in logs)
sudo journalctl -u voicebot | grep -E "(wake word|transcribed|response)"

# Error rates
sudo journalctl -u voicebot --since="1 hour ago" | grep -c ERROR
```

## 🔄 Backend Switching

### Using Local LLM (Llama.cpp)

1. **Install Llama.cpp Server**
   ```bash
   # Clone and build llama.cpp
   git clone https://github.com/ggerganov/llama.cpp.git
   cd llama.cpp && make
   
   # Download a model (e.g., Llama 2 7B)
   wget https://huggingface.co/TheBloke/Llama-2-7B-Chat-GGUF/resolve/main/llama-2-7b-chat.q4_0.gguf
   
   # Start server
   ./server -m llama-2-7b-chat.q4_0.gguf -c 2048 --host 0.0.0.0 --port 8080
   ```

2. **Configure VoiceBot**
   ```bash
   echo 'CHAT__PROVIDER=llama_cpp' >> /etc/voicebot/.env
   echo 'CHAT__LLAMA_ENDPOINT=http://localhost:8080' >> /etc/voicebot/.env
   sudo systemctl restart voicebot
   ```

### Using Alternative STT/TTS

**Switch to Whisper.cpp:**
```bash
echo 'STT__PROVIDER=whisper' >> /etc/voicebot/.env
echo 'STT__WHISPER_MODEL_SIZE=base.en' >> /etc/voicebot/.env
```

**Switch to eSpeak TTS:**
```bash
echo 'TTS__PROVIDER=espeak' >> /etc/voicebot/.env
echo 'TTS__ESPEAK_VOICE=en-us' >> /etc/voicebot/.env
```

## 🔒 Security Notes

- API keys stored in `/etc/voicebot/.env` with restricted permissions
- Service runs with minimal privileges (no sudo/root access)
- Audio processing happens locally (privacy-preserving)
- Network access only for configured chat backends
- No data transmission unless explicitly configured

## 🚧 Development

### Development Setup
```bash
git clone https://github.com/username/pi-assist.git
cd pi-assist
python -m venv venv
source venv/bin/activate
pip install -r requirements-dev.txt
pip install -e .
```

### Running Tests
```bash
# Unit tests
pytest tests/unit -v

# Integration tests
pytest tests/integration -v

# With coverage
pytest --cov=voicebot --cov-report=html
```

### Code Quality
```bash
# Format code
black src/ tests/
ruff --fix src/ tests/

# Type checking
mypy src/

# Pre-commit hooks
pre-commit install
pre-commit run --all-files
```

## 📚 Architecture

VoiceBot follows a modular architecture:

```
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│  Wake Word      │───▶│  Voice Activity  │───▶│  Speech-to-Text │
│  Detection      │    │  Detection       │    │  (Vosk/Whisper) │
└─────────────────┘    └──────────────────┘    └─────────────────┘
                                                         │
┌─────────────────┐    ┌──────────────────┐    ┌─────────────────┐
│  Audio Output   │◀───│  Text-to-Speech  │◀───│  Chat Backend   │
│  (Piper/eSpeak) │    │  Synthesis       │    │  (OpenAI/Local) │
└─────────────────┘    └──────────────────┘    └─────────────────┘
```

See [docs/ARCHITECTURE.md](docs/ARCHITECTURE.md) for detailed technical documentation.

## 🤝 Contributing

1. Fork the repository
2. Create a feature branch: `git checkout -b feature/amazing-feature`
3. Make your changes with tests
4. Run quality checks: `pre-commit run --all-files`
5. Commit: `git commit -m 'Add amazing feature'`
6. Push: `git push origin feature/amazing-feature`
7. Open a Pull Request

## 📄 License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 Acknowledgments

- [OpenWakeWord](https://github.com/dscripka/openWakeWord) for wake word detection
- [Vosk](https://alphacephei.com/vosk/) for offline speech recognition
- [Piper TTS](https://github.com/rhasspy/piper) for high-quality speech synthesis
- [WebRTC VAD](https://webrtc.org/) for voice activity detection
- Raspberry Pi Foundation for the amazing platform

---

**Made with ❤️ for the Raspberry Pi community**