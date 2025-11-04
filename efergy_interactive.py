#!/usr/bin/env python3
"""
Interactive Efergy E2 Tool
Send custom commands and see responses in real-time
"""

import serial
import time
import sys
import threading

class EfergyInteractive:
    def __init__(self, port='/dev/ttyUSB0', baudrate=19200):
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        self.running = False
        
    def connect(self):
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                timeout=0.1,
                rtscts=False,
                dsrdtr=False
            )
            print(f"✓ Connected to {self.port} at {self.baudrate} baud")
            return True
        except Exception as e:
            print(f"✗ Error: {e}")
            return False
    
    def read_thread(self):
        """Background thread to continuously read data"""
        while self.running:
            try:
                if self.ser.in_waiting > 0:
                    data = self.ser.read(self.ser.in_waiting)
                    print(f"\n<< Received {len(data)} bytes: {data.hex()}")
                    print(f"   Decimal: {list(data)}")
                    print(f"   ASCII: {''.join([chr(b) if 32 <= b < 127 else '.' for b in data])}")
                    print(">>> ", end='', flush=True)
                time.sleep(0.05)
            except Exception as e:
                if self.running:
                    print(f"\nRead error: {e}")
                break
    
    def send_command(self, cmd_hex):
        """Send a hex command"""
        try:
            cmd = bytes.fromhex(cmd_hex.replace(' ', '').replace('0x', ''))
            print(f">> Sending: {cmd.hex()}")
            self.ser.write(cmd)
            self.ser.flush()
            time.sleep(0.1)
        except Exception as e:
            print(f"Error sending: {e}")
    
    def run(self):
        """Run interactive mode"""
        print("\nEfergy E2 Interactive Tool")
        print("="*60)
        print("Commands:")
        print("  hex string - Send hex bytes (e.g., 'a5 5a' or 'a55a')")
        print("  dtr on/off - Toggle DTR line")
        print("  rts on/off - Toggle RTS line")
        print("  init       - Send common init sequences")
        print("  quit       - Exit")
        print("="*60)
        
        # Start read thread
        self.running = True
        reader = threading.Thread(target=self.read_thread, daemon=True)
        reader.start()
        
        # Known commands to try
        print("\nKnown Efergy commands to try:")
        print("  a5 5a    - Wake up")
        print("  01       - Start transmission")
        print("  a1       - Alternative start")
        print("  55 aa    - Sync pattern")
        print("  51       - Request data")
        print()
        
        try:
            while True:
                cmd = input(">>> ").strip().lower()
                
                if not cmd:
                    continue
                    
                if cmd in ['quit', 'exit', 'q']:
                    break
                elif cmd == 'init':
                    print("Sending initialization sequences...")
                    for seq in ['a55a', '01', 'a1', '55aa', '51', '00']:
                        self.send_command(seq)
                        time.sleep(0.3)
                elif cmd.startswith('dtr '):
                    state = cmd.split()[1]
                    self.ser.dtr = (state == 'on')
                    print(f"DTR set to {self.ser.dtr}")
                elif cmd.startswith('rts '):
                    state = cmd.split()[1]
                    self.ser.rts = (state == 'on')
                    print(f"RTS set to {self.ser.rts}")
                else:
                    self.send_command(cmd)
                    
        except KeyboardInterrupt:
            print("\n\nInterrupted by user")
        finally:
            self.running = False
            if self.ser:
                self.ser.close()
            print("Connection closed")

if __name__ == '__main__':
    port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'
    baudrate = int(sys.argv[2]) if len(sys.argv) > 2 else 19200
    
    tool = EfergyInteractive(port, baudrate)
    if tool.connect():
        tool.run()
