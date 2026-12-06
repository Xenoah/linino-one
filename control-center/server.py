#!/usr/bin/env python
# -*- coding: utf-8 -*-
"""Linino Control Center - runs ON the Linino ONE (Python 2.7, OpenWrt AA).

lininoIO exposes the ATmega32u4 pins as Linux sysfs devices:
  GPIO  /sys/class/gpio/D2..D13        (exported from gpiochip100)
  ADC   /sys/bus/iio/devices/iio:device0/in_voltage_A0..A5_raw (10 bit)
  PWM   /sys/class/pwm/pwmchip0/D3,D5,D6,D9,D10,D11
This server samples them, runs an automation rule engine and serves a web UI.
"""
import os, sys, time, json, threading, subprocess, re, fcntl, socket, struct, collections
import BaseHTTPServer, SocketServer, urlparse

PORT = 8080
BASE = os.path.dirname(os.path.abspath(__file__))
WWW = os.path.join(BASE, 'www')
CONF_DIR = '/etc/linino-cc'
CONF = CONF_DIR + '/config.json'
IIO = '/sys/bus/iio/devices/iio:device0'
GPIO = '/sys/class/gpio'
PWMCHIP = '/sys/class/pwm/pwmchip0'
LEDS = {'LED_usb': '/sys/class/leds/usb'}
DIGITAL = ['D2', 'D3', 'D4', 'D5', 'D6', 'D8', 'D9', 'D10', 'D11', 'D12', 'D13']
ANALOG = ['A0', 'A1', 'A2', 'A3', 'A4', 'A5']
SAMPLE_HZ = 5
HISTORY_SEC = 600
PWM_PERIOD = 4000000  # ns (250 Hz); driver resolution is 15625 ns -> 256 steps
MORSE = {
    'A': '.-', 'B': '-...', 'C': '-.-.', 'D': '-..', 'E': '.', 'F': '..-.', 'G': '--.', 'H': '....',
    'I': '..', 'J': '.---', 'K': '-.-', 'L': '.-..', 'M': '--', 'N': '-.', 'O': '---', 'P': '.--.',
    'Q': '--.-', 'R': '.-.', 'S': '...', 'T': '-', 'U': '..-', 'V': '...-', 'W': '.--', 'X': '-..-',
    'Y': '-.--', 'Z': '--..', '0': '-----', '1': '.----', '2': '..---', '3': '...--', '4': '....-',
    '5': '.....', '6': '-....', '7': '--...', '8': '---..', '9': '----.', '.': '.-.-.-', ',': '--..--',
    '?': '..--..', '!': '-.-.--', '/': '-..-.', '@': '.--.-.', '-': '-....-',
}

lock = threading.RLock()
history = collections.deque(maxlen=HISTORY_SEC * SAMPLE_HZ)   # (t, a0..a5)
sys_history = collections.deque(maxlen=HISTORY_SEC)            # (t, cpu%, mem%)
events = collections.deque(maxlen=300)
event_seq = [0]
state = {
    'adc': [0] * 6, 'din': {}, 'button': 0, 'sys': {}, 'wifi': {},
    'pins': {}, 'rules': [], 'pwm_pins': [], 'morse_busy': False,
}
dirty = [False]
started = time.time()


# ---------------------------------------------------------------- helpers
def rd(path):
    with open(path) as f:
        return f.read().strip()


def wr(path, val):
    with open(path, 'w') as f:
        f.write(str(val))


def log(msg, level='info'):
    with lock:
        event_seq[0] += 1
        events.append({'id': event_seq[0], 't': time.time(), 'level': level, 'msg': msg})


def save_config_soon():
    dirty[0] = True


def save_config():
    with lock:
        data = {'pins': state['pins'], 'rules': [strip_rule(r) for r in state['rules']]}
    if not os.path.isdir(CONF_DIR):
        os.makedirs(CONF_DIR)
    tmp = CONF + '.tmp'
    with open(tmp, 'w') as f:
        json.dump(data, f, indent=1)
    os.rename(tmp, CONF)


def strip_rule(r):
    return dict((k, v) for k, v in r.items() if not k.startswith('_'))


