#!/usr/bin/env python3
"""
Efergy E2 Command Scanner
Systematically tries all possible command combinations
"""

import serial
import time
import sys

class CommandScanner:
    def __init__(self, port='/dev/ttyUSB0', baudrate=19200):
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        self.successful_commands = []
        
    def connect(self):
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=1,
                rtscts=False,
                dsrdtr=False
            )
            print(f"✓ Connected to {self.port}")
            return True
        except Exception as e:
            print(f"✗ Error: {e}")
            return False
    
    def init_device(self):
        """Initialize with 0xA5"""
        print("\nInitializing device...")
        self.ser.reset_input_buffer()
        self.ser.write(b'\xa5')
        time.sleep(1)
        
        if self.ser.in_waiting > 0:
            data = self.ser.read(self.ser.in_waiting)
            print(f"✓ Init response: {data.hex()}")
            return True
        else:
            print("⚠ No init response (may be normal)")
            return True  # Continue anyway
    
    def test_command(self, cmd, name=""):
        """Test a single command"""
        self.ser.reset_input_buffer()
        self.ser.write(cmd)
        self.ser.flush()
        time.sleep(0.3)  # Wait for response
        
        if self.ser.in_waiting > 0:
            data = self.ser.read(self.ser.in_waiting)
            print(f"\n✓✓✓ SUCCESS with {name} ({cmd.hex()})")
            print(f"    Response ({len(data)} bytes): {data.hex()}")
            print(f"    Decimal: {list(data)}")
            self.successful_commands.append((cmd, name, data))
            return data
        return None
    
    def scan_single_byte(self):
        """Scan all single-byte commands"""
        print("\n" + "="*60)
        print("Scanning Single-Byte Commands (0x00-0xFF)")
        print("="*60)
        
        for i in range(256):
            cmd = bytes([i])
            if i % 32 == 0:
                print(f"\nProgress: {i}/256 ({i*100//256}%)")
            
            response = self.test_command(cmd, f"0x{i:02X}")
            if response:
                print(f"    Waiting for more data...")
                time.sleep(2)
                if self.ser.in_waiting > 0:
                    more = self.ser.read(self.ser.in_waiting)
                    print(f"    Additional: {more.hex()}")
                
                # Try sending it again to see if it's repeatable
                response2 = self.test_command(cmd, f"0x{i:02X} (verify)")
                if response2:
                    print(f"    ✓ Repeatable!")
            
            time.sleep(0.05)
    
    def scan_two_byte(self):
        """Scan two-byte commands starting with common prefixes"""
        print("\n" + "="*60)
        print("Scanning Two-Byte Commands")
        print("="*60)
        
        prefixes = [0xA5, 0x51, 0x01, 0xFF, 0xAA, 0x55]
        
        for prefix in prefixes:
            print(f"\nTesting prefix 0x{prefix:02X}...")
            for i in range(256):
                cmd = bytes([prefix, i])
                if i % 64 == 0:
                    print(f"  Progress: {i}/256")
                
                response = self.test_command(cmd, f"0x{prefix:02X} 0x{i:02X}")
                if response:
                    time.sleep(1)
                
                time.sleep(0.02)
    
    def continuous_poll(self, cmd=b'\x51', duration=30):
        """Continuously poll with a command"""
        print(f"\n" + "="*60)
        print(f"Continuous Polling with {cmd.hex()}")
        print("="*60)
        
        start = time.time()
        count = 0
        
        while time.time() - start < duration:
            self.ser.write(cmd)
            time.sleep(0.5)
            
            if self.ser.in_waiting > 0:
                data = self.ser.read(self.ser.in_waiting)
                count += 1
                print(f"\n[{time.time()-start:.1f}s] Response #{count}:")
                print(f"Hex: {data.hex()}")
                print(f"Dec: {list(data)}")
            
            time.sleep(0.5)
        
        print(f"\nTotal responses: {count}")
    
    def run_full_scan(self):
        """Run complete scan"""
        print("="*60)
        print("Efergy E2 Complete Command Scanner")
        print("="*60)
        print("\nThis will take several minutes...")
        print("Press Ctrl+C to skip to next section\n")
        
        if not self.connect():
            return
        
        if not self.init_device():
            print("Failed to initialize")
            return
        
        try:
            # Scan single bytes
            self.scan_single_byte()
            
            # Scan two bytes
            self.scan_two_byte()
            
            # Try continuous polling with successful commands
            if self.successful_commands:
                print("\n" + "="*60)
                print("Trying continuous polling with successful commands")
                print("="*60)
                for cmd, name, _ in self.successful_commands[:3]:
                    self.continuous_poll(cmd, duration=10)
            
        except KeyboardInterrupt:
            print("\n\nScan interrupted by user")
        finally:
            self.show_summary()
            self.close()
    
    def show_summary(self):
        """Show summary of successful commands"""
        print("\n" + "="*60)
        print("SCAN SUMMARY")
        print("="*60)
        
        if self.successful_commands:
            print(f"\n✓ Found {len(self.successful_commands)} commands that got responses:\n")
            for cmd, name, response in self.successful_commands:
                print(f"  • {name}: {cmd.hex()} → {response.hex()}")
        else:
            print("\n✗ No commands produced responses")
            print("\nPossible reasons:")
            print("  1. Transmisor not transmitting (check batteries)")
            print("  2. Device needs specific initialization sequence")
            print("  3. Data is sent periodically, not on-demand")
            print("  4. Communication uses a different protocol layer")
    
    def close(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("\nConnection closed")

def main():
    scanner = CommandScanner()
    scanner.run_full_scan()

if __name__ == '__main__':
    main()
