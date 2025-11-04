# Siguientes Pasos - Efergy E2

## Situación Actual ✓

- ✅ Dispositivo detectado: FTDI FT232R USB UART
- ✅ Puerto serial: `/dev/ttyUSB0`
- ✅ Permisos correctos: usuario en grupo `dialout`
- ✅ Scripts de lectura creados
- ⚠️  Dispositivo no responde a comandos estándar

## Scripts Disponibles

### 1. `efergy_interactive.py` - **Prueba Manual (EMPIEZA AQUÍ)**
```bash
python3 efergy_interactive.py
```
Te permite enviar comandos hex manualmente y ver respuestas en tiempo real.

**Comandos a probar:**
- `init` - Envía secuencia completa
- `a55a` - Wake up
- `01` - Start transmission  
- `51` - Request data
- `dtr on` + `dtr off` - Toggle DTR
- `rts on` + `rts off` - Toggle RTS

### 2. `diagnose.py` - Diagnóstico Automático
```bash
python3 diagnose.py
```
Prueba múltiples baudrates y comandos automáticamente.

### 3. `efergy_e2_advanced.py` - Lector Avanzado
```bash
python3 efergy_e2_advanced.py
```
Intenta varios métodos de inicialización.

### 4. `usb_info.sh` - Información del Sistema
```bash
bash usb_info.sh
```
Muestra toda la información del dispositivo USB.

## ¿Por qué no funciona?

### Posibilidad 1: Transmisor Apagado/Sin Batería
**El problema más común** - El Efergy E2 tiene dos partes:
- Receptor USB (conectado ✓)
- Transmisor inalámbrico (¿activo?)

**Solución:** Verificar el transmisor:
- ¿Tiene pilas? (usualmente 2-3x AA)
- ¿LED parpadea? (indica transmisión)
- ¿Está correctamente instalado en el cuadro eléctrico?
- ¿Está en rango? (máx ~30m)

### Posibilidad 2: Necesita Comando Específico
El comando de inicialización exacto puede variar por modelo.

**Solución:** Capturar tráfico del software Windows:
```bash
# En Windows con USBPcap/Wireshark
1. Instalar software oficial de Efergy
2. Instalar USBPcap o Wireshark
3. Capturar tráfico USB mientras lee datos
4. Identificar bytes enviados al dispositivo
```

### Posibilidad 3: Protocolo USB HID
Algunos modelos usan USB HID en lugar de serial.

**Solución:** Probar con libusb:
```bash
pip3 install pyusb
python3 -c "import usb.core; print(usb.core.find(idVendor=0x0403))"
```

### Posibilidad 4: Driver FTDI Incorrecto
Puede necesitar el driver D2XX en lugar de VCP.

**Solución:** Instalar pylibftdi:
```bash
pip3 install pylibftdi
# Luego modificar scripts para usar pylibftdi en lugar de pyserial
```

## Plan de Acción Recomendado

### Paso 1: Verificar Hardware (5 minutos)
1. Localizar el transmisor inalámbrico en tu cuadro eléctrico
2. Verificar que tiene pilas y el LED parpadea
3. Si no parpadea, cambiar pilas
4. Acercar transmisor al receptor USB como prueba

### Paso 2: Prueba Interactiva (10 minutos)
```bash
python3 efergy_interactive.py
```
Probar manualmente diferentes comandos mientras observas el transmisor.

### Paso 3: Captura Windows (30 minutos)
Si Paso 1 y 2 fallan:
1. Conectar el Efergy E2 a un PC Windows
2. Instalar software oficial desde `~/Descargas/eLink*.exe`
3. Instalar USBPcap/Wireshark
4. Capturar tráfico mientras el software lee datos
5. Analizar bytes enviados al inicio

### Paso 4: Consultar Comunidad
Si nada funciona:
1. Buscar en GitHub: "efergy e2 linux protocol"
2. Foros de Home Assistant
3. Reddit r/homeassistant
4. Grupo de Telegram de Home Assistant España

## Comandos Hex Conocidos del Protocolo Efergy

Basado en ingeniería inversa de la comunidad:

```
a55a       - Wake up / Inicio
01         - Start transmission
51         - Request data
55aa       - Sync pattern
ff0001     - Init sequence
aa55       - Reverse sync
00         - Null/reset
```

## Alternativas si Efergy E2 no Funciona

### Hardware Alternativo:
1. **Shelly EM** (~45€) - WiFi, nativo HA
2. **Sonoff POW** (~15€) - WiFi, Tasmota
3. **CircuitSetup Split Phase** (~30€) - ESPHome
4. **Aeotec Home Energy Meter** (~50€) - Z-Wave

### Software:
Si tienes inversor solar, muchos ya exponen datos de consumo.

## Archivos Útiles

- `efergy_e2_protocol.md` - Documentación del protocolo
- `TROUBLESHOOTING.md` - Guía completa de problemas
- `efergy_reader.py` - Lector básico (para cuando funcione)
- `efergy_mqtt.py` - Bridge a Home Assistant (para cuando funcione)
- `docker-compose.yml` - Despliegue Docker (para cuando funcione)

## Contacto

Si consigues que funcione, ¡documenta qué comandos usaste para ayudar a otros!
