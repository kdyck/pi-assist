"""
Audio I/O management for VoiceBot.

Handles audio input/output device detection, selection, and management.
Supports USB microphones, USB/Bluetooth speakers with auto-reconnection.
"""

import asyncio
import subprocess
import threading
import time
from contextlib import contextmanager
from pathlib import Path
from typing import Optional, Dict, Any, List, Tuple, Generator
from dataclasses import dataclass

import numpy as np
import pyaudio
from loguru import logger

from ..config import AudioConfig
from ..utils.circuit_breaker import CircuitBreaker
from ..utils.exceptions import AudioError, DeviceNotFoundError


@dataclass
class AudioDevice:
    """Represents an audio input or output device."""
    
    index: int
    name: str
    channels: int
    sample_rate: int
    is_input: bool
    is_output: bool
    api_name: str


class AudioDeviceManager:
    """Manages audio input/output devices and their selection."""
    
    def __init__(self, config: AudioConfig):
        self.config = config
        self.pa = pyaudio.PyAudio()
        self._devices_cache: Optional[List[AudioDevice]] = None
        self._cache_timestamp = 0
        self._cache_ttl = 5.0  # Cache TTL in seconds
    
    def __del__(self):
        """Cleanup PyAudio instance."""
        if hasattr(self, 'pa'):
            self.pa.terminate()
    
    def list_devices(self, refresh: bool = False) -> List[AudioDevice]:
        """List all available audio devices with caching."""
        current_time = time.time()
        
        if not refresh and self._devices_cache and (current_time - self._cache_timestamp) < self._cache_ttl:
            return self._devices_cache
        
        devices = []
        device_count = self.pa.get_device_count()
        
        for i in range(device_count):
            try:
                device_info = self.pa.get_device_info_by_index(i)
                api_info = self.pa.get_host_api_info_by_index(device_info['hostApi'])
                
                device = AudioDevice(
                    index=i,
                    name=device_info['name'],
                    channels=max(device_info['maxInputChannels'], device_info['maxOutputChannels']),
                    sample_rate=int(device_info['defaultSampleRate']),
                    is_input=device_info['maxInputChannels'] > 0,
                    is_output=device_info['maxOutputChannels'] > 0,
                    api_name=api_info['name']
                )
                devices.append(device)
                
            except Exception as e:
                logger.warning(f"Error getting info for device {i}: {e}")
                continue
        
        self._devices_cache = devices
        self._cache_timestamp = current_time
        logger.info(f"Found {len(devices)} audio devices")
        
        return devices
    
    def find_input_device(self) -> Optional[AudioDevice]:
        """Find the best input device based on configuration."""
        devices = self.list_devices()
        input_devices = [d for d in devices if d.is_input]
        
        if not input_devices:
            return None
        
        # Try to find by name first
        if self.config.input_device_name:
            for device in input_devices:
                if self.config.input_device_name.lower() in device.name.lower():
                    logger.info(f"Found input device by name: {device.name}")
                    return device
        
        # Try to find by index
        if self.config.input_device_index is not None:
            for device in input_devices:
                if device.index == self.config.input_device_index:
                    logger.info(f"Found input device by index: {device.name}")
                    return device
        
        # Prefer USB devices over built-in
        usb_devices = [d for d in input_devices if 'usb' in d.name.lower() or 'microphone' in d.name.lower()]
        if usb_devices:
            device = usb_devices[0]
            logger.info(f"Auto-selected USB input device: {device.name}")
            return device
        
        # Fall back to first available input device
        device = input_devices[0]
        logger.info(f"Using default input device: {device.name}")
        return device
    
    def find_output_device(self) -> Optional[AudioDevice]:
        """Find the best output device based on configuration."""
        devices = self.list_devices()
        output_devices = [d for d in devices if d.is_output]
        
        if not output_devices:
            return None
        
        # Try to find by name first
        if self.config.output_device_name:
            for device in output_devices:
                if self.config.output_device_name.lower() in device.name.lower():
                    logger.info(f"Found output device by name: {device.name}")
                    return device
        
        # Try to find by index
        if self.config.output_device_index is not None:
            for device in output_devices:
                if device.index == self.config.output_device_index:
                    logger.info(f"Found output device by index: {device.name}")
                    return device
        
        # Check for Bluetooth device if enabled
        if self.config.bluetooth_enabled:
            bt_device = self._find_bluetooth_device(output_devices)
            if bt_device:
                return bt_device
        
        # Prefer USB devices over built-in
        usb_devices = [d for d in output_devices if 'usb' in d.name.lower()]
        if usb_devices:
            device = usb_devices[0]
            logger.info(f"Auto-selected USB output device: {device.name}")
            return device
        
        # Fall back to first available output device
        device = output_devices[0]
        logger.info(f"Using default output device: {device.name}")
        return device
    
    def _find_bluetooth_device(self, output_devices: List[AudioDevice]) -> Optional[AudioDevice]:
        """Find and connect to Bluetooth audio device."""
        # Look for existing Bluetooth audio devices
        bt_keywords = ['bluetooth', 'bt', 'wireless', 'a2dp']
        bt_devices = [
            d for d in output_devices 
            if any(keyword in d.name.lower() for keyword in bt_keywords)
        ]
        
        if bt_devices:
            device = bt_devices[0]
            logger.info(f"Found Bluetooth output device: {device.name}")
            return device
        
        # Try to connect to Bluetooth device if MAC address is configured
        if self.config.bluetooth_mac_address:
            if self._connect_bluetooth_device(self.config.bluetooth_mac_address):
                # Refresh device list to pick up newly connected device
                devices = self.list_devices(refresh=True)
                output_devices = [d for d in devices if d.is_output]
                bt_devices = [
                    d for d in output_devices 
                    if any(keyword in d.name.lower() for keyword in bt_keywords)
                ]
                if bt_devices:
                    device = bt_devices[0]
                    logger.info(f"Connected and found Bluetooth device: {device.name}")
                    return device
        
        return None
    
    def _connect_bluetooth_device(self, mac_address: str) -> bool:
        """Attempt to connect to a Bluetooth device by MAC address."""
        try:
            logger.info(f"Attempting to connect to Bluetooth device: {mac_address}")
            
            # Use bluetoothctl to connect
            result = subprocess.run(
                ["bluetoothctl", "connect", mac_address],
                capture_output=True,
                text=True,
                timeout=10
            )
            
            if result.returncode == 0:
                logger.info(f"Successfully connected to Bluetooth device: {mac_address}")
                time.sleep(2)  # Give time for audio profile to activate
                return True
            else:
                logger.warning(f"Failed to connect to Bluetooth device: {result.stderr}")
                return False
                
        except subprocess.TimeoutExpired:
            logger.error("Bluetooth connection timeout")
            return False
        except Exception as e:
            logger.error(f"Error connecting to Bluetooth device: {e}")
            return False


