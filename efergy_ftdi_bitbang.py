#!/usr/bin/env python3
"""
FTDI bitbang + UART combo para E2 Classic.
El REF4066BT switch bilateral necesita activarse via pines del FTDI.
"""
import time
import sys
import serial
from pyftdi.ftdi import Ftdi

def ftdi_read_pins():
    """Lee el estado actual de los pines del FTDI en bitbang."""
    print("\n[?] Leyendo pines FTDI...")
    ftdi = Ftdi()
    ftdi.open_from_url('ftdi://0x0403:0x6001/1')
    ftdi.set_bitmode(0x00, Ftdi.BitMode.BITBANG)  # all input

    # Leer estado de pines
    pins = ftdi.read_pins()
    if isinstance(pins, int):
        pinval = pins
    else:
        pinval = pins[0]
    print(f"    Pin state: 0x{pinval:02X} = {pinval:08b}")
    print(f"    TXD(0)={pinval&1} RXD(1)={(pinval>>1)&1} RTS#(2)={(pinval>>2)&1} CTS(3)={(pinval>>3)&1}")
    print(f"    DTR#(4)={(pinval>>4)&1} DSR(5)={(pinval>>5)&1} DCD(6)={(pinval>>6)&1} RI(7)={(pinval>>7)&1}")

    ftdi.set_bitmode(0x00, Ftdi.BitMode.RESET)
    ftdi.close()
    return pinval

def ftdi_bitbang_wakeup():
    """
    Activa bitbang en el FTDI, togglea pines, vuelve a UART.
    Esto puede activar el switch bilateral REF4066BT.
    """
    print("[1] Abriendo FTDI en bitbang mode...")
    ftdi = Ftdi()
    ftdi.open_from_url('ftdi://0x0403:0x6001/1')

    # Configurar todos los pines como salida (0xFF dir)
    ftdi.set_bitmode(0xFF, Ftdi.BitMode.BITBANG)

    # Secuencia 1: toggle todos los pines rapidamente
    print("    Toggle pines: FF 00 FF 00 FF 00...")
    for _ in range(10):
        ftdi.write_data(b'\xFF')
        time.sleep(0.05)
        ftdi.write_data(b'\x00')
        time.sleep(0.05)

    # Secuencia 2: toggle DTR/RTS via bitbang
    print("    Toggle DTR/RTS via bitbang...")
    ftdi.write_data(bytes([0x04]))  # DTR active (bit4=0)
    time.sleep(0.1)
    ftdi.write_data(bytes([0x10]))  # RTS active (bit2=0)
    time.sleep(0.1)
    ftdi.write_data(bytes([0x00]))  # ambos active
    time.sleep(0.2)
    ftdi.write_data(bytes([0x14]))  # ambos inactive
    time.sleep(0.1)

    # Volver a modo UART
    print("    Volviendo a modo UART...")
    ftdi.set_bitmode(0x00, Ftdi.BitMode.RESET)
    ftdi.close()
    print("[OK] Bitbang completado")

def uart_test_after_bitbang():
    """Despues del bitbang, abrir UART y intentar comunicacion."""
    print("\n[2] Abriendo UART @ 19200...")
    ser = serial.Serial('/dev/ttyUSB0', 19200, timeout=0.5)
    ser.reset_input_buffer()

    # Dar tiempo al PIC a entrar en modo USB
    print("    Esperando 1s...")
    time.sleep(1)

    # Escuchar si el PIC envia algo espontaneamente
    if ser.in_waiting:
        data = ser.read(ser.in_waiting)
        print(f"    RX espontaneo: {data.hex(' ')} ({list(data)})")
    else:
        print("    (nada espontanea)")

    # Probar comando EL
    for desc, payload in [
        ("EL 00 00", b'\x45\x4C\x00\x00'),
        ("EL 00 0F", b'\x45\x4C\x00\x0F'),
        ("EL 01 00", b'\x45\x4C\x01\x00'),
        ("EL 07 00", b'\x45\x4C\x07\x00'),
        ("A5 + EL 00 00", b'\xA5\x45\x4C\x00\x00'),
        ("A5 only", b'\xA5'),
        ("0x22 only", b'\x22'),
    ]:
        ser.reset_input_buffer()
        ser.write(payload)
        ser.flush()
        time.sleep(0.3)
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            print(f"    TX {desc:20s} -> RX ({len(data)}B): {data.hex(' ')} ({list(data)})")
        # Don't print nothing case to keep output compact

    # Escucha pasiva 5s
    print("    Escucha pasiva 5s...", end="", flush=True)
    total = bytearray()
    end = time.time() + 5
    while time.time() < end:
        if ser.in_waiting:
            total.extend(ser.read(ser.in_waiting))
        time.sleep(0.02)
    if total:
        print(f" RX: {bytes(total).hex(' ')} ({list(total)})")
    else:
        print(" (nada)")

    ser.close()

