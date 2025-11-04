#!/usr/bin/env python3
"""
USB Serial Sniffer
Intercepts communication on /dev/ttyUSB0 using a virtual serial port pair
"""

import os
import sys
import pty
import serial
import time
import threading
from datetime import datetime

class USBSniffer:
    def __init__(self, real_port='/dev/ttyUSB0', baudrate=19200):
        self.real_port = real_port
        self.baudrate = baudrate
        self.running = False
        
    def hex_dump(self, data, direction):
        """Print hex dump of data"""
        timestamp = datetime.now().strftime('%H:%M:%S.%f')[:-3]
        arrow = "→" if direction == "write" else "←"
        print(f"\n[{timestamp}] {arrow} {direction.upper()} ({len(data)} bytes)")
        print(f"Hex: {data.hex()}")
        print(f"Dec: {list(data)}")
        print(f"ASCII: {''.join([chr(b) if 32 <= b < 127 else '.' for b in data])}")
    
    def forward_data(self, src, dst, direction):
        """Forward data and log it"""
        while self.running:
            try:
                if src.in_waiting > 0:
                    data = src.read(src.in_waiting)
                    if data:
                        self.hex_dump(data, direction)
                        dst.write(data)
                        dst.flush()
                time.sleep(0.01)
            except Exception as e:
                if self.running:
                    print(f"Error in {direction}: {e}")
                break
    
    def run(self):
        """Run the sniffer - needs socat"""
        print("="*60)
        print("USB Serial Sniffer")
        print("="*60)
        print(f"Real device: {self.real_port}")
        print(f"Baudrate: {self.baudrate}")
        print("\nNote: This requires socat to create virtual port pair")
        print("Install with: sudo apt install socat")
        print("="*60)
        
        print("\nAlternative: Run this while ecomm_cxx is active to")
        print("monitor what it sends/receives...")
        
        # Simple approach: just try to open and read
        try:
            ser = serial.Serial(self.real_port, self.baudrate, timeout=0.1)
            print(f"\n✓ Opened {self.real_port}")
            print("⚠ Note: ecomm_cxx must be stopped for this to work")
            print("\nMonitoring for any data...")
            
            self.running = True
            while self.running:
                if ser.in_waiting > 0:
                    data = ser.read(ser.in_waiting)
                    self.hex_dump(data, "read")
                time.sleep(0.1)
                
        except serial.SerialException as e:
            print(f"\n✗ Cannot open port: {e}")
            print("\nThe port is probably in use by ecomm_cxx")
            print("This sniffer needs the port to be free, or requires")
            print("advanced tools like interceptty or serial port tap hardware")
        except KeyboardInterrupt:
            print("\n\nStopped by user")
        finally:
            self.running = False
            if 'ser' in locals():
                ser.close()

if __name__ == '__main__':
    sniffer = USBSniffer()
    sniffer.run()
