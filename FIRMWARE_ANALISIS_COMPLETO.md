# Análisis completo del firmware Efergy E2 Classic (PIC16F1939)

**Fecha:** 2026-12-19
**Método:** decompilación estática del firmware (asm ~24k líneas) + verificación empírica en hardware real
**Resultado:** mecanismo de wake/despertar identificado con certeza, tabla completa de comandos serie extraída de la ISR, y corrección de hipótesis previas sobre el timeout de sueño.

---

## 1. Arquitectura del firmware

- **MCU:** PIC16F1939 (config word `_FOSC_XT` = 0x29f9, oscilador XT)
- **Vectores:** `Rst_Vector` en org 0x0000, `Int_Vector` en org 0x0004 (vector único de interrupción)
- **Bucle principal:** `loop_0955` con `clrwdt` (watchdog)
- **Interruptor bilateral:** REF4066BT controla la conmutación USB↔PIC (MUX analógico entre el chip FTDI externo y el transceptor serie del PIC)
- **Detección USB:** pin `RC2` (PORTC bit 2) — presencia de VBUS/USB
- **Habilitación USB:** pin `RC3` (PORTC bit 3) — controla el MUX vía REF4066BT

## 2. La ISR procesa los comandos SERIALES directamente (hallazgo clave)

A diferencia de lo que suponíamos durante meses, **el bucle principal no procesa los comandos serie**. Todo ocurre dentro de `Int_Vector` (0x0004):

```
Int_Vector (0x0004):
  1. ¿PIR1.RCIF? (byte recibido) → si no, salta al manejo TX/Timer0
  2. GATE: ¿mem_3b == 0x22? (modo serie activo)
     → NO: descarta el byte (lo traga sin procesar)
     → SÍ: acumula en serial_buffer0..3, incrementa serial_count
  3. label_00e7: dispatch según serial_count:
     count==1 → verifica serial_buffer0 == 0x45 ('E'), si no reset
     count==2 → verifica serial_buffer1 == 0x4C ('L'), si no reset
     count==3 → continúa recepción
     count==4 → loop_00c6: dispatch de comando
  4. loop_00c6: dispatch sobre serial_buffer2 (cmd), parámetro en serial_buffer3
     → construye la respuesta directamente en serial_output6..9
     → mem_16f = índice de la cola TX; la ISR va transmitiendo byte a byte
       (FSR1 = 0x01A0 + mem_16f, apunta a serial_output*)
```

**Consecuencia:** si `mem_3b != 0x22` (modo serie inactivo), cualquier byte que llegue —probe, DTR-break, cualquier comando— es descartado por la ISR sin procesar. No hay forma de "hablar" con el PIC cuando el modo serie está apagado.

### Tabla de comandos extraída de la ISR (loop_00c6)

| Cmd (buffer2) | Param (buffer3) | Acción en firmware | Respuesta observada |
|---|---|---|---|
| `0x00` | — | loop_0026: construye respuesta | `45 4C 00 62` |
| `0x01` | — | loop_0037: probe | `45 4C 01 A6` |
| `0x02` | — | loop_005c: ruta fecha/hora (mem_132, mem_1c0 = mem_c0 + param) | — |
| `0x03` | — | loop_0090: ruta histórico/datos | frame de datos |
| `0x04` | `0x01` | loop_0084: **`mem_135 = 1`** (⚠ ver §4: esto DISPARA el sueño, no lo previene) | — |
| `0x04` | ≠1 | loop_0080: `call sub_2000` | — |
| `0x05`/`0x06`/`0x07` | — | loop_0090 | frame de datos |
| `0x08` | — | loop_00a4: lectura RTC | `45 4C 08 00` + bytes fecha de mem_39/38/35/36/37 |
| `0x0F` | — | respuesta de 9 bytes (instantáneo) | `45 4C 0F ...` 9B |
| `0xF0`/`0xF1` | — | loop_0042: latch mem_d3 = buffer2, mem_148=1 | — |

### Manejo TX dentro de la ISR

- Cola circular en `serial_output*` con índice `mem_16f`
- Transmite mientras `mem_16f < 0x0A` (10 slots)
- Al terminar: si `mem_d3 == 3`, selecciona carácter de cierre 'G' (0x47) o 'Ç' (0xC7) según `mem_132`/`mem_ea`; `mem_148 = 1` como checksum/fallback
- Timer0: reload `TMR0 = 0x06`, prescaler 0x28

## 3. Mecanismo de wake: latch de hardware (RC2 + mem_146 + mem_135)

Esta es la pieza que explica por qué **ningún comando software despierta al E2 dormido**.

### Estado de las variables

