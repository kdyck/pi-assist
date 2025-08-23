#!/usr/bin/env python3
"""
Audio device listing utility for VoiceBot.

Lists available audio input and output devices with their properties.
Helps users identify device names and indices for configuration.
"""

import sys
from pathlib import Path

# Add src to path so we can import voicebot modules
sys.path.insert(0, str(Path(__file__).parent.parent / "src"))

try:
    import pyaudio
    from voicebot.config import get_config
    from voicebot.audio.manager import AudioDeviceManager
except ImportError as e:
    print(f"Error importing dependencies: {e}")
    print("Please install VoiceBot dependencies: pip install -r requirements.txt")
    sys.exit(1)


def list_all_devices():
    """List all available audio devices."""
    print("VoiceBot Audio Device Listing")
    print("=" * 50)
    
    try:
        config = get_config()
        device_manager = AudioDeviceManager(config.audio)
        devices = device_manager.list_devices()
        
        if not devices:
            print("No audio devices found!")
            return
        
        # Separate input and output devices
        input_devices = [d for d in devices if d.is_input]
        output_devices = [d for d in devices if d.is_output]
        
        # Display input devices
        print(f"\nINPUT DEVICES ({len(input_devices)} found):")
        print("-" * 30)
        if input_devices:
            for device in input_devices:
                print(f"  [{device.index:2d}] {device.name}")
                print(f"       API: {device.api_name}")
                print(f"       Channels: {device.channels}, Sample Rate: {device.sample_rate}Hz")
                print()
        else:
            print("  No input devices found")
        
        # Display output devices
        print(f"\nOUTPUT DEVICES ({len(output_devices)} found):")
        print("-" * 30)
        if output_devices:
            for device in output_devices:
                print(f"  [{device.index:2d}] {device.name}")
                print(f"       API: {device.api_name}")
                print(f"       Channels: {device.channels}, Sample Rate: {device.sample_rate}Hz")
                print()
        else:
            print("  No output devices found")
        
        # Show current configuration
        print("\nCURRENT CONFIGURATION:")
        print("-" * 30)
        
        # Find configured devices
        input_device = device_manager.find_input_device()
        output_device = device_manager.find_output_device()
        
        if input_device:
            print(f"Selected Input:  [{input_device.index:2d}] {input_device.name}")
        else:
            print("Selected Input:  None (no suitable device found)")
        
        if output_device:
            print(f"Selected Output: [{output_device.index:2d}] {output_device.name}")
        else:
            print("Selected Output: None (no suitable device found)")
        
        # Configuration hints
        print("\nCONFIGURATION HINTS:")
        print("-" * 30)
        print("To use a specific device, add to config/local.toml:")
        print()
        if input_devices:
            best_input = input_devices[0]
            print(f'[audio]')
            print(f'input_device_name = "{best_input.name}"')
            print(f'# or')
            print(f'input_device_index = {best_input.index}')
            print()
        
        if output_devices:
            best_output = output_devices[0]
            print(f'output_device_name = "{best_output.name}"')
            print(f'# or')
            print(f'output_device_index = {best_output.index}')
        
        print("\nOr set environment variables:")
        if input_devices:
            print(f'export AUDIO__INPUT_DEVICE_NAME="{input_devices[0].name}"')
        if output_devices:
            print(f'export AUDIO__OUTPUT_DEVICE_NAME="{output_devices[0].name}"')
    
    except Exception as e:
        print(f"Error listing audio devices: {e}")
        return False
    
    return True


def test_audio_devices():
    """Test selected audio devices."""
    print("\nTesting selected audio devices...")
    print("=" * 40)
    
    try:
        config = get_config()
        device_manager = AudioDeviceManager(config.audio)
        
        # Test input device
        input_device = device_manager.find_input_device()
        if input_device:
            print(f"Testing input device: {input_device.name}")
            try:
                pa = pyaudio.PyAudio()
                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=16000,
                    input=True,
                    input_device_index=input_device.index,
                    frames_per_buffer=1024
                )
                
                # Read a small amount of data to test
                data = stream.read(1024, exception_on_overflow=False)
                stream.stop_stream()
                stream.close()
                pa.terminate()
                
                print("  ✓ Input device test PASSED")
                
            except Exception as e:
                print(f"  ✗ Input device test FAILED: {e}")
        else:
            print("  ✗ No input device selected")
        
        # Test output device
        output_device = device_manager.find_output_device()
        if output_device:
            print(f"Testing output device: {output_device.name}")
            try:
                import numpy as np
                
                pa = pyaudio.PyAudio()
                stream = pa.open(
                    format=pyaudio.paInt16,
                    channels=1,
                    rate=22050,
                    output=True,
                    output_device_index=output_device.index
                )
                
                # Generate a short test tone
                duration = 0.1  # 100ms
                sample_rate = 22050
                frequency = 440  # A4 note
                
                t = np.linspace(0, duration, int(sample_rate * duration), False)
                tone = np.sin(2 * np.pi * frequency * t)
                tone = (tone * 16384).astype(np.int16)
                
                stream.write(tone.tobytes())
                stream.stop_stream()
                stream.close()
                pa.terminate()
                
                print("  ✓ Output device test PASSED (you should hear a short beep)")
                
            except Exception as e:
                print(f"  ✗ Output device test FAILED: {e}")
        else:
            print("  ✗ No output device selected")
    
    except Exception as e:
        print(f"Error testing audio devices: {e}")


def main():
    """Main function."""
    import argparse
    
    parser = argparse.ArgumentParser(description="List and test VoiceBot audio devices")
    parser.add_argument(
        "--test", 
        action="store_true", 
        help="Test selected audio devices"
    )
    parser.add_argument(
        "--verbose", "-v",
        action="store_true", 
        help="Verbose output"
    )
    
    args = parser.parse_args()
    
    success = list_all_devices()
    
    if not success:
        sys.exit(1)
    
    if args.test:
        test_audio_devices()


if __name__ == "__main__":
    main()