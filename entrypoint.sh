#!/bin/bash

# Default values
MQTT_BROKER=${MQTT_BROKER:-localhost}
MQTT_PORT=${MQTT_PORT:-1883}
SERIAL_PORT=${SERIAL_PORT:-/dev/ttyUSB0}
DEVICE_NAME=${DEVICE_NAME:-efergy_e2}
READ_INTERVAL=${READ_INTERVAL:-1}

# Build command
CMD="python3 /app/efergy_mqtt.py -p $SERIAL_PORT -m $MQTT_BROKER --mqtt-port $MQTT_PORT -n $DEVICE_NAME -i $READ_INTERVAL"

# Add credentials if provided
if [ ! -z "$MQTT_USER" ]; then
    CMD="$CMD -u $MQTT_USER"
fi

if [ ! -z "$MQTT_PASSWORD" ]; then
    CMD="$CMD --mqtt-password $MQTT_PASSWORD"
fi

echo "Starting Efergy E2 MQTT Bridge..."
echo "Serial port: $SERIAL_PORT"
echo "MQTT broker: $MQTT_BROKER:$MQTT_PORT"
echo "Device name: $DEVICE_NAME"
echo "Read interval: ${READ_INTERVAL}s"

exec $CMD