| Variable | Rol |
|---|---|
| `mem_3b` | Modo actual: `0x22` = serie activo, `0x3C` = serie inactivo |
| `RC2` | Detección física de USB (leída SOLO en 0x0957 del bucle principal, `btfss PORTC, RC2`) |
| `mem_135` | Contador/cuenta atrás del modo serie |
| `mem_146` | **Latch** que bloquea la re-inicialización serie |
| `usb_count` (0x133) | Contador de la habilitación USB (RC3) |

### Máquina de estados en el bucle principal (loop_0955 → loop_0969 → loop_0988)

```
loop_0955 (RC2 alto = USB conectado):
  decfsz mem_135, W
    → mem_135 != 0: decrementar, ir a loop_0969
    → mem_135 == 0: CAER EN BLOQUE DE APAGADO:
        mem_146 = 1          ← LATCH
        mem_3b = 0x3C        ← serie OFF
        call sub_0644
        call disable_serial  ← CREN = 0

loop_0969 (después del decremento):
  ¿mem_3b == 0x22? → modo serie OK, seguir (loop_0998)
  ¿mem_146 == 0?   → RE-ENTRAR en modo serie:
        mem_3b = 0x22
        mem_146 = 1          ← se re-latchea para evitar re-init inmediato
        radio_disable2, sub_1682
        call init_serial     ← CREN = 1, TXEN = 1
  ¿mem_146 == 1?   → NO re-iniciar (latch activo)

loop_0988 (RC2 bajo = USB desconectado):
  call disable_serial
  mem_146 = 0               ← ÚNICA vía de limpieza del latch
  si mem_3b == 0x22: mem_3b = 0x3C, sub_0644
```

### Conclusión del wake

1. Al **desconectar** USB: RC2=0 → `mem_146 = 0` (latch limpio), serie OFF.
2. Al **reconectar** USB: RC2=1 → si `mem_135 != 0`, decrementa y al siguiente ciclo `loop_0969` detecta `mem_3b != 0x22` + `mem_146 == 0` → re-inicializa serie (`init_serial`). **El E2 despierta.**
3. Si `mem_135` llega a 0 con RC2 alto: se ejecuta el bloque de apagado → `mem_146 = 1` (latch) → la serie queda OFF y **ningún comando puede reentrar** porque la ISR exige `mem_3b == 0x22` y no hay ruta de dispatch que rearme el modo serie.
4. **`mem_146` solo se limpia con RC2=0** (desconexión física). Por tanto: **el único wake garantizado es el replug físico.**

Esto se verificó empíricamente: se probaron DTR, RTS, BREAK (50/250/500/1000 ms), y todos los comandos de la tabla (§2) sobre un E2 dormido — ninguno respondió. Solo el replug físico lo despierta.

### sub_167c / usb_count / RC3 (MUX USB)

- `sub_167c` (dir 0x167C): `usb_count = 2` + `bsf PORTC, RC3` → habilita el lado USB del REF4066BT
- **18 call sites** totales (0x117B, 0x118D, 0x1404, 0x1428, 0x1464, 0x1488, 0x14E9, 0x1526, 0x159B, 0x15FC, 0x35E4, 0x35F8, 0x3627, 0x3644, 0x367D, 0x36A4, 0x36F8, 0x373A) — **todas** en subrutinas de estado/radio/display. **Ninguna** es alcanzable desde el dispatch de comandos serie ni desde la ISR.
- `enable_usb` (0x0160): `decfsz usb_count` → al llegar a 0: `bcf PORTC, RC3` (USB OFF)
- Confirmado: **ningún handler de comandos serie invoca sub_167c ni manipula RC3/usb_count** más allá del decremento automático.

## 4. Corrección de hipótesis: el "timeout de 4-5 minutos" era FALSO

### Lo que creíamos
El E2 se dormía a los ~260-304 s hiciera lo que hiciera (polling o no), y el keepalive no servía de nada.

### Lo que verificamos el 2026-12-19
Con el daemon `efergy_e2_ha.py` corriendo (probe keepalive cada 10 s + poll de datos cada 15 s):

```
$ ps -eo pid,etime,args | grep efergy_e2_ha
2262522  01:32:20  python3 efergy_e2_ha.py --port /dev/ttyUSB0 ...

$ tail efergy.log
2026-12-19 19:31:23,811 [INFO] HA publicado: 331.6W (1.442A) ok=True
2026-12-19 19:31:38,844 [INFO] HA publicado: 331.6W (1.442A) ok=True
2026-12-19 19:31:53,895 [INFO] HA publicado: 331.6W (1.442A) ok=True
```

**El E2 lleva más de 1h32min despierto y publicando, sin ningún re-plug.** El polling continuo MANTIENE despierto al E2 indefinidamente.

### Por qué 0x04/0x01 mataba la sesión a los ~15s
El experimento anterior enviaba `45 4C 04 01` como keepalive. Según la tabla §2, cmd `0x04` param `0x01` ejecuta `mem_135 = 1`. En la siguiente iteración del bucle principal, `decfsz mem_135` → 0 → **bloque de apagado** → serie OFF + latch `mem_146`. Es decir: **`0x04/0x01` es un comando "dormirse ahora", no un keepalive.** El keepalive real son los frames de probe/datos normales: mientras lleguen frames válidos, la cuenta atrás no expira (mecanismo fino aún no trazado al 100%, pero el resultado empírico es sólido y reproducible).

### Estado real del sueño del E2
- **Con daemon polling:** despierto indefinidamente (verificado >1.5h).
- **Sin polling (daemon parado, E2 conectado):** se duerme tras un tiempo de inactividad (los ~260-304 s observados antes eran con el daemon parado o enviando 0x04/0x01).
- **Tras dormirse:** solo replug físico lo despierta (§3).

## 5. Daemon de producción (`efergy_e2_ha.py`)

Arquitectura actual (versión 2026-12-19, la de `.104:~/workspace/efergy/`):

- **Keepalive:** `CMD_PROBE (0x01)` cada ~10 s (NO `0x04/0x01`, ver §4)
- **Poll de datos:** cada 15 s
- **Reconexión serial:** captura `serial.SerialException`, cierra puerto, reintenta cada 2 s
- **Miss counter:** 3 polls sin datos → cierra puerto y reintentа desde cero
- **Publicación HA:** REST API `POST /api/states/sensor.efergy_e2_power` y `sensor.efergy_e2_daily`, acepta 200 y 201
- **Despliegue:** rpi3b-4 (192.168.0.104), `/dev/ttyUSB0` (FTDI FT232R 0403:6001), 38400 8N1
- **Arranque:** `run_efergy.sh` (nohup) o `efergy-e2-ha.service` (systemd, en el repo)

## 6. Scripts de diagnóstico incluidos

| Script | Propósito | Resultado |
|---|---|---|
| `test_keepalive.py` | Experimentos de keepalive (probe vs 0x04/0x01) | Demostró que 0x04/0x01 mata la sesión |
| `efergy_watch.py` | Watchdog de sesión serie | — |
| `efergy_idle_test.py` | Test de inactividad controlada | Confirmó sueño tras inactividad |
| `ftdi_cbus.py` | Intento de wake vía pines CBUS del FT232R (bitmode 0x1f, pulsos) | **No funcionó** (coherente con §3: el latch es del PIC, no del FTDI) |
| `efergy_e2_ha.py` | Daemon de producción → Home Assistant | **Funcional, validado** |

## 7. Lo que queda pendiente (para futuras sesiones)

1. **Trazar el mecanismo fino** de por qué los frames de probe reinician la cuenta atrás de `mem_135` (¿la ISR recarga mem_135 al procesar un frame válido? ¿hay un timer que se resetea?). El resultado empírico está probado; falta el mecanismo exacto en asm.
2. ~~**Wake sin replug:** probar `echo 0/1 > /sys/bus/usb/devices/1-1.3/authorized` (reset USB del FT232R) sobre un E2 dormido.~~ **TESTEADO 2026-12-22 — NEGATIVO.** E2 dormido (hueco de ~30 min sin keep-alive tras sesión válida). Reset USB vía `authorized` sysfs con sudo en .104: el FT232R se reenumeró correctamente (`ttyUSB0` reapareció, dmesg `authorized to connect`), pero el probe siguió fallando en bucle. **Conclusión:** el reset USB del FTDI no produce el flanco en RC2 que despertaría el latch del PIC — coherente con §3 (el latch es del PIC; alimentar/re-enumerar el FTDI no basta). **El replug físico sigue siendo el único wake garantizado.**
3. ~~**Servicio systemd** en .104 para arranque automático tras reboot~~ **RESUELTO 2026-12-22 con cron:** .104 (DietPi ARM64) no tiene dbus funcional para unidades de usuario (`systemctl` falla con *Failed to connect to system scope bus*), así que el arranque automático se hace con **cron watchdog**: `@reboot` + `*/5 * * * *` → `~/efergy/start_daemon.sh` (idempotente: sale si el daemon ya corre; lee el token de `~/efergy/ha_token`, chmod 600). Validado en producción: daemon vivo (pid estable), probe OK, publicación HA 200.

---

*Análisis estático basado en el asm desensamblado del firmware del E2 (~24k líneas). Verificación empírica en hardware real (rpi3b-4 + FT232R + E2 Classic).*