# ---------------------------------------------------------------- hardware setup
def setup_hardware():
    # ADC
    try:
        wr(IIO + '/enable', 1)
    except Exception as e:
        log('ADC enable failed: %s' % e, 'error')
    # GPIO: export MCU lines until every pin we need has a named node
    if [p for p in DIGITAL if not os.path.exists(os.path.join(GPIO, p))]:
        for n in range(100, 140):
            before = set(os.listdir(GPIO))
            try:
                wr(GPIO + '/export', n)
            except (IOError, OSError):
                continue
            new = set(os.listdir(GPIO)) - before
            # keep only the pins we use; give everything else back
            if not (new & set(DIGITAL)):
                try:
                    wr(GPIO + '/unexport', n)
                except (IOError, OSError):
                    pass
    # PWM
    try:
        for i in range(int(rd(PWMCHIP + '/npwm'))):
            try:
                wr(PWMCHIP + '/export', i)
            except (IOError, OSError):
                pass
    except Exception as e:
        log('PWM init failed: %s' % e, 'error')
    state['pwm_pins'] = sorted([p for p in DIGITAL if os.path.exists(os.path.join(PWMCHIP, p))],
                               key=lambda p: int(p[1:]))
    for p in state['pwm_pins']:
        try:
            wr(os.path.join(PWMCHIP, p, 'enable'), 0)
            wr(os.path.join(PWMCHIP, p, 'period'), PWM_PERIOD)
        except Exception as e:
            log('PWM %s setup failed: %s' % (p, e), 'error')
    try:
        wr(LEDS['LED_usb'] + '/trigger', 'none')
    except Exception:
        pass


def default_pins():
    pins = {}
    for p in DIGITAL:
        pins[p] = {'mode': 'in', 'value': 0, 'duty': 0}
    pins['D13'] = {'mode': 'out', 'value': 0, 'duty': 0}
    pins['LED_usb'] = {'mode': 'out', 'value': 0, 'duty': 0}
    return pins


def apply_pin(name):
    """Push state['pins'][name] to hardware."""
    cfg = state['pins'][name]
    if name in LEDS:
        wr(LEDS[name] + '/brightness', 255 if cfg['value'] else 0)
        return
    gp = os.path.join(GPIO, name)
    is_pwm = name in state['pwm_pins']
    if is_pwm and cfg['mode'] != 'pwm':
        wr(os.path.join(PWMCHIP, name, 'enable'), 0)
    if cfg['mode'] == 'in':
        wr(gp + '/direction', 'in')
    elif cfg['mode'] == 'out':
        wr(gp + '/direction', 'high' if cfg['value'] else 'low')
    elif cfg['mode'] == 'pwm' and is_pwm:
        wr(gp + '/direction', 'low')
        pd = os.path.join(PWMCHIP, name)
        ns = int(PWM_PERIOD * max(0.0, min(100.0, float(cfg['duty']))) / 100.0)
        ns = (ns // 15625) * 15625
        wr(pd + '/duty_cycle', ns)
        wr(pd + '/enable', 1 if ns > 0 else 0)


def set_pin(name, mode=None, value=None, duty=None, source='ui'):
    with lock:
        if name not in state['pins']:
            raise ValueError('unknown pin %s' % name)
        cfg = state['pins'][name]
        old = dict(cfg)
        if mode is not None:
            if mode == 'pwm' and name not in state['pwm_pins']:
                raise ValueError('%s does not support PWM' % name)
            if mode not in ('in', 'out', 'pwm'):
                raise ValueError('bad mode')
            cfg['mode'] = mode
        if value is not None:
            cfg['value'] = 1 if int(value) else 0
        if duty is not None:
            cfg['duty'] = max(0, min(100, int(round(float(duty)))))
        apply_pin(name)
        save_config_soon()
    if old.get('mode') != cfg['mode']:
        log(u'%s -> %s (%s)' % (name, cfg['mode'].upper(), source))
    elif source != 'rule-follow' and cfg['mode'] == 'out' and old.get('value') != cfg['value']:
        log('%s = %s (%s)' % (name, 'HIGH' if cfg['value'] else 'LOW', source))


def load_config():
    pins = default_pins()
    rules = []
    try:
        data = json.load(open(CONF))
        for k, v in data.get('pins', {}).items():
            if k in pins:
                pins[k].update(v)
        rules = data.get('rules', [])
    except (IOError, ValueError):
        log('no saved config, using defaults')
    state['pins'] = pins
    state['rules'] = rules
    for p in pins:
        try:
            if pins[p]['mode'] == 'pwm' and p not in state['pwm_pins']:
                pins[p]['mode'] = 'in'
            apply_pin(p)
        except Exception as e:
            log('apply %s failed: %s' % (p, e), 'error')


# ---------------------------------------------------------------- sensors
def read_button():
    # gpio-20 is owned by gpio-keys (WLAN/config button) - read its level via debugfs
    try:
        for line in open('/sys/kernel/debug/gpio'):
            if 'gpio-20 ' in line:
                return 1 if line.rstrip().endswith('lo') else 0
    except IOError:
        pass
    return 0


_cpu_prev = [None]


def read_cpu():
    v = [int(x) for x in open('/proc/stat').readline().split()[1:]]
    idle, total = v[3] + (v[4] if len(v) > 4 else 0), sum(v)
    prev = _cpu_prev[0]
    _cpu_prev[0] = (idle, total)
    if not prev or total == prev[1]:
        return 0.0
    return round(100.0 * (1 - float(idle - prev[0]) / (total - prev[1])), 1)


def read_mem():
    m = {}
    for line in open('/proc/meminfo'):
        k, v = line.split(':', 1)
        m[k] = int(v.split()[0])
    used = m['MemTotal'] - m['MemFree'] - m.get('Buffers', 0) - m.get('Cached', 0)
    return m['MemTotal'], used


def get_ip(ifname='wlan0'):
    try:
        s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
        return socket.inet_ntoa(fcntl.ioctl(s.fileno(), 0x8915, struct.pack('256s', ifname[:15]))[20:24])
    except Exception:
        return None


def read_wifi():
    info = {'ip': get_ip()}
    try:
        out = subprocess.Popen(['iw', 'dev', 'wlan0', 'link'], stdout=subprocess.PIPE).communicate()[0]
        for key, rx in (('ssid', r'SSID: (.*)'), ('signal', r'signal: (-?\d+)'),
                        ('bitrate', r'tx bitrate: ([\d.]+)'), ('freq', r'freq: (\d+)')):
            m = re.search(rx, out)
            if m:
                info[key] = m.group(1)
        info['signal'] = int(info['signal']) if 'signal' in info else None
    except Exception:
        pass
    return info


def read_sys():
    total, used = read_mem()
    st = os.statvfs('/overlay')
    rss = 0
    for line in open('/proc/self/status'):
        if line.startswith('VmRSS'):
            rss = int(line.split()[1])
    up = float(open('/proc/uptime').read().split()[0])
    return {
        'cpu': read_cpu(), 'load': open('/proc/loadavg').read().split()[:3],
        'mem_total': total, 'mem_used': used, 'uptime': int(up),
        'flash_free': st.f_bavail * st.f_frsize // 1024, 'flash_total': st.f_blocks * st.f_frsize // 1024,
        'rss': rss, 'hostname': socket.gethostname(), 'time': time.strftime('%Y-%m-%d %H:%M:%S'),
        'server_uptime': int(time.time() - started),
    }


# ---------------------------------------------------------------- rule engine
def src_value(src):
    if src in ANALOG:
        return state['adc'][ANALOG.index(src)]
    if src in DIGITAL:
        return state['din'].get(src, state['pins'].get(src, {}).get('value', 0))
    if src == 'button':
        return state['button']
    if src == 'cpu':
        return state['sys'].get('cpu', 0)
    if src == 'signal':
        return state['wifi'].get('signal') or -100
    if src == 'time':
        return time.strftime('%H:%M')
    return None


def compare(v, op, ref, prev=None, hyst=0):
    """prev = last result; hyst widens the threshold once the condition is
    active so noisy analog inputs don't flap around it (Schmitt trigger)."""
    if isinstance(v, basestring):
        ref = unicode(ref)
    else:
        try:
            ref = float(ref)
        except (TypeError, ValueError):
            return False
    if op == '>':
        return v > (ref - hyst if prev else ref)
    if op == '<':
        return v < (ref + hyst if prev else ref)
    if op == '==':
        return v == ref
    if op == '!=':
        return v != ref
    return False


def do_action(r, firing):
    act, tgt, arg = r.get('act'), r.get('target'), r.get('arg')
    name = r.get('name') or 'rule'
    if act == 'set':
        val = arg if firing else r.get('else')
        if val in (None, ''):
            return
        set_pin(tgt, mode='out', value=int(val), source='rule:' + name)
    elif act == 'toggle' and firing:
        with lock:
            cur = state['pins'][tgt]['value']
        set_pin(tgt, mode='out', value=0 if cur else 1, source='rule:' + name)
    elif act == 'pwm':
        val = arg if firing else r.get('else')
        if val in (None, ''):
            return
        set_pin(tgt, mode='pwm', duty=float(val), source='rule:' + name)
    elif act == 'blink' and firing:
        start_pattern(tgt, [(1, 0.15), (0, 0.15)] * max(1, min(20, int(arg or 3))))
    elif act == 'morse' and firing:
        start_morse(arg or 'SOS', tgt or 'D13')
    elif act == 'log' and firing:
        log('%s: %s' % (name, arg or 'triggered'), 'rule')


def run_rules():
    with lock:
        rules = list(state['rules'])
    for r in rules:
        if not r.get('enabled', True):
            continue
        try:
            src = r.get('src')
            v = src_value(src)
            if r.get('act') == 'follow':
                # continuous: PWM duty follows an analog input (0-1023 -> 0-100 %)
                lo, hi = float(r.get('lo', 0)), float(r.get('hi', 1023))
                duty = 0 if hi == lo else (float(v) - lo) / (hi - lo) * 100.0
                duty = int(max(0, min(100, duty)))
                if r.get('invert'):
                    duty = 100 - duty
                with lock:
                    cfg = state['pins'][r['target']]
                    changed = cfg['mode'] != 'pwm' or abs(cfg['duty'] - duty) >= 1
                if changed:
                    set_pin(r['target'], mode='pwm', duty=duty, source='rule-follow')
                continue
            prev = r.get('_state')
            hyst = float(r.get('hyst', 10 if src in ANALOG else 0))
            cond = compare(v, r.get('op', '>'), r.get('val'), prev, hyst)
            if prev is None:
                r['_state'] = cond
                if cond and r.get('act') in ('set', 'pwm'):
                    do_action(r, True)
                continue
            if cond != prev:
                r['_state'] = cond
                if cond:
                    log('rule "%s" fired (%s=%s)' % (r.get('name', ''), src, v), 'rule')
                do_action(r, cond)
        except Exception as e:
            if not r.get('_err'):
                log('rule "%s" error: %s' % (r.get('name', ''), e), 'error')
            r['_err'] = True


# ---------------------------------------------------------------- patterns / morse
pattern_lock = threading.Lock()


def start_pattern(pin, steps, label=None):
    def run():
        if not pattern_lock.acquire(False):
            log('LED pattern busy, skipped', 'warn')
            return
        state['morse_busy'] = label or True
        try:
            with lock:
                saved = dict(state['pins'][pin])
            for val, dur in steps:
                set_pin(pin, mode='out', value=val, source='rule-follow')
                time.sleep(dur)
            with lock:
                state['pins'][pin].update(saved)
                apply_pin(pin)
        finally:
            state['morse_busy'] = False
            pattern_lock.release()
    t = threading.Thread(target=run)
    t.daemon = True
    t.start()


def start_morse(text, pin='D13', unit=0.12):
    steps = []
    for word in text.upper().split():
        for ch in word:
            code = MORSE.get(ch)
            if not code:
                continue
            for sym in code:
                steps.append((1, unit if sym == '.' else unit * 3))
                steps.append((0, unit))
            steps.append((0, unit * 2))
        steps.append((0, unit * 4))
    if steps:
        log('Morse "%s" on %s' % (text, pin))
        start_pattern(pin, steps, label=text)


# ---------------------------------------------------------------- sampler thread
def sampler():
    period = 1.0 / SAMPLE_HZ
    n = 0
    while True:
        t0 = time.time()
        try:
            adc = []
            for a in ANALOG:
                try:
                    adc.append(int(rd('%s/in_voltage_%s_raw' % (IIO, a))))
                except (IOError, ValueError):
                    adc.append(-1)
            din = {}
            for p in DIGITAL:
                if state['pins'][p]['mode'] == 'in':
                    try:
                        din[p] = int(rd(os.path.join(GPIO, p, 'value')))
                    except (IOError, ValueError):
                        pass
            btn = read_button()
            with lock:
                if btn != state['button']:
                    log('button %s' % ('pressed' if btn else 'released'))
                state['adc'], state['din'], state['button'] = adc, din, btn
                history.append((round(t0, 2),) + tuple(adc))
            if n % SAMPLE_HZ == 0:
                s = read_sys()
                with lock:
                    state['sys'] = s
                    sys_history.append((int(t0), s['cpu'], round(100.0 * s['mem_used'] / s['mem_total'], 1)))
            if n % (SAMPLE_HZ * 5) == 0:
                w = read_wifi()
                with lock:
                    state['wifi'] = w
            run_rules()
        except Exception as e:
            log('sampler error: %s' % e, 'error')
        n += 1
        time.sleep(max(0.0, period - (time.time() - t0)))


def saver():
    while True:
        time.sleep(10)
        if dirty[0]:
            dirty[0] = False
            try:
                save_config()
            except Exception as e:
                log('save failed: %s' % e, 'error')


# ---------------------------------------------------------------- tools
def wifi_scan():
    out = subprocess.Popen(['iw', 'dev', 'wlan0', 'scan'], stdout=subprocess.PIPE,
                           stderr=subprocess.STDOUT).communicate()[0]
    aps, cur = [], None
    for line in out.splitlines():
        m = re.match(r'^BSS ([0-9a-f:]{17})', line)
        if m:
            cur = {'bssid': m.group(1), 'ssid': '', 'signal': None, 'freq': None,
                   'assoc': 'associated' in line, 'secure': False}
            aps.append(cur)
            continue
        if cur is None:
            continue
        s = line.strip()
        if s.startswith('SSID:'):
            cur['ssid'] = s[5:].strip()
        elif s.startswith('signal:'):
            cur['signal'] = float(s.split()[1])
        elif s.startswith('freq:'):
            cur['freq'] = int(s.split()[1])
        elif s.startswith('RSN:') or s.startswith('WPA:') or 'Privacy' in s:
            cur['secure'] = True
    aps.sort(key=lambda a: -(a['signal'] or -999))
    return aps


def i2c_scan():
    found = []
    fd = os.open('/dev/i2c-0', os.O_RDWR)
    try:
        for a in range(0x08, 0x78):
            try:
                fcntl.ioctl(fd, 0x0703, a)
                os.read(fd, 1)
                found.append(a)
            except (IOError, OSError):
                pass
    finally:
        os.close(fd)
    return found


def capture(ch, n):
    path = '%s/in_voltage_%s_raw' % (IIO, ch)
    f = open(path)
    t0 = time.time()
    data = []
    for _ in range(n):
        f.seek(0)
        data.append(int(f.read().strip() or 0))
    dt = time.time() - t0
    f.close()
    return {'ch': ch, 'n': n, 'seconds': round(dt, 4), 'rate': round(n / dt, 1) if dt else 0, 'data': data}


# ---------------------------------------------------------------- HTTP
CTYPES = {'.html': 'text/html; charset=utf-8', '.js': 'application/javascript', '.css': 'text/css',
          '.svg': 'image/svg+xml', '.ico': 'image/x-icon', '.json': 'application/json'}


class Handler(BaseHTTPServer.BaseHTTPRequestHandler):
    server_version = 'LininoCC/1.0'

    def log_message(self, *a):
        pass

    def send_json(self, obj, code=200):
        body = json.dumps(obj, separators=(',', ':'))
        self.send_response(code)
        self.send_header('Content-Type', 'application/json')
        self.send_header('Cache-Control', 'no-store')
        self.send_header('Content-Length', str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def read_json(self):
        n = int(self.headers.getheader('content-length') or 0)
        return json.loads(self.rfile.read(n) or '{}')

    def do_GET(self):
        u = urlparse.urlparse(self.path)
        q = dict((k, v[0]) for k, v in urlparse.parse_qs(u.query).items())
        try:
            if u.path == '/api/state':
                since = int(q.get('ev', 0))
                with lock:
                    out = {
                        'adc': state['adc'], 'din': state['din'], 'button': state['button'],
                        'sys': state['sys'], 'wifi': state['wifi'], 'pins': state['pins'],
                        'pwm_pins': state['pwm_pins'], 'digital': DIGITAL, 'analog': ANALOG,
                        'rules': [dict(strip_rule(r), active=bool(r.get('_state')), error=bool(r.get('_err')))
                                  for r in state['rules']],
                        'events': [e for e in events if e['id'] > since],
                        'busy': state['morse_busy'],
                    }
                self.send_json(out)
            elif u.path == '/api/history':
                since = float(q.get('since', 0))
                with lock:
                    h = [s for s in history if s[0] > since]
                    sh = list(sys_history) if since == 0 else []
                self.send_json({'adc': h, 'sys': sh})
            elif u.path == '/api/wifiscan':
                self.send_json({'aps': wifi_scan()})
            elif u.path == '/api/i2cscan':
                self.send_json({'found': i2c_scan()})
            elif u.path == '/api/capture':
                ch = q.get('ch', 'A0')
                if ch not in ANALOG:
                    raise ValueError('bad channel')
                self.send_json(capture(ch, max(10, min(2000, int(q.get('n', 500))))))
            else:
                self.serve_static(u.path)
        except Exception as e:
            self.send_json({'error': str(e)}, 500)

    def do_POST(self):
        u = urlparse.urlparse(self.path)
        try:
            body = self.read_json()
            if u.path == '/api/pin':
                set_pin(body['pin'], body.get('mode'), body.get('value'), body.get('duty'))
                self.send_json({'ok': True, 'pin': state['pins'][body['pin']]})
            elif u.path == '/api/rules':
                rules = body.get('rules', [])
                for r in rules:
                    for k in [k for k in r if k.startswith('_') or k in ('active', 'error')]:
                        del r[k]
                with lock:
                    state['rules'] = rules
                save_config_soon()
                log('rules updated (%d)' % len(rules))
                self.send_json({'ok': True})
            elif u.path == '/api/morse':
                start_morse(body.get('text', 'SOS')[:64], body.get('pin', 'D13'), float(body.get('unit', 0.12)))
                self.send_json({'ok': True})
            elif u.path == '/api/blink':
                start_pattern(body.get('pin', 'D13'), [(1, 0.1), (0, 0.1)] * int(body.get('n', 5)))
                self.send_json({'ok': True})
            else:
                self.send_json({'error': 'not found'}, 404)
        except Exception as e:
            self.send_json({'error': str(e)}, 400)

    def serve_static(self, path):
        if path in ('', '/'):
            path = '/index.html'
        full = os.path.normpath(os.path.join(WWW, path.lstrip('/')))
        if not full.startswith(WWW) or not os.path.isfile(full):
            self.send_json({'error': 'not found'}, 404)
            return
        data = open(full, 'rb').read()
        self.send_response(200)
        self.send_header('Content-Type', CTYPES.get(os.path.splitext(full)[1], 'application/octet-stream'))
        self.send_header('Content-Length', str(len(data)))
        self.end_headers()
        self.wfile.write(data)


class Server(SocketServer.ThreadingMixIn, BaseHTTPServer.HTTPServer):
    daemon_threads = True
    allow_reuse_address = True


def main():
    setup_hardware()
    load_config()
    log('Linino Control Center started (PWM: %s)' % ', '.join(state['pwm_pins']))
    for fn in (sampler, saver):
        t = threading.Thread(target=fn)
        t.daemon = True
        t.start()
    srv = Server(('0.0.0.0', PORT), Handler)
    try:
        srv.serve_forever()
    finally:
        if dirty[0]:
            save_config()


if __name__ == '__main__':
    main()
