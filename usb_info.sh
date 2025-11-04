#!/bin/bash
echo "====================================================="
echo "Información del Dispositivo Efergy E2"
echo "====================================================="
echo

echo "1. Dispositivos USB conectados:"
lsusb | grep -i "ftdi\|efergy\|0403"
echo

echo "2. Puertos seriales disponibles:"
ls -l /dev/ttyUSB* 2>/dev/null || echo "No se encontraron dispositivos /dev/ttyUSB*"
echo

echo "3. Información detallada del FTDI (si existe):"
lsusb -v -d 0403:6001 2>/dev/null | grep -A 5 "iManufacturer\|iProduct\|iSerial\|bInterfaceClass"
echo

echo "4. Permisos del usuario actual:"
groups | grep -o dialout && echo "✓ Usuario en grupo dialout" || echo "✗ Usuario NO está en grupo dialout"
echo

echo "5. Información del kernel sobre el dispositivo:"
dmesg | grep -i "ftdi\|ttyUSB" | tail -10
echo

echo "====================================================="
echo "Si el transmisor está activo, deberías ver:"
echo "- FTDI device en lsusb"  
echo "- /dev/ttyUSB0 disponible"
echo "- Usuario en grupo dialout"
echo "====================================================="