class AudioInputStream:
    """Manages audio input stream with error handling and reconnection."""
    
    def __init__(self, device: AudioDevice, config: AudioConfig):
        self.device = device
        self.config = config
        self.pa = pyaudio.PyAudio()
        self.stream: Optional[pyaudio.Stream] = None
        self.is_running = False
        self._circuit_breaker = CircuitBreaker(
            failure_threshold=5,
            timeout=30.0,
            name="audio_input"
        )
    
    def __del__(self):
        """Cleanup resources."""
        self.stop()
        if hasattr(self, 'pa'):
            self.pa.terminate()
    
    def start(self) -> bool:
        """Start the audio input stream."""
        try:
            if self.stream is not None:
                self.stop()
            
            self.stream = self.pa.open(
                format=pyaudio.paInt16,
                channels=self.config.input_channels,
                rate=self.config.input_sample_rate,
                input=True,
                input_device_index=self.device.index,
                frames_per_buffer=self.config.input_chunk_size,
                start=False
            )
            
            self.stream.start_stream()
            self.is_running = True
            self._circuit_breaker.reset()
            
            logger.info(f"Started audio input stream: {self.device.name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start audio input stream: {e}")
            self._circuit_breaker.record_failure()
            return False
    
    def stop(self):
        """Stop the audio input stream."""
        if self.stream is not None:
            try:
                if self.stream.is_active():
                    self.stream.stop_stream()
                self.stream.close()
            except Exception as e:
                logger.warning(f"Error stopping audio input stream: {e}")
            finally:
                self.stream = None
                self.is_running = False
        
        logger.info("Stopped audio input stream")
    
    def read(self, chunk_size: Optional[int] = None) -> Optional[np.ndarray]:
        """Read audio data from the input stream."""
        if not self.is_running or self.stream is None:
            return None
        
        try:
            chunk_size = chunk_size or self.config.input_chunk_size
            
            if self._circuit_breaker.is_open:
                logger.warning("Audio input circuit breaker is open")
                return None
            
            data = self.stream.read(chunk_size, exception_on_overflow=False)
            audio_array = np.frombuffer(data, dtype=np.int16)
            
            # Apply gain and normalization
            if self.config.input_gain != 1.0:
                audio_array = audio_array * self.config.input_gain
                audio_array = np.clip(audio_array, -32768, 32767).astype(np.int16)
            
            if self.config.normalize_audio:
                max_val = np.max(np.abs(audio_array))
                if max_val > 0:
                    audio_array = audio_array * (32767 / max_val)
                    audio_array = audio_array.astype(np.int16)
            
            self._circuit_breaker.record_success()
            return audio_array
            
        except Exception as e:
            logger.error(f"Error reading audio data: {e}")
            self._circuit_breaker.record_failure()
            return None


