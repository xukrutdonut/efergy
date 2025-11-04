#!/bin/bash

echo "======================================================"
echo "Monitor Raw USB - Efergy E2"
echo "======================================================"
echo
echo "Este script captura TODO el tráfico del puerto USB"
echo "Útil para detectar si el dispositivo envía datos automáticamente"
echo
echo "INSTRUCCIONES:"
echo "1. Mantén este script ejecutándose"
echo "2. Desconecta y reconecta el Efergy E2"
echo "3. Observa si aparecen datos cuando la pantalla cambia a 'USB'"
echo
echo "Presiona Ctrl+C para detener"
echo "======================================================"
echo

# Detectar el puerto
PORT="/dev/ttyUSB0"
if [ ! -e "$PORT" ]; then
    echo "Error: $PORT no existe"
    echo "Puertos disponibles:"
    ls -l /dev/ttyUSB* 2>/dev/null || echo "Ninguno"
    exit 1
fi

echo "Monitoreando $PORT..."
echo
echo "Timestamp        | Hex Data                          | ASCII"
echo "================================================================"

# Capturar con timestamp
sudo timeout 120 cat "$PORT" | while IFS= read -r -n1 char; do
    printf "[%s] " "$(date +%H:%M:%S.%3N)"
    printf "%02x " "'$char"
    if [ "$char" -ge 32 ] && [ "$char" -le 126 ]; then
        echo " | $char"
    else
        echo " | ."
    fi
done

echo
echo "======================================================"
echo "Captura finalizada"
echo "======================================================"
