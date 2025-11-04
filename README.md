# Efergy E2 para Linux y Home Assistant

Este proyecto permite leer datos de consumo eléctrico del **Efergy E2** en Linux y exponerlos a **Home Assistant** mediante MQTT.

## ⚠️ Estado Actual

El Efergy E2 está conectado (detectado en `/dev/ttyUSB0`) pero aún no responde a los comandos de inicialización estándar. Se han creado varios scripts de diagnóstico y prueba para identificar el protocolo correcto.

## Características

- ✅ Lectura en tiempo real del Efergy E2 via USB
- ✅ Publicación a MQTT con autodiscovery de Home Assistant
- ✅ Soporte para Docker
- ✅ Sensores: Potencia (W), Corriente (A), Energía (kWh)

## Requisitos

- Efergy E2 conectado via USB (`/dev/ttyUSB0`)
- Python 3.7+ o Docker
- Broker MQTT (Mosquitto, etc.)
- Home Assistant con MQTT configurado

## Próximos pasos para activar el dispositivo

### Opción 1: Usar el script interactivo (RECOMENDADO)

El script interactivo te permite probar diferentes comandos manualmente:

```bash
python3 efergy_interactive.py /dev/ttyUSB0 19200
```

Comandos a probar:
- `init` - Envía secuencia completa de inicialización
- `a55a` - Wake up command
- `01` - Start transmission
- `51` - Request data
- `dtr on` / `dtr off` - Toggle DTR line
- `rts on` / `rts off` - Toggle RTS line

### Opción 2: Diagnóstico avanzado

```bash
python3 efergy_e2_advanced.py /dev/ttyUSB0
```

Prueba automáticamente varios baudrates y secuencias de inicialización.

### Opción 3: Reverse engineering del exe de Windows

El ejecutable está en `~/Descargas/eLink_V2.3_for_efergy_20140522.exe_*/`. Opciones:

1. **Ejecutar en Windows con USBPcap/Wireshark:**
   - Capturar tráfico USB mientras el software oficial lee datos
   - Identificar la secuencia exacta de inicialización
   
2. **Usar Wine + USB passthrough:**
   ```bash
   wine ~/Descargas/eLink*.exe
   ```

3. **Decompilador/Debugger:**
   - Usar herramientas como x64dbg o IDA para analizar el binario
   - Buscar funciones de comunicación serial/USB

### Opción 4: Verificar si el transmisor está activo

El Efergy E2 tiene dos partes:
- **Receptor USB** (lo que está conectado)
- **Transmisor inalámbrico** (en el cuadro eléctrico)

Verificar:
- ¿El transmisor tiene pilas nuevas?
- ¿El LED del transmisor parpadea?
- ¿Está en rango del receptor (< 30m)?
- ¿Está correctamente instalado rodeando un cable de fase?

## Instalación

### Opción 1: Uso directo con Python

1. Instalar dependencias:
```bash
pip3 install -r requirements.txt
```

2. Verificar que el usuario tenga acceso al puerto serial:
```bash
sudo usermod -a -G dialout $USER
# Cerrar sesión y volver a entrar
```

3. Probar lectura del dispositivo:
```bash
python3 efergy_reader.py --test
```

4. Ejecutar el bridge MQTT:
```bash
python3 efergy_mqtt.py -m <IP_MQTT_BROKER> -u <usuario> --mqtt-password <contraseña>
```

### Opción 2: Docker (Recomendado)

1. Editar `docker-compose.yml` con tu configuración MQTT:
```yaml
environment:
  - MQTT_BROKER=192.168.1.100  # IP de tu broker MQTT
  - MQTT_USER=tu_usuario       # Si usas autenticación
  - MQTT_PASSWORD=tu_password  # Si usas autenticación
```

2. Construir y ejecutar:
```bash
docker-compose up -d
```

3. Ver logs:
```bash
docker-compose logs -f
```

## Uso del script Python standalone

### Leer datos en tiempo real
```bash
python3 efergy_reader.py
```

### Opciones disponibles
```bash
python3 efergy_reader.py -p /dev/ttyUSB0 -i 2  # Leer cada 2 segundos
python3 efergy_reader.py --test                 # Modo test: una lectura
```

### Bridge MQTT con opciones
```bash
python3 efergy_mqtt.py \
  -p /dev/ttyUSB0 \
  -m 192.168.1.100 \
  --mqtt-port 1883 \
  -u usuario \
  --mqtt-password contraseña \
  -n efergy_e2 \
  -i 1
```

## Configuración en Home Assistant

Una vez ejecutando, los sensores aparecerán automáticamente en Home Assistant gracias a MQTT Discovery:

- `sensor.efergy_power` - Potencia actual en Watts
- `sensor.efergy_current` - Corriente en Amperios
- `sensor.efergy_energy` - Energía acumulada en kWh

### Crear tarjeta de energía

En Home Assistant, puedes agregar una tarjeta:

```yaml
type: entities
title: Consumo Eléctrico Efergy
entities:
  - entity: sensor.efergy_power
    name: Potencia
  - entity: sensor.efergy_current
    name: Corriente
  - entity: sensor.efergy_energy
    name: Energía Total
```

## Troubleshooting

### No se detecta el dispositivo USB
```bash
# Verificar conexión USB
lsusb | grep -i "ftdi\|efergy"

# Verificar puerto serial
ls -l /dev/ttyUSB*

# Verificar permisos
groups  # Debe aparecer 'dialout'
```

### Error de permisos
```bash
sudo usermod -a -G dialout $USER
# Reiniciar sesión
```

### Docker no puede acceder al USB
```bash
# Verificar que el dispositivo esté en el path correcto
ls -l /dev/ttyUSB0

# Si es otro puerto, editar docker-compose.yml
```

### No aparecen sensores en Home Assistant
1. Verificar que MQTT esté configurado en Home Assistant
2. Verificar logs del bridge: `docker-compose logs -f`
3. Comprobar conexión MQTT: `mosquitto_sub -h <broker> -t "homeassistant/#" -v`

## Protocolo Efergy E2

El Efergy E2 envía paquetes de 9 bytes por serial a 19200 baud:
- Byte 0: Start byte (0x51)
- Bytes 1-3: Corriente (raw)
- Bytes 4-6: Potencia (raw)
- Bytes 7-8: Checksum/Status

**Nota:** Los valores raw se convierten usando fórmulas específicas. Si los valores no son correctos, puede que necesites ajustar las fórmulas en `efergy_reader.py`.

## Servicio systemd (alternativa a Docker)

Crear `/etc/systemd/system/efergy-mqtt.service`:

```ini
[Unit]
Description=Efergy E2 MQTT Bridge
After=network.target

[Service]
Type=simple
User=arkantu
WorkingDirectory=/home/arkantu/docker/efergy
ExecStart=/usr/bin/python3 /home/arkantu/docker/efergy/efergy_mqtt.py -m localhost
Restart=always
RestartSec=10

[Install]
WantedBy=multi-user.target
```

Activar:
```bash
sudo systemctl daemon-reload
sudo systemctl enable efergy-mqtt
sudo systemctl start efergy-mqtt
sudo systemctl status efergy-mqtt
```

## Contribuir

Si encuentras problemas o tienes mejoras, abre un issue o pull request.

## Licencia

MIT
