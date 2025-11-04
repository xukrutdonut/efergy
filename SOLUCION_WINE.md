# Solución: Usar Software Windows con Wine

## Problema Identificado

Tu Efergy E2:
- ✅ Funciona (muestra lecturas cuando está desconectado)
- ✅ Detecta la conexión USB (muestra "USB" en pantalla)
- ❌ No responde a comandos seriales estándar
- 🔍 Probablemente usa protocolo propietario

## Solución con Wine

### Opción 1: Ejecutar directamente con Wine

```bash
# Navegar al directorio
cd ~/Descargas/eLink_V2.3_for_efergy_20140522.exe_\ \(4\)/

# Ejecutar con Wine
wine eLink_V2.3_for_efergy_20140522.exe
```

### Opción 2: Configurar Wine para acceso USB/Serial

Wine puede necesitar permisos especiales para acceder a puertos USB:

```bash
# Crear enlace simbólico para COM port
ln -s /dev/ttyUSB0 ~/.wine/dosdevices/com1

# O crear para múltiples puertos
for i in {0..3}; do
    ln -sf /dev/ttyUSB$i ~/.wine/dosdevices/com$(($i+1)) 2>/dev/null
done

# Ejecutar el software
wine ~/Descargas/eLink_V2.3_for_efergy_20140522.exe_\ \(4\)/eLink_V2.3_for_efergy_20140522.exe
```

### Opción 3: Capturar tráfico con strace

Si el software funciona en Wine, podemos capturar qué comandos envía:

```bash
# Capturar todas las llamadas al sistema
strace -e trace=write,read -o /tmp/efergy_trace.txt wine eLink_V2.3_for_efergy_20140522.exe

# Luego analizar el archivo
grep -A 5 "ttyUSB\|COM" /tmp/efergy_trace.txt
```

### Opción 4: Monitor en tiempo real

Mientras ejecutas el software en Wine, monitorea el puerto en otra terminal:

```bash
# Terminal 1: Ejecutar software Wine
wine eLink_V2.3_for_efergy_20140522.exe

# Terminal 2: Monitorear tráfico serial
sudo cat /dev/ttyUSB0 | hexdump -C

# O mejor con interceptty (si lo instalas)
sudo apt install interceptty
interceptty /dev/ttyUSB0 /tmp/efergy_capture
```

## Alternativa: VirtualBox con USB Passthrough

Si Wine no funciona:

1. Instalar VirtualBox
2. Crear VM Windows
3. Configurar USB passthrough
4. Instalar el software de Efergy
5. Capturar tráfico con Wireshark/USBPcap

## Script de Monitoreo Creado

He creado `monitor_usb_raw.sh` que captura tráfico raw del puerto USB.

```bash
bash monitor_usb_raw.sh
```

Ejecuta esto MIENTRAS tienes el dispositivo sin conectar al PC (mostrando lecturas), 
luego conéctalo y observa si hay actividad automática.