class AudioOutputStream:
    """Manages audio output stream with Bluetooth reconnection support."""
    
    def __init__(self, device: AudioDevice, config: AudioConfig, device_manager: AudioDeviceManager):
        self.device = device
        self.config = config
        self.device_manager = device_manager
        self.pa = pyaudio.PyAudio()
        self.stream: Optional[pyaudio.Stream] = None
        self.is_running = False
        self._circuit_breaker = CircuitBreaker(
            failure_threshold=3,
            timeout=10.0,
            name="audio_output"
        )
        self._fallback_device: Optional[AudioDevice] = None
    
    def __del__(self):
        """Cleanup resources."""
        self.stop()
        if hasattr(self, 'pa'):
            self.pa.terminate()
    
    def start(self) -> bool:
        """Start the audio output stream."""
        try:
            if self.stream is not None:
                self.stop()
            
            self.stream = self.pa.open(
                format=pyaudio.paInt16,
                channels=self.config.output_channels,
                rate=self.config.output_sample_rate,
                output=True,
                output_device_index=self.device.index,
                start=False
            )
            
            self.stream.start_stream()
            self.is_running = True
            self._circuit_breaker.reset()
            
            logger.info(f"Started audio output stream: {self.device.name}")
            return True
            
        except Exception as e:
            logger.error(f"Failed to start audio output stream: {e}")
            self._circuit_breaker.record_failure()
            
            # Try fallback device if available
            if self._fallback_device and self._fallback_device != self.device:
                logger.info("Trying fallback output device")
                self.device = self._fallback_device
                return self.start()
            
            return False
    
    def stop(self):
        """Stop the audio output stream."""
        if self.stream is not None:
            try:
                if self.stream.is_active():
                    self.stream.stop_stream()
                self.stream.close()
            except Exception as e:
                logger.warning(f"Error stopping audio output stream: {e}")
            finally:
                self.stream = None
                self.is_running = False
        
        logger.info("Stopped audio output stream")
    
    def write(self, audio_data: np.ndarray) -> bool:
        """Write audio data to the output stream."""
        if not self.is_running or self.stream is None:
            return False
        
        try:
            if self._circuit_breaker.is_open:
                logger.warning("Audio output circuit breaker is open")
                return False
            
            # Apply volume
            if self.config.output_volume != 1.0:
                audio_data = audio_data * self.config.output_volume
                audio_data = np.clip(audio_data, -32768, 32767).astype(np.int16)
            
            self.stream.write(audio_data.tobytes())
            self._circuit_breaker.record_success()
            return True
            
        except Exception as e:
            logger.error(f"Error writing audio data: {e}")
            self._circuit_breaker.record_failure()
            
            # Try to reconnect if this looks like a device disconnection
            if "device" in str(e).lower() or "stream" in str(e).lower():
                self._attempt_reconnection()
            
            return False
    
    def _attempt_reconnection(self):
        """Attempt to reconnect to the audio device or switch to fallback."""
        logger.info("Attempting audio output reconnection...")
        
        # If this is a Bluetooth device, try reconnecting
        if any(keyword in self.device.name.lower() for keyword in ['bluetooth', 'bt', 'wireless']):
            if self.config.bluetooth_mac_address:
                for attempt in range(self.config.bluetooth_reconnect_attempts):
                    logger.info(f"Bluetooth reconnection attempt {attempt + 1}")
                    
                    if self.device_manager._connect_bluetooth_device(self.config.bluetooth_mac_address):
                        time.sleep(self.config.bluetooth_reconnect_delay)
                        if self.start():
                            logger.info("Successfully reconnected to Bluetooth device")
                            return
                    
                    time.sleep(self.config.bluetooth_reconnect_delay)
        
        # Try to find and switch to a fallback device
        logger.info("Switching to fallback audio output device")
        fallback_device = self.device_manager.find_output_device()
        if fallback_device and fallback_device != self.device:
            self._fallback_device = self.device
            self.device = fallback_device
            if self.start():
                logger.info(f"Successfully switched to fallback device: {self.device.name}")


