#!/usr/bin/env python3
"""
Efergy E2 Diagnostic Tool
Tests different baudrates and configurations
"""

import serial
import time
import sys

def send_init_commands(ser):
    """Send various initialization commands to wake up the device"""
    print("\n  Sending initialization commands...")
    
    # List of known Efergy E2 initialization commands
    init_sequences = [
        (b'\xa5\x5a', "Wake up (0xA5 0x5A)"),
        (b'\x01', "Start transmission (0x01)"),
        (b'\xa1', "Alt start (0xA1)"),
        (b'\x55\xaa', "Sync pattern (0x55 0xAA)"),
        (b'\xff\x00\x01', "Init sequence 1"),
        (b'\x00', "Null byte"),
        (b'\x51', "Request data (0x51)"),
        (b'\xaa\x55', "Reverse sync"),
    ]
    
    for cmd, desc in init_sequences:
        try:
            print(f"    Sending {desc}: {cmd.hex()}")
            ser.reset_input_buffer()
            ser.write(cmd)
            time.sleep(0.2)
            
            if ser.in_waiting > 0:
                response = ser.read(ser.in_waiting)
                print(f"    ✓ Got response: {response.hex()}")
                return True
        except Exception as e:
            print(f"    Error: {e}")
    
    # Try toggling control lines
    print("    Toggling DTR/RTS lines...")
    try:
        ser.dtr = False
        ser.rts = False
        time.sleep(0.1)
        ser.dtr = True
        ser.rts = True
        time.sleep(0.1)
        ser.dtr = False
        ser.rts = False
        time.sleep(0.2)
    except:
        pass
    
    return False

def test_port(port, baudrate, timeout=2):
    """Test a specific port configuration"""
    print(f"\n{'='*60}")
    print(f"Testing {port} at {baudrate} baud...")
    print(f"{'='*60}")
    
    try:
        ser = serial.Serial(
            port=port,
            baudrate=baudrate,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=timeout,
            rtscts=False,
            dsrdtr=False
        )
        
        print(f"✓ Connected successfully")
        
        # Send initialization commands
        send_init_commands(ser)
        
        print(f"  Waiting for data (15 seconds)...")
        
        # Try to read for 15 seconds
        start_time = time.time()
        bytes_received = 0
        
        while time.time() - start_time < 15:
            if ser.in_waiting > 0:
                data = ser.read(ser.in_waiting)
                bytes_received += len(data)
                print(f"\n  ✓ Received {len(data)} bytes: {data.hex()}")
                print(f"     ASCII: {[chr(b) if 32 <= b < 127 else '.' for b in data]}")
                print(f"     Decimal: {list(data)}")
                
                # Keep reading if we're getting data
                if bytes_received < 100:
                    start_time = time.time()  # Reset timer
            time.sleep(0.1)
        
        ser.close()
        
        if bytes_received > 0:
            print(f"\n✓ SUCCESS: Received {bytes_received} bytes total at {baudrate} baud")
            return True
        else:
            print(f"\n✗ No data received in 15 seconds")
            return False
            
    except serial.SerialException as e:
        print(f"✗ Error: {e}")
        return False
    except Exception as e:
        print(f"✗ Unexpected error: {e}")
        import traceback
        traceback.print_exc()
        return False

def main():
    port = '/dev/ttyUSB0'
    
    if len(sys.argv) > 1:
        port = sys.argv[1]
    
    print(f"Efergy E2 Diagnostic Tool")
    print(f"Testing port: {port}")
    print(f"\nThis will test common baudrates for Efergy devices...")
    
    # Common baudrates for Efergy devices
    baudrates = [19200, 9600, 57600, 115200, 4800, 38400]
    
    results = {}
    for baudrate in baudrates:
        success = test_port(port, baudrate)
        results[baudrate] = success
        time.sleep(1)  # Pause between tests
    
    # Summary
    print(f"\n\n{'='*60}")
    print("SUMMARY")
    print(f"{'='*60}")
    
    successful = [br for br, success in results.items() if success]
    
    if successful:
        print(f"\n✓ Successful baudrates:")
        for br in successful:
            print(f"  - {br} baud")
        print(f"\nUse these baudrates with efergy_reader.py:")
        print(f"  python3 efergy_reader.py -b {successful[0]}")
    else:
        print(f"\n✗ No data received at any baudrate")
        print(f"\nTroubleshooting tips:")
        print(f"  1. Verify device is connected: lsusb | grep -i ftdi")
        print(f"  2. Check permissions: ls -l {port}")
        print(f"  3. Try unplugging and replugging the device")
        print(f"  4. Some Efergy models may need initialization commands")
        print(f"  5. The transmitter may be off or out of range")

if __name__ == '__main__':
    main()
