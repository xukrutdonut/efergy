#!/usr/bin/env python3
"""
Efergy E2 Classic → Home Assistant REST API daemon.

Mantiene el modo USB activo con keep-alive cada 10s (el PIC desconecta
a los 60s de inactividad). Publica sensores via REST API de HA.

Protocolo descifrado del firmware PIC16F1939 + ecomm_cxx.exe:
  - 38400 baud, 8N1, sin DTR/RTS
  - Frame: 45 4C [cmd] [param]
  - cmd 0x01 = probe → 45 4C 01 [dev_id] (0xA5 = E2 Classic)
  - cmd 0x03 = read hourly data (24 registros x 3 bytes)
  - cmd 0x04 param=0x01 = keep-alive (reset timeout USB)
  - cmd 0x08 = get date/time
  - Formula corriente: adc / 2^(15-exp), exp con signo (0xFF=-1)
"""
import serial
import time
import json
import logging
import argparse
import os
import signal
import sys
import urllib.request
import urllib.error
from datetime import datetime

# ─── Config ───────────────────────────────────────────────────
PORT = os.environ.get('EFERGY_PORT', '/dev/efergy-e2')
BAUD = 38400
VOLTAGE = float(os.environ.get('EFERGY_VOLTAGE', '230'))
HA_URL = os.environ.get('HA_URL', 'http://192.168.0.193:8123')
HA_TOKEN = os.environ.get('HA_TOKEN', '')
POLL_INTERVAL = float(os.environ.get('EFERGY_POLL_INTERVAL', '5'))
KEEPALIVE_INTERVAL = float(os.environ.get('EFERGY_KEEPALIVE', '10'))

EL_HEADER = b'\x45\x4C'
CMD_PROBE       = 0x01
CMD_DATA_OFFSET = 0x03
CMD_CONFIG      = 0x04
CMD_GET_DATETIME = 0x08
CMD_INSTANT_PWR  = 0xF0

DEVICE_IDS = {0xA5: 'E2 Classic', 0xA6: 'E2 Pro', 0xA7: 'Elite Classic'}

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
)
log = logging.getLogger('efergy-ha')


# ─── Protocol ─────────────────────────────────────────────────
def purge(ser):
    ser.reset_input_buffer()
    ser.reset_output_buffer()

def send_cmd(ser, cmd, param=0x00, timeout=1.0, max_bytes=80):
    purge(ser)
    ser.write(EL_HEADER + bytes([cmd, param]))
    ser.flush()
    deadline = time.time() + timeout
    data = b''
    while time.time() < deadline and len(data) < max_bytes:
        chunk = ser.read(max_bytes - len(data))
        if chunk:
            data += chunk
        elif data:
            break
        else:
            time.sleep(0.05)
    return data

def do_probe(ser):
    resp = send_cmd(ser, CMD_PROBE, 0x00, timeout=2.0, max_bytes=4)
    if resp and len(resp) >= 4 and resp[0] == 0x45 and resp[1] == 0x4C:
        dev_id = resp[3]
        name = DEVICE_IDS.get(dev_id, f'Unknown 0x{dev_id:02X}')
        log.info(f"Probe OK: {name} (0x{dev_id:02X})")
        return dev_id
    return None

def keepalive(ser):
    send_cmd(ser, CMD_CONFIG, 0x01, timeout=0.3, max_bytes=4)

def decode_current(adc_high, adc_low, exp_byte):
    if adc_high == 0 and adc_low == 0:
        return None
    adc = (adc_high << 8) | adc_low
    exp = exp_byte if exp_byte < 0x80 else exp_byte - 0x100
    if 15 - exp < 0:
        return None
    return adc / (1 << (15 - exp))

def read_hourly(ser):
    resp = send_cmd(ser, CMD_DATA_OFFSET, 0x00, timeout=2.0, max_bytes=80)
    if not resp or len(resp) < 8:
        return None
    data = resp[4:]
    records = []
    for i in range(0, min(len(data) - 2, 72), 3):
        b0, b1, b2 = data[i], data[i+1], data[i+2]
        current = decode_current(b0, b1, b2)
        records.append({
            'hour': i // 3,
            'current_A': current,
            'power_W': current * VOLTAGE if current else None,
        })
    return records

def get_datetime(ser):
    resp = send_cmd(ser, CMD_GET_DATETIME, 0x00, timeout=1.5, max_bytes=9)
    if resp and len(resp) >= 9:
        return {
            'year': resp[4] + 2000,
            'month': resp[5],
            'day': resp[6],
            'hour': resp[7],
            'minute': resp[8],
        }
    return None


# ─── HA REST API ──────────────────────────────────────────────
import threading
import socket
from concurrent.futures import ThreadPoolExecutor
from http.client import HTTPConnection

_executor = ThreadPoolExecutor(max_workers=8)

# Forzar bind a la IP correcta (Python puede elegir otra interfaz con tantas bridges Docker)
_SOURCE_IP = None

def _detect_source_ip():
    """Detecta la IP source para llegar a HA."""
    global _SOURCE_IP
    if _SOURCE_IP:
        return _SOURCE_IP
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        s.connect(('192.168.0.193', 8123))
        _SOURCE_IP = s.getsockname()[0]
        s.close()
        log.info(f"Source IP para HA: {_SOURCE_IP}")
    except Exception:
        _SOURCE_IP = '192.168.0.100'
    return _SOURCE_IP

class BoundHTTPConnection(HTTPConnection):
    """HTTPConnection que hace bind a una IP source específica."""
    def connect(self):
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_STREAM)
        self.sock.settimeout(self.timeout)
        self.sock.bind((_detect_source_ip(), 0))
        self.sock.connect((self.host, self.port))
        if self._tunnel_host:
            self._tunnel()

def ha_post_state(entity_id, value, attrs=None, friendly_name=None):
    """Publica un estado via REST API de HA usando curl (Python socket tiene problemas de ruta)."""
    body = {'state': f'{value:.2f}' if isinstance(value, float) else str(value)}
    if attrs:
        body['attributes'] = attrs
    if friendly_name:
        if 'attributes' not in body:
            body['attributes'] = {}
        body['attributes']['friendly_name'] = friendly_name
    data = json.dumps(body)

    import subprocess
    try:
        r = subprocess.run(
            ['curl', '-s', '-m', '8', '--interface', '192.168.0.100', '-X', 'POST',
             '-H', f'Authorization: Bearer {HA_TOKEN}',
             '-H', 'Content-Type: application/json',
             '-d', data,
             f'{HA_URL}/api/states/{entity_id}'],
            capture_output=True, text=True, timeout=10)
        if r.returncode == 0:
            return True
        log.error(f"HA API curl error {entity_id}: exit={r.returncode}")
        return False
    except Exception as e:
        log.error(f"HA API error {entity_id}: {e}")
        return False

def ha_post_state_async(entity_id, value, attrs=None, friendly_name=None):
    """Wrapper async para no bloquear el bucle serial."""
    _executor.submit(ha_post_state, entity_id, value, attrs, friendly_name)


# ─── Main loop ────────────────────────────────────────────────
running = True

def signal_handler(sig, frame):
    global running
    running = False
    log.info("Deteniendo daemon...")

def open_serial():
    for attempt in range(10):
        try:
            ser = serial.Serial(PORT, BAUD, timeout=0.5)
            return ser
        except serial.SerialException as e:
            log.warning(f"Abriendo {PORT} (intento {attempt+1}): {e}")
            time.sleep(2)
    return None

def main():
    global running, HA_URL, HA_TOKEN, VOLTAGE, POLL_INTERVAL
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    parser = argparse.ArgumentParser(description='Efergy E2 → HA REST API daemon')
    parser.add_argument('--port', default=PORT)
    parser.add_argument('--ha-url', default=HA_URL)
    parser.add_argument('--ha-token', default=HA_TOKEN)
    parser.add_argument('--voltage', type=float, default=VOLTAGE)
    parser.add_argument('--poll-interval', type=float, default=POLL_INTERVAL)
    parser.add_argument('--debug', action='store_true')
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    HA_URL = args.ha_url
    HA_TOKEN = args.ha_token
    VOLTAGE = args.voltage
    POLL_INTERVAL = args.poll_interval
    port = args.port

    if not HA_TOKEN:
        log.error("Falta HA_TOKEN. Crea un Long-Lived Access Token en HA y pasa --ha-token=xxx")
        sys.exit(1)

    log.info(f"Efergy E2 HA daemon | puerto={port} HA={HA_URL}")
    log.info(f"Voltaje={VOLTAGE}V | poll={POLL_INTERVAL}s | keepalive={KEEPALIVE_INTERVAL}s")

    ser = None
    last_keepalive = 0
    last_poll = 0
    last_power = None

    while running:
        now = time.time()

        # Abrir puerto si necesario
        if ser is None:
            ser = open_serial()
            if ser is None:
                time.sleep(5)
                continue
            time.sleep(0.5)
            dev_id = do_probe(ser)
            if dev_id is None:
                log.error("Probe fallo, reintentando...")
                ser.close()
                ser = None
                time.sleep(3)
                continue
            last_keepalive = now

        # Keep-alive
        if now - last_keepalive >= KEEPALIVE_INTERVAL:
            try:
                keepalive(ser)
                last_keepalive = now
                log.debug("Keep-alive enviado")
            except serial.SerialException as e:
                log.error(f"Keep-alive fallo: {e}")
                ser.close()
                ser = None
                continue

        # Poll datos (cada 30s - los datos horarios no cambian mas rapido)
        if now - last_poll >= 30.0:
            try:
                records = read_hourly(ser)
                if records:
                    # Ultimo slot con datos = consumo actual
                    current_power = None
                    current_A = None
                    for r in reversed(records):
                        if r['power_W'] is not None:
                            current_power = r['power_W']
                            current_A = r['current_A']
                            break

                    if current_power is not None:
                        # Publicar a HA (solo 2 POST por ciclo)
                        ha_ok = ha_post_state('sensor.efergy_e2_power', current_power,
                            {'unit_of_measurement': 'W', 'device_class': 'power',
                             'state_class': 'measurement', 'friendly_name': 'Efergy Potencia Instantánea',
                             'current_A': round(current_A, 3),
                             'voltage': VOLTAGE})
                        valid = [r for r in records if r['power_W'] is not None]
                        if valid:
                            avg = sum(r['power_W'] for r in valid) / len(valid)
                            mx = max(r['power_W'] for r in valid)
                            mn = min(r['power_W'] for r in valid)
                            hourly = {f'h{r["hour"]:02d}': r['power_W'] for r in valid}
                            ha_post_state('sensor.efergy_e2_daily', avg,
                                {'unit_of_measurement': 'W', 'device_class': 'power',
                                 'friendly_name': 'Efergy Consumo Diario',
                                 'max_W': round(mx, 1), 'min_W': round(mn, 1),
                                 'hourly': hourly})
                        log.info(f"HA publicado: {current_power:.1f}W ({current_A:.3f}A) ok={ha_ok}")
                        last_power = current_power

                last_poll = now
            except serial.SerialException as e:
                log.error(f"Poll fallo: {e}")
                ser.close()
                ser = None
                continue
            except Exception as e:
                log.error(f"Error inesperado: {e}")

        time.sleep(0.5)

    if ser:
        ser.close()
    log.info("Daemon detenido")

if __name__ == '__main__':
    main()