#!/usr/bin/env python3
"""
Efergy E2 USB Mode Activator
Para receptores que muestran "USB" al conectarse y esperan comandos
"""

import serial
import time
import sys

def try_command(ser, cmd_bytes, cmd_name, wait_time=1):
    """Envía un comando y verifica respuesta"""
    print(f"\n{'='*60}")
    print(f"Probando: {cmd_name}")
    print(f"Bytes: {cmd_bytes.hex()}")
    print(f"{'='*60}")
    
    try:
        # Limpiar buffer
        ser.reset_input_buffer()
        ser.reset_output_buffer()
        
        # Enviar comando
        written = ser.write(cmd_bytes)
        ser.flush()
        print(f"✓ Enviados {written} bytes")
        
        # Esperar y leer respuesta
        time.sleep(wait_time)
        
        if ser.in_waiting > 0:
            data = ser.read(ser.in_waiting)
            print(f"\n✓✓✓ RESPUESTA RECIBIDA! ✓✓✓")
            print(f"Bytes recibidos: {len(data)}")
            print(f"Hex: {data.hex()}")
            print(f"Decimal: {list(data)}")
            print(f"ASCII: {''.join([chr(b) if 32 <= b < 127 else '.' for b in data])}")
            
            # Intentar parsear como datos de potencia
            if len(data) >= 6:
                try_parse_power(data)
            
            return True
        else:
            print("✗ Sin respuesta")
            return False
            
    except Exception as e:
        print(f"✗ Error: {e}")
        return False

def try_parse_power(data):
    """Intenta interpretar los datos como lecturas de potencia"""
    print("\nIntentando parsear datos:")
    
    # Método 1: Bytes 1-3 como potencia (little endian)
    if len(data) >= 6:
        for start_byte in [0, 1, 2]:
            try:
                raw = (data[start_byte+2] << 16) | (data[start_byte+1] << 8) | data[start_byte]
                power1 = (raw / 32768.0) * 230.0
                power2 = raw / 10.0
                power3 = raw / 100.0
                
                print(f"\nDatos desde byte {start_byte}:")
                print(f"  Raw value: {raw}")
                print(f"  Opción 1 (Efergy estándar): {power1:.2f} W")
                print(f"  Opción 2 (división 10): {power2:.2f} W")
                print(f"  Opción 3 (división 100): {power3:.2f} W")
            except:
                pass

def continuous_read(ser, duration=30):
    """Lee continuamente esperando datos automáticos"""
    print(f"\n{'='*60}")
    print(f"Lectura continua por {duration} segundos...")
    print(f"El dispositivo podría enviar datos automáticamente ahora")
    print(f"{'='*60}\n")
    
    start = time.time()
    last_data_time = time.time()
    
    while time.time() - start < duration:
        if ser.in_waiting > 0:
            data = ser.read(ser.in_waiting)
            print(f"\n[{time.time() - start:.1f}s] Datos recibidos: {len(data)} bytes")
            print(f"Hex: {data.hex()}")
            print(f"Decimal: {list(data)}")
            try_parse_power(data)
            last_data_time = time.time()
        
        # Cada 5 segundos, enviar un "ping" suave
        if time.time() - last_data_time > 5:
            ser.write(b'\x01')
            last_data_time = time.time()
        
        time.sleep(0.1)

def main():
    port = sys.argv[1] if len(sys.argv) > 1 else '/dev/ttyUSB0'
    
    print("="*60)
    print("Efergy E2 USB Mode Activator")
    print("="*60)
    print(f"Puerto: {port}")
    print("\nEste script prueba comandos para activar el modo de")
    print("transmisión cuando el receptor muestra 'USB'")
    print("="*60)
    
    # Probar diferentes baudrates
    for baudrate in [19200, 57600, 9600, 115200]:
        print(f"\n\n{'#'*60}")
        print(f"# PROBANDO BAUDRATE: {baudrate}")
        print(f"{'#'*60}")
        
        try:
            ser = serial.Serial(
                port=port,
                baudrate=baudrate,
                bytesize=serial.EIGHTBITS,
                parity=serial.PARITY_NONE,
                stopbits=serial.STOPBITS_ONE,
                timeout=1,
                rtscts=False,
                dsrdtr=False
            )
            
            print(f"✓ Conectado a {baudrate} baud")
            
            # Lista de comandos a probar basados en protocolos Efergy conocidos
            commands = [
                # Comandos simples
                (b'\x01', "Start transmission (0x01)"),
                (b'\xa5\x5a', "Wake up (0xA5 0x5A)"),
                (b'\x51', "Request data (0x51)"),
                (b'\xa1', "Alternative start (0xA1)"),
                (b'\x55\xaa', "Sync pattern (0x55 0xAA)"),
                
                # Comandos con parámetros
                (b'\xff\x00\x01', "Init sequence 1"),
                (b'\x01\x00', "Start with parameter"),
                (b'\x51\x00', "Request with parameter"),
                
                # Comandos de configuración
                (b'\xa0\x00', "Config command 1"),
                (b'\xa0\x01', "Config command 2"),
                (b'\x02', "Command 0x02"),
                (b'\x03', "Command 0x03"),
                
                # Secuencias específicas de eLink
                (b'\xa5\x5a\x01', "eLink wake + start"),
                (b'\x55\xaa\x51', "Sync + request"),
            ]
            
            # Probar cada comando
            success = False
            for cmd, name in commands:
                if try_command(ser, cmd, name, wait_time=0.5):
                    success = True
                    print(f"\n{'*'*60}")
                    print(f"*** ÉXITO CON: {name} ***")
                    print(f"*** BAUDRATE: {baudrate} ***")
                    print(f"{'*'*60}")
                    
                    # Hacer lectura continua
                    continuous_read(ser, duration=20)
                    break
                
                time.sleep(0.3)
            
            if success:
                print("\n\n")
                print("╔═══════════════════════════════════════════════════════╗")
                print("║          ¡COMUNICACIÓN ESTABLECIDA!                  ║")
                print("╚═══════════════════════════════════════════════════════╝")
                print(f"\nBaudrate exitoso: {baudrate}")
                print(f"Comando exitoso: {name}")
                print("\nPuedes usar estos valores en efergy_reader.py")
                ser.close()
                return 0
            
            ser.close()
            
        except serial.SerialException as e:
            print(f"✗ Error: {e}")
        except Exception as e:
            print(f"✗ Error inesperado: {e}")
            import traceback
            traceback.print_exc()
    
    print("\n\n")
    print("="*60)
    print("No se encontró comando de activación")
    print("="*60)
    print("\nSugerencias:")
    print("1. Verifica que el receptor muestre 'USB' (esperando PC)")
    print("2. Prueba desconectar y reconectar el USB")
    print("3. Considera usar Wine con el software Windows")
    print("4. Busca información específica de tu modelo exacto")
    
    return 1

if __name__ == '__main__':
    sys.exit(main())
