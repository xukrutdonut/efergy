# Efergy E2 Classic - Lector USB + Home Assistant

Ingenieria inversa del protocolo USB-serie del medidor de consumo electrico
Efergy E2 Classic. Lee datos en tiempo real via USB (FTDI FT232R) y los
publica en Home Assistant via REST API.

## Estado: FUNCIONAL Y VALIDADO CON HARDWARE

- Protocolo USB descifrado del firmware PIC16F1939
- Baudrate confirmado: 38400 8N1
- Lectura de consumo en tiempo real validada (235.7W / 1.025A)
- Daemon REST API para Home Assistant funcional
- Keep-alive USB cada 10s mantiene el dispositivo activo

## Hardware

- Efergy E2 Classic (TX + sensor amperimetrico)
- Cable USB con chip FTDI FT232R (0403:6001)
- PIC16F1939 + REF4066BT bilateral switch
- Protocolo: USB-serie a 38400 baud, framing "EL" (0x45 0x4C)

## Requisitos

```bash
pip install pyserial
```

Usuario en grupo dialout:
```bash
sudo usermod -aG dialout $USER
# cerrar sesion y reabrir
```

Regla udev para symlink estable (ajustar serial):
```
SUBSYSTEM=="tty", ATTRS{idVendor}=="0403", ATTRS{idProduct}=="6001", ATTRS{serial}=="A100eEop", SYMLINK+="efergy-e2", MODE="0666"
```

## Protocolo USB descubierto

Framing: `[0x45][0x4C][cmd][param]` ("EL")

| Comando | Param | Funcion | Respuesta |
|---------|-------|---------|-----------|
| 0x01 | 0x00 | Probe | 45 4C 01 A5 (4B, device ID=0xA5) |
| 0x03 | offset | Leer EEPROM historico | 24 records x 3 bytes |
| 0x04 | 0x01 | Keep-alive | Echo (mantiene modo USB activo) |
| 0x08 | 0x00 | Get date/time | 5 bytes (year, month, day, hour, min) |
| 0xF0 | 0x00 | Instant power start | Echo/preparacion |

### Formato EEPROM historico

24 records de 3 bytes: `[ADC_high][ADC_low][exp_signed]`

- Exponente con signo: 0xFF=-1, 0x01=+1, 0x02=+2
- `current_A = (ADC_high << 8 | ADC_low) / (1 << (15 - exp))`
- `power_W = current_A * voltage` (230V por defecto)

### Keep-alive

El E2 decae del modo USB tras ~60s de inactividad. El probe (0x01)
cada 10s mantiene la sesion activa. Si el dispositivo se duerme,
hay que desenchufar y reenchufar el USB fisicamente.

## Uso

### Lector standalone

```bash
# Probe
python3 efergy_e2_reader.py probe

# Lectura en vivo
python3 efergy_e2_reader.py live

# Historico EEPROM
python3 efergy_e2_reader.py history

# Scan EEPROM completo
python3 efergy_e2_reader.py scan

# Todos los modos
python3 efergy_e2_reader.py all

# Debug (ver TX/RX)
python3 efergy_e2_reader.py --debug

# Otro puerto o voltaje
python3 efergy_e2_reader.py --port /dev/ttyUSB1 --voltage 230
```

### Daemon Home Assistant

```bash
python3 efergy_e2_ha.py --ha-url http://192.168.0.193:8123 --ha-token TOKEN --voltage 230 --debug
```

Sensores publicados:
- `sensor.efergy_e2_power`: potencia instantanea (W), con current_A y voltage como atributos
- `sensor.efergy_e2_daily`: promedio diario (W), con max/min y historico horario h00-h23

### Servicio systemd

```bash
sudo cp efergy-e2-ha.service /etc/systemd/system/
sudo systemctl daemon-reload
sudo systemctl enable efergy-e2-ha
sudo systemctl start efergy-e2-ha
```

## Estructura del repo

```
efergy_e2_ha.py             - Daemon REST API para Home Assistant
efergy_e2_reader.py          - Lector standalone (probe/live/history/scan/all)
PROTOCOLO_FIRMWARE.md        - Analisis del firmware PIC16F1939
efergy-e2-ha.service         - Servicio systemd
```

## Notas importantes

1. NO escanear los 256 comandos: mata el dispositivo (requiere re-enchufe fisico).
2. El daemon usa curl con --interface para evitar problemas de ruta en Python.
3. HA Container sin Supervisor: REST API directo (no MQTT, no HACS, no add-ons).
4. Si el dispositivo se duerme: desenchufar y reenchufar USB, luego arrancar daemon.

## Fuentes

- Firmware dump + disassembly: https://github.com/iduno/efergy-e2-classic
- Decoder RTL-SDR: https://github.com/merbanan/rtl_433
- Decoder Arduino: https://github.com/micooke/efergy
- Decoder original: https://github.com/magellannh/RPI_Efergy