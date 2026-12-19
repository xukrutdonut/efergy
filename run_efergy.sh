#!/bin/bash
cd /home/arkantu/workspace/efergy
exec /usr/bin/python3 /home/arkantu/workspace/efergy/efergy_e2_ha.py --port /dev/ttyUSB0 --ha-url http://192.168.0.193:8123 --ha-token $(cat /home/arkantu/workspace/efergy/ha_token) --voltage 230
