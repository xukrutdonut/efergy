import serial, glob, time

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

def probe(s):
    try:
        s.reset_input_buffer()
        s.write(bytes([0x45, 0x4C, 0x01, 0x00])); s.flush()
        time.sleep(0.3)
        return s.read(32)
    except Exception as e:
        log('err', e); return b''

log("watch_idle: esperando E2...")
while True:
    ports = sorted(glob.glob('/dev/ttyUSB*'))
    if not ports:
        time.sleep(2); continue
    try:
        s = serial.Serial(ports[0], 38400, timeout=0.4)
    except Exception:
        time.sleep(2); continue
    r = probe(s)
    if not r:
        try: s.close()
        except Exception: pass
        time.sleep(2); continue
    log("ENGAGED", ports[0], r.hex(' '))
    t0 = time.time()
    # 6 minutos SIN NINGUN TRAFICO
    time.sleep(360)
    log("pasados 360s sin tráfico, sondeando...")
    for k in range(6):
        t = round(time.time() - t0)
        r = probe(s)
        log(f"t={t}s probe ->", r.hex(' ') if r else "(sin respuesta)")
        time.sleep(10)
    log("fin test idle")
    try: s.close()
    except Exception: pass
    break
