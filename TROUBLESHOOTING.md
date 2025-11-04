# Resolución de Problemas - Efergy E2

## El dispositivo no envía datos

El Efergy E2 consta de dos partes:
1. **Receptor USB** - el dongle que conectas al ordenador
2. **Transmisor/Sensor** - el dispositivo que se coloca en el cuadro eléctrico

### Verificaciones básicas

1. **¿Está el transmisor encendido y con pilas?**
   - El transmisor suele tener un LED que parpadea cuando transmite
   - Verifica que las pilas no estén agotadas
   - Suele necesitar pilas AA o AAA

2. **¿Está el transmisor en rango del receptor?**
   - La distancia máxima suele ser 30-50 metros
   - Prueba acercando el transmisor al receptor USB

3. **¿Están sincronizados?**
   - Algunos modelos requieren sincronización (pairing)
   - Consulta el manual para el procedimiento de pairing

4. **¿Está el transmisor correctamente instalado en el cuadro eléctrico?**
   - Debe rodear uno de los cables de fase (no el neutro)
   - La flecha debe apuntar hacia la carga (electrodomésticos)

## Métodos alternativos de lectura

### Método 1: Usando la API Web de Efergy

Si tienes cuenta en Efergy Engage (https://engage.efergy.com), puedes usar su API:

```python
# efergy_api.py - Leer desde la nube de Efergy
import requests
import json

API_TOKEN = "tu_token_aquí"  # Obtener de https://engage.efergy.com
URL = "https://engage.efergy.com/mobile_proxy/getCurrentValuesSummary"

params = {
    'token': API_TOKEN
}

response = requests.get(URL, params=params)
data = response.json()
print(json.dumps(data, indent=2))
```

### Método 2: Captura USB directa con pyusb

Algunos Efergy E2 usan comunicación USB HID en lugar de serial:

```bash
# Instalar pyusb
pip3 install pyusb

# Ejecutar
python3 efergy_usb_reader.py
```

### Método 3: Reverse engineering del protocolo

Si nada funciona, puedes capturar el tráfico USB en Windows con el software oficial:

1. Instalar USBPcap o Wireshark en Windows
2. Capturar tráfico mientras el software oficial lee datos
3. Analizar el protocolo y replicarlo en Linux

## Verificar que el dispositivo funciona

### En Windows (si tienes acceso)

1. Descargar el software oficial de Efergy
2. Verificar que muestra datos en tiempo real
3. Esto confirma que hardware y transmisor funcionan

### Captura raw de datos USB

```bash
# Capturar todo el tráfico del puerto USB
sudo cat /dev/ttyUSB0 | od -x

# O en hexadecimal
sudo cat /dev/ttyUSB0 | hexdump -C
```

Deja esto ejecutándose y observa si aparecen datos cuando:
- Enciendes/apagas luces
- Conectas un electrodoméstico potente

## El modelo exacto importa

Hay varios modelos de Efergy:
- **Efergy E2** - Modelo básico, 433 MHz
- **Efergy Elite** - Modelos más avanzados
- **Efergy Engage** - Con conexión a internet

Cada uno puede usar un protocolo diferente. Identifica tu modelo exacto buscando en la etiqueta del receptor USB.

## Alternativas si no funciona

### 1. Shelly EM
- Medidor de energía con WiFi
- Compatible nativamente con Home Assistant
- ~45€

### 2. Sonoff POW
- Medidor de energía WiFi integrado en enchufe
- Firmware Tasmota compatible
- ~15€

### 3. CircuitSetup Split Single Phase
- Medidor de energía DIY con ESPHome
- Muy preciso
- ~30€

### 4. Monitor de energía del inversor solar
Si tienes placas solares, muchos inversores ya exponen estos datos.

## Contacto y ayuda

Si sigues teniendo problemas:

1. Abre un issue con:
   - Salida de `lsusb -v -d 0403:6001`
   - Salida de `diagnose.py`
   - Modelo exacto de tu Efergy E2
   - Fotos del transmisor y receptor

2. Consulta en:
   - Foro de Home Assistant
   - r/homeassistant en Reddit
   - Home Assistant Community Discord

## Referencias útiles

- [Efergy Protocol Analysis](https://github.com/magellannh/RaspberryPi_Efergy)
- [Python Efergy Reader](https://github.com/mlongob/efergy-reader)
- [Home Assistant Efergy Integration](https://www.home-assistant.io/integrations/efergy/)
