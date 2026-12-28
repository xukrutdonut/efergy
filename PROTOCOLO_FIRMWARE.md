# PROTOCOLO USB DEL EFERGY E2 CLASSIC

## Descubrimiento: 18 Agosto 2026

## Metodo

Analisis del firmware del PIC16F1939 extraido del proyecto 
https://github.com/iduno/efergy-e2-classic que contiene:
- `firmware_dump/e2_classic.hex` - dump del firmware
- `assembly/efergy.asm` - disassembly comentado
- `pic16f1_disassembler/unPIC.pl` - herramienta usada

Combinado con el decoder de radio de rtl_433:
- `src/devices/efergy_e2_classic.c` - formato del paquete RF

## Hardware del receptor E2 Classic

| Componente | Funcion |
|---|---|
| PIC16F1939 | Microcontrolador principal |
| HT1620 | Driver LCD |
| A72C01AUF | Receptor radio 433MHz |
| SIL 2104 F1XSH 1317 | USB-to-Serial (FTDI compatible) |
| REF4066BT | Switch bilateral USB <-> PIC |
| 24LC512 | EEPROM 512KB (historico) |

## Configuracion UART (del firmware)

```
RCSTA = 0x90  (SPEN=1, CREN=1)
TXSTA = 0x04  (BRGH=1, TXEN se activa dinamicamente)
BAUDCON.BRG16 = 0  (8-bit baudrate generator)
SPBRGL = 0x0C (12)
```

Con Fosc = 4MHz:
```
Baudrate = Fosc / (16 * (SPBRGL + 1))
         = 4000000 / (16 * 13)
         = 19230 baud  (~19200)
```

**Baudrate confirmado: 19200, 8N1**

## Arquitectura del protocolo serie

### Maquina de estados del PIC

El PIC usa `mem_3b` como variable de estado:

| Valor | Estado | Descripcion |
|---|---|---|
| 0x00-0x01 | Normal | Funcionamiento autónomo (display + radio) |
| 0x22 | Modo USB | Recibe comandos serie del PC |
| 0x3C | Timeout USB | Saliendo del modo USB |
| 0x04 | Radio activo | Procesando datos de radio |
| 0x07 | Inicial | |
| 0x19 | Grabando EEPROM | Escribiendo historico |

### Entrada al modo USB

Cuando se conecta el cable USB, el PIC detecta la conexion y entra en 
modo USB (`mem_3b = 0x22`). Esto:

1. Desactiva el receptor de radio (`radio_disable2`)
2. Activa la UART en modo recepcion (`init_serial`: TXEN=1, CREN=1)
3. Muestra "USB" en la pantalla
4. Espera comandos del PC

**IMPORTANTE: El dispositivo decae del modo USB tras un periodo de 
inactividad.** La rutina `disable_serial` desactiva la UART y vuelve 
al modo normal. Es necesario enviar comandos periodicamente 
(keepalive) para mantenerlo en modo USB.

### Framing de comandos

Todos los comandos del PC al PIC usan el framing "EL":

```
Byte 0: 0x45 ('E')
Byte 1: 0x4C ('L')
Byte 2: comando
Byte 3: parametro
```

El PIC acumula los bytes recibidos en `serial_buffer0..3` usando 
`serial_count` como indice. Solo procesa el comando cuando 
`serial_buffer0 == 0x45` y `serial_buffer1 == 0x4C`.

### Tabla de comandos (del disassembly)

| CMD | Param | Funcion | Respuesta |
|---|---|---|---|
| 0x00 | 0x00 | Init / eco | 6 bytes: [45 4C 00 00 xx xx] |
| 0x00 | 0x0F | Solicita datos instantaneos | 9 bytes (ver abajo) |
| 0x01 | 0x00 | Leer almacenado | 6+ bytes |
| 0x02 | 0x00 | Leer con offset | 6+ bytes |
| 0x07 | 0x00 | Leer configuracion | variable |
| 0x08 | 0x00 | (via sub_2000) | 6 bytes: [45 4C cmd param xx xx] |

### Comando 0x00 con param 0x0F - Datos instantaneos

Esta es la rutina `loop_00a4` (linea 245 del disassembly):

```
output0 = (no se usa, se envia vacio)
output1 = 0x45 ('E')
output2 = 0x4C ('L')
output3 = 0x08 (longitud/tipo)
output4 = 0x00
output5 = mem_39  ; dato 1
output6 = mem_38  ; dato 2
output7 = mem_35  ; dato 3
output8 = mem_36  ; dato 4
output9 = mem_37  ; dato 5
mem_16f = 0x01 (envia desde output1, no output0)
```

