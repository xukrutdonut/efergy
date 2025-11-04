#!/usr/bin/env python3
"""
Efergy E2 to MQTT Bridge for Home Assistant
Reads from Efergy E2 and publishes to MQTT with Home Assistant autodiscovery
"""

import json
import time
import argparse
import sys
from efergy_reader import EfergyE2Reader

try:
    import paho.mqtt.client as mqtt
except ImportError:
    print("Error: paho-mqtt not installed. Install with: pip3 install paho-mqtt")
    sys.exit(1)

class EfergyMQTTBridge:
    def __init__(self, reader, mqtt_broker='localhost', mqtt_port=1883, 
                 mqtt_user=None, mqtt_password=None, device_name='efergy_e2'):
        self.reader = reader
        self.mqtt_broker = mqtt_broker
        self.mqtt_port = mqtt_port
        self.mqtt_user = mqtt_user
        self.mqtt_password = mqtt_password
        self.device_name = device_name
        self.base_topic = f"homeassistant/sensor/{device_name}"
        
        # MQTT client
        self.mqtt_client = mqtt.Client(client_id=f"{device_name}_bridge")
        if mqtt_user and mqtt_password:
            self.mqtt_client.username_pw_set(mqtt_user, mqtt_password)
        
        self.mqtt_client.on_connect = self.on_connect
        self.mqtt_client.on_disconnect = self.on_disconnect
        
    def on_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"Connected to MQTT broker at {self.mqtt_broker}:{self.mqtt_port}")
            self.publish_discovery()
        else:
            print(f"Failed to connect to MQTT broker, return code {rc}")
    
    def on_disconnect(self, client, userdata, rc):
        if rc != 0:
            print("Unexpected MQTT disconnection. Will auto-reconnect")
    
    def publish_discovery(self):
        """Publish Home Assistant MQTT discovery messages"""
        device_info = {
            "identifiers": [self.device_name],
            "name": "Efergy E2",
            "model": "E2",
            "manufacturer": "Efergy"
        }
        
        # Power sensor
        power_config = {
            "name": "Efergy Power",
            "unique_id": f"{self.device_name}_power",
            "state_topic": f"{self.base_topic}/power/state",
            "unit_of_measurement": "W",
            "device_class": "power",
            "state_class": "measurement",
            "icon": "mdi:flash",
            "device": device_info
        }
        
        # Current sensor
        current_config = {
            "name": "Efergy Current",
            "unique_id": f"{self.device_name}_current",
            "state_topic": f"{self.base_topic}/current/state",
            "unit_of_measurement": "A",
            "device_class": "current",
            "state_class": "measurement",
            "icon": "mdi:current-ac",
            "device": device_info
        }
        
        # Energy sensor (cumulative)
        energy_config = {
            "name": "Efergy Energy",
            "unique_id": f"{self.device_name}_energy",
            "state_topic": f"{self.base_topic}/energy/state",
            "unit_of_measurement": "kWh",
            "device_class": "energy",
            "state_class": "total_increasing",
            "icon": "mdi:lightning-bolt",
            "device": device_info
        }
        
        # Publish discovery configs
        self.mqtt_client.publish(f"{self.base_topic}_power/config", 
                                json.dumps(power_config), retain=True)
        self.mqtt_client.publish(f"{self.base_topic}_current/config", 
                                json.dumps(current_config), retain=True)
        self.mqtt_client.publish(f"{self.base_topic}_energy/config", 
                                json.dumps(energy_config), retain=True)
        
        print("Home Assistant discovery messages published")
    
    def publish_data(self, data):
        """Publish sensor data to MQTT"""
        if data:
            # Publish power
            self.mqtt_client.publish(f"{self.base_topic}/power/state", 
                                    data['power_watts'])
            
            # Publish current
            self.mqtt_client.publish(f"{self.base_topic}/current/state", 
                                    data['current_amps'])
            
            # Calculate and publish energy (simple integration)
            # For real usage tracking, you'd want to persist this
            if hasattr(self, 'last_reading_time') and hasattr(self, 'total_energy'):
                time_diff = time.time() - self.last_reading_time
                energy_increment = data['power_watts'] * (time_diff / 3600) / 1000  # kWh
                self.total_energy += energy_increment
                self.mqtt_client.publish(f"{self.base_topic}/energy/state", 
                                        round(self.total_energy, 3))
            else:
                self.total_energy = 0
            
            self.last_reading_time = time.time()
            
            print(f"Published: {data['power_watts']}W, {data['current_amps']}A")
    
    def connect_mqtt(self):
        """Connect to MQTT broker"""
        try:
            self.mqtt_client.connect(self.mqtt_broker, self.mqtt_port, 60)
            self.mqtt_client.loop_start()
            return True
        except Exception as e:
            print(f"Error connecting to MQTT broker: {e}")
            return False
    
    def run(self, interval=1):
        """Main run loop"""
        if not self.reader.connect():
            print("Failed to connect to Efergy E2")
            return
        
        if not self.connect_mqtt():
            print("Failed to connect to MQTT broker")
            return
        
        print("Starting Efergy E2 to MQTT bridge... Press Ctrl+C to stop")
        try:
            while True:
                data = self.reader.read_data()
                if data:
                    self.publish_data(data)
                time.sleep(interval)
        except KeyboardInterrupt:
            print("\nStopping...")
        finally:
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
            self.reader.close()

def main():
    parser = argparse.ArgumentParser(description='Efergy E2 to MQTT Bridge')
    parser.add_argument('-p', '--port', default='/dev/ttyUSB0', 
                       help='Serial port (default: /dev/ttyUSB0)')
    parser.add_argument('-b', '--baudrate', type=int, default=19200, 
                       help='Baudrate (default: 19200)')
    parser.add_argument('-m', '--mqtt-broker', default='localhost', 
                       help='MQTT broker address (default: localhost)')
    parser.add_argument('--mqtt-port', type=int, default=1883, 
                       help='MQTT port (default: 1883)')
    parser.add_argument('-u', '--mqtt-user', help='MQTT username')
    parser.add_argument('--mqtt-password', help='MQTT password')
    parser.add_argument('-n', '--name', default='efergy_e2', 
                       help='Device name (default: efergy_e2)')
    parser.add_argument('-i', '--interval', type=int, default=1, 
                       help='Read interval in seconds (default: 1)')
    
    args = parser.parse_args()
    
    reader = EfergyE2Reader(port=args.port, baudrate=args.baudrate)
    bridge = EfergyMQTTBridge(
        reader=reader,
        mqtt_broker=args.mqtt_broker,
        mqtt_port=args.mqtt_port,
        mqtt_user=args.mqtt_user,
        mqtt_password=args.mqtt_password,
        device_name=args.name
    )
    
    bridge.run(interval=args.interval)

if __name__ == '__main__':
    main()
