import serial, time, glob

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

def find_port():
    p = sorted(glob.glob('/dev/ttyUSB*'))
    return p[0] if p else None

def openport():
    port = find_port()
    if not port: return None
    try:
        return serial.Serial(port, 38400, timeout=0.5)
    except Exception:
        return None

def cmd(s, c, p, wait=0.35, maxb=64):
    try:
        s.reset_input_buffer()
        s.write(bytes([0x45, 0x4C, c, p])); s.flush()
        time.sleep(wait)
        return s.read(maxb)
    except Exception as e:
        log("err cmd", e)
        return b''

def dec(d, idx):
    if len(d) < 4 + (idx + 1) * 3: return None
    b0, b1, b2 = d[4 + idx * 3], d[5 + idx * 3], d[6 + idx * 3]
    if b0 == 0 and b1 == 0: return None
    adc = (b0 << 8) | b1
    exp = b2 if b2 < 128 else b2 - 256
    if 15 - exp < 0: return None
    return round(adc / (1 << (15 - exp)) * 230, 1)

log("esperando dispositivo...")
s = None
while s is None:
    s = openport()
    if s is None: time.sleep(1)
log("puerto:", s.port)

while True:
    r = cmd(s, 0x01, 0x00)
    if r[:2] == b'\x45\x4c':
        log("probe OK:", r.hex(' ')); break
    log("esperando probe..."); time.sleep(2)

t0 = time.time(); last04 = 0; last03 = 0; lastprobe = 0
while time.time() - t0 < 200:
    now = time.time()
    if now - last04 >= 10:
        r = cmd(s, 0x04, 0x01); log("0x04 ->", r.hex(' ')); last04 = now
    if now - last03 >= 15:
        r = cmd(s, 0x03, 0x00, wait=0.6)
        log("0x03 len", len(r), "h3=", dec(r, 3), "h4=", dec(r, 4)); last03 = now
    if now - lastprobe >= 30:
        r = cmd(s, 0x01, 0x00); log("probe ->", r.hex(' ')); lastprobe = now
    time.sleep(0.5)
log("fin test")
s.close()