def ftdi_all_baudrates():
    """Prueba EL en todos los baudrates despues de bitbang."""
    print("\n[4] EL command en todos los baudrates (post-bitbang)...")
    for baud in [19200, 9600, 38400, 4800, 57600, 115200, 2400, 14400, 31250]:
        try:
            ser = serial.Serial('/dev/ttyUSB0', baud, timeout=0.3)
            ser.reset_input_buffer()
            ser.dtr = False
            ser.rts = False
            time.sleep(0.05)
            ser.write(b'\x45\x4C\x00\x00')
            ser.flush()
            time.sleep(0.2)
            if ser.in_waiting:
                data = ser.read(ser.in_waiting)
                print(f"    {baud:>6} baud: RX ({len(data)}B): {data.hex(' ')} ({list(data)})")
            ser.close()
        except Exception as e:
            print(f"    {baud:>6} baud: ERR {e}")

def ftdi_cbus_test():
    """FT232R CBUS bitbang."""
    print("\n[5] CBUS bitbang test...")
    ftdi = Ftdi()
    ftdi.open_from_url('ftdi://0x0403:0x6001/1')

    try:
        ftdi.set_bitmode(0x00, Ftdi.BitMode.CBUS)
        print("    CBUS bitbang activado")

        data = ftdi.read_pins()
        if isinstance(data, int):
            val = data
        else:
            val = data[0]
        print(f"    CBUS state: 0x{val:02X} = {val:08b}")

        for v in [0x00, 0xFF, 0x00, 0x0F, 0xF0, 0x00]:
            ftdi.write_data(bytes([v]))
            time.sleep(0.1)
            rd = ftdi.read_pins()
            if isinstance(rd, int):
                rdval = rd
            else:
                rdval = rd[0]
            print(f"    Write 0x{v:02X} -> Read 0x{rdval:02X}")

    except Exception as e:
        print(f"    CBUS error: {e}")

    ftdi.set_bitmode(0x00, Ftdi.BitMode.RESET)
    ftdi.close()

def dtr_rts_sequence():
    """
    Prueba secuencias DTR/RTS via pyserial (mas simple que bitbang).
    El E2 Classic puede necesitar una secuencia especifica de DTR/RTS
    para activar el modo USB.
    """
    print("\n[6] Secuencias DTR/RTS via pyserial...")
    ser = serial.Serial('/dev/ttyUSB0', 19200, timeout=0.3)

    sequences = [
        # (dtr, rts, delay_s, description)
        (True, False, 0.5, "DTR on"),
        (False, True, 0.5, "RTS on"),
        (True, True, 0.5, "Both on"),
        (False, False, 0.5, "Both off"),
        (True, False, 0.1, "DTR pulse"),
        (False, False, 0.1, ""),
        (False, True, 0.1, "RTS pulse"),
        (False, False, 0.1, ""),
        (True, True, 0.5, "Both on long"),
        (False, False, 0.5, "Both off"),
    ]

    for dtr, rts, delay, desc in sequences:
        ser.dtr = dtr
        ser.rts = rts
        time.sleep(delay)
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            print(f"    DTR={dtr} RTS={rts} ({desc}): RX {data.hex(' ')} ({list(data)})")

    # Ahora probar EL con DTR/RTS en diferentes estados
    print("    Probando EL con DTR/RTS activos...")
    ser.dtr = True
    ser.rts = True
    time.sleep(0.2)
    ser.reset_input_buffer()
    ser.write(b'\x45\x4C\x00\x00')
    ser.flush()
    time.sleep(0.3)
    if ser.in_waiting:
        data = ser.read(ser.in_waiting)
        print(f"    EL con DTR+RTS: RX {data.hex(' ')} ({list(data)})")

    ser.dtr = False
    ser.rts = False
    ser.close()

def long_sniff():
    """Escucha pasiva 30 segundos."""
    print("\n[7] Escucha pasiva 30s @ 19200 (sin enviar NADA)...")
    ser = serial.Serial('/dev/ttyUSB0', 19200, timeout=0.1)
    start = time.time()
    total = bytearray()

    while time.time() - start < 30:
        if ser.in_waiting:
            data = ser.read(ser.in_waiting)
            total.extend(data)
            elapsed = time.time() - start
            print(f"  [{elapsed:6.1f}s] +{len(data)}B: {data.hex(' ')} ({list(data)})")
        time.sleep(0.02)

    print(f"\n  Total: {len(total)} bytes en 30s")
    ser.close()

if __name__ == '__main__':
    mode = sys.argv[1] if len(sys.argv) > 1 else 'all'

    if mode == 'sniff':
        long_sniff()
    elif mode == 'dtr':
        dtr_rts_sequence()
    elif mode == 'all':
        ftdi_read_pins()
        ftdi_bitbang_wakeup()
        uart_test_after_bitbang()
        ftdi_all_baudrates()
        ftdi_cbus_test()
        dtr_rts_sequence()
        ftdi_read_pins()
    else:
        print(f"Uso: {sys.argv[0]} [all|sniff|dtr]")