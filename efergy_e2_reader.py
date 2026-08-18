#!/usr/bin/env python3
"""
Efergy E2 Classic - Lector de consumo en tiempo real
Protocolo descubierto del analisis del firmware PIC16F1939

Hardware:
  - PIC16F1939: microcontrolador principal
  - SIL 2104 (FT232): USB-to-Serial
  - REF4066BT: switch bilateral entre USB y PIC
  - A72C01AUF: receptor de radio 433MHz

Protocolo serie (del disassembly del firmware):
  - UART: 19200 baud, 8N1 (SPBRGL=0x0C, BRGH=1, Fosc=4MHz)
  - El dispositivo entra en modo USB (mem_3b=0x22) al detectar conexion USB
  - El PC envia comandos con framing "EL" (0x45 0x4C)
  - Comando 0x00 + param: eco / inicializacion
  - Comando 0x01 + param: lee datos almacenados ( EEPROM historico)
  - Comando 0x02 + param: lee datos con offset
  - Comando 0x07 + param: lee configuracion / historico
  - Comando 0x08 + 0x00: lee datos de consumo en tiempo real
    Respuesta: 9 bytes [0x45][0x4C][0x08][0x00][d1..d5]
    d1=mem_39, d2=mem_38, d3=mem_35, d4=mem_36, d5=mem_37
  - El dispositivo decae del modo USB tras inactividad
    (rutina disable_serial pone mem_3b=0x3C) -> necesita keepalive

Formato de datos de radio (del decoder rtl_433 efergy_e2_classic.c):
  Paquete de 8 bytes recibido por radio 433MHz:
  - Byte 0: sync bits
  - Byte 1-2: ID del transmisor
  - Byte 3: learn/interval/battery
  - Byte 4-5: current (ADC value, big-endian)
  - Byte 6: exponent
  - Byte 7: checksum

  current_A = (byte4 << 8 | byte5) / (2 ^ (15 - byte6))
  power_W = current_A * voltage

Nota: Los datos recibidos por USB pueden estar en formato diferente al
paquete de radio. Los 5 bytes (mem_35..39) son procesados por el PIC
antes de enviarlos por serie. Hay que correlacionar experimentalmente.

El 0xA5 del software eLink era un probe del FTDI, NO un comando del PIC.
"""

import serial
import time
import sys
import struct
import argparse
from datetime import datetime

# --- Constantes del protocolo ---
PORT_DEFAULT = '/dev/ttyUSB0'
BAUDRATE = 19200
HEADER = b'\x45\x4c'  # "EL"
CMD_INIT = 0x00
CMD_READ_STORED = 0x01
CMD_READ_OFFSET = 0x02
CMD_READ_CONFIG = 0x07
CMD_READ_INSTANT = 0x08

# Keepalive: enviar un comando ligero cada N segundos
KEEPALIVE_INTERVAL = 3.0

# Voltaje por defecto (Europa)
VOLTAGE_DEFAULT = 230.0


class EfergyE2:
    def __init__(self, port=PORT_DEFAULT, baudrate=BAUDRATE, voltage=VOLTAGE_DEFAULT, debug=False):
        self.port = port
        self.baudrate = baudrate
        self.voltage = voltage
        self.debug = debug
        self.ser = None
        self.connected = False
        self.last_keepalive = 0.0

    def connect(self):
        """Abre el puerto serie."""
        try:
            self.ser = serial.Serial(
                port=self.port,
                baudrate=self.baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=0.5,
                rtscts=False,
                dsrdtr=False,
            )
            self.ser.reset_input_buffer()
            self.ser.reset_output_buffer()
            print(f"[OK] Puerto {self.port} abierto a {self.baudrate} baud")
            return True
        except Exception as e:
            print(f"[ERR] No se pudo abrir {self.port}: {e}")
            return False

    def close(self):
        if self.ser and self.ser.is_open:
            self.ser.close()
            print("[OK] Puerto cerrado")

    def _send_command(self, cmd, param=0x00):
        """Envia un comando con framing EL."""
        frame = bytes([0x45, 0x4C, cmd, param])
        self.ser.write(frame)
        self.ser.flush()
        if self.debug:
            print(f"  >> TX: {frame.hex(' ')}")
        self.last_keepalive = time.time()

    def _read_response(self, timeout=2.0, min_bytes=4):
        """Lee la respuesta del dispositivo."""
        deadline = time.time() + timeout
        buf = bytearray()
        while time.time() < deadline:
            if self.ser.in_waiting > 0:
                chunk = self.ser.read(self.ser.in_waiting)
                buf.extend(chunk)
                if len(buf) >= min_bytes:
                    # Pequena ventana por si llegan mas bytes
                    time.sleep(0.05)
                    if self.ser.in_waiting > 0:
                        buf.extend(self.ser.read(self.ser.in_waiting))
                    break
            time.sleep(0.01)
        if self.debug and buf:
            print(f"  << RX ({len(buf)}): {bytes(buf).hex(' ')}")
        return bytes(buf)

    def _keepalive(self):
        """Envia un comando ligero para mantener el modo USB activo."""
        if time.time() - self.last_keepalive < KEEPALIVE_INTERVAL:
            return
        self._send_command(CMD_INIT, 0x00)
        # No esperamos respuesta necesariamente, solo mantener vivo
        time.sleep(0.1)
        if self.ser.in_waiting > 0:
            self.ser.read(self.ser.in_waiting)  # descartar

    def probe(self):
        """
        Probe del dispositivo: envia secuencia de inicializacion.
        El PIC entra en modo USB cuando detecta conexion USB (mem_3b=0x22).
        Enviaremos comandos EL para confirmar que responde.
        """
        print("\n[...] Probando dispositivo...")

        # El dispositivo deberia estar en modo USB al conectar fisicamente
        # Enviamos comando 0x00 (init/eco) para verificar respuesta
        for attempt in range(3):
            self.ser.reset_input_buffer()
            self._send_command(CMD_INIT, 0x00)
            resp = self._read_response(timeout=2.0, min_bytes=4)

            if resp and len(resp) >= 4:
                if resp[0] == 0x45 and resp[1] == 0x4C:
                    print(f"[OK] Dispositivo responde! Respuesta: {resp.hex(' ')}")
                    self.connected = True
                    return True
                else:
                    print(f"[?] Respuesta inesperada: {resp.hex(' ')}")
                    # Podria ser dato suelto, reintentar
            elif resp:
                print(f"[?] Respuesta parcial ({len(resp)} bytes): {resp.hex(' ')}")
            else:
                print(f"  Intento {attempt+1}/3: sin respuesta")

            # Entre intentos, toggle DTR/RTS por si acaso despierta el modo USB
            if attempt < 2:
                self.ser.dtr = False
                self.ser.rts = False
                time.sleep(0.1)
                self.ser.dtr = True
                self.ser.rts = True
                time.sleep(0.1)
                self.ser.dtr = False
                self.ser.rts = False
                time.sleep(0.3)

        print("[ERR] El dispositivo no responde al probe EL")
        print("      Verifica que la pantalla muestra 'USB'")
        print("      Si no, desconecta y reconecta el USB del E2")
        return False

    def read_instant(self):
        """
        Lee datos de consumo en tiempo real.
        Comando: EL 08 00
        Respuesta esperada: 9 bytes [45 4C 08 00 d1 d2 d3 d4 d5]
        d1=mem_39, d2=mem_38, d3=mem_35, d4=mem_36, d5=mem_37
        """
        self.ser.reset_input_buffer()
        self._send_command(CMD_READ_INSTANT, 0x00)
        resp = self._read_response(timeout=2.0, min_bytes=9)

        if not resp or len(resp) < 9:
            if self.debug and resp:
                print(f"  Respuesta corta: {resp.hex(' ') if resp else 'vacía'}")
            return None

        # Verificar header
        if resp[0] != 0x45 or resp[1] != 0x4C:
            # Buscar header en la respuesta
            idx = -1
            for i in range(len(resp) - 3):
                if resp[i] == 0x45 and resp[i+1] == 0x4C:
                    idx = i
                    break
            if idx < 0 or idx + 8 >= len(resp):
                return None
            resp = resp[idx:]

        # Extraer los 5 bytes de datos
        data_bytes = resp[4:9]
        return self._parse_data(data_bytes)

    def read_stored(self, param=0x00):
        """
        Lee datos almacenados (historico EEPROM).
        Comando: EL 01 param
        """
        self.ser.reset_input_buffer()
        self._send_command(CMD_READ_STORED, param)
        resp = self._read_response(timeout=2.0, min_bytes=6)
        if self.debug and resp:
            print(f"  Stored [{param}]: {resp.hex(' ')}")
        return resp

    def read_config(self, param=0x00):
        """
        Lee configuracion del dispositivo.
        Comando: EL 07 param
        """
        self.ser.reset_input_buffer()
        self._send_command(CMD_READ_CONFIG, param)
        resp = self._read_response(timeout=2.0, min_bytes=6)
        if self.debug and resp:
            print(f"  Config [{param}]: {resp.hex(' ')}")
        return resp

    def _parse_data(self, data):
        """
        Parsea los 5 bytes de datos de consumo.

        Mapeo del firmware (comando 0x08, loop_00a4):
          output5 = mem_39  -> data[0]
          output6 = mem_38  -> data[1]
          output7 = mem_35  -> data[2]
          output8 = mem_36  -> data[3]
          output9 = mem_37  -> data[4]

        Los datos de radio (8 bytes) se guardan en mem_35..39 tras procesarlos.
        Basado en rtl_433 y el firmware, el mapeo probable es:

        Hipotesis A - datos crudos del paquete de radio:
          mem_35 = byte1 (ID high)
          mem_36 = byte2 (ID low)
          mem_37 = byte3 (learn/interval/battery)
          mem_38 = byte4+byte5 (current ADC, 16-bit)
          mem_39 = byte6 (exponent)

        Hipotesis B - datos pre-procesados por el PIC:
          mem_35..39 contienen valores ya calculados

        Probamos ambas interpretaciones.
        """
        d = list(data)
        result = {
            'timestamp': datetime.now().isoformat(),
            'raw_bytes': bytes(data).hex(),
            'raw_decimal': d,
        }

        # Hipotesis A: formato de paquete de radio
        # Si mem_35=ID_hi, mem_36=ID_lo, mem_37=flags, mem_38=current_hi, mem_39=current_lo
        # Necesitamos el exponente que podria estar en otro byte
        # Pero el comando 0x08 solo devuelve 5 bytes

        # Interpretacion 1: current en bytes 3-4 (mem_36:mem_37), exponent en byte 0 (mem_39)
        try:
            current_raw = (d[3] << 8) | d[4]  # mem_36:mem_37
            exponent = d[0]                    # mem_39
            if 7 <= exponent <= 23:  # rango valido segun rtl_433
                fact = 15 - exponent
                if fact >= 0:
                    current_a = current_raw / (2 ** fact)
                    power_w = current_a * self.voltage
                    if 0 < power_w < 50000:
                        result['current_a'] = round(current_a, 3)
                        result['power_w'] = round(power_w, 1)
                        result['format'] = 'A1'
        except:
            pass

        # Interpretacion 2: current en bytes 1-2, exponent en byte 0
        if 'power_w' not in result:
            try:
                current_raw = (d[1] << 8) | d[2]
                exponent = d[0]
                if 7 <= exponent <= 23:
                    fact = 15 - exponent
                    if fact >= 0:
                        current_a = current_raw / (2 ** fact)
                        power_w = current_a * self.voltage
                        if 0 < power_w < 50000:
                            result['current_a'] = round(current_a, 3)
                            result['power_w'] = round(power_w, 1)
                            result['format'] = 'A2'
            except:
                pass

        # Interpretacion 3: current en bytes 3-4, exponent en byte 1
        if 'power_w' not in result:
            try:
                current_raw = (d[3] << 8) | d[4]
                exponent = d[1]
                if 7 <= exponent <= 23:
                    fact = 15 - exponent
                    if fact >= 0:
                        current_a = current_raw / (2 ** fact)
                        power_w = current_a * self.voltage
                        if 0 < power_w < 50000:
                            result['current_a'] = round(current_a, 3)
                            result['power_w'] = round(power_w, 1)
                            result['format'] = 'A3'
            except:
                pass

        # Interpretacion 4: valor directo (potencia ya calculada por el PIC)
        if 'power_w' not in result:
            try:
                # 16-bit big-endian en bytes 3-4
                raw16 = (d[3] << 8) | d[4]
                if 0 < raw16 < 50000:
                    result['power_w_raw'] = raw16
                    result['format'] = 'B1-raw16'
                # 24-bit en bytes 2-3-4
                raw24 = (d[2] << 16) | (d[3] << 8) | d[4]
                if 0 < raw24 < 500000:
                    result['power_w_raw24'] = raw24
                    result['format'] = 'B2-raw24'
            except:
                pass

        # Interpretacion 5: little-endian variants
        if 'power_w' not in result:
            try:
                raw16le = (d[4] << 8) | d[3]
                if 0 < raw16le < 50000:
                    result['power_w_raw_le'] = raw16le
                    result['format'] = 'B3-raw16le'
            except:
                pass

        # Metadatos del transmisor
        try:
            tx_id = (d[2] << 8) | d[3]  # mem_35:mem_36 como ID
            result['tx_id'] = tx_id
            flags = d[4]  # mem_37
            result['battery_ok'] = bool((flags >> 6) & 1)
            result['learn'] = bool((flags >> 7) & 1)
            interval_code = (flags >> 4) & 0x03
            result['interval_s'] = (interval_code + 1) * 6
        except:
            pass

        return result

    def monitor(self, duration=0, interval=1.0):
        """
        Monitoriza el consumo en tiempo real.
        duration: 0 = indefinido (Ctrl+C para parar)
        interval: segundos entre lecturas
        """
        print(f"\n{'='*60}")
        print(f"  Monitorizando consumo - {self.voltage}V")
        print(f"  Intervalo: {interval}s | Keepalive cada {KEEPALIVE_INTERVAL}s")
        if duration > 0:
            print(f"  Duracion: {duration}s")
        print(f"  Ctrl+C para parar")
        print(f"{'='*60}\n")

        start = time.time()
        readings = 0
        reconnect_attempts = 0

        try:
            while True:
                elapsed = time.time() - start
                if duration > 0 and elapsed >= duration:
                    break

                # Keepalive entre lecturas
                self._keepalive()

                # Leer consumo instantaneo
                data = self.read_instant()

                if data:
                    readings += 1
                    reconnect_attempts = 0
                    ts = datetime.now().strftime('%H:%M:%S')
                    if 'power_w' in data:
                        print(f"[{ts}] {data['power_w']:>8.1f} W"
                              f"  | {data.get('current_a', '?'):>8.3f} A"
                              f"  | fmt={data.get('format', '?')}"
                              f"  | raw={data['raw_bytes']}")
                    elif 'power_w_raw' in data:
                        print(f"[{ts}] raw={data['power_w_raw']} (fmt={data.get('format', '?')})"
                              f"  | bytes={data['raw_decimal']}")
                    elif 'power_w_raw24' in data:
                        print(f"[{ts}] raw24={data['power_w_raw24']} (fmt={data.get('format', '?')})"
                              f"  | bytes={data['raw_decimal']}")
                    else:
                        print(f"[{ts}] Sin interpretacion valida"
                              f"  | bytes={data['raw_decimal']}"
                              f"  | hex={data['raw_bytes']}"
                              f"  | fmt={data.get('format', '?')}")
                else:
                    # Sin respuesta - podria haber salido del modo USB
                    reconnect_attempts += 1
                    if reconnect_attempts <= 3:
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] "
                              f"Sin respuesta (intento {reconnect_attempts}/3)")
                        if reconnect_attempts == 2:
                            print("  [...] Re-probando dispositivo...")
                            self.probe()
                    else:
                        print(f"[{datetime.now().strftime('%H:%M:%S')}] "
                              f"Sin respuesta - reconecta USB del E2")

                # Esperar hasta el siguiente intervalo
                wait = interval - (time.time() - start) % interval
                if wait > 0:
                    time.sleep(wait)

        except KeyboardInterrupt:
            print(f"\n\n[OK] Monitorizacion detenida por usuario")
        finally:
            print(f"  Lecturas validas: {readings}")

    def scan_commands(self):
        """
        Escanea todos los comandos posibles y muestra las respuestas.
        Util para depuracion y descubrimiento.
        """
        print(f"\n{'='*60}")
        print("  Escaneo de comandos")
        print(f"{'='*60}\n")

        for cmd in range(0x00, 0x10):
            for param in [0x00]:
                self.ser.reset_input_buffer()
                self._send_command(cmd, param)
                resp = self._read_response(timeout=1.0, min_bytes=1)
                if resp:
                    print(f"  CMD 0x{cmd:02X} param=0x{param:02X} "
                          f"-> ({len(resp)}B) {resp.hex(' ')}")
                else:
                    print(f"  CMD 0x{cmd:02X} param=0x{param:02X} -> sin respuesta")
                time.sleep(0.2)

        # Probar comando 0x08 con diferentes params
        print("\n  --- Comando 0x08 (instant) con varios params ---")
        for param in range(0x00, 0x06):
            self.ser.reset_input_buffer()
            self._send_command(CMD_READ_INSTANT, param)
            resp = self._read_response(timeout=1.0, min_bytes=1)
            if resp:
                print(f"  CMD 0x08 param=0x{param:02X} "
                      f"-> ({len(resp)}B) {resp.hex(' ')}")
            else:
                print(f"  CMD 0x08 param=0x{param:02X} -> sin respuesta")
            time.sleep(0.2)

    def raw_sniff(self, duration=30):
        """
        Escucha pasiva: lee cualquier dato que el dispositivo envie espontaneamente.
        Algunos dispositivos envian datos periodicamente sin necesidad de comandos.
        """
        print(f"\n{'='*60}")
        print(f"  Escucha pasiva durante {duration}s")
        print(f"  (sin enviar comandos, solo escuchar)")
        print(f"{'='*60}\n")

        start = time.time()
        total = bytearray()

        while time.time() - start < duration:
            if self.ser.in_waiting > 0:
                data = self.ser.read(self.ser.in_waiting)
                total.extend(data)
                elapsed = time.time() - start
                print(f"[{elapsed:6.1f}s] +{len(data)}B: {data.hex(' ')}")
                print(f"           dec: {list(data)}")
                print(f"           asc: {''.join(chr(b) if 32 <= b < 127 else '.' for b in data)}")
            time.sleep(0.05)

        print(f"\n  Total recibido: {len(total)} bytes")
        if total:
            print(f"  Hex completo: {total.hex(' ')}")


def main():
    parser = argparse.ArgumentParser(
        description='Efergy E2 Classic - Lector de consumo USB'
    )
    parser.add_argument('port', nargs='?', default=PORT_DEFAULT,
                        help=f'Puerto serie (defecto: {PORT_DEFAULT})')
    parser.add_argument('-b', '--baud', type=int, default=BAUDRATE,
                        help=f'Baudrate (defecto: {BAUDRATE})')
    parser.add_argument('-v', '--voltage', type=float, default=VOLTAGE_DEFAULT,
                        help='Voltaje de red (defecto: 230)')
    parser.add_argument('-d', '--debug', action='store_true',
                        help='Modo debug (mostrar TX/RX)')
    parser.add_argument('-s', '--scan', action='store_true',
                        help='Escanear todos los comandos')
    parser.add_argument('-r', '--raw', action='store_true',
                        help='Escucha pasiva (sniff) sin enviar comandos')
    parser.add_argument('-t', '--time', type=int, default=0,
                        help='Duracion del monitor en segundos (0=indefinido)')
    parser.add_argument('-i', '--interval', type=float, default=1.0,
                        help='Intervalo entre lecturas en segundos')

    args = parser.parse_args()

    reader = EfergyE2(args.port, args.baud, args.voltage, args.debug)

    if not reader.connect():
        sys.exit(1)

    try:
        if args.raw:
            reader.raw_sniff(args.time if args.time > 0 else 30)
        elif args.scan:
            if not reader.probe():
                print("\n[!] Probe fallo, intentando scan de todas formas...")
            reader.scan_commands()
        else:
            if not reader.probe():
                print("\n[!] No se pudo inicializar el dispositivo")
                print("    Prueba con --scan para ver si responde a algun comando")
                print("    o --raw para escuchar datos espontaneos")
                sys.exit(1)
            reader.monitor(duration=args.time, interval=args.interval)

    except KeyboardInterrupt:
        print("\n\n[OK] Interrumpido por usuario")
    finally:
        reader.close()


if __name__ == '__main__':
    main()