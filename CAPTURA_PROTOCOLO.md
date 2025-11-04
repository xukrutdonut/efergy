# Guía de Captura del Protocolo Efergy E2

## Estado Actual

✅ **Confirmado:**
- Comando de inicialización: `0xA5`
- ecomm_cxx.exe se ejecuta correctamente en Wine
- El dispositivo se conecta y muestra "E2" en el log

⚠️ **Desafío:**
- strace se bloquea porque el proceso espera datos del dispositivo
- El dispositivo probablemente necesita que el transmisor inalámbrico esté enviando lecturas

## Próximos Pasos para Captura Completa

### Método 1: Asegurar que el Transmisor Transmite

**Problema posible:** El transmisor inalámbrico puede estar apagado o sin pilas

**Verificar:**
1. ¿El transmisor tiene pilas nuevas?
2. ¿El LED del transmisor parpadea?
3. ¿Está dentro del rango (< 30m)?
4. ¿Está correctamente instalado rodeando un cable de fase?

**Prueba:**
- Acerca el transmisor al receptor USB
- Enciende/apaga luces para generar cambios en el consumo
- Si el transmisor funciona, ecomm_cxx debería recibir datos

### Método 2: Captura con tcpdump (USB nivel bajo)

```bash
# Instalar usbmon
echo "akelarre" | sudo -S modprobe usbmon

# Encontrar el bus USB
lsusb | grep FTDI
# Ejemplo: Bus 001 Device 012

# Capturar tráfico
echo "akelarre" | sudo -S tcpdump -i usbmon1 -w /tmp/efergy_usb.pcap

# Dejar capturando mientras el software muestra datos
# Luego analizar con Wireshark
```

### Método 3: Usar dd para Captura Raw

```bash
# Mientras ecomm_cxx está conectado, en otra terminal:
# (No funcionará si ecomm_cxx tiene el puerto abierto)

# Detener ecomm_cxx
wineserver -k

# Capturar directamente
dd if=/dev/ttyUSB0 bs=1 | hexdump -C | tee /tmp/efergy_raw_capture.txt
```

### Método 4: Analizar Binario ecomm_cxx

```bash
# Extraer strings del ejecutable
strings "/home/arkantu/.wine/drive_c/Program Files (x86)/eLink2.3/ecomm_cxx.exe" > /tmp/ecomm_strings.txt

# Buscar patrones
grep -E "read|write|recv|send|socket" /tmp/ecomm_strings.txt

# Usar objdump para análisis más profundo
objdump -d "/home/arkantu/.wine/drive_c/Program Files (x86)/eLink2.3/ecomm_cxx.exe" > /tmp/ecomm_disasm.txt
```

### Método 5: Usar Proyectos Open Source

Buscar en GitHub proyectos que ya resolvieron esto:

```bash
# Proyectos conocidos:
https://github.com/magellannh/RaspberryPi_Efergy
https://github.com/mlongob/efergy-reader  
https://github.com/TomWis97/Efergy-monitor

# Clonar y analizar
git clone https://github.com/magellannh/RaspberryPi_Efergy
cd RaspberryPi_Efergy
# Buscar el código de lectura
```

## Configuración Serial Confirmada

Basado en ecomm_cxx.exe:

```python
port = '/dev/ttyUSB0'
baudrate = 19200  # Probable (estándar FTDI)
bytesize = 8
parity = None
stopbits = 1
timeout = 2
rtscts = False
dsrdtr = False
```

## Protocolo Conocido

### Inicialización:
1. Abrir puerto serial
2. Enviar `0x01` (prueba, falla)
3. Enviar `0xA5` (éxito, dispositivo responde)
4. Dispositivo confirma con identificación "E2"

### Lectura de Datos (A capturar):
- Formato de paquete: Desconocido
- Longitud: Probablemente 9-11 bytes
- Start byte: Probablemente 0x51 o 0x59
- Frecuencia: Desconocida (probablemente cada 1-2 segundos)

## Scripts Creados Listos para Usar

Una vez capturado el formato:

- `efergy_reader_final.py` - Lector con protocolo descubierto
- `efergy_mqtt.py` - Bridge a Home Assistant
- `docker-compose.yml` - Despliegue en producción

## Alternativa Inmediata

**Si la captura resulta muy compleja:**

Usar la integración cloud de Efergy:
1. Ejecutar software Windows (VM, PC prestado)
2. Registrar en engage.efergy.com
3. Usar integración nativa de Home Assistant

```yaml
sensor:
  - platform: efergy
    app_token: TU_TOKEN
    utc_offset: 1
    monitored_variables:
      - type: instant_readings
```

## Comandos Útiles

```bash
# Ver log en tiempo real
tail -f "/home/arkantu/.wine/drive_c/Program Files (x86)/eLink2.3/ecomm_cxx.log"

# Ejecutar ecomm_cxx directamente
cd "/home/arkantu/.wine/drive_c/Program Files (x86)/eLink2.3/"
wine ecomm_cxx.exe

# Verificar proceso
ps aux | grep ecomm

# Verificar uso del puerto
lsof /dev/ttyUSB0

# Capturar con strace (requiere sudo)
echo "akelarre" | sudo -S strace -p $(pgrep ecomm_cxx) -e trace=read,write,ioctl -xx
```

---

**Estado:** Comando init confirmado (0xA5) ✅  
**Pendiente:** Captura de formato de datos ⏳  
**Bloqueador:** Transmisor puede no estar transmitiendo 🔍
