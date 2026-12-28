# Protocolo Efergy E2 Classic — validado empíricamente

Fecha de validación: 28 diciembre 2026, hardware real (E2 Classic 0xA5 + FTDI FT232R
en RPi3b-4, daemon `efergy_e2_ha.py` en producción desde el 27-dic-2026).

Corrige y completa `PROTOCOLO_FIRMWARE.md` (análisis del firmware PIC16F1939 de
https://github.com/iduno/efergy-e2-classic) con lo confirmado sobre el hardware.

## UART

- **38400 baud, 8N1, sin DTR/RTS.** El documento de firmware decía 19200 asumiendo
  Fosc = 4 MHz; con BRGH=0 y SPBRG=12, 38400 implica **Fosc = 8 MHz**
  (4·10⁶/(16·13) ≈ 19230 vs 8·10⁶/(16·13) ≈ 38461). Empíricamente solo responde a
  38400; a 19200/9600/57600 el probe queda vacío.
- Abrir con DTR=False, RTS=False y mantenerlos así: el toggle las líneas no despierta
  el dispositivo (probado).

## Framing

Comandos PC→PIC: `45 4C <cmd> <param>` ('E','L'). Respuestas PIC→PC empiezan por
`45 4C`.

## Tabla de comandos validada

| CMD | Param | Envío | Respuesta observada | Notas |
|-----|-------|-------|---------------------|-------|
| 0x01 | 0x00 | `45 4C 01 00` | `45 4C 01 A5` (4 bytes) | Probe; byte 3 = ID de dispositivo: 0xA5 E2 Classic, 0xA6 E2 Pro, 0xA7 Elite Classic. También sirve de keepalive. |
| 0x00 | 0x00 | `45 4C 00 00` | `45 4C 00 28` | Init/eco, sin datos. |
| 0xF0 | 0x00 | `45 4C F0 00` | `45 4C 00 28` | "Instantánea": solo eco, **no** trae los 9 bytes que sugería el análisis de firmware. |
| 0x04 | 0x00 | `45 4C 04 00` | `45 4C 04 00` | Config: solo eco. |
| 0x08 | 0x00 | `45 4C 08 00` | `45 4C 08 00 YY MM DD hh mm` (9 bytes) | RTC del sensor. En la unidad de producción va ~5 semanas atrasado; no usar para timestamps. |
| 0x02 | 0x00 | `45 4C 02 00` | `45 4C 02 00` + 6 bytes | Lectura almacenada (formato no mapeado). |
| 0x03 | 0x00 | `45 4C 03 00` | `45 4C 03 00` + 24 slots × 3 bytes | Histórico horario (ver abajo). Comando de trabajo del daemon. |
| 0x05/0x06/0x07 | 0x00 | `45 4C 0<567> 00` | `45 4C 0<567> 00` + 3 bytes | Contadores/lentas: 0x05 y 0x06 estáticos en observación de 2 min; 0x07 es la **potencia instantánea real** con escala W = ADC/32 (ADC 16 bits BE en bytes 4-5; byte 6 = exponente sin usar). Validado: ADC 0x528F → 660.5 W vs lector Efergy 0.660 kW con aire acondicionado enchufado. |

## Registro horario (cmd 0x03)

Tras la cabecera de 4 bytes, 24 slots de 3 bytes (hora 0..23):

```
byte 0: ADC alto
byte 1: ADC bajo
byte 2: exponente (signed; < 0x80 positivo)
current_A = ADC / 2^(15 - exponente)   (ADC = 0 → slot vacío)
power_W   = current_A × voltaje (230 V Europa)
```

Ejemplo capturado: `7a b4 00` → ADC 0x7AB4=31412, exp 0 → 0,959 A → 220 W.
El daemon publica cada 15 s: potencia del último slot con datos + media de los 24
slots como "consumo diario" (media móvil 24 h en W).

## Modo USB, keepalive y caída

- Al conectar USB el PIC entra en modo USB y muestra "USB"; la UART se desactiva sola
  tras inactividad (`disable_serial`), por eso el daemon manda el probe 0x01 cada 10 s.
- El dispositivo se cuelga del bus con regularidad (~cada 20-30 min de uso): el probe
  deja de responder y ni el toggle DTR/RTS, ni el wake 0xA5 de eLink, ni close/open
  del puerto lo despiertan.
- Recuperación: corte real de VBUS. `unbind/bind` del FTDI en sysfs
  (`/sys/bus/usb/devices/1-1.3` → driver `usb`) a veces basta tras varios reintentos;
  el enchufe físico del FTDI lo revive siempre al instante.
- El daemon de producción, tras 15 probes fallidos seguidos (~45 s), lanza solo el
  `unbind/bind` del FTDI (0403:6001) y sigue reintentando; además tolera errores
  termios/I-O del puerto tras re-enumeración sin morir.
- 28-dic-2026 (tarde): 6 caídas en ~3 h, una cada ~10-20 min, incluso con el
  keepalive activo. Sospecha: el probe de keepalive cada 10 s (el propio código
  advierte que los probes mataban la sesión a los ~15 s); el poll de 15 s con 0x03
  ya mantiene el modo USB vivo por sí solo. Pendiente de probar: quitar el
  keepalive y observar.

## Diferencias con el análisis de firmware

- Baudrate real 38400 (Fosc 8 MHz), no 19200.
- El comando de datos instantáneos del firmware (0x00 param 0x0F, 9 bytes) no se
  observa; el flujo de trabajo real es probe 0x01 + histórico 0x03.
- El probe 0xA5 del software eLink no existe en el protocolo EL; es propio de eLink
  (probablemente conmuta el switch bilateral REF4066BT). El probe EL 0x01 funciona
  directamente.
