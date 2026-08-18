# Efergy E2 Classic - Lector USB Linux

Ingenieria inversa del protocolo USB del medidor de consumo electrico 
Efergy E2 Classic. Lee datos de consumo en tiempo real via el puerto 
serie USB (FTDI FT232 / SIL 2104).

## Estado

- **Protocolo descifrado** del firmware del PIC16F1939
- **Baudrate confirmado**: 19200 8N1
- **Framing**: comandos "EL" (0x45 0x4C + cmd + param)
- **Lector Python funcional** con keepalive y auto-reconexion
- **Pendiente**: validacion empirica con hardware real

## Requisitos

```bash
pip install pyserial
```

El usuario debe estar en el grupo `dialout` o tener acceso a `/dev/ttyUSB0`:

```bash
sudo usermod -aG dialout $USER
# cerrar sesion y reabrir
```

## Uso

```bash
# Monitor de consumo en tiempo real
python3 efergy_e2_reader.py

# Escanear todos los comandos (depuracion)
python3 efergy_e2_reader.py --scan

# Escucha pasiva (sniff sin enviar comandos)
python3 efergy_e2_reader.py --raw

# Con debug (ver TX/RX)
python3 efergy_e2_reader.py --debug

# Otro puerto o voltaje
python3 efergy_e2_reader.py /dev/ttyUSB1 -v 230

# Monitor durante 60 segundos
python3 efergy_e2_reader.py -t 60
```

## Protocolo descubierto

Ver `PROTOCOLO_FIRMWARE.md` para el analisis completo del firmware.

### Resumen

```
Comando:  [0x45][0x4C][cmd][param]   (framing "EL")
Respuesta: [0x45][0x4C][cmd][param][d1][d2][d3][d4][d5]

Comando 0x00 param 0x0F: datos instantaneos (9 bytes respuesta)
Comando 0x01: leer almacenado
Comando 0x07: leer configuracion
```

### Notas importantes

1. **El E2 decae del modo USB** tras un periodo de inactividad. 
   El lector envia keepalive cada 3 segundos.

2. El comando `0xA5` del software oficial eLink era un probe del 
   chip FTDI, NO del PIC. El PIC espera framing "EL".

3. Los datos de consumo se mapean desde el paquete de radio 433MHz 
   (8 bytes) a 5 bytes internos (mem_35..39). La formula de calculo 
   viene de rtl_433: `current = ADC / 2^(15-exponent)`.

## Estructura del repo

```
efergy_e2_reader.py        - Lector principal (nuevo)
PROTOCOLO_FIRMWARE.md      - Analisis del firmware PIC (nuevo)
efergy_e2_protocol.md      - Info de protocolo (anterior)
DESCUBRIMIENTO_PROTOCOLO.md - Descubrimiento del 0xA5 (anterior)
SOLUCION_FINAL.md          - Guia anterior
efergy_reader_final.py     - Lector anterior (0xA5, obsoleto)
efergy_e2_advanced.py      - Tester avanzado anterior
efergy_interactive.py      - Herramienta interactiva anterior
```

## Fuentes

- Firmware dump + disassembly: https://github.com/iduno/efergy-e2-classic
- Decoder RTL-SDR: https://github.com/merbanan/rtl_433
- Decoder Arduino: https://github.com/micooke/efergy
- Decoder original: https://github.com/magellannh/RPI_Efergy