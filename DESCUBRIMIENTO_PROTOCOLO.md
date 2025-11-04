# 🎉 DESCUBRIMIENTO DEL PROTOCOLO EFERGY E2

## Fecha: 31 Octubre 2024

## Método Utilizado

Análisis del archivo de log generado por el software oficial eLink ejecutándose bajo Wine:
- Archivo: `~/.wine/drive_c/Program Files (x86)/eLink2.3/ecomm_cxx.log`
- Componente: `ecomm_cxx.exe` (módulo de comunicación USB del software oficial)

## Comandos Descubiertos

### Comando de Inicialización: `0xA5`

**Evidencia del log:**
```
2025-10-31 21:39:09 00440 ERROR   probe failed: 01
2025-10-31 21:39:11 00440 ERROR   probe failed: 01
...
2025-10-31 21:39:18 00440 INFO    probe successed: a5
2025-10-31 21:39:18 00440 INFO    connect changed: true
2025-10-31 21:39:18 00440 INFO    socket : A5
2025-10-31 21:39:18 00440 INFO    E2.
```

### Protocolo de Descubrimiento

El software oficial usa un mecanismo de "probe" (sondeo):

1. **Primer intento:** Envía `0x01` repetidamente (falla)
2. **Segundo intento:** Envía `0xA5` (¡éxito!)
3. **Respuesta:** El dispositivo responde y confirma conexión
4. **Identificación:** El dispositivo se identifica como "E2"

### Configuración Serial

- **Puerto:** `/dev/ttyUSB0` (COM1 en Wine)
- **Baudrate:** 19200 (inferido del comportamiento estándar)
- **Chip:** FTDI FT232 (VID: 0x0403, PID: 0x6001)

## Comportamiento del Dispositivo

1. Al conectar USB: La pantalla cambia a mostrar "USB"
2. Espera comando de inicialización
3. Al recibir `0xA5`: Establece conexión
4. Comienza a transmitir datos de consumo eléctrico

## Formato de Datos (A Confirmar)

Basado en protocolos Efergy conocidos, probablemente:

```
Paquete: 11 bytes
Byte 0: Start marker (0x51 o 0x59)
Bytes 1-2: Datos de corriente
Bytes 3-5: Datos de potencia (little-endian)
Bytes 6-10: Metadatos/checksum
```

Fórmula típica:
```python
power_raw = (byte[5] << 16) | (byte[4] << 8) | byte[3]
power_watts = (power_raw / 32768.0) * 230.0  # Para 230V
```

## Próximos Pasos

### 1. Capturar Datos Reales

Con el comando de inicialización confirmado, ahora necesitamos capturar los datos que envía el dispositivo:

```bash
# Terminal 1: Ejecutar software Wine
wine ~/Descargas/eLink*.exe

# Terminal 2: Capturar tráfico USB
cat /dev/ttyUSB0 | hexdump -C | tee /tmp/efergy_data_capture.txt
```

Dejar ejecutándose mientras el software muestra lecturas de consumo.

### 2. Analizar Formato de Paquetes

Una vez capturados los datos:
- Identificar longitud de paquetes
- Identificar byte de inicio
- Correlacionar cambios en los datos con cambios en el consumo eléctrico
- Validar fórmula de conversión

### 3. Implementar en Python

Actualizar `efergy_reader.py` con:
- Comando de init: `0xA5`
- Formato de paquete correcto
- Fórmula de conversión validada

### 4. Probar y Validar

```bash
python3 efergy_reader.py          # Ver lecturas en consola
python3 efergy_mqtt.py -m broker  # Publicar a Home Assistant
```

## Scripts Actualizados

Ya se actualizó `efergy_reader.py` con el comando `0xA5`.

Falta:
- Capturar formato real de datos
- Validar fórmula de conversión
- Probar lectura continua

## Créditos

Descubrimiento realizado mediante análisis del software oficial eLink v2.3 ejecutándose bajo Wine en Linux.

---

**Estado:** Comando de inicialización confirmado ✅  
**Pendiente:** Captura y análisis de formato de datos 🔄
