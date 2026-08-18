#!/usr/bin/env python3
"""
Probe agresivo del E2 Classic.
Prueba multiples baudrates, wake-up bytes, DTR/RTS, y escucha pasiva.
"""
import serial
import time
import sys

PORT = '/dev/ttyUSB0'
BAUDRATES = [19200, 9600, 38400, 4800, 57600, 115200, 2400, 14400]
WAKEUP_BYTES = [0xA5, 0x45, 0x00, 0xFF, 0x22, 0x55, 0xAA]

def test_baudrate(baud):
    """Prueba un baudrate: toggle DTR/RTS, envia wake-up bytes, escucha."""
    print(f"\n{'='*50}")
    print(f"  Baudrate: {baud}")
    print(f"{'='*50}")

    try:
        ser = serial.Serial(PORT, baud, timeout=0.3)
    except Exception as e:
        print(f"  [ERR] {e}")
        return

    # 1. Toggle DTR/RTS en varias secuencias
    print("  [1] DTR/RTS toggle...")
    for pattern in [
        (True, False), (False, True), (True, True), (False, False)
    ]:
        ser.dtr, ser.rts = pattern
        time.sleep(0.1)
    ser.dtr = False
    ser.rts = False
    time.sleep(0.2)

    # Leer si algo llego tras el toggle
    if ser.in_waiting:
        data = ser.read(ser.in_waiting)
        print(f"      RX tras toggle: {data.hex(' ')} ({list(data)})")
    else:
        print(f"      (nada)")

    # 2. Enviar cada wake-up byte y escuchar
    for wb in WAKEUP_BYTES:
        ser.reset_input_buffer()
        ser.write(bytes([wb]))
        ser.flush()
        time.sleep(0.15)
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            print(f"  [2] Wake-up 0x{wb:02X} -> RX: {data.hex(' ')} ({list(data)})")
        # No imprimir nada si no hay respuesta (demasiado verbose)

    # 3. Enviar comando EL en este baudrate
    ser.reset_input_buffer()
    ser.write(b'\x45\x4C\x00\x00')
    ser.flush()
    time.sleep(0.3)
    if ser.in_waiting:
        data = ser.read(ser.in_waiting)
        print(f"  [3] EL 00 00 -> RX: {data.hex(' ')} ({list(data)})")
    else:
        print(f"  [3] EL 00 00 -> (nada)")

    # 4. Enviar 0xA5 seguido de EL
    ser.reset_input_buffer()
    ser.write(b'\xA5\x45\x4C\x00\x00')
    ser.flush()
    time.sleep(0.3)
    if ser.in_waiting:
        data = ser.read(ser.in_waiting)
        print(f"  [4] A5+EL 00 00 -> RX: {data.hex(' ')} ({list(data)})")
    else:
        print(f"  [4] A5+EL 00 00 -> (nada)")

    # 5. Escucha pasiva 2 segundos
    ser.reset_input_buffer()
    print(f"  [5] Escucha pasiva 2s...", end="", flush=True)
    total = bytearray()
    end = time.time() + 2.0
    while time.time() < end:
        if ser.in_waiting:
            total.extend(ser.read(ser.in_waiting))
        time.sleep(0.02)
    if total:
        print(f" RX: {bytes(total).hex(' ')} ({list(total)})")
    else:
        print(f" (nada)")

    ser.close()

def sniff_long(seconds=10):
    """Escucha pasiva larga en 19200."""
    print(f"\n{'='*50}")
    print(f"  Escucha pasiva {seconds}s @ 19200")
    print(f"  (sin enviar NADA, solo escuchar)")
    print(f"{'='*50}\n")

    ser = serial.Serial(PORT, 19200, timeout=0.1)
    start = time.time()
    total = bytearray()

    while time.time() - start < seconds:
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            total.extend(data)
            elapsed = time.time() - start
            print(f"  [{elapsed:6.1f}s] +{len(data)}B: {data.hex(' ')}")
            print(f"             dec: {list(data)}")
            print(f"             asc: {''.join(chr(b) if 32<=b<127 else '.' for b in data)}")
        time.sleep(0.02)

    print(f"\n  Total: {len(total)} bytes")
    if total:
        print(f"  Hex: {bytes(total).hex(' ')}")
    ser.close()

def ftdi_bitbang_test():
    """
    Prueba bitbang del FTDI para activar el switch bilateral REF4066BT.
    Usa libftdi via pyftdi si esta disponible.
    """
    print(f"\n{'='*50}")
    print(f"  FTDI bitbang test (REF4066BT switch)")
    print(f"{'='*50}")
    try:
        from pyftdi.ftdi import Ftdi
        ftdi = Ftdi()
        ftdi.open_from_url('ftdi://0x0403:0x6001/1')
        # Configurar todos los pines como salida
        ftdi.set_bitmode(0xFF, Ftdi.BITMODE_BITBANG)
        # Toggle todos los pines
        ftdi.write_data(b'\xFF\x00\xFF\x00')
        time.sleep(0.1)
        # Volver a modo UART
        ftdi.set_bitmode(0x00, Ftdi.BITMODE_RESET)
        ftdi.close()
        print("  [OK] Bitbang toggled")
    except ImportError:
        print("  [SKIP] pyftdi no instalado. Instalar con: pip install pyftdi")
    except Exception as e:
        print(f"  [ERR] {e}")

def raw_byte_sweep():
    """
    Envia cada byte individual (0x00-0xFF) y escucha respuesta.
    Solo en 19200.
    """
    print(f"\n{'='*50}")
    print(f"  Byte sweep 0x00-0xFF @ 19200")
    print(f"{'='*50}\n")

    ser = serial.Serial(PORT, 19200, timeout=0.2)

    for b in range(256):
        ser.reset_input_buffer()
        ser.write(bytes([b]))
        ser.flush()
        time.sleep(0.05)
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            print(f"  0x{b:02X} -> RX ({len(data)}B): {data.hex(' ')} ({list(data)})")

    # Tambien probar pares de bytes
    print("\n  --- Pares de bytes ---")
    interesting = [0xA5, 0x45, 0x22, 0x00, 0xFF]
    for b1 in interesting:
        for b2 in interesting:
            if b1 == b2:
                continue
            ser.reset_input_buffer()
            ser.write(bytes([b1, b2]))
            ser.flush()
            time.sleep(0.08)
            if ser.in_waiting:
                data = ser.read(ser.in_waiting)
                print(f"  0x{b1:02X} 0x{b2:02X} -> RX: {data.hex(' ')} ({list(data)})")

    ser.close()
    print("\n  Byte sweep completado (solo se muestran respuestas)")

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'

    if mode == 'sniff':
        sniff_long(30)
    elif mode == 'sweep':
        raw_byte_sweep()
    elif mode == 'bitbang':
        ftdi_bitbang_test()
    elif mode == 'all':
        # 1. Probar todos los baudrates
        for baud in BAUDRATES:
            test_baudrate(baud)

        # 2. Escucha pasiva larga
        sniff_long(10)

        # 3. Byte sweep
        raw_byte_sweep()

        # 4. FTDI bitbang
        ftdi_bitbang_test()
    else:
        print(f"Uso: {sys.argv[0]} [all|sniff|sweep|bitbang]")