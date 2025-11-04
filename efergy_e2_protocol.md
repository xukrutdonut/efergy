# Efergy E2 Protocol Information

## Based on reverse engineering and community findings

### Hardware
- USB Vendor ID: 0x0403 (FTDI)
- USB Product ID: 0x6001 (FT232 USB Serial)
- Baudrate: 19200 (most common) or 57600

### Initialization Sequence

According to various sources, the Efergy E2 requires specific initialization:

1. **DTR/RTS Toggle Method:**
   - Set DTR = LOW, RTS = LOW
   - Wait 100ms
   - Set DTR = HIGH, RTS = HIGH  
   - Wait 100ms
   - Set DTR = LOW, RTS = LOW

2. **Command Method:**
   - Send: 0xA5 0x5A (wake up)
   - Send: 0x01 (start transmission)
   - Alternative: 0x55 0xAA (sync pattern)

3. **Continuous Reading:**
   - Some models send data automatically after init
   - Others need periodic 0x01 or 0x51 commands

### Data Format

The E2 sends 11-byte packets:

```
Byte 0: Start marker (0x51 or 0x59)
Byte 1-2: Current sensor reading (little-endian)
Byte 3-5: Power reading (3 bytes, little-endian)
Byte 6-8: Additional data
Byte 9-10: Checksum or status
```

Power calculation:
```
power_watts = ((byte[5] << 16) | (byte[4] << 8) | byte[3]) / 32768.0 * voltage
```

Where voltage is typically 230V (Europe) or 120V (US).

### Alternative: Direct USB HID

Some E2 models use USB HID instead of serial:
- Need libusb/hidapi
- Different protocol entirely

### References
- https://github.com/magellannh/RaspberryPi_Efergy
- https://github.com/mlongob/efergy-reader
- Various forum posts on Efergy hacking
