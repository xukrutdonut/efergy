#!/usr/bin/env python3
"""
Efergy E2 Reader - Protocolo Descubierto
Basado en análisis del software oficial eLink
"""

import serial
import time
import sys
from datetime import datetime

class EfergyE2:
    def __init__(self, port='/dev/ttyUSB0', baudrate=19200):
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        self.connected = False
        
    def connect(self):
        """Connect to Efergy E2"""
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
            print(f"✓ Connected to {self.port} at {self.baudrate} baud")
            return True
        except Exception as e:
            print(f"✗ Connection error: {e}")
            return False
    
    def probe_device(self):
        """
        Probe device with discovered protocol
        Sequence: Try 0x01 first, then 0xA5
        """
        print("\nProbing device...")
        
        # Clear buffers
        self.ser.reset_input_buffer()
        self.ser.reset_output_buffer()
        
        # Try 0x01 (will likely fail, but matches official behavior)
        print("  Trying probe 0x01...")
        for i in range(3):
            self.ser.write(b'\x01')
            time.sleep(0.5)
            if self.ser.in_waiting > 0:
                data = self.ser.read(self.ser.in_waiting)
                print(f"  Response to 0x01: {data.hex()}")
                self.connected = True
                return True
        
        # Try 0xA5 (discovered working command)
        print("  Trying probe 0xA5...")
        self.ser.write(b'\xa5')
        time.sleep(1)
        
        if self.ser.in_waiting > 0:
            data = self.ser.read(self.ser.in_waiting)
            print(f"  ✓ Response to 0xA5: {data.hex()}")
            print(f"  ✓ Probe succeeded!")
            self.connected = True
            return True
        else:
            print("  ✗ No response to probe")
            return False
    
    def read_data(self):
        """Read data from device"""
        if not self.ser or not self.ser.is_open:
            return None
        
        if self.ser.in_waiting > 0:
            data = self.ser.read(self.ser.in_waiting)
            return data
        return None
    
    def parse_packet(self, data):
        """Parse Efergy E2 data packet"""
        if not data or len(data) < 6:
            return None
        
        results = []
        
        # Try different packet formats
        # Format 1: 11-byte packet with 0x51 or 0x59 start
        for i in range(len(data) - 10):
            if data[i] in [0x51, 0x59]:
                packet = data[i:i+11]
                try:
                    # Power calculation (bytes 3-5)
                    power_raw = (packet[5] << 16) | (packet[4] << 8) | packet[3]
                    power_w = (power_raw / 32768.0) * 230.0
                    
                    if 0 < power_w < 50000:
                        results.append({
                            'timestamp': datetime.now().isoformat(),
                            'power_watts': round(power_w, 2),
                            'packet': packet.hex(),
                            'format': '11-byte'
                        })
                except:
                    pass
        
        # Format 2: Alternative formats
        if len(data) >= 6:
            try:
                # Simple 3-byte power reading
                power_raw = (data[2] << 16) | (data[1] << 8) | data[0]
                power_w = power_raw / 10.0
                
                if 0 < power_w < 50000:
                    results.append({
                        'timestamp': datetime.now().isoformat(),
                        'power_watts': round(power_w, 2),
                        'packet': data[:6].hex(),
                        'format': 'simple'
                    })
            except:
                pass
        
        return results if results else None
    
    def monitor(self, duration=60):
        """Monitor for data"""
        print(f"\n{'='*60}")
        print(f"Monitoring for {duration} seconds...")
        print(f"{'='*60}\n")
        
        start = time.time()
        packet_count = 0
        
        while time.time() - start < duration:
            data = self.read_data()
            
            if data:
                packet_count += 1
                print(f"\n[{time.time() - start:.1f}s] Packet #{packet_count}")
                print(f"Raw ({len(data)} bytes): {data.hex()}")
                print(f"Decimal: {list(data)}")
                print(f"ASCII: {''.join([chr(b) if 32 <= b < 127 else '.' for b in data])}")
                
                # Try to parse
                parsed = self.parse_packet(data)
                if parsed:
                    for p in parsed:
                        print(f"\n✓ Parsed ({p['format']}):")
                        print(f"  Power: {p['power_watts']} W")
                        print(f"  Time: {p['timestamp']}")
            
            time.sleep(0.1)
        
        print(f"\n{'='*60}")
        print(f"Total packets received: {packet_count}")
        print(f"{'='*60}")
    
    def close(self):
        """Close connection"""
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("\nConnection closed")

def main():
    port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'
    
    print("="*60)
    print("Efergy E2 Reader - Protocolo Descubierto")
    print("="*60)
    
    reader = EfergyE2(port)
    
    if not reader.connect():
        sys.exit(1)
    
    if not reader.probe_device():
        print("\n✗ Failed to initialize device")
        print("Make sure the device shows 'USB' on the display")
        reader.close()
        sys.exit(1)
    
    try:
        reader.monitor(duration=120)
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    finally:
        reader.close()

if __name__ == '__main__':
    main()
