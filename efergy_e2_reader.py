#!/usr/bin/env python3
"""
Efergy E2 Classic USB Reader
=============================
Protocolo descifrado del firmware PIC16F1939 + ecomm_cxx.exe (eLink software).

UART: 38400 baud, 8N1 (extraido del DCB del ecomm_cxx.exe: 0x9600 = 38400 decimal)
Framing: 'E' 'L' [cmd] [param]
No DTR/RTS - eLink no usa EscapeCommFunction.
PurgeComm(0x0F) antes de cada transaccion.
Timeouts: ReadIntervalTimeout=500ms, ReadTotalTimeoutConstant=500ms.

Comandos del firmware PIC:
  0x01 = probe → respuesta: 45 4C 01 00 A5 (A5 = device ID E2 Classic)
  0x03 = data offset → lee datos almacenados en EEPROM (hasta 71 o 199 bytes)
  0x04 = config/history → param=1 resetea timeout USB (keep-alive)
  0x05/0x06/0x07 = datos con offset (config/historial)
  0x08 = get_date_time → 45 4C 08 00 [year] [month] [day] [hours] [minutes]
  0xF0 = instant_power start → eco + activa modo medicion (mem_d3=0xF0)

Datos RF del transmisor 433MHz (guardados en mem_137-139 del PIC):
  mem_139 = radio_data_e = current ADC high byte
  mem_138 = radio_data_f = current ADC low byte
  mem_137 = radio_data_10 = exponent
  Formula: current_A = (mem_139 << 8 | mem_138) / (1 << (15 - mem_137))

NOTA: mem_137-139 NO se envian directamente por USB.
      El eLink obtiene el consumo via cmd 0x03 (data offset) leyendo EEPROM.
"""
import serial
import time
import sys
import argparse
from datetime import datetime, timedelta

VOLTAGE = 230.0  # Voltaje nominal Europa (ajustable)


def decode_current(adc_high, adc_low, exp_byte):
    """Decodifica corriente usando la formula del firmware PIC + rtl433.
    adc = (adc_high << 8) | adc_low
    exp = exp_byte con signo (0xFF = -1, 0x01 = +1, 0x02 = +2)
    current_A = adc / (1 << (15 - exp))
    """
    if adc_high == 0 and adc_low == 0:
        return None  # slot vacio
    adc = (adc_high << 8) | adc_low
    exp = exp_byte if exp_byte < 0x80 else exp_byte - 0x100  # signed
    if 15 - exp < 0:
        return None
    return adc / (1 << (15 - exp))


def decode_hourly_data(data):
    """Decodifica datos horarios de cmd 0x03 (registros de 3 bytes)."""
    records = []
    for i in range(0, len(data) - 2, 3):
        b0, b1, b2 = data[i], data[i+1], data[i+2]
        current = decode_current(b0, b1, b2)
        if current is not None:
            power = current * VOLTAGE
            records.append({
                'index': i // 3,
                'raw': (b0, b1, b2),
                'adc': (b0 << 8) | b1,
                'exp': b2 if b2 < 0x80 else b2 - 0x100,
                'current_A': current,
                'power_W': power,
            })
        else:
            records.append({
                'index': i // 3,
                'raw': (b0, b1, b2),
                'current_A': None,
                'power_W': None,
            })
    return records

PORT = '/dev/ttyUSB0'
BAUD = 38400
EL_HEADER = b'\x45\x4C'  # 'E' 'L'

# Comandos del protocolo PIC
CMD_PROBE          = 0x01
CMD_DATA_OFFSET    = 0x03
CMD_CONFIG         = 0x04
CMD_GET_DATE_TIME  = 0x08
CMD_INSTANT_POWER  = 0xF0

# Comandos del ecomm_cxx.exe (capa superior)
CMD_ELINK_HOURLY       = 0x02
CMD_ELINK_CANCEL       = 0x03
CMD_ELINK_GET_VOLTAGE  = 0x04
CMD_ELINK_MAX_POWER    = 0x0C
CMD_ELINK_DAILY_MAX    = 0x0C
CMD_ELINK_DEV_VER      = 0x0A
CMD_ELINK_SET_DATE     = 0x0D

DEVICE_IDS = {
    0xA5: 'E2 Classic',
    0xA6: 'E2 Pro',
    0xA7: 'Elite Classic',
    0xA8: 'EcoTouch',
    0xA9: 'Unknown Efergy',
}


def open_port(port=PORT, baud=BAUD):
    """Abre el puerto exactamente como ecomm_cxx.exe"""
    ser = serial.Serial(
        port=port,
        baudrate=baud,
        bytesize=serial.EIGHTBITS,
        parity=serial.PARITY_NONE,
        stopbits=serial.STOPBITS_ONE,
        xonxoff=False,
        rtscts=False,
        dsrdtr=False,
        timeout=0.5,
        write_timeout=0.5,
    )
    # PurgeComm(0x0F)
    ser.reset_input_buffer()
    ser.reset_output_buffer()
    return ser


