#!/bin/bash

# VoiceBot Installation Script for Raspberry Pi OS (Bookworm)
# This script sets up VoiceBot as a system service

set -e

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_DIR="$(dirname "$SCRIPT_DIR")"
SERVICE_NAME="voicebot"
SERVICE_USER="pi"
INSTALL_DIR="/opt/voicebot"
LOG_DIR="/var/log/voicebot"
CONFIG_DIR="/etc/voicebot"

# Colors for output
RED='\033[0;31m'
GREEN='\033[0;32m'
YELLOW='\033[1;33m'
BLUE='\033[0;34m'
NC='\033[0m' # No Color

# Logging functions
log_info() {
    echo -e "${GREEN}[INFO]${NC} $1"
}

log_warn() {
    echo -e "${YELLOW}[WARN]${NC} $1"
}

log_error() {
    echo -e "${RED}[ERROR]${NC} $1"
}

log_section() {
    echo -e "\n${BLUE}=== $1 ===${NC}"
}

# Check if running as root
check_root() {
    if [[ $EUID -ne 0 ]]; then
        log_error "This script must be run as root (use sudo)"
        exit 1
    fi
}

# Check if running on Raspberry Pi OS
check_pi_os() {
    if ! grep -q "Raspberry Pi OS" /etc/os-release 2>/dev/null; then
        log_warn "This script is designed for Raspberry Pi OS, but will continue anyway"
    fi
    
    # Check Python version
    python_version=$(python3 --version | cut -d' ' -f2)
    required_version="3.11"
    
    if ! python3 -c "import sys; sys.exit(0 if sys.version_info >= (3, 11) else 1)"; then
        log_error "Python 3.11+ is required, found Python $python_version"
        exit 1
    fi
    
    log_info "Python $python_version detected"
}

# Install system dependencies
install_system_deps() {
    log_section "Installing System Dependencies"
    
    # Update package list
    log_info "Updating package list..."
    apt-get update
    
    # Install system packages
    log_info "Installing system packages..."
    apt-get install -y \
        python3-dev \
        python3-pip \
        python3-venv \
        portaudio19-dev \
        libasound2-dev \
        espeak-ng \
        espeak-ng-data \
        pulseaudio \
        pulseaudio-utils \
        alsa-utils \
        bluetooth \
        bluez \
        bluez-tools \
        git \
        curl \
        build-essential \
        pkg-config
    
    # Install additional audio libraries
    apt-get install -y \
        libportaudio2 \
        libportaudiocpp0 \
        ffmpeg \
        sox
    
    log_info "System dependencies installed"
}

# Create service user and directories
setup_directories() {
    log_section "Setting up Directories and Permissions"
    
    # Create directories
    log_info "Creating directories..."
    mkdir -p "$INSTALL_DIR"
    mkdir -p "$LOG_DIR"
    mkdir -p "$CONFIG_DIR"
    mkdir -p "$INSTALL_DIR/models"
    mkdir -p "$INSTALL_DIR/cache"
    
    # Set ownership
    log_info "Setting directory permissions..."
    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
    chown -R "$SERVICE_USER:$SERVICE_USER" "$LOG_DIR"
    chown -R "$SERVICE_USER:$SERVICE_USER" "$CONFIG_DIR"
    
    # Set permissions
    chmod 755 "$INSTALL_DIR"
    chmod 755 "$LOG_DIR"
    chmod 755 "$CONFIG_DIR"
    chmod 755 "$INSTALL_DIR/models"
    chmod 755 "$INSTALL_DIR/cache"
}

# Install VoiceBot application
install_voicebot() {
    log_section "Installing VoiceBot Application"
    
    # Copy application files
    log_info "Copying application files..."
    cp -r "$PROJECT_DIR/src" "$INSTALL_DIR/"
    cp -r "$PROJECT_DIR/config" "$INSTALL_DIR/"
    cp -r "$PROJECT_DIR/tools" "$INSTALL_DIR/"
    cp "$PROJECT_DIR/pyproject.toml" "$INSTALL_DIR/"
    cp "$PROJECT_DIR/requirements.txt" "$INSTALL_DIR/"
    cp "$PROJECT_DIR/.env.example" "$INSTALL_DIR/"
    
    # Create Python virtual environment
    log_info "Creating Python virtual environment..."
    sudo -u "$SERVICE_USER" python3 -m venv "$INSTALL_DIR/venv"
    
    # Install Python dependencies
    log_info "Installing Python dependencies..."
    sudo -u "$SERVICE_USER" "$INSTALL_DIR/venv/bin/pip" install --upgrade pip setuptools wheel
    sudo -u "$SERVICE_USER" "$INSTALL_DIR/venv/bin/pip" install -r "$INSTALL_DIR/requirements.txt"
    sudo -u "$SERVICE_USER" "$INSTALL_DIR/venv/bin/pip" install -e "$INSTALL_DIR"
    
    # Copy configuration to system location
    log_info "Setting up configuration..."
    cp "$INSTALL_DIR/config/default.toml" "$CONFIG_DIR/"
    cp "$INSTALL_DIR/.env.example" "$CONFIG_DIR/.env"
    
    # Set ownership
    chown -R "$SERVICE_USER:$SERVICE_USER" "$INSTALL_DIR"
    chown -R "$SERVICE_USER:$SERVICE_USER" "$CONFIG_DIR"
    
    log_info "VoiceBot application installed"
}

# Configure audio permissions
setup_audio() {
    log_section "Configuring Audio Permissions"
    
    # Add user to audio groups
    log_info "Adding $SERVICE_USER to audio groups..."
    usermod -a -G audio "$SERVICE_USER"
    usermod -a -G pulse-access "$SERVICE_USER"
    
    # Configure PulseAudio for system mode (optional)
    if [ ! -f "/etc/pulse/system.pa" ]; then
        log_info "Configuring PulseAudio..."
        cp /etc/pulse/default.pa /etc/pulse/system.pa
        
        # Enable system mode in PulseAudio
        cat >> /etc/pulse/system.pa << 'EOF'
# Load additional modules for VoiceBot
load-module module-native-protocol-unix auth-anonymous=1 socket=/tmp/pulse-socket
EOF
    fi
    
    log_info "Audio permissions configured"
}

# Setup Bluetooth permissions
setup_bluetooth() {
    log_section "Configuring Bluetooth Permissions"
    
    # Add user to bluetooth group
    log_info "Adding $SERVICE_USER to bluetooth group..."
    usermod -a -G bluetooth "$SERVICE_USER"
    
    # Configure bluetoothctl for auto-connect
    log_info "Configuring Bluetooth auto-connect..."
    
    # Create bluetooth configuration directory
    mkdir -p "/home/$SERVICE_USER/.config/systemd/user"
    
    # Enable bluetooth service
    systemctl enable bluetooth
    systemctl start bluetooth
    
    log_info "Bluetooth permissions configured"
}

# Install systemd service
install_systemd_service() {
    log_section "Installing Systemd Service"
    
    # Create systemd service file
    log_info "Creating systemd service file..."
    cat > "/etc/systemd/system/$SERVICE_NAME.service" << EOF
[Unit]
Description=VoiceBot - Raspberry Pi Voice Assistant
After=network.target sound.target bluetooth.target
Wants=network.target sound.target bluetooth.target

[Service]
Type=simple
User=$SERVICE_USER
Group=$SERVICE_USER
WorkingDirectory=$INSTALL_DIR
Environment=PATH=$INSTALL_DIR/venv/bin
Environment=PYTHONPATH=$INSTALL_DIR/src
ExecStart=$INSTALL_DIR/venv/bin/python -m voicebot.main run --config $CONFIG_DIR
ExecReload=/bin/kill -HUP \$MAINPID
KillMode=mixed
KillSignal=SIGTERM
TimeoutStopSec=30
Restart=always
RestartSec=5
StartLimitInterval=60s
StartLimitBurst=3

# Logging
StandardOutput=journal
StandardError=journal
SyslogIdentifier=$SERVICE_NAME

# Security settings
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=$INSTALL_DIR $LOG_DIR $CONFIG_DIR /tmp /home/$SERVICE_USER/.config
ProtectKernelTunables=true
ProtectKernelModules=true
ProtectControlGroups=true
RestrictRealtime=true
RestrictNamespaces=true

# Audio/Bluetooth access
SupplementaryGroups=audio pulse-access bluetooth

[Install]
WantedBy=multi-user.target
EOF
    
    # Reload systemd
    log_info "Reloading systemd daemon..."
    systemctl daemon-reload
    
    log_info "Systemd service installed"
}

# Download and setup models
setup_models() {
    log_section "Setting up Models"
    
    # Create models directory structure
    sudo -u "$SERVICE_USER" mkdir -p "$INSTALL_DIR/models/vosk"
    sudo -u "$SERVICE_USER" mkdir -p "$INSTALL_DIR/models/piper"
    sudo -u "$SERVICE_USER" mkdir -p "$INSTALL_DIR/models/whisper"
    
    log_info "Model directories created"
    log_info "Models will be downloaded automatically on first run"
    
    # Note: Actual model downloads would happen here in a production script
    # For now, we'll let the application download them on demand
}

# Setup udev rules for audio devices
setup_udev_rules() {
    log_section "Setting up udev Rules"
    
    # Create udev rule for audio devices
    cat > /etc/udev/rules.d/99-voicebot-audio.rules << 'EOF'
# VoiceBot audio device rules
# USB Audio devices
SUBSYSTEM=="sound", ATTR{id}=="*", GROUP="audio", MODE="0664"
SUBSYSTEM=="usb", ATTRS{idVendor}=="*", ATTRS{idProduct}=="*", ATTRS{manufacturer}=="*Microphone*", GROUP="audio", MODE="0664"

# Allow access to audio devices
KERNEL=="controlC[0-9]*", GROUP="audio", MODE="0664"
EOF
    
    # Reload udev rules
    udevadm control --reload-rules
    udevadm trigger
    
    log_info "udev rules configured"
}

# Configure logrotate
setup_logging() {
    log_section "Configuring Logging"
    
    # Create logrotate configuration
    cat > /etc/logrotate.d/voicebot << 'EOF'
/var/log/voicebot/*.log {
    daily
    missingok
    rotate 7
    compress
    delaycompress
    notifempty
    create 644 pi pi
    postrotate
        systemctl reload voicebot 2>/dev/null || true
    endscript
}
EOF
    
    log_info "Log rotation configured"
}

# Run post-installation tests
run_tests() {
    log_section "Running Post-Installation Tests"
    
    # Test VoiceBot CLI
    log_info "Testing VoiceBot CLI..."
    if sudo -u "$SERVICE_USER" "$INSTALL_DIR/venv/bin/python" -m voicebot.main version; then
        log_info "✓ VoiceBot CLI is working"
    else
        log_error "✗ VoiceBot CLI test failed"
        return 1
    fi
    
    # Test diagnostics
    log_info "Running diagnostics..."
    if sudo -u "$SERVICE_USER" "$INSTALL_DIR/venv/bin/python" -m voicebot.main diag; then
        log_info "✓ Diagnostics completed successfully"
    else
        log_warn "⚠ Some diagnostic tests failed (this may be normal on first install)"
    fi
    
    log_info "Post-installation tests completed"
}

# Main installation function
main() {
    log_info "Starting VoiceBot installation..."
    
    check_root
    check_pi_os
    install_system_deps
    setup_directories
    install_voicebot
    setup_audio
    setup_bluetooth
    install_systemd_service
    setup_models
    setup_udev_rules
    setup_logging
    run_tests
    
    log_section "Installation Complete!"
    
    echo -e "\n${GREEN}VoiceBot has been successfully installed!${NC}\n"
    echo "Next steps:"
    echo "1. Configure your OpenAI API key (if using OpenAI):"
    echo "   sudo nano $CONFIG_DIR/.env"
    echo "   # Set OPENAI_API_KEY=your_api_key_here"
    echo ""
    echo "2. Test audio devices:"
    echo "   sudo -u $SERVICE_USER $INSTALL_DIR/venv/bin/python -m voicebot.main list-devices"
    echo ""
    echo "3. Start the VoiceBot service:"
    echo "   sudo systemctl enable $SERVICE_NAME"
    echo "   sudo systemctl start $SERVICE_NAME"
    echo ""
    echo "4. Check service status:"
    echo "   sudo systemctl status $SERVICE_NAME"
    echo ""
    echo "5. View logs:"
    echo "   sudo journalctl -u $SERVICE_NAME -f"
    echo ""
    echo -e "Configuration files: ${BLUE}$CONFIG_DIR${NC}"
    echo -e "Installation directory: ${BLUE}$INSTALL_DIR${NC}"
    echo -e "Log directory: ${BLUE}$LOG_DIR${NC}"
    
    log_info "Installation completed successfully!"
}

# Run main function
main "$@"