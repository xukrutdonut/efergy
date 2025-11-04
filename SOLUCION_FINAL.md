# 🎯 SOLUCIÓN FINAL - Efergy E2 en Linux

## 📋 Resumen de la Situación

**Descubrimiento Clave:** Tu receptor muestra lecturas normalmente, pero al conectar USB cambia a mostrar "USB". Esto significa que el dispositivo:
- ✅ Funciona correctamente (hardware OK)
- ✅ Detecta la conexión USB
- ✅ Entra en "modo PC" esperando comandos
- ❌ No responde a comandos seriales estándares

**Conclusión:** El Efergy E2 usa un protocolo propietario que necesitamos descubrir.

## 🚀 MÉTODO 1: Usar Wine (MÁS RÁPIDO)

Wine ya está instalado y configurado. El software de Windows debería funcionar:

```bash
# Ejecutar el software de Efergy con Wine
cd ~/Descargas/"eLink_V2.3_for_efergy_20140522.exe_ (4)"
wine eLink_V2.3_for_efergy_20140522.exe
```

**Si el software funciona:**
1. Verás las lecturas en la aplicación
2. El receptor seguirá mostrando "USB" pero transmitirá datos al PC
3. Ya sabremos que es posible comunicarse

**Para capturar el protocolo mientras Wine funciona:**

Terminal 1:
```bash
wine ~/Descargas/eLink_V2.3_for_efergy_20140522.exe_\ \(4\)/eLink_V2.3_for_efergy_20140522.exe
```

Terminal 2 (simultáneamente):
```bash
sudo cat /dev/ttyUSB0 | hexdump -C | tee /tmp/efergy_capture.txt
```

O mejor aún, con strace:
```bash
strace -e trace=write,read,ioctl -s 200 -o /tmp/efergy_strace.txt \
  wine ~/Descargas/eLink_V2.3_for_efergy_20140522.exe_\ \(4\)/eLink_V2.3_for_efergy_20140522.exe

# Luego analizar:
grep -B2 -A2 "write\|read" /tmp/efergy_strace.txt | grep -A2 "ttyUSB\|COM1"
```

## 🔍 MÉTODO 2: Análisis Manual del Ejecutable

Buscar strings relacionados con inicialización:

```bash
strings ~/Descargas/eLink_V2.3_for_efergy_20140522.exe_\ \(4\)/eLink_V2.3_for_efergy_20140522.exe \
  | grep -i "init\|start\|serial\|open\|close\|read" > /tmp/efergy_strings.txt

# Buscar patrones hex (posibles comandos)
strings ~/Descargas/eLink_V2.3_for_efergy_20140522.exe_\ \(4\)/eLink_V2.3_for_efergy_20140522.exe \
  | grep -E "^[0-9A-F ]{6,}$" > /tmp/efergy_hex_patterns.txt
```

## 📡 MÉTODO 3: Monitoreo de Datos Automáticos

Algunos dispositivos envían datos automáticamente después de conectarse:

```bash
# Ejecutar el monitor
sudo ~/docker/efergy/monitor_usb_raw.sh

# Mientras está ejecutándose:
# 1. Desconecta el Efergy E2
# 2. Espera 5 segundos
# 3. Reconéctalo
# 4. Observa si aparecen datos cuando cambia a "USB"
```

## 🧪 MÉTODO 4: Pruebas con Herramientas Especializadas

### Opción A: cutecom (GUI)
```bash
sudo apt install cutecom
sudo cutecom
```
- Seleccionar /dev/ttyUSB0
- Probar 19200, 57600 baud
- Enviar comandos manualmente

### Opción B: minicom
```bash
sudo apt install minicom
sudo minicom -D /dev/ttyUSB0 -b 19200
```

### Opción C: screen
```bash
screen /dev/ttyUSB0 19200
```

## 🎓 Comandos a Probar Manualmente

Si usas el script interactivo:
```bash
python3 ~/docker/efergy/efergy_interactive.py
```

Prueba estos comandos en orden:

1. **Comandos básicos:**
   ```
   01
   51  
   a55a
   55aa
   ```

2. **Secuencias con longitud:**
   ```
   010000
   510000
   a55a01
   ```

3. **Comandos de configuración:**
   ```
   a000
   a001
   a002
   ff0001
   ```

4. **Toggle de líneas de control:**
   ```
   dtr on
   dtr off
   rts on
   rts off
   ```

## 📊 ¿Qué Buscamos?

Cuando encuentres el comando correcto:
- El receptor puede volver a mostrar lecturas (o seguir en "USB")
- Recibirás datos en hexadecimal
- Los datos cambiarán si enciendes/apagas luces

**Formato típico de respuesta:**
```
51 XX XX XX XX XX ...  (paquetes de 9-11 bytes)
59 XX XX XX XX XX ...  (alternativo)
```

## 🔧 Siguiente Paso Cuando Funcione

Una vez que captures datos:

1. **Identificar el patrón:**
   ```bash
   # Guardar captura
   cat /dev/ttyUSB0 | hexdump -C > /tmp/captura.txt
   ```

2. **Actualizar efergy_reader.py:**
   - Modificar la función `initialize_device()` con el comando correcto
   - Ajustar `parse_data()` con el formato de paquete correcto

3. **Probar lectura continua:**
   ```bash
   python3 efergy_reader.py
   ```

4. **Conectar a Home Assistant:**
   ```bash
   python3 efergy_mqtt.py -m <IP_BROKER_MQTT>
   ```

## 🆘 Si Nada Funciona

### Plan B: Integración Alternativa de Home Assistant

El Efergy E2 tiene integración oficial en Home Assistant que usa su API cloud:

```yaml
# En configuration.yaml de Home Assistant
sensor:
  - platform: efergy
    app_token: TU_TOKEN_AQUI
    utc_offset: 1  # Ajusta según tu zona horaria
    monitored_variables:
      - type: instant_readings
      - type: budget
      - type: cost
      - type: amount
      - type: current_values
```

**Para obtener el token:**
1. Crear cuenta en https://engage.efergy.com
2. Registrar tu dispositivo usando el software Windows (con Wine)
3. Obtener API token desde la configuración de cuenta
4. Usar la integración cloud de HA

**Ventaja:** No necesitas comunicación USB directa  
**Desventaja:** Depende de internet y servidores de Efergy

## 📚 Recursos Útiles

### Proyectos similares en GitHub:
```bash
# Buscar proyectos de Efergy en GitHub
firefox "https://github.com/search?q=efergy+e2+linux"
firefox "https://github.com/search?q=efergy+protocol"
```

### Comunidades:
- Home Assistant Community Forum
- Reddit: r/homeassistant
- Home Assistant Discord

## ✅ Checklist de Acción Inmediata

- [ ] Probar Wine con el software de Efergy
- [ ] Si funciona, capturar tráfico con hexdump
- [ ] Analizar comandos de inicialización capturados
- [ ] Actualizar scripts con el comando correcto
- [ ] Documentar para la comunidad

## 📝 Reportar Éxito

Si logras que funcione, por favor documenta:
1. Comando(s) de inicialización exacto(s)
2. Baudrate usado
3. Formato de paquete de datos
4. Modelo exacto de tu Efergy E2

Esto ayudará a otros usuarios con el mismo problema.

---

**Archivo creado:** `~/docker/efergy/SOLUCION_FINAL.md`
**Scripts disponibles:** Ver `ls ~/docker/efergy/`
**Siguiente paso recomendado:** Probar Wine con el software oficial
