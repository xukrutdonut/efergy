#!/usr/bin/env python3
"""
Efergy E2 Classic → MQTT daemon for Home Assistant.

Mantiene el modo USB activo con keep-alive cada 10s (el PIC desconecta
a los 60s de inactividad). Publica datos via MQTT con HA auto-discovery.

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
from datetime import datetime

try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("ERROR: pip3 install paho-mqtt")
    sys.exit(1)

# ─── Config ───────────────────────────────────────────────────
PORT = os.environ.get('EFERGY_PORT', '/dev/efergy-e2')
BAUD = 38400
VOLTAGE = float(os.environ.get('EFERGY_VOLTAGE', '230'))
MQTT_HOST = os.environ.get('MQTT_HOST', '192.168.0.193')
MQTT_PORT = int(os.environ.get('MQTT_PORT', '1883'))
MQTT_USER = os.environ.get('MQTT_USER', '')
MQTT_PASS = os.environ.get('MQTT_PASS', '')
MQTT_PREFIX = os.environ.get('MQTT_PREFIX', 'efergy_e2')
POLL_INTERVAL = float(os.environ.get('EFERGY_POLL_INTERVAL', '5'))   # s entre lecturas
KEEPALIVE_INTERVAL = float(os.environ.get('EFERGY_KEEPALIVE', '10')) # s entre keep-alives

EL_HEADER = b'\x45\x4C'
CMD_PROBE       = 0x01
CMD_DATA_OFFSET = 0x03
CMD_CONFIG      = 0x04  # keep-alive
CMD_GET_DATETIME = 0x08
CMD_INSTANT_PWR  = 0xF0

DEVICE_IDS = {0xA5: 'E2 Classic', 0xA6: 'E2 Pro', 0xA7: 'Elite Classic'}

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s [%(levelname)s] %(message)s',
)
log = logging.getLogger('efergy-mqtt')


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
    """Resetea el timer USB del PIC (mem_3b) enviando cmd 0x04 param=0x01"""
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
    """Lee 24 registros horarios (cmd 0x03 offset 0)"""
    resp = send_cmd(ser, CMD_DATA_OFFSET, 0x00, timeout=2.0, max_bytes=80)
    if not resp or len(resp) < 8:
        return None
    # resp = 45 4C 03 00 [72 bytes data]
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


# ─── MQTT ─────────────────────────────────────────────────────
def mqtt_connect():
    client = mqtt.Client(
        mqtt.CallbackAPIVersion.VERSION2,
        client_id='efergy_e2_daemon',
    )
    if MQTT_USER:
        client.username_pw_set(MQTT_USER, MQTT_PASS)
    client.reconnect_delay_set(min_delay=5, max_delay=60)
    client.connect(MQTT_HOST, MQTT_PORT, keepalive=30)
    client.loop_start()
    return client

def publish_discovery(client):
    """Publica MQTT auto-discovery para HA — sensores aparecen solos."""
    base = f"homeassistant/sensor/{MQTT_PREFIX}"

    sensors = [
        ('power', 'Potencia Instantánea', 'power', 'W',
         'mdi:flash', 'measurement', None),
        ('current', 'Corriente Instantánea', 'current', 'A',
         'mdi:current-ac', 'measurement', None),
        ('voltage', 'Voltaje', 'voltage', 'V',
         'mdi:sine-wave', 'measurement', None),
        ('daily_avg', 'Consumo Medio Hoy', 'power', 'W',
         'mdi:flash-outline', 'measurement', 'today'),
        ('daily_max', 'Pico Hoy', 'power', 'W',
         'mdi:flash', 'measurement', 'today'),
        ('daily_min', 'Mínimo Hoy', 'power', 'W',
         'mdi:flash-off', 'measurement', 'today'),
        ('hourly_00', 'Hora 00', 'power', 'W',
         'mdi:clock-time-zero', 'measurement', None),
        ('hourly_01', 'Hora 01', 'power', 'W',
         'mdi:clock-time-one', 'measurement', None),
        ('hourly_02', 'Hora 02', 'power', 'W',
         'mdi:clock-time-two', 'measurement', None),
        ('hourly_03', 'Hora 03', 'power', 'W',
         'mdi:clock-time-three', 'measurement', None),
        ('hourly_04', 'Hora 04', 'power', 'W',
         'mdi:clock-time-four', 'measurement', None),
        ('hourly_05', 'Hora 05', 'power', 'W',
         'mdi:clock-time-five', 'measurement', None),
        ('hourly_06', 'Hora 06', 'power', 'W',
         'mdi:clock-time-six', 'measurement', None),
        ('hourly_07', 'Hora 07', 'power', 'W',
         'mdi:clock-time-seven', 'measurement', None),
        ('hourly_08', 'Hora 08', 'power', 'W',
         'mdi:clock-time-eight', 'measurement', None),
        ('hourly_09', 'Hora 09', 'power', 'W',
         'mdi:clock-time-nine', 'measurement', None),
        ('hourly_10', 'Hora 10', 'power', 'W',
         'mdi:clock-time-ten', 'measurement', None),
        ('hourly_11', 'Hora 11', 'power', 'W',
         'mdi:clock-time-eleven', 'measurement', None),
        ('hourly_12', 'Hora 12', 'power', 'W',
         'mdi:clock-time-twelve', 'measurement', None),
        ('hourly_13', 'Hora 13', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_14', 'Hora 14', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_15', 'Hora 15', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_16', 'Hora 16', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_17', 'Hora 17', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_18', 'Hora 18', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_19', 'Hora 19', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_20', 'Hora 20', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_21', 'Hora 21', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_22', 'Hora 22', 'power', 'W',
         'mdi:clock', 'measurement', None),
        ('hourly_23', 'Hora 23', 'power', 'W',
         'mdi:clock', 'measurement', None),
    ]

    for sid, name, dev_class, unit, icon, state_class, entity_cat in sensors:
        cfg = {
            'name': name,
            'state_topic': f'{MQTT_PREFIX}/state/{sid}',
            'unit_of_measurement': unit,
            'device_class': dev_class,
            'state_class': state_class,
            'icon': icon,
            'unique_id': f'{MQTT_PREFIX}_{sid}',
            'device': {
                'identifiers': [MQTT_PREFIX],
                'name': 'Efergy E2 Classic',
                'manufacturer': 'Efergy',
                'model': 'E2 Classic',
                'sw_version': '1.0',
            },
        }
        if entity_cat:
            cfg['entity_category'] = entity_cat
        client.publish(f'{base}_{sid}/config', json.dumps(cfg), retain=True)
        log.debug(f"Discovery: {sid}")

    log.info(f"MQTT discovery publicado: {len(sensors)} sensores")

def publish_state(client, sid, value):
    if value is not None:
        topic = f'{MQTT_PREFIX}/state/{sid}'
        client.publish(topic, f'{value:.2f}', retain=False)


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
    global running
    signal.signal(signal.SIGTERM, signal_handler)
    signal.signal(signal.SIGINT, signal_handler)

    parser = argparse.ArgumentParser(description='Efergy E2 → MQTT daemon')
    parser.add_argument('--port', default=PORT)
    parser.add_argument('--mqtt-host', default=MQTT_HOST)
    parser.add_argument('--mqtt-port', type=int, default=MQTT_PORT)
    parser.add_argument('--mqtt-user', default=MQTT_USER)
    parser.add_argument('--mqtt-pass', default=MQTT_PASS)
    parser.add_argument('--voltage', type=float, default=VOLTAGE)
    parser.add_argument('--poll-interval', type=float, default=POLL_INTERVAL)
    parser.add_argument('--debug', action='store_true')
    args = parser.parse_args()

    if args.debug:
        logging.getLogger().setLevel(logging.DEBUG)

    global MQTT_HOST, MQTT_PORT, MQTT_USER, MQTT_PASS, VOLTAGE, POLL_INTERVAL
    MQTT_HOST = args.mqtt_host
    MQTT_PORT = args.mqtt_port
    MQTT_USER = args.mqtt_user
    MQTT_PASS = args.mqtt_pass
    VOLTAGE = args.voltage
    POLL_INTERVAL = args.poll_interval
    port = args.port

    log.info(f"Efergy E2 MQTT daemon | puerto={port} mqtt={MQTT_HOST}:{MQTT_PORT}")
    log.info(f"Voltaje={VOLTAGE}V | poll={POLL_INTERVAL}s | keepalive={KEEPALIVE_INTERVAL}s")

    # MQTT
    client = mqtt_connect()
    time.sleep(1)
    publish_discovery(client)

    # Serial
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

        # Keep-alive cada KEEPALIVE_INTERVAL segundos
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

        # Poll datos cada POLL_INTERVAL segundos
        if now - last_poll >= POLL_INTERVAL:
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
                        # Publicar instantaneo
                        publish_state(client, 'power', current_power)
                        publish_state(client, 'current', current_A)
                        publish_state(client, 'voltage', VOLTAGE)

                        # Publicar historico horario
                        valid = [r for r in records if r['power_W'] is not None]
                        if valid:
                            avg = sum(r['power_W'] for r in valid) / len(valid)
                            mx = max(r['power_W'] for r in valid)
                            mn = min(r['power_W'] for r in valid)
                            publish_state(client, 'daily_avg', avg)
                            publish_state(client, 'daily_max', mx)
                            publish_state(client, 'daily_min', mn)

                        for r in records:
                            sid = f"hourly_{r['hour']:02d}"
                            publish_state(client, sid, r['power_W'])

                        if current_power != last_power:
                            log.info(f"Potencia: {current_power:.1f}W ({current_A:.3f}A)")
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

    # Cleanup
    if ser:
        ser.close()
    client.loop_stop()
    client.disconnect()
    log.info("Daemon detenido")

if __name__ == '__main__':
    main()