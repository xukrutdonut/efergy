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
    # El probe (0x01) cada ~10s mantiene activo el modo USB.
    # (0x04/0x01 mató la sesión a los ~15s: NO enviarlo)
    send_cmd(ser, CMD_PROBE, 0x00, timeout=0.4, max_bytes=4)

def decode_current(adc_high, adc_low, exp_byte):
    if adc_high == 0 and adc_low == 0:
        return None
    adc = (adc_high << 8) | adc_low
    exp = exp_byte if exp_byte < 0x80 else exp_byte - 0x100
    if 15 - exp < 0:
        return None
    return adc / (1 << (15 - exp))

def read_instant(ser):
    """Potencia instantanea real via cmd 0x07 (W = ADC/32).

    Validado 28-dic-2026: ADC 0x528F=21135 -> 660.5 W, coincide con el lector
    Efergy (0.660 kW) con el aire acondicionado enchufado. El tercer byte
    (0x09) se registra sin usar por si hace falta calibrar despues.
    """
    try:
        ser.reset_input_buffer()
        ser.write(bytes([0x45, 0x4C, 0x07, 0x00]))
        ser.flush()
        time.sleep(0.5)
        r = ser.read(16)
    except (serial.SerialException, OSError):
        return None
    if len(r) >= 7 and r[0] == 0x45 and r[1] == 0x4C and r[2] == 0x07:
        adc = (r[4] << 8) | r[5]
        return adc / 32.0
    return None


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
from concurrent.futures import ThreadPoolExecutor

_executor = ThreadPoolExecutor(max_workers=4)

def ha_post_state(entity_id, value, attrs=None, friendly_name=None):
    """Publica un estado via REST API de HA usando urllib nativo."""
    body = {'state': f'{value:.2f}' if isinstance(value, float) else str(value)}
    if attrs:
        body['attributes'] = attrs
    if friendly_name:
        if 'attributes' not in body:
            body['attributes'] = {}
        body['attributes']['friendly_name'] = friendly_name
    data = json.dumps(body).encode('utf-8')
    try:
        req = urllib.request.Request(
            f'{HA_URL}/api/states/{entity_id}',
            data=data,
            headers={
                'Authorization': f'Bearer {HA_TOKEN}',
                'Content-Type': 'application/json',
            },
            method='POST')
        with urllib.request.urlopen(req, timeout=8) as resp:
            if resp.status in (200, 201):
                return True
            log.error(f"HA API {entity_id}: HTTP {resp.status}")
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


def usb_power_cycle():
    """Reinicio electrico del puerto USB del FTDI via sysfs (unbind/bind).

    El E2 se queda colgado del bus y solo revive con un corte de VBUS real;
    unbind/bind del dispositivo FTDI (0403:6001) lo consigue sin manos.
    Requiere sudo sin contrasena (DietPi en la RPi3b-4).
    """
    import glob, subprocess
    for dev in glob.glob('/sys/bus/usb/devices/*'):
        try:
            vid = open(dev + '/idVendor').read().strip()
            pid = open(dev + '/idProduct').read().strip()
        except OSError:
            continue
        if vid == '0403' and pid == '6001':
            name = dev.rstrip('/').split('/')[-1]
            for op in ('unbind', 'bind'):
                try:
                    subprocess.run(
                        ['sudo', '-n', 'tee', f'/sys/bus/usb/drivers/usb/{op}'],
                        input=name.encode(), timeout=5,
                        stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
                except Exception as e:
                    log.warning(f"usb_power_cycle {op} {name}: {e}")
                time.sleep(1.5)
            log.info(f"Puerto USB {name} reiniciado (unbind/bind)")
            return
    log.warning("usb_power_cycle: FTDI 0403:6001 no encontrado en sysfs")

def main():
    global running, HA_URL, HA_TOKEN, VOLTAGE, POLL_INTERVAL, PORT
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
    PORT = args.port

    if not HA_TOKEN:
        log.error("Falta HA_TOKEN. Crea un Long-Lived Access Token en HA y pasa --ha-token=xxx")
        sys.exit(1)

    log.info(f"Efergy E2 HA daemon | puerto={PORT} HA={HA_URL}")
    log.info(f"Voltaje={VOLTAGE}V | poll={POLL_INTERVAL}s | keepalive={KEEPALIVE_INTERVAL}s")

    ser = None
    last_keepalive = 0
    last_poll = 0
    miss_count = 0
    last_power = None
    probe_fails = 0
    USB_CYCLE_AFTER = 15  # tras ~45s de probes fallidos: reinicio electrico del puerto USB

    while running:
        now = time.time()

        # Abrir puerto si necesario
        if ser is None:
            ser = open_serial()
            if ser is None:
                time.sleep(5)
                continue
            time.sleep(0.5)
            try:
                dev_id = do_probe(ser)
            except (serial.SerialException, OSError) as e:
                log.warning(f"Probe/disconnect: {e}")
                try:
                    ser.close()
                except OSError:
                    pass
                ser = None
                time.sleep(2)
                continue
            if dev_id is None:
                probe_fails += 1
                log.error(f"Probe fallo ({probe_fails}), reintentando...")
                ser.close()
                ser = None
                if probe_fails >= USB_CYCLE_AFTER:
                    log.error("Probe fallido repetidamente: reinicio electrico del puerto USB")
                    usb_power_cycle()
                    probe_fails = 0
                time.sleep(3)
                continue
            probe_fails = 0
            last_keepalive = now

        # Keep-alive
        if now - last_keepalive >= KEEPALIVE_INTERVAL:
            try:
                keepalive(ser)
                last_keepalive = now
                log.debug("Keep-alive enviado")
            except (serial.SerialException, OSError) as e:
                log.error(f"Keep-alive fallo: {e}")
                try:
                    ser.close()
                except OSError:
                    pass
                ser = None
                continue

        # Poll datos (cada 15s - los datos horarios no cambian mas rapido)
        if now - last_poll >= 15.0:
            try:
                inst_w = read_instant(ser)
                if inst_w is not None:
                    ha_post_state_async('sensor.efergy_e2_power_instant', inst_w,
                        {'unit_of_measurement': 'W', 'device_class': 'power',
                         'state_class': 'measurement',
                         'friendly_name': 'Efergy Potencia Instantánea Real'})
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
                    miss_count = 0
                else:
                    miss_count += 1
                    log.warning(f"Sin datos de E2 (miss {miss_count}/3)")
                    if miss_count >= 3:
                        log.error("E2 sin respuesta; cerrando puerto y reintentando")
                        ser.close()
                        ser = None
                        last_poll = 0
                        time.sleep(2)
                        continue

                last_poll = now
            except (serial.SerialException, OSError) as e:
                log.error(f"Poll fallo: {e}")
                try:
                    ser.close()
                except OSError:
                    pass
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