def purge(ser):
    """PurgeComm(0x0F) - limpia buffers RX y TX"""
    ser.reset_input_buffer()
    ser.reset_output_buffer()


def send_cmd(ser, cmd, param=0x00, expect_len=9, timeout=2.0):
    """Envia comando EL y espera respuesta"""
    packet = EL_HEADER + bytes([cmd, param])
    purge(ser)
    ser.write(packet)
    ser.flush()

    deadline = time.time() + timeout
    response = bytearray()
    while time.time() < deadline:
        chunk = ser.read(max(1, expect_len - len(response)))
        if chunk:
            response.extend(chunk)
            if len(response) >= expect_len:
                break
        elif response:
            break
    return bytes(response)


def send_cmd_long(ser, cmd, param=0x00, timeout=3.0, max_bytes=256):
    """Envia comando y lee respuesta larga (para cmd 0x03 que puede enviar 71-199 bytes)"""
    packet = EL_HEADER + bytes([cmd, param])
    purge(ser)
    ser.write(packet)
    ser.flush()

    deadline = time.time() + timeout
    response = bytearray()
    last_byte_time = time.time()
    while time.time() < deadline:
        chunk = ser.read(max(1, min(64, max_bytes - len(response))))
        if chunk:
            response.extend(chunk)
            last_byte_time = time.time()
            if len(response) >= max_bytes:
                break
        elif response and (time.time() - last_byte_time) > 0.5:
            # No hay mas datos despues de 500ms
            break
    return bytes(response)


def keep_alive(ser):
    """Cmd 0x04 param=1 - resetea el timeout USB (mem_135=1)"""
    return send_cmd(ser, CMD_CONFIG, 0x01, expect_len=4, timeout=1.0)


def do_probe(ser):
    """Probe inicial"""
    print("[PROBE] 45 4C 01 00")
    resp = send_cmd(ser, CMD_PROBE, 0x00, expect_len=4, timeout=3.0)
    if not resp:
        print("[PROBE] Sin respuesta")
        return False
    print(f"[PROBE] Respuesta ({len(resp)}B): {resp.hex(' ')}")
    if len(resp) >= 4 and resp[0] == 0x45 and resp[1] == 0x4C:
        dev_id = resp[3]
        dev_name = DEVICE_IDS.get(dev_id, f'Unknown (0x{dev_id:02X})')
        print(f"[PROBE] Device ID: 0x{dev_id:02X} = {dev_name}")
        return dev_id in DEVICE_IDS
    elif len(resp) >= 1:
        dev_id = resp[0]
        dev_name = DEVICE_IDS.get(dev_id, f'Unknown (0x{dev_id:02X})')
        print(f"[PROBE] Device ID: 0x{dev_id:02X} = {dev_name}")
        return dev_id in DEVICE_IDS
    return False


def do_get_date_time(ser):
    """Cmd 0x08 - fecha/hora del PIC"""
    print("\n[DATETIME] 45 4C 08 00")
    resp = send_cmd(ser, CMD_GET_DATE_TIME, 0x00, expect_len=9, timeout=2.0)
    if not resp:
        print("[DATETIME] Sin respuesta")
        return None
    print(f"[DATETIME] Respuesta ({len(resp)}B): {resp.hex(' ')}")
    if len(resp) >= 9 and resp[0] == 0x45 and resp[1] == 0x4C:
        # output5=mem_39=year, output6=mem_38=month, output7=mem_35=day
        # output8=mem_36=hours, output9=mem_37=minutes
        year = resp[4] + 2000
        month = resp[5]
        day = resp[6]
        hours = resp[7]
        minutes = resp[8]
        dt_str = f"{year:04d}-{month:02d}-{day:02d} {hours:02d}:{minutes:02d}"
        print(f"[DATETIME] {dt_str}")
        return dt_str
    return None


def do_instant_power_start(ser):
    """Cmd 0xF0 - inicia modo instant power (eco + activa mem_d3=0xF0)"""
    print("\n[INSTANT] 45 4C F0 00")
    resp = send_cmd(ser, CMD_INSTANT_POWER, 0x00, expect_len=4, timeout=2.0)
    if not resp:
        print("[INSTANT] Sin respuesta")
        return False
    print(f"[INSTANT] Respuesta ({len(resp)}B): {resp.hex(' ')}")
    if len(resp) >= 4 and resp[0] == 0x45 and resp[1] == 0x4C and resp[2] == 0xF0:
        print("[INSTANT] Modo instant power activado (mem_d3=0xF0)")
        return True
    return False


