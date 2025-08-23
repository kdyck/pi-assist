#!/usr/bin/env python3
"""
VoiceBot main application and CLI.

Entry point for the VoiceBot voice assistant system.
"""

import asyncio
import signal
import sys
import time
from pathlib import Path
from typing import Optional

import typer
from loguru import logger

from .config import get_config, reload_config
from .core.voicebot import VoiceBotCore
from .utils.exceptions import VoiceBotError


app = typer.Typer(
    name="voicebot",
    help="VoiceBot - A production-ready Raspberry Pi voice assistant",
    add_completion=False
)


def setup_logging(log_level: str = "INFO", log_file: Optional[str] = None):
    """Setup logging configuration."""
    # Remove default logger
    logger.remove()
    
    # Add console logging
    logger.add(
        sys.stderr,
        level=log_level,
        format="<green>{time:YYYY-MM-DD HH:mm:ss}</green> | <level>{level: <8}</level> | <cyan>{name}</cyan>:<cyan>{function}</cyan>:<cyan>{line}</cyan> - <level>{message}</level>",
        colorize=True
    )
    
    # Add file logging if specified
    if log_file:
        log_path = Path(log_file)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        
        logger.add(
            log_file,
            level=log_level,
            format="{time:YYYY-MM-DD HH:mm:ss} | {level: <8} | {name}:{function}:{line} - {message}",
            rotation="10 MB",
            retention="7 days",
            compression="gz"
        )


@app.command()
def run(
    config_dir: Optional[Path] = typer.Option(
        None,
        "--config",
        "-c",
        help="Configuration directory path"
    ),
    log_level: Optional[str] = typer.Option(
        None,
        "--log-level",
        "-l",
        help="Logging level (DEBUG, INFO, WARNING, ERROR)"
    ),
    daemon: bool = typer.Option(
        False,
        "--daemon",
        "-d",
        help="Run in daemon mode"
    )
):
    """Run the VoiceBot voice assistant."""
    try:
        # Load configuration
        if config_dir:
            config = reload_config(config_dir)
        else:
            config = get_config()
        
        # Setup logging
        effective_log_level = log_level or config.system.log_level
        effective_log_file = config.system.log_file if not daemon else None
        setup_logging(effective_log_level, effective_log_file)
        
        logger.info("Starting VoiceBot...")
        logger.info(f"Configuration loaded from: {config_dir or 'default'}")
        
        # Create and run VoiceBot
        voicebot = VoiceBotCore(config)
        
        # Setup signal handlers for graceful shutdown
        def signal_handler(signum, frame):
            logger.info(f"Received signal {signum}, shutting down...")
            asyncio.create_task(voicebot.stop())
        
        signal.signal(signal.SIGINT, signal_handler)
        signal.signal(signal.SIGTERM, signal_handler)
        
        # Run the voice bot
        asyncio.run(voicebot.run())
        
    except KeyboardInterrupt:
        logger.info("Interrupted by user")
        sys.exit(0)
    except VoiceBotError as e:
        logger.error(f"VoiceBot error: {e}")
        sys.exit(1)
    except Exception as e:
        logger.error(f"Unexpected error: {e}")
        sys.exit(1)


@app.command()
def test_audio_in(
    duration: int = typer.Option(5, "--duration", "-d", help="Test duration in seconds"),
    config_dir: Optional[Path] = typer.Option(None, "--config", "-c", help="Configuration directory")
):
    """Test audio input (microphone)."""
    try:
        from .audio.manager import AudioManager
        import numpy as np
        
        # Load config
        config = reload_config(config_dir) if config_dir else get_config()
        setup_logging("INFO")
        
        logger.info("Testing audio input...")
        
        # Create audio manager
        audio_manager = AudioManager(config.audio)
        
        if not audio_manager.start():
            logger.error("Failed to start audio input")
            return
        
        logger.info(f"Recording for {duration} seconds...")
        logger.info("Speak into your microphone...")
        
        # Record audio
        start_time = time.time()
        audio_chunks = []
        
        while time.time() - start_time < duration:
            if audio_manager.input_stream:
                chunk = audio_manager.input_stream.read()
                if chunk is not None:
                    audio_chunks.append(chunk)
            time.sleep(0.01)
        
        audio_manager.stop()
        
        if audio_chunks:
            # Analyze recorded audio
            combined_audio = np.concatenate(audio_chunks)
            duration_actual = len(combined_audio) / config.audio.input_sample_rate
            max_amplitude = np.max(np.abs(combined_audio))
            rms = np.sqrt(np.mean(combined_audio.astype(float) ** 2))
            
            logger.info(f"✓ Audio input test completed:")
            logger.info(f"  Duration: {duration_actual:.2f} seconds")
            logger.info(f"  Samples: {len(combined_audio)}")
            logger.info(f"  Max amplitude: {max_amplitude}")
            logger.info(f"  RMS level: {rms:.2f}")
            
            if max_amplitude > 1000:
                logger.info("✓ Good audio levels detected")
            else:
                logger.warning("⚠ Low audio levels - check microphone connection/volume")
        else:
            logger.error("✗ No audio data recorded")
            
    except Exception as e:
        logger.error(f"Audio input test failed: {e}")
        sys.exit(1)


@app.command()
def test_audio_out(
    frequency: int = typer.Option(440, "--frequency", "-f", help="Test tone frequency in Hz"),
    duration: float = typer.Option(1.0, "--duration", "-d", help="Test tone duration in seconds"),
    config_dir: Optional[Path] = typer.Option(None, "--config", "-c", help="Configuration directory")
):
    """Test audio output (speaker)."""
    try:
        from .audio.manager import AudioManager
        import numpy as np
        
        # Load config
        config = reload_config(config_dir) if config_dir else get_config()
        setup_logging("INFO")
        
        logger.info("Testing audio output...")
        
        # Create audio manager
        audio_manager = AudioManager(config.audio)
        
        if not audio_manager.start():
            logger.error("Failed to start audio output")
            return
        
        logger.info(f"Playing {frequency}Hz tone for {duration} seconds...")
        
        # Generate test tone
        sample_rate = config.audio.output_sample_rate
        t = np.linspace(0, duration, int(sample_rate * duration), False)
        tone = np.sin(2 * np.pi * frequency * t)
        
        # Apply volume and convert to int16
        tone = tone * config.audio.output_volume * 16384
        tone = tone.astype(np.int16)
        
        # Play tone
        if audio_manager.output_stream:
            success = audio_manager.output_stream.write(tone)
            
            if success:
                logger.info("✓ Audio output test completed")
                logger.info("You should have heard a tone")
            else:
                logger.error("✗ Failed to play test tone")
        else:
            logger.error("✗ No audio output stream available")
        
        audio_manager.stop()
        
    except Exception as e:
        logger.error(f"Audio output test failed: {e}")
        sys.exit(1)


@app.command()
def diag():
    """Run comprehensive diagnostics."""
    try:
        setup_logging("INFO")
        logger.info("Running VoiceBot diagnostics...")
        
        # Test configuration loading
        logger.info("1. Testing configuration...")
        try:
            config = get_config()
            logger.info("✓ Configuration loaded successfully")
        except Exception as e:
            logger.error(f"✗ Configuration error: {e}")
            return
        
        # Test audio devices
        logger.info("2. Testing audio devices...")
        try:
            from .audio.manager import AudioDeviceManager
            device_manager = AudioDeviceManager(config.audio)
            devices = device_manager.list_devices()
            
            input_devices = [d for d in devices if d.is_input]
            output_devices = [d for d in devices if d.is_output]
            
            logger.info(f"✓ Found {len(input_devices)} input devices")
            logger.info(f"✓ Found {len(output_devices)} output devices")
            
            selected_input = device_manager.find_input_device()
            selected_output = device_manager.find_output_device()
            
            if selected_input:
                logger.info(f"✓ Selected input: {selected_input.name}")
            else:
                logger.warning("⚠ No suitable input device found")
            
            if selected_output:
                logger.info(f"✓ Selected output: {selected_output.name}")
            else:
                logger.warning("⚠ No suitable output device found")
                
        except Exception as e:
            logger.error(f"✗ Audio device test failed: {e}")
        
        # Test STT
        logger.info("3. Testing STT...")
        try:
            from .stt.transcriber import STTManager
            stt = STTManager(config.stt)
            logger.info("✓ STT backend initialized successfully")
            stt.close()
        except Exception as e:
            logger.error(f"✗ STT test failed: {e}")
        
        # Test TTS
        logger.info("4. Testing TTS...")
        try:
            from .tts.synthesizer import TTSManager
            tts = TTSManager(config.tts)
            logger.info("✓ TTS backend initialized successfully")
            tts.close()
        except Exception as e:
            logger.error(f"✗ TTS test failed: {e}")
        
        # Test Chat
        logger.info("5. Testing Chat backend...")
        try:
            from .chat.backends import ChatManager
            chat = ChatManager(config.chat)
            logger.info("✓ Chat backend initialized successfully")
            asyncio.run(chat.close())
        except Exception as e:
            logger.error(f"✗ Chat test failed: {e}")
        
        # Test Wake Word
        logger.info("6. Testing Wake Word detection...")
        try:
            from .wake_word.detector import WakeWordManager
            wake_word = WakeWordManager(config.wake_word)
            logger.info("✓ Wake word detector initialized successfully")
            wake_word.close()
        except Exception as e:
            logger.error(f"✗ Wake word test failed: {e}")
        
        logger.info("Diagnostics completed!")
        
    except Exception as e:
        logger.error(f"Diagnostics failed: {e}")
        sys.exit(1)


@app.command()
def list_devices():
    """List available audio devices."""
    try:
        from .tools.list_audio import list_all_devices
        list_all_devices()
    except Exception as e:
        logger.error(f"Failed to list devices: {e}")
        sys.exit(1)


@app.command()
def version():
    """Show VoiceBot version information."""
    from . import __version__
    
    typer.echo(f"VoiceBot v{__version__}")
    typer.echo("A production-ready Raspberry Pi voice assistant")


def main():
    """Main entry point for the CLI."""
    app()


if __name__ == "__main__":
    main()