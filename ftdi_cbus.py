from pyftdi.ftdi import Ftdi
import time, serial, glob

try:
    f = Ftdi()
    f.open(0x0403, 0x6001, interface=1)
    print('opened', f.usb_dev)
    try:
        f.set_bitmode(0x1f, Ftdi.BitMode.CBUS)
        print('CBUS bitmode ok')
        for v in (0x00, 0x1f, 0x00, 0x1f, 0x00, 0x1f, 0x00):
            f.write_data(bytes([v])); time.sleep(0.15)
        f.set_bitmode(0, Ftdi.BitMode.RESET)
    except Exception as e:
        print('bitmode err', repr(e))
    f.close()
except Exception as e:
    print('open err', repr(e))

time.sleep(0.5)
ports = sorted(glob.glob('/dev/ttyUSB*'))
if ports:
    s = serial.Serial(ports[0], 38400, timeout=0.4)
    s.reset_input_buffer()
    s.write(bytes([0x45, 0x4C, 0x01, 0x00])); s.flush(); time.sleep(0.3)
    r = s.read(32)
    print('probe:', r.hex(' ') if r else '(sin respuesta)')
    s.close()