def do_data_offset(ser, offset=0x00, timeout=3.0):
    """Cmd 0x03 - lee datos almacenados en EEPROM desde offset"""
    print(f"\n[DATA] 45 4C 03 {offset:02X} (offset={offset})")
    resp = send_cmd_long(ser, CMD_DATA_OFFSET, offset, timeout=timeout, max_bytes=256)
    if not resp:
        print("[DATA] Sin respuesta")
        return None
    print(f"[DATA] Respuesta ({len(resp)}B): {resp.hex(' ')}")
    if len(resp) > 4:
        data = resp[4:]
        print(f"[DATA] Data ({len(data)}B): {data.hex(' ')}")
        return data
    return None


def do_history(ser):
    """Lee y decodifica datos horarios de cmd 0x03"""
    print("\n=== HISTORIAL HORARIO ===")
    # Obtener hora actual del dispositivo
    resp_dt = send_cmd(ser, CMD_GET_DATE_TIME, 0x00, expect_len=9, timeout=2.0)
    if resp_dt and len(resp_dt) >= 9:
        hour_now = resp_dt[7]
        print(f"Hora actual del dispositivo: {hour_now:02d}:00")
    else:
        hour_now = datetime.now().hour
        print(f"Usando hora del sistema: {hour_now:02d}:00")

    # Leer offset 0 (24 registros de 3 bytes = 72 bytes)
    data = do_data_offset(ser, 0x00, timeout=3.0)
    if not data:
        print("No se pudieron obtener datos")
        return

    records = decode_hourly_data(data)
    print(f"\n{'Hora':>6} {'Corriente':>10} {'Potencia':>10}  {'ADC':>8} {'Exp':>4}")
    print("-" * 48)
    for r in records:
        hour = r['index']
        if r['current_A'] is not None:
            print(f"{hour:6d} {r['current_A']:10.4f}A {r['power_W']:8.1f}W  "
                  f"0x{r['adc']:04X} {r['exp']:+4d}")
        else:
            print(f"{hour:6d} {'---':>10} {'---':>10}  vacio")

    # Estadisticas
    valid = [r for r in records if r['current_A'] is not None]
    if valid:
        avg_power = sum(r['power_W'] for r in valid) / len(valid)
        max_power = max(r['power_W'] for r in valid)
        min_power = min(r['power_W'] for r in valid)
        print(f"\nResumen: {len(valid)} horas con datos")
        print(f"  Promedio: {avg_power:.1f}W ({avg_power/VOLTAGE:.3f}A)")
        print(f"  Maximo: {max_power:.1f}W ({max_power/VOLTAGE:.3f}A)")
        print(f"  Minimo: {min_power:.1f}W ({min_power/VOLTAGE:.3f}A)")


def do_instant_monitor(ser, interval=2.0, duration=60):
    """Monitor de instant power en tiempo real.
    El PIC almacena la ultima lectura RF en mem_137-139.
    cmd 0xF0 activa el modo instant power (mem_d3=0xF0).
    Despues, las lecturas RF se reenvian por USB automaticamente.
    Tambien podemos leer el historial (cmd 0x03) repetidamente para
    ver el ultimo dato (slot actual) que se actualiza con cada RF.
    """
    print(f"\n=== MONITOR INSTANTANEO (interval={interval}s, duration={duration}s) ===")
    print("Leyendo slot mas reciente del historial (cmd 0x03 offset 0)...")
    print(f"{'Timestamp':>12} {'Corriente':>10} {'Potencia':>10}  {'ADC':>8} {'Exp':>4}")
    print("-" * 60)

    start = time.time()
    last_val = None
    count = 0
    try:
        while time.time() - start < duration:
            # Keep-alive para evitar timeout USB
            send_cmd(ser, CMD_CONFIG, 0x01, expect_len=4, timeout=0.5)

            # Leer datos
            purge(ser)
            ser.write(EL_HEADER + bytes([CMD_DATA_OFFSET, 0x00]))
            ser.flush()
            time.sleep(0.3)
            resp = ser.read(80)
            if resp and len(resp) > 4:
                data = resp[4:]
                # Ultimo slot con datos = el mas reciente
                records = decode_hourly_data(data)
                last_valid = None
                for r in reversed(records):
                    if r['current_A'] is not None:
                        last_valid = r
                        break
                if last_valid:
                    ts = time.strftime('%H:%M:%S')
                    current = last_valid['current_A']
                    power = last_valid['power_W']
                    marker = " <- NEW" if last_val != current else ""
                    print(f"{ts:>12} {current:10.4f}A {power:8.1f}W  "
                          f"0x{last_valid['adc']:04X} {last_valid['exp']:+4d}{marker}")
                    last_val = current
                    count += 1
                else:
                    print(f"{time.strftime('%H:%M:%S'):>12} sin datos validos")
            else:
                print(f"{time.strftime('%H:%M:%S'):>12} sin respuesta (timeout USB?)")
                break

            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[Monitor detenido]")
    print(f"\nTotal lecturas: {count}")


def scan_all_commands(ser):
    """Escanea todos los comandos 0x00-0xFF"""
    print("\n=== SCAN COMPLETO 0x00-0xFF ===")
    for cmd in range(0x100):
        packet = EL_HEADER + bytes([cmd, 0x00])
        purge(ser)
        ser.write(packet)
        ser.flush()
        time.sleep(0.15)
        resp = ser.read(20)
        if resp:
            print(f"  cmd=0x{cmd:02X} → {resp.hex(' ')} ({len(resp)}B)")
        # Keep alive cada 10 comandos
        if cmd % 10 == 0 and cmd > 0:
            keep_alive(ser)


def scan_data_offsets(ser, max_offset=0xF2):
    """Escanea offsets de cmd 0x03 para mapear la EEPROM"""
    print(f"\n=== SCAN OFFSETS 0x00-0x{max_offset:02X} ===")
    results = {}
    for offset in range(0, max_offset + 1, 16):
        packet = EL_HEADER + bytes([CMD_DATA_OFFSET, offset])
        purge(ser)
        ser.write(packet)
        ser.flush()
        time.sleep(0.3)
        resp = ser.read(80)
        if resp and len(resp) > 4:
            data = resp[4:]
            print(f"  offset=0x{offset:02X} → {data.hex(' ')} ({len(data)}B)")
            results[offset] = data
        else:
            print(f"  offset=0x{offset:02X} → sin datos")
        # Keep alive
        keep_alive(ser)
    return results


def monitor(ser, interval=2.0, duration=60):
    """Monitor continuo - probe + keep-alive + datetime"""
    print(f"\n=== MONITOR (interval={interval}s, duration={duration}s) ===")
    start = time.time()
    count = 0
    try:
        while time.time() - start < duration:
            ts = time.strftime('%H:%M:%S')
            # Keep alive
            keep_alive(ser)
            # Probe
            resp = send_cmd(ser, CMD_PROBE, 0x00, expect_len=5, timeout=1.5)
            if resp:
                count += 1
                print(f"{ts} [{count}] probe: {resp.hex(' ')}")
            else:
                print(f"{ts} [{count}] sin respuesta")
            time.sleep(interval)
    except KeyboardInterrupt:
        print("\n[Monitor detenido]")
    print(f"\nTotal lecturas: {count}")


def main():
    parser = argparse.ArgumentParser(description='Efergy E2 Classic USB Reader')
    parser.add_argument('mode', nargs='?', default='all',
                       choices=['probe', 'datetime', 'instant', 'data', 'history',
                                'live', 'scan', 'scanoffset', 'monitor', 'all'])
    parser.add_argument('-p', '--port', default=PORT)
    parser.add_argument('-b', '--baud', type=int, default=BAUD)
    parser.add_argument('-o', '--offset', type=lambda x: int(x, 0), default=0x00,
                       help='Offset para cmd data (hex)')
    parser.add_argument('-i', '--interval', type=float, default=2.0)
    parser.add_argument('-d', '--duration', type=float, default=60.0)
    args = parser.parse_args()

    print(f"=== Efergy E2 Classic USB Reader ===")
    print(f"Puerto: {args.port} | Baud: {args.baud}")

    try:
        ser = open_port(args.port, args.baud)
    except serial.SerialException as e:
        print(f"ERROR abriendo puerto: {e}")
        sys.exit(1)

    print("Puerto abierto OK")

    try:
        if args.mode == 'probe':
            do_probe(ser)
        elif args.mode == 'datetime':
            do_probe(ser)
            do_get_date_time(ser)
        elif args.mode == 'instant':
            do_probe(ser)
            do_instant_power_start(ser)
        elif args.mode == 'data':
            do_probe(ser)
            do_data_offset(ser, args.offset)
        elif args.mode == 'history':
            if do_probe(ser):
                do_history(ser)
        elif args.mode == 'live':
            if do_probe(ser):
                do_instant_power_start(ser)
                do_instant_monitor(ser, args.interval, args.duration)
        elif args.mode == 'scan':
            do_probe(ser)
            scan_all_commands(ser)
        elif args.mode == 'scanoffset':
            do_probe(ser)
            scan_data_offsets(ser)
        elif args.mode == 'monitor':
            if do_probe(ser):
                monitor(ser, args.interval, args.duration)
        elif args.mode == 'all':
            do_probe(ser)
            do_get_date_time(ser)
            do_instant_power_start(ser)
            print("\n--- Historial ---")
            do_history(ser)
    finally:
        ser.close()
        print("\n[Puerto cerrado]")


if __name__ == '__main__':
    main()