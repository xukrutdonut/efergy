# Guía: Efergy Wine Bridge

## 📋 Descripción

Esta solución ejecuta el software oficial de Efergy (ecomm_cxx.exe) via Wine y parsea su log para extraer datos de consumo eléctrico, publicándolos a MQTT/Home Assistant.

## ✅ Ventajas

- ✅ Funciona inmediatamente (el software ya está instalado)
- ✅ No requiere reverse engineering adicional
- ✅ Usa el software oficial (100% compatible)
- ✅ Integración completa con Home Assistant
- ✅ Puede ejecutarse como servicio permanente

## ⚠️ Consideraciones

- Requiere Wine ejecutándose permanentemente
- Usa más recursos que una solución nativa
- Depende del log del software oficial

## 🚀 Instalación

### Opción 1: Ejecución Manual (Pruebas)

```bash
# Ejecutar directamente
cd ~/docker/efergy
python3 efergy_wine_bridge.py -m <IP_BROKER_MQTT>

# Con autenticación MQTT
python3 efergy_wine_bridge.py -m 192.168.1.100 -u usuario --mqtt-password contraseña

# Solo mostrar en consola (sin MQTT)
python3 efergy_wine_bridge.py
```

### Opción 2: Servicio Systemd (Producción)

```bash
# 1. Editar configuración MQTT
nano ~/docker/efergy/efergy-wine-bridge.service
# Cambiar MQTT_BROKER=localhost por tu broker

# 2. Copiar servicio
sudo cp ~/docker/efergy/efergy-wine-bridge.service /etc/systemd/system/

# 3. Habilitar e iniciar
sudo systemctl daemon-reload
sudo systemctl enable efergy-wine-bridge
sudo systemctl start efergy-wine-bridge

# 4. Verificar estado
sudo systemctl status efergy-wine-bridge

# 5. Ver logs
sudo journalctl -u efergy-wine-bridge -f
```

### Opción 3: Inicio Automático con .bashrc

```bash
# Agregar al final de ~/.bashrc
echo "python3 ~/docker/efergy/efergy_wine_bridge.py -m localhost &" >> ~/.bashrc
```

## 📊 Configuración Home Assistant

Una vez ejecutándose, los sensores aparecen automáticamente gracias a MQTT Discovery:

- `sensor.efergy_power` - Potencia actual en Watts
- `sensor.efergy_status` - Estado de conexión
- `sensor.efergy_energy` - Energía acumulada en kWh

### Tarjeta de Energía

```yaml
type: entities
title: Consumo Eléctrico
entities:
  - entity: sensor.efergy_power
    name: Potencia Actual
  - entity: sensor.efergy_energy
    name: Energía Total
  - entity: sensor.efergy_status
    name: Estado
```

### Gráfica

```yaml
type: history-graph
title: Histórico de Consumo
entities:
  - sensor.efergy_power
hours_to_show: 24
```

## 🔧 Troubleshooting

### El servicio no inicia

```bash
# Verificar logs
sudo journalctl -u efergy-wine-bridge -n 50

# Verificar que ecomm_cxx.exe existe
ls -l ~/.wine/drive_c/Program\ Files\ \(x86\)/eLink2.3/ecomm_cxx.exe

# Verificar permisos USB
ls -l /dev/ttyUSB0
groups | grep dialout
```

### No aparecen datos

```bash
# Verificar que ecomm_cxx está ejecutándose
ps aux | grep ecomm

# Verificar el log
tail -f ~/.wine/drive_c/Program\ Files\ \(x86\)/eLink2.3/ecomm_cxx.log

# Verificar conexión MQTT
mosquitto_sub -h <broker> -t "homeassistant/#" -v
```

### El transmisor no envía datos

1. Verificar pilas del transmisor
2. Acercar transmisor al receptor
3. Esperar hasta 60 segundos para la primera lectura

### Ajustar Parsing del Log

Si los valores no se capturan, edita `efergy_wine_bridge.py`:

```python
# En la función parse_log_line(), ajusta los patrones regex:
power_patterns = [
    r'tu_patron_aquí',  # Agregar tu patrón específico
]
```

Busca en el log qué formato tiene y ajusta el regex.

## 🔄 Actualización

```bash
# Detener servicio
sudo systemctl stop efergy-wine-bridge

# Editar script
nano ~/docker/efergy/efergy_wine_bridge.py

# Reiniciar servicio
sudo systemctl start efergy-wine-bridge
```

## 📈 Monitoreo

### Ver datos en tiempo real

```bash
# Desde la terminal
python3 efergy_wine_bridge.py

# Ver log de ecomm_cxx
tail -f ~/.wine/drive_c/Program\ Files\ \(x86\)/eLink2.3/ecomm_cxx.log
```

### Verificar MQTT

```bash
# Suscribirse a todos los topics
mosquitto_sub -h localhost -t "homeassistant/sensor/efergy_e2/#" -v

# Ver solo potencia
mosquitto_sub -h localhost -t "homeassistant/sensor/efergy_e2/power/state"
```

## 🎛️ Configuración Avanzada

### Cambiar nombre del dispositivo

```bash
python3 efergy_wine_bridge.py -n mi_efergy_casa
```

### Cambiar puerto MQTT

```bash
python3 efergy_wine_bridge.py -m broker.local --mqtt-port 1884
```

### Ejecutar sin MQTT (solo consola)

```bash
# No instalar paho-mqtt, o desconectar de la red
python3 efergy_wine_bridge.py
```

## 🐳 Docker (Opcional)

Si prefieres ejecutar en Docker:

```yaml
# docker-compose.yml
version: '3.8'

services:
  efergy-wine:
    build: .
    container_name: efergy-wine-bridge
    restart: unless-stopped
    devices:
      - /dev/ttyUSB0:/dev/ttyUSB0
    volumes:
      - ~/.wine:/root/.wine
      - /tmp/.X11-unix:/tmp/.X11-unix
    environment:
      - DISPLAY=:0
      - MQTT_BROKER=192.168.1.100
    network_mode: host
```

## 📝 Notas

- El script detecta automáticamente si el log contiene datos de potencia
- Si el formato del log cambia, necesitarás ajustar los patrones regex
- La energía acumulada se calcula integrando la potencia en el tiempo
- Los datos se guardan solo en memoria (se reinicia al arrancar el servicio)

## 🔗 Archivos Relacionados

- `efergy_wine_bridge.py` - Script principal
- `efergy-wine-bridge.service` - Servicio systemd
- `ecomm_cxx.log` - Log del software oficial

## ✅ Checklist de Instalación

- [ ] Wine instalado y funcionando
- [ ] ecomm_cxx.exe instalado
- [ ] Script efergy_wine_bridge.py creado
- [ ] MQTT broker configurado en Home Assistant
- [ ] Servicio systemd configurado (opcional)
- [ ] Transmisor con pilas y en rango
- [ ] Sensores aparecen en Home Assistant

---

**Versión:** 1.0  
**Fecha:** 31 Octubre 2024  
**Autor:** Proyecto Efergy Linux
