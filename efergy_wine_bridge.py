#!/usr/bin/env python3
"""
Efergy Wine Bridge
Runs ecomm_cxx.exe via Wine and parses its log to extract power data
Publishes to MQTT for Home Assistant
"""

import subprocess
import time
import re
import json
import signal
import sys
from datetime import datetime
from pathlib import Path

try:
    import paho.mqtt.client as mqtt
    MQTT_AVAILABLE = True
except ImportError:
    MQTT_AVAILABLE = False
    print("Warning: paho-mqtt not installed. MQTT publishing disabled.")
    print("Install with: pip3 install paho-mqtt")

class EfergyWineBridge:
    def __init__(self, mqtt_broker='localhost', mqtt_port=1883, 
                 mqtt_user=None, mqtt_password=None, device_name='efergy_e2'):
        self.ecomm_process = None
        self.running = False
        self.log_file = Path.home() / ".wine/drive_c/Program Files (x86)/eLink2.3/ecomm_cxx.log"
        
        # MQTT setup
        self.mqtt_broker = mqtt_broker
        self.mqtt_port = mqtt_port
        self.mqtt_user = mqtt_user
        self.mqtt_password = mqtt_password
        self.device_name = device_name
        self.base_topic = f"homeassistant/sensor/{device_name}"
        
        # Data storage
        self.last_power = None
        self.connected = False
        self.total_energy = 0.0
        self.last_reading_time = None
        
        if MQTT_AVAILABLE:
            self.mqtt_client = mqtt.Client(client_id=f"{device_name}_wine_bridge")
            if mqtt_user and mqtt_password:
                self.mqtt_client.username_pw_set(mqtt_user, mqtt_password)
            self.mqtt_client.on_connect = self.on_mqtt_connect
            self.mqtt_client.on_disconnect = self.on_mqtt_disconnect
    
    def on_mqtt_connect(self, client, userdata, flags, rc):
        if rc == 0:
            print(f"✓ Connected to MQTT broker at {self.mqtt_broker}:{self.mqtt_port}")
            self.publish_discovery()
        else:
            print(f"✗ Failed to connect to MQTT broker, return code {rc}")
    
    def on_mqtt_disconnect(self, client, userdata, rc):
        if rc != 0:
            print("⚠ Unexpected MQTT disconnection. Will auto-reconnect")
    
    def publish_discovery(self):
        """Publish Home Assistant MQTT discovery messages"""
        device_info = {
            "identifiers": [self.device_name],
            "name": "Efergy E2 (Wine Bridge)",
            "model": "E2",
            "manufacturer": "Efergy",
            "sw_version": "Wine Bridge v1.0"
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
        
        # Connection status
        status_config = {
            "name": "Efergy Status",
            "unique_id": f"{self.device_name}_status",
            "state_topic": f"{self.base_topic}/status/state",
            "icon": "mdi:connection",
            "device": device_info
        }
        
        # Energy sensor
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
        
        self.mqtt_client.publish(f"{self.base_topic}_power/config", json.dumps(power_config), retain=True)
        self.mqtt_client.publish(f"{self.base_topic}_status/config", json.dumps(status_config), retain=True)
        self.mqtt_client.publish(f"{self.base_topic}_energy/config", json.dumps(energy_config), retain=True)
        
        print("✓ Home Assistant discovery messages published")
    
    def start_ecomm(self):
        """Start ecomm_cxx.exe via Wine"""
        ecomm_path = Path.home() / ".wine/drive_c/Program Files (x86)/eLink2.3/ecomm_cxx.exe"
        
        if not ecomm_path.exists():
            print(f"✗ Error: ecomm_cxx.exe not found at {ecomm_path}")
            return False
        
        print(f"Starting ecomm_cxx.exe...")
        try:
            self.ecomm_process = subprocess.Popen(
                ['wine', str(ecomm_path)],
                stdout=subprocess.PIPE,
                stderr=subprocess.PIPE,
                cwd=ecomm_path.parent
            )
            time.sleep(2)
            
            if self.ecomm_process.poll() is None:
                print(f"✓ ecomm_cxx.exe started (PID: {self.ecomm_process.pid})")
                return True
            else:
                print(f"✗ ecomm_cxx.exe failed to start")
                return False
                
        except Exception as e:
            print(f"✗ Error starting ecomm_cxx.exe: {e}")
            return False
    
    def parse_log_line(self, line):
        """Parse a log line for power data"""
        # Look for various patterns in the log
        
        # Connection status
        if "probe successed" in line:
            self.connected = True
            print("✓ Device connected (probe succeeded)")
            return None
        
        if "connect changed: true" in line:
            self.connected = True
            return None
        
        # Look for power values (you may need to adjust these patterns)
        # Typical patterns: "power: XXX W", "instant: XXX", etc.
        
        power_patterns = [
            r'power[:\s]+(\d+(?:\.\d+)?)\s*[wW]?',
            r'instant[:\s]+(\d+(?:\.\d+)?)',
            r'watt[:\s]+(\d+(?:\.\d+)?)',
            r'consumption[:\s]+(\d+(?:\.\d+)?)',
        ]
        
        for pattern in power_patterns:
            match = re.search(pattern, line, re.IGNORECASE)
            if match:
                power = float(match.group(1))
                return power
        
        return None
    
    def monitor_log(self):
        """Monitor the log file for new data"""
        print(f"Monitoring log file: {self.log_file}")
        
        if not self.log_file.exists():
            print(f"Waiting for log file to be created...")
            while not self.log_file.exists() and self.running:
                time.sleep(1)
        
        with open(self.log_file, 'r') as f:
            # Go to end of file
            f.seek(0, 2)
            
            while self.running:
                line = f.readline()
                
                if line:
                    line = line.strip()
                    if line:
                        # Parse the line
                        power = self.parse_log_line(line)
                        
                        if power is not None:
                            self.last_power = power
                            self.update_energy()
                            self.publish_data()
                            print(f"[{datetime.now().strftime('%H:%M:%S')}] Power: {power} W")
                else:
                    time.sleep(0.1)
    
    def update_energy(self):
        """Update energy calculation"""
        if self.last_power is not None:
            now = time.time()
            if self.last_reading_time:
                time_diff = now - self.last_reading_time
                energy_increment = self.last_power * (time_diff / 3600) / 1000  # kWh
                self.total_energy += energy_increment
            self.last_reading_time = now
    
    def publish_data(self):
        """Publish data to MQTT"""
        if not MQTT_AVAILABLE:
            return
        
        if self.last_power is not None:
            self.mqtt_client.publish(f"{self.base_topic}/power/state", self.last_power)
        
        status = "connected" if self.connected else "disconnected"
        self.mqtt_client.publish(f"{self.base_topic}/status/state", status)
        
        if self.total_energy > 0:
            self.mqtt_client.publish(f"{self.base_topic}/energy/state", round(self.total_energy, 3))
    
    def connect_mqtt(self):
        """Connect to MQTT broker"""
        if not MQTT_AVAILABLE:
            print("⚠ MQTT not available, running in console mode only")
            return True
        
        try:
            self.mqtt_client.connect(self.mqtt_broker, self.mqtt_port, 60)
            self.mqtt_client.loop_start()
            return True
        except Exception as e:
            print(f"✗ Error connecting to MQTT broker: {e}")
            print("⚠ Continuing without MQTT...")
            return False
    
    def run(self):
        """Main run loop"""
        print("="*60)
        print("Efergy Wine Bridge")
        print("="*60)
        
        # Start Wine process
        if not self.start_ecomm():
            print("✗ Failed to start ecomm_cxx.exe")
            return 1
        
        # Connect to MQTT
        self.connect_mqtt()
        
        # Wait for device connection
        print("\nWaiting for device connection (this may take 30-60 seconds)...")
        time.sleep(5)
        
        # Start monitoring
        self.running = True
        try:
            self.monitor_log()
        except KeyboardInterrupt:
            print("\n\nShutting down...")
        finally:
            self.cleanup()
        
        return 0
    
    def cleanup(self):
        """Clean up resources"""
        self.running = False
        
        if self.ecomm_process:
            print("Stopping ecomm_cxx.exe...")
            self.ecomm_process.terminate()
            try:
                self.ecomm_process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                self.ecomm_process.kill()
        
        if MQTT_AVAILABLE and hasattr(self, 'mqtt_client'):
            self.mqtt_client.loop_stop()
            self.mqtt_client.disconnect()
        
        print("✓ Cleanup complete")

def main():
    import argparse
    
    parser = argparse.ArgumentParser(description='Efergy Wine Bridge')
    parser.add_argument('-m', '--mqtt-broker', default='localhost', 
                       help='MQTT broker address (default: localhost)')
    parser.add_argument('--mqtt-port', type=int, default=1883, 
                       help='MQTT port (default: 1883)')
    parser.add_argument('-u', '--mqtt-user', help='MQTT username')
    parser.add_argument('--mqtt-password', help='MQTT password')
    parser.add_argument('-n', '--name', default='efergy_e2', 
                       help='Device name (default: efergy_e2)')
    
    args = parser.parse_args()
    
    bridge = EfergyWineBridge(
        mqtt_broker=args.mqtt_broker,
        mqtt_port=args.mqtt_port,
        mqtt_user=args.mqtt_user,
        mqtt_password=args.mqtt_password,
        device_name=args.name
    )
    
    # Handle Ctrl+C gracefully
    def signal_handler(sig, frame):
        print("\nReceived interrupt signal...")
        bridge.running = False
    
    signal.signal(signal.SIGINT, signal_handler)
    signal.signal(signal.SIGTERM, signal_handler)
    
    return bridge.run()

if __name__ == '__main__':
    sys.exit(main())