Respuesta: 9 bytes
```
[0x45] [0x4C] [0x08] [0x00] [mem_39] [mem_38] [mem_35] [mem_36] [mem_37]
```

### Mapeo de mem_35..39

Los datos de radio (8 bytes del transmisor) se procesan y guardan en 
mem_35..39. Del analisis del flujo de datos en el firmware:

```
mem_35 = ID del transmisor (byte alto)
mem_36 = ID del transmisor (byte bajo)
mem_37 = flags (battery, interval, learn)
mem_38 = corriente ADC (byte alto)
mem_39 = corriente ADC (byte bajo)  o  exponente
```

El paquete de radio original (8 bytes, de rtl_433):
```
Byte 0: sync bits (0x00 o 0xFF)
Byte 1-2: Transmitter ID
Byte 3: learn(7) | battery(6) | interval(5:4) | unused(3:0)
Byte 4-5: Current ADC value (big-endian)
Byte 6: Exponent (values ~7..15)
Byte 7: Checksum (sum of bytes 0-6)
```

Formula de calculo (de rtl_433 y EfergyRPI_log.c):
```python
fact = 15 - exponent  # exponent es byte 6
current_adc = (byte4 << 8) | byte5
current_amps = current_adc / (2 ** fact)
power_watts = current_amps * voltage  # 230V Europa, 120V US
```

## Diferencia con el software eLink

El software oficial eLink (ecomm_cxx.exe) usaba el comando `0xA5` como 
probe de inicializacion. Esto se confirmo en los logs de Wine:

```
probe failed: 01
probe successed: a5
connect changed: true
socket : A5
E2.
```

Sin embargo, **0xA5 no aparece en el firmware del PIC**. El comando 
0xA5 es probablemente un probe del chip FTDI (SIL 2104) o un comando 
D2XX/bitbang que activa el switch bilateral REF4066BT para conectar 
el USB al PIC. Una vez activado el switch, el PIC entra en modo USB y 
espera comandos con framing "EL".

## Flujo de comunicacion recomendado

```
1. Abrir puerto serie /dev/ttyUSB0 a 19200 8N1
2. (Opcional) Toggle DTR/RTS para activar el switch bilateral
3. Enviar probe: [45 4C 00 00]
4. Si responde con [45 4C ...], dispositivo en modo USB
5. Enviar comando de datos: [45 4C 00 0F]  (datos instantaneos)
6. Leer 9 bytes de respuesta
7. Parsear mem_35..39 con la formula de rtl_433
8. Keepalive cada 3s: [45 4C 00 00]
9. Si sin respuesta tras 3 intentos, re-probar
```

## Archivos de referencia

- `efergy.asm` - Disassembly del firmware PIC16F1939
  (https://github.com/iduno/efergy-e2-classic)
- `efergy_e2_classic.c` - Decoder rtl_433
  (https://github.com/merbanan/rtl_433)
- `efergy_structs.h` - Structs del paquete (micooke/efergy)
- `efergy_rx.h` - Decoder Arduino del paquete RF

## Estado

- [x] Baudrate confirmado: 38400 (no 19200; Fosc real 8 MHz) — ver PROTOCOLO_VALIDADO.md
- [x] Framing confirmado: "EL" (0x45 0x4C)
- [x] Comando de datos: histórico horario 0x03 (24 slots × 3 bytes); el 0x00/0x0F de 9 bytes no se observa en hardware
- [x] Formato de respuesta: probe 0x01 → 4 bytes con ID (0xA5 E2 Classic)
- [x] Mapeo de datos: ADC + exponente por slot horario → amperios → vatios
- [x] Keepalive necesario (timeout del modo USB); el dispositivo se cuelga y requiere corte de VBUS
- [x] Validacion empirica con hardware real (28-dic-2026, PROTOCOLO_VALIDADO.md)
- [x] Confirmar cual de los 5 bytes es el exponente → por slot: byte 2 ( signed, base 2^(15-exp))
- [x] Correlacionar lecturas con consumo real conocido (daemon en producción desde 27-dic-2026)

## Siguiente paso

Daemon de producción: `efergy_e2_ha.py` (probe 0x01 cada 10 s, histórico 0x03 cada
15 s, publicación REST a HA, auto-reinicio del puerto USB tras 15 probes fallidos).