import serial, time, glob

def log(*a):
    print(time.strftime('%H:%M:%S'), *a, flush=True)

def cmd(s, c, p, wait=0.35, maxb=96):
    try:
        s.reset_input_buffer()
        s.write(bytes([0x45, 0x4C, c, p])); s.flush()
        time.sleep(wait)
        return s.read(maxb)
    except Exception as e:
        log("err cmd:", e); return None

def dec(d, idx):
    if not d or len(d) < 4 + (idx + 1) * 3: return None
    b0, b1, b2 = d[4 + idx * 3], d[5 + idx * 3], d[6 + idx * 3]
    if b0 == 0 and b1 == 0: return None
    adc = (b0 << 8) | b1
    exp = b2 if b2 < 128 else b2 - 256
    if 15 - exp < 0: return None
    return round(adc / (1 << (15 - exp)) * 230, 1)

log("watcher: esperando E2...")
while True:
    ports = sorted(glob.glob('/dev/ttyUSB*'))
    if not ports:
        time.sleep(1); continue
    p = ports[0]
    try:
        s = serial.Serial(p, 38400, timeout=0.5)
    except Exception:
        time.sleep(1); continue
    r = cmd(s, 0x01, 0x00)
    if not r or r[:2] != b'\x45\x4c':
        try: s.close()
        except Exception: pass
        time.sleep(1.5); continue
    log("ENGAGED", p, r.hex(' '))
    t0 = time.time(); last = None; fails = 0; n = 0
    while time.time() - t0 < 420:
        r = cmd(s, 0x03, 0x00, wait=0.5)
        if r is None or len(r) == 0:
            fails += 1
            if fails >= 3:
                log("pérdida de respuesta a los", round(time.time() - t0), "s")
                break
            time.sleep(2); continue
        fails = 0; n += 1
        v3, v4 = dec(r, 3), dec(r, 4)
        if v4 != last and (n % 1 == 0):
            log(f"t={round(time.time()-t0):3d}s h3={v3} h4={v4}")
            last = v4
        elif n % 40 == 0:
            log(f"t={round(time.time()-t0):3d}s (sigue vivo) h3={v3} h4={v4}")
        time.sleep(3)
    try: s.close()
    except Exception: pass
    log("sesión terminada tras", round(time.time() - t0), "s; reintento tras replug...")
    time.sleep(2)