class AudioManager:
    """High-level audio I/O manager that coordinates input and output streams."""
    
    def __init__(self, config: AudioConfig):
        self.config = config
        self.device_manager = AudioDeviceManager(config)
        self.input_stream: Optional[AudioInputStream] = None
        self.output_stream: Optional[AudioOutputStream] = None
        self._lock = threading.Lock()
    
    @contextmanager
    def audio_context(self) -> Generator[Tuple[Optional[AudioInputStream], Optional[AudioOutputStream]], None, None]:
        """Context manager for audio I/O streams."""
        try:
            self.start()
            yield (self.input_stream, self.output_stream)
        finally:
            self.stop()
    
    def start(self) -> bool:
        """Start audio input and output streams."""
        with self._lock:
            success = True
            
            # Start input stream
            input_device = self.device_manager.find_input_device()
            if input_device:
                self.input_stream = AudioInputStream(input_device, self.config)
                if not self.input_stream.start():
                    logger.error("Failed to start audio input")
                    success = False
            else:
                logger.error("No input device found")
                success = False
            
            # Start output stream
            output_device = self.device_manager.find_output_device()
            if output_device:
                self.output_stream = AudioOutputStream(output_device, self.config, self.device_manager)
                if not self.output_stream.start():
                    logger.error("Failed to start audio output")
                    success = False
            else:
                logger.error("No output device found")
                success = False
            
            return success
    
    def stop(self):
        """Stop all audio streams."""
        with self._lock:
            if self.input_stream:
                self.input_stream.stop()
                self.input_stream = None
            
            if self.output_stream:
                self.output_stream.stop()
                self.output_stream = None
    
    def is_running(self) -> bool:
        """Check if audio streams are running."""
        return (
            self.input_stream is not None and self.input_stream.is_running and
            self.output_stream is not None and self.output_stream.is_running
        )
    
    def list_devices(self) -> Dict[str, List[Dict[str, Any]]]:
        """List all available audio devices."""
        devices = self.device_manager.list_devices()
        
        input_devices = []
        output_devices = []
        
        for device in devices:
            device_info = {
                'index': device.index,
                'name': device.name,
                'channels': device.channels,
                'sample_rate': device.sample_rate,
                'api_name': device.api_name
            }
            
            if device.is_input:
                input_devices.append(device_info)
            if device.is_output:
                output_devices.append(device_info)
        
        return {
            'input_devices': input_devices,
            'output_devices': output_devices
        }