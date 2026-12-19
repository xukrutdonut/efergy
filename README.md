# Efergy E2 Classic - Lector USB + Home Assistant

Ingenieria inversa del protocolo USB-serie del medidor de consumo electrico
Efergy E2 Classic. Lee datos en tiempo real via USB (FTDI FT232R) y los
publica en Home Assistant via REST API.

## Estado: FUNCIONAL Y VALIDADO CON HARDWARE

- Protocolo USB descifrado del firmware PIC16F1939
- Baudrate confirmado: 38400 8N1
- Lectura de consumo en tiempo real validada (235.7W / 1.025A)
- Daemon REST API para Home Assistant funcional
- Keep-alive USB cada 10s mantiene el dispositivo activo **indefinidamente** (verificado >1h32min de uptime continuo, 2026-12-19)
- **Mecanismo de wake del firmware completamente documentado** (latch RC2/mem_146/mem_135) — ver `FIRMWARE_ANALISIS_COMPLETO.md`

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

**Importante:** los comandos los procesa la ISR del PIC directamente (gateada por
`mem_3b == 0x22`). Tabla completa extraída del dispatch `loop_00c6` en
`FIRMWARE_ANALISIS_COMPLETO.md` §2.

| Comando | Param | Funcion | Respuesta |
|---------|-------|---------|-----------|
| 0x00 | — | Link test | 45 4C 00 62 (4B) |
| 0x01 | 0x00 | Probe | 45 4C 01 A5/A6 (4B, device ID) |
| 0x03 | offset | Leer EEPROM historico | 24 records x 3 bytes |
| 0x04 | 0x01 | ⚠ NO es keep-alive: pone mem_135=1 → **dispara el sueño** (sesión muerta en ~15s) | — |
| 0x08 | 0x00 | Get date/time | 45 4C 08 00 + 5 bytes (year, month, day, hour, min) |
| 0x0F | — | Instant power | 9 bytes |
| 0xF0 | 0x00 | Instant power start | Echo/preparacion |

### Formato EEPROM historico

24 records de 3 bytes: `[ADC_high][ADC_low][exp_signed]`

- Exponente con signo: 0xFF=-1, 0x01=+1, 0x02=+2
- `current_A = (ADC_high << 8 | ADC_low) / (1 << (15 - exp))`
- `power_W = current_A * voltage` (230V por defecto)

### Keep-alive y sueño del dispositivo (CORREGIDO 2026-12-19)

- El probe (0x01) cada 10s mantiene la sesion activa **indefinidamente**
  (verificado >1h32min sin re-plug). NO hace falta nada más.
- El comando 0x04/0x01 NO es un keep-alive: en el firmware ejecuta
  `mem_135 = 1`, y la siguiente iteracion del bucle principal lo lleva a 0,
  disparando el bloque de apagado de serie (latch `mem_146 = 1`). Es un
  comando "dormirse ahora".
- Sin polling, el E2 se duerme tras un tiempo de inactividad (~4-5 min).
- Si el dispositivo se duerme, **el unico wake es desenchufar y reenchufar
  el USB fisicamente**: el latch `mem_146` solo se limpia con RC2 a nivel bajo
  (deteccion de USB). Ningun comando serie, DTR, RTS ni BREAK lo despierta
  (verificado empíricamente y explicado a nivel de firmware en
  `FIRMWARE_ANALISIS_COMPLETO.md` §3).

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
efergy_e2_ha.py             - Daemon REST API para Home Assistant (version 2026-12-19)
efergy_e2_reader.py          - Lector standalone (probe/live/history/scan/all)
FIRMWARE_ANALISIS_COMPLETO.md - Analisis completo del firmware: wake latch, tabla ISR, correcciones
PROTOCOLO_FIRMWARE.md        - Analisis del firmware PIC16F1939 (version anterior)
efergy-e2-ha.service         - Servicio systemd
run_efergy.sh                - Arranque del daemon (nohup)
test_keepalive.py            - Experimentos de keep-alive (demostracion 0x04/0x01 = sleep)
ftdi_cbus.py                 - Intento de wake via pines CBUS del FT232R (no funciono)
efergy_watch.py              - Watchdog de sesion serie
efergy_idle_test.py          - Test de inactividad controlada
```

## Notas importantes

1. NO escanear los 256 comandos: mata el dispositivo (requiere re-enchufe fisico).
   Ahora sabemos por que: comandos como 0x04/0x01 disparan el latch de sueño.
2. El daemon usa la REST API de HA directamente (token por argumento o fichero).
3. HA Container sin Supervisor: REST API directo (no MQTT, no HACS, no add-ons).
4. Si el dispositivo se duerme: desenchufar y reenchufar USB, luego arrancar daemon.
   Es el UNICO metodo de wake conocido (latch de hardware, ver §3 del analisis).
5. Con el daemon corriendo (probe cada 10s), el E2 NO se duerme — uptime
   infinito verificado.

## Fuentes

- Firmware dump + disassembly: https://github.com/iduno/efergy-e2-classic
- Decoder RTL-SDR: https://github.com/merbanan/rtl_433
- Decoder Arduino: https://github.com/micooke/efergy
- Decoder original: https://github.com/magellannh/RPI_Efergy