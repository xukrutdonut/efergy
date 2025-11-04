#!/usr/bin/env python3
"""
Efergy E2 Advanced Protocol Tester
Tests various command sequences discovered from ecomm_cxx.exe
"""

import serial
import time
import sys

class EfergyE2Advanced:
    def __init__(self, port='/dev/ttyUSB0', baudrate=19200):
        self.port = port
        self.baudrate = baudrate
        self.ser = None
        
    def connect(self):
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
            print(f"✓ Connected to {self.port}")
            return True
        except Exception as e:
            print(f"✗ Error: {e}")
            return False
    
    def send_and_read(self, cmd, name, wait=1):
        """Send command and read response"""
        print(f"\n{'='*60}")
        print(f"Testing: {name}")
        print(f"Command: {cmd.hex()}")
        print(f"{'='*60}")
        
        self.ser.reset_input_buffer()
        self.ser.write(cmd)
        self.ser.flush()
        time.sleep(wait)
        
        if self.ser.in_waiting > 0:
            data = self.ser.read(self.ser.in_waiting)
            print(f"✓ Response ({len(data)} bytes):")
            print(f"  Hex: {data.hex()}")
            print(f"  Dec: {list(data)}")
            print(f"  ASCII: {''.join([chr(b) if 32 <= b < 127 else '.' for b in data])}")
            return data
        else:
            print("✗ No response")
            return None
    
    def test_all_commands(self):
        """Test all discovered command patterns"""
        
        # 1. Initialize with 0xA5
        print("\n" + "="*60)
        print("STEP 1: Initialization")
        print("="*60)
        self.send_and_read(b'\xa5', "Init (0xA5)", wait=1)
        
        # Comandos probables basados en análisis
        # Formato típico: [Comando][Parámetros]
        
        commands = [
            # Comandos simples de 1 byte
            (b'\x51', "Request data (0x51)"),
            (b'\x52', "Request (0x52)"),
            (b'\x53', "Request (0x53)"),
            (b'\x54', "Request (0x54)"),
            (b'\x55', "Request (0x55)"),
            (b'\x56', "Request (0x56)"),
            
            # Comandos de 2 bytes
            (b'\xa5\x00', "Get instant power"),
            (b'\xa5\x01', "Get hourly data"),
            (b'\xa5\x02', "Get daily max"),
            (b'\xa5\x03', "Get max power"),
            (b'\xa5\x04', "Get battery info"),
            (b'\xa5\x05', "Get device version"),
            (b'\xa5\x06', "Get date/time"),
            (b'\xa5\x07', "Get voltage"),
            
            # Comandos alternativos
            (b'\x01\x00', "Query 0x01 0x00"),
            (b'\x51\x00', "Query 0x51 0x00"),
            
            # Patrón de polling continuo
            (b'\xaa', "Poll (0xAA)"),
            (b'\xff', "Poll (0xFF)"),
        ]
        
        print("\n" + "="*60)
        print("STEP 2: Testing Command Sequences")
        print("="*60)
        
        for cmd, name in commands:
            response = self.send_and_read(cmd, name, wait=0.5)
            if response and len(response) > 0:
                # Si obtenemos respuesta, intentar parsear
                self.try_parse(response)
            time.sleep(0.3)
    
    def try_parse(self, data):
        """Try to parse response data"""
        if len(data) < 3:
            return
        
        print("\n  Parsing attempts:")
        
        # Intento 1: Power en diferentes posiciones
        for i in range(min(3, len(data) - 2)):
            try:
                raw = (data[i+2] << 16) | (data[i+1] << 8) | data[i]
                power = (raw / 32768.0) * 230.0
                if 0 < power < 50000:
                    print(f"    Pos {i}: {power:.2f} W (formula Efergy)")
            except:
                pass
        
        # Intento 2: Valor directo
        try:
            if len(data) >= 2:
                val16 = (data[1] << 8) | data[0]
                print(f"    16-bit LE: {val16} ({val16/10:.1f} W si /10)")
        except:
            pass
    
    def continuous_monitor(self, duration=60):
        """Monitor continuously for any incoming data"""
        print(f"\n{'='*60}")
        print(f"Continuous monitoring for {duration}s")
        print("(Device may send data periodically)")
        print(f"{'='*60}\n")
        
        start = time.time()
        packet_count = 0
        
        # Send periodic polls
        while time.time() - start < duration:
            # Try polling every 5 seconds
            if int(time.time() - start) % 5 == 0:
                self.ser.write(b'\x51')  # Try 0x51 as poll
            
            if self.ser.in_waiting > 0:
                data = self.ser.read(self.ser.in_waiting)
                packet_count += 1
                print(f"\n[{time.time()-start:.1f}s] Packet #{packet_count}:")
                print(f"Hex: {data.hex()}")
                print(f"Dec: {list(data)}")
                self.try_parse(data)
            
            time.sleep(0.1)
        
        print(f"\nTotal packets: {packet_count}")
    
    def close(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("\nConnection closed")

def main():
    port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'
    
    print("="*60)
    print("Efergy E2 Advanced Protocol Tester")
    print("="*60)
    
    tester = EfergyE2Advanced(port)
    
    if not tester.connect():
        sys.exit(1)
    
    try:
        # Test all command sequences
        tester.test_all_commands()
        
        # Then monitor for continuous data
        print("\n" + "="*60)
        print("Now monitoring for continuous/periodic data...")
        print("="*60)
        tester.continuous_monitor(duration=30)
        
    except KeyboardInterrupt:
        print("\n\nInterrupted by user")
    finally:
        tester.close()

if __name__ == '__main__':
    main()
