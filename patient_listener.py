#!/usr/bin/env python3
"""
Efergy E2 Patient Listener
Connects with 0xA5 and patiently waits for data
Based on observed behavior from ecomm_cxx.exe
"""

import serial
import time
import sys
from datetime import datetime

def main():
    port = '/dev/ttyUSB0'
    baudrate = 19200
    
    print("="*60)
    print("Efergy E2 Patient Listener")
    print("="*60)
    
    try:
        ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=1,
            rtscts=False,
            dsrdtr=False
        )
        print(f"✓ Connected to {port} at {baudrate} baud")
    except Exception as e:
        print(f"✗ Error: {e}")
        return 1
    
    # Step 1: Initialize with 0xA5
    print("\nSending initialization command 0xA5...")
    ser.reset_input_buffer()
    ser.reset_output_buffer()
    ser.write(b'\xa5')
    ser.flush()
    time.sleep(1)
    
    if ser.in_waiting > 0:
        response = ser.read(ser.in_waiting)
        print(f"✓ Init response: {response.hex()}")
    else:
        print("⚠ No immediate response (normal for E2)")
    
    # Step 2: Wait patiently for data
    print("\nNow waiting patiently for data...")
    print("The device may send data periodically (every few seconds)")
    print("Or it may need the transmisor to be active and sending")
    print("\nMonitoring for 5 minutes. Press Ctrl+C to stop.\n")
    print("="*60)
    
    start_time = time.time()
    packet_count = 0
    last_poll = time.time()
    
    try:
        while time.time() - start_time < 300:  # 5 minutes
            # Check for incoming data
            if ser.in_waiting > 0:
                data = ser.read(ser.in_waiting)
                packet_count += 1
                timestamp = datetime.now().strftime('%H:%M:%S')
                elapsed = time.time() - start_time
                
                print(f"\n[{timestamp}] [{elapsed:.1f}s] Packet #{packet_count}")
                print(f"Length: {len(data)} bytes")
                print(f"Hex:    {data.hex()}")
                print(f"Dec:    {list(data)}")
                print(f"ASCII:  {''.join([chr(b) if 32 <= b < 127 else '.' for b in data])}")
                
                # Try to parse as power data
                if len(data) >= 6:
                    print("\nParsing attempts:")
                    # Method 1: bytes 3-5 (Efergy standard)
                    try:
                        if len(data) >= 6:
                            raw = (data[5] << 16) | (data[4] << 8) | data[3]
                            power = (raw / 32768.0) * 230.0
                            if 0 < power < 50000:
                                print(f"  Method 1 (bytes 3-5): {power:.2f} W")
                    except:
                        pass
                    
                    # Method 2: first 2 bytes
                    try:
                        val = (data[1] << 8) | data[0]
                        print(f"  Method 2 (16-bit LE): {val} ({val/10:.1f} W if /10)")
                    except:
                        pass
                
                print("-"*60)
            
            # Gentle polling every 10 seconds (optional)
            if time.time() - last_poll > 10:
                # Try gentle poll (just in case)
                ser.write(b'\x51')  # or b'\xa5'
                last_poll = time.time()
            
            time.sleep(0.1)
        
        print(f"\n{'='*60}")
        print(f"Monitoring complete. Total packets received: {packet_count}")
        
        if packet_count == 0:
            print("\n⚠ No data received. Possible reasons:")
            print("  1. Transmisor not transmitting (check batteries/LED)")
            print("  2. Transmisor out of range")
            print("  3. Receiver needs different command sequence")
            print("  4. Receiver only transmits when requested by full GUI app")
        
    except KeyboardInterrupt:
        print(f"\n\nStopped by user. Packets received: {packet_count}")
    finally:
        ser.close()
        print("Connection closed")
    
    return 0

if __name__ == '__main__':
    sys.exit(main())
