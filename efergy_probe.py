#!/usr/bin/env python3
"""
Efergy E2 Classic USB - Probe exhaustivo de protocolo
Prueba multiples baudrates, comandos init, y modos de escucha.
"""

import serial
import time
import sys
import struct

PORT = '/dev/ttyUSB0'

BAUDRATES = [19200, 57600, 9600, 115200, 38400, 4800]

# Comandos de inicializacion conocidos/sospechados
INIT_COMMANDS = [
    (b'\xa5', "Probe 0xA5 (descubierto en ecomm_cxx.log)"),
    (b'\x01', "Probe 0x01 (falla en log oficial)"),
    (b'\xa5\x5a', "Wake up A5 5A"),
    (b'\x55\xaa', "Sync 55 AA"),
    (b'\xaa\x55', "Reverse sync AA 55"),
    (b'\xa5\x01', "A5 + start"),
    (b'\xa5\x5a\x01', "Full init A5 5A 01"),
    (b'\x51', "Request data 0x51"),
    (b'\x59', "Request data 0x59"),
    (b'\xff\x00\x01', "Init FF 00 01"),
    (b'\x00', "Null/Reset"),
    (b'\xa5\x00', "A5 00"),
    (b'\xa5\x02', "A5 02"),
    (b'\xa5\x03', "A5 03"),
    (b'\xa5\x04', "A5 04"),
    (b'\xa5\x05', "A5 05"),
    (b'\xa5\x06', "A5 06"),
    (b'\xa5\x07', "A5 07"),
    (b'\xa5\x08', "A5 08"),
    (b'\xa5\x09', "A5 09"),
    (b'\xa5\x0a', "A5 0A"),
    (b'\xa5\x0b', "A5 0B"),
    (b'\xa5\x0c', "A5 0C"),
    (b'\xa5\x0d', "A5 0D"),
    (b'\xa5\x0e', "A5 0E"),
    (b'\xa5\x0f', "A5 0F"),
    (b'\xa5\x10', "A5 10"),
    (b'\xa5\x20', "A5 20"),
    (b'\xa5\xff', "A5 FF"),
]

def hexdump(data, prefix="  "):
    """Pretty hex dump"""
    if not data:
        return f"{prefix}(empty)"
    lines = []
    for i in range(0, len(data), 16):
        chunk = data[i:i+16]
        hex_part = ' '.join(f'{b:02x}' for b in chunk)
        ascii_part = ''.join(chr(b) if 32 <= b < 127 else '.' for b in chunk)
        lines.append(f"{prefix}{i:04x}: {hex_part:<48s} {ascii_part}")
    return '\n'.join(lines)

def test_baudrate(baud):
    """Test a single baudrate with all init commands + passive listen"""
    print(f"\n{'='*70}")
    print(f"BAUDRATE: {baud}")
    print(f"{'='*70}")

    try:
        ser = serial.Serial(
            port=PORT,
            baudrate=baud,
            bytesize=serial.EIGHTBITS,
            parity=serial.PARITY_NONE,
            stopbits=serial.STOPBITS_ONE,
            timeout=0.5,
            rtscts=False,
            dsrdtr=False,
        )
    except Exception as e:
        print(f"  ERROR opening port: {e}")
        return

    # Step 1: Passive listen (maybe device sends data automatically)
    print(f"\n  [1] Passive listen (3s) - sin enviar nada...")
    ser.reset_input_buffer()
    time.sleep(3)
    if ser.in_waiting > 0:
        data = ser.read(ser.in_waiting)
        print(f"  >>> DATA RECIBIDA sin comando! ({len(data)} bytes):")
        print(hexdump(data))
    else:
        print(f"  (sin datos espontaneos)")

    # Step 2: Try DTR/RTS toggles then listen
    print(f"\n  [2] DTR/RTS toggle + listen (3s)...")
    ser.dtr = False
    ser.rts = False
    time.sleep(0.1)
    ser.dtr = True
    ser.rts = True
    time.sleep(0.1)
    ser.dtr = False
    ser.rts = False
    time.sleep(0.1)
    ser.reset_input_buffer()
    time.sleep(3)
    if ser.in_waiting > 0:
        data = ser.read(ser.in_waiting)
        print(f"  >>> DATA tras DTR/RTS toggle! ({len(data)} bytes):")
        print(hexdump(data))
    else:
        print(f"  (sin datos tras toggle)")

    # Step 3: Try each init command
    print(f"\n  [3] Enviando comandos de init...")
    for cmd, desc in INIT_COMMANDS:
        ser.reset_input_buffer()
        try:
            ser.write(cmd)
            ser.flush()
        except Exception as e:
            print(f"  ERROR escribiendo {cmd.hex()}: {e}")
            continue
        time.sleep(0.8)
        if ser.in_waiting > 0:
            data = ser.read(ser.in_waiting)
            print(f"\n  >>> RESPUESTA a {cmd.hex()} ({desc}) - {len(data)} bytes:")
            print(hexdump(data))
            # Si hay respuesta, escuchar mas
            time.sleep(2)
            if ser.in_waiting > 0:
                more = ser.read(ser.in_waiting)
                print(f"  >>> MAS DATOS ({len(more)} bytes):")
                print(hexdump(more))
        # Brief pause between commands
        time.sleep(0.1)

    # Step 4: Extended passive listen after all commands
    print(f"\n  [4] Escucha extendida post-comandos (5s)...")
    ser.reset_input_buffer()
    time.sleep(5)
    if ser.in_waiting > 0:
        data = ser.read(ser.in_waiting)
        print(f"  >>> DATA en escucha extendida! ({len(data)} bytes):")
        print(hexdump(data))
    else:
        print(f"  (sin datos)")

    ser.close()
    print(f"\n  --- Baudrate {baud} completado ---")


def main():
    print("="*70)
    print("EFERGY E2 CLASSIC USB - PROBE EXHAUSTIVO")
    print(f"Puerto: {PORT}")
    print(f"Baudrates: {BAUDRATES}")
    print(f"Comandos: {len(INIT_COMMANDS)}")
    print("="*70)

    # Start with 19200 (most likely) and do deep test
    for baud in BAUDRATES:
        test_baudrate(baud)

    print("\n" + "="*70)
    print("PROBE COMPLETADO")
    print("="*70)


if __name__ == '__main__':
    main()