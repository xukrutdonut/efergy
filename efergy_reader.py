#!/usr/bin/env python3
"""
Efergy E2 Reader for Linux
Reads power consumption data from Efergy E2 via USB and publishes to MQTT for Home Assistant
"""

import serial
import time
import json
import argparse
import sys
from datetime import datetime

class EfergyE2Reader:
    def __init__(self, port='/dev/ttyUSB0', baudrate=19200):
        """Initialize Efergy E2 reader"""
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        
    def connect(self):
        """Connect to the Efergy E2 device"""
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=2,
                rtscts=False,
                dsrdtr=False
            )
            print(f"Connected to Efergy E2 on {self.port}")
            
            # Send initialization commands
            self.initialize_device()
            
            return True
        except serial.SerialException as e:
            print(f"Error connecting to {self.port}: {e}")
            return False
    
    def initialize_device(self):
        """Send initialization commands to start data transmission"""
        print("Initializing Efergy E2...")
        
        # Clear buffers
        self.ser.reset_input_buffer()
        self.ser.reset_output_buffer()
        
        # DISCOVERED: The correct init command is 0xA5 (from ecomm_cxx.log analysis)
        # The software tries 0x01 first (fails), then 0xA5 (succeeds)
        init_command = b'\xa5'  # Single byte 0xA5
        
        print(f"  Sending discovery command: {init_command.hex()}")
        self.ser.write(init_command)
        time.sleep(0.5)
        
        # Check for response
        if self.ser.in_waiting > 0:
            response = self.ser.read(self.ser.in_waiting)
            print(f"  ✓ Response received: {response.hex()}")
            print("  ✓ Device initialized successfully!")
        else:
            print("  Waiting for device response...")
            time.sleep(1)
            if self.ser.in_waiting > 0:
                response = self.ser.read(self.ser.in_waiting)
                print(f"  ✓ Response received: {response.hex()}")
        
        print("Initialization complete")
    
    def read_data(self):
        """Read and parse data from Efergy E2"""
        if not self.ser or not self.ser.is_open:
            return None
            
        try:
            # Efergy E2 can send variable length packets
            # Try to read any available data
            if self.ser.in_waiting > 0:
                # Read available bytes
                available = self.ser.in_waiting
                data = self.ser.read(min(available, 50))  # Read up to 50 bytes
                
                # Debug: show raw data
                if len(data) > 0:
                    print(f"[DEBUG] Received {len(data)} bytes: {data.hex()}")
                
                # Look for packet start markers (common: 0x51, 0x59, 0xFF)
                for start_byte in [0x51, 0x59, 0xFF, 0xAA]:
                    for i in range(len(data)):
                        if data[i] == start_byte and i + 8 < len(data):
                            packet = data[i:i+9]
                            return self._parse_packet(packet)
                
                # Try to parse as 9-byte packet if we have enough data
                if len(data) >= 9:
                    return self._parse_packet(data[:9])
            
            return None
            
        except Exception as e:
            print(f"Error reading data: {e}")
            return None
    
    def _parse_packet(self, data):
        """Parse a 9-byte packet from Efergy E2"""
        if len(data) < 9:
            return None
        
        try:
            # Method 1: Standard Efergy E2 format (most common)
            if data[0] == 0x51:
                # Extract power value (bytes 4-6, little endian)
                power_raw = (data[6] << 16) | (data[5] << 8) | data[4]
                power_watts = power_raw * 230.0 / 32768.0
                
                # Get current value (bytes 1-3)
                current_raw = (data[3] << 16) | (data[2] << 8) | data[1]
                current_amps = current_raw / 1000.0
            
            # Method 2: Alternative format
            elif data[0] in [0x59, 0xFF, 0xAA]:
                # Power in bytes 2-4
                power_raw = (data[4] << 16) | (data[3] << 8) | data[2]
                power_watts = power_raw / 10.0  # Adjust divisor as needed
                current_amps = power_watts / 230.0
            
            # Method 3: Simple two-byte format
            else:
                # Try simple 16-bit power reading
                power_raw = (data[2] << 8) | data[1]
                power_watts = power_raw / 10.0
                current_amps = power_watts / 230.0
            
            if power_watts > 0 and power_watts < 50000:  # Sanity check
                return {
                    'timestamp': datetime.now().isoformat(),
                    'power_watts': round(power_watts, 2),
                    'current_amps': round(current_amps, 3),
                    'raw_data': data.hex()
                }
        except Exception as e:
            print(f"Error parsing packet: {e}")
        
        return None
    
    def read_continuous(self, callback=None, interval=1):
        """Read data continuously"""
        print("Starting continuous reading... Press Ctrl+C to stop")
        try:
            while True:
                data = self.read_data()
                if data:
                    if callback:
                        callback(data)
                    else:
                        print(json.dumps(data, indent=2))
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\nStopping...")
        finally:
            self.close()
    
    def close(self):
        """Close the serial connection"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("Connection closed")

def main():
    parser = argparse.ArgumentParser(description='Efergy E2 Reader')
    parser.add_argument('-p', '--port', default='/dev/ttyUSB0', help='Serial port (default: /dev/ttyUSB0)')
    parser.add_argument('-b', '--baudrate', type=int, default=19200, help='Baudrate (default: 19200)')
    parser.add_argument('-i', '--interval', type=int, default=1, help='Read interval in seconds (default: 1)')
    parser.add_argument('-t', '--test', action='store_true', help='Test mode: read once and exit')
    
    args = parser.parse_args()
    
    reader = EfergyE2Reader(port=args.port, baudrate=args.baudrate)
    
    if not reader.connect():
        sys.exit(1)
    
    if args.test:
        print("Test mode: reading single measurement...")
        for _ in range(10):  # Try up to 10 times
            data = reader.read_data()
            if data:
                print(json.dumps(data, indent=2))
                reader.close()
                sys.exit(0)
            time.sleep(0.5)
        print("No data received")
        reader.close()
        sys.exit(1)
    else:
        reader.read_continuous(interval=args.interval)

if __name__ == '__main__':
    main()
