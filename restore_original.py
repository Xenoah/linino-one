"""Linino ONE: restore the original MCU firmware (backed up 2026-12-06).

Usage:  python restore_original.py
Writes backup/mcu_flash_original_app.hex (app area 0x0000-0x6FFF only,
bootloader untouched) and backup/mcu_eeprom_original.hex via the Caterina bootloader.
"""
import os, subprocess, sys, time
import serial
import serial.tools.list_ports as lp

HERE = os.path.dirname(os.path.abspath(__file__))
AVRDUDE = os.path.expanduser(r'~\.platformio\packages\tool-avrdude\avrdude.exe')
CONF = os.path.expanduser(r'~\.platformio\packages\tool-avrdude\avrdude.conf')
# Relative paths + cwd=HERE: avrdude cannot open non-ASCII (e.g. Japanese) absolute paths
FLASH = 'backup/mcu_flash_original_app.hex'
EEPROM = 'backup/mcu_eeprom_original.hex'
for f in (FLASH, EEPROM):
    if not os.path.isfile(os.path.join(HERE, f)):
        sys.exit(f'missing {f}')


BOOTLOADER_IDS = ('VID:PID=2341:0041',)          # Caterina ("Arduino Yun bootloader")
BOARD_IDS = ('VID:PID=2A03:', 'VID:PID=2341:')    # original fw 2A03:0001, sketches 2A03:8001


def ports_matching(ids):
    return sorted(p.device for p in lp.comports() if any(i in p.hwid.upper() for i in ids))


boot = ports_matching(BOOTLOADER_IDS)
if boot:
    # Already in the bootloader (e.g. app area empty after an erase) - no touch needed
    port = boot[0]
else:
    cur = ports_matching(BOARD_IDS)
    if not cur:
        sys.exit('Linino ONE not found (no USB VID 2A03/2341 port)')
    before = {p.device for p in lp.comports()}
    print('board port:', cur[0], '-> 1200bps touch')
    s = serial.Serial()
    s.port, s.baudrate = cur[0], 1200
    s.open(); s.dtr = False; time.sleep(0.1); s.close()
    port, t = None, time.time()
    while time.time() - t < 8 and not port:
        new = [d for d in (p.device for p in lp.comports()) if d not in before]
        port = new[0] if new else None
        time.sleep(0.2)
    port = port or cur[0]
print('bootloader port:', port)
time.sleep(0.5)

cmd = [AVRDUDE, '-C', CONF, '-p', 'atmega32u4', '-c', 'avr109', '-P', port, '-b', '57600',
       '-U', f'flash:w:{FLASH}:i', '-U', f'eeprom:w:{EEPROM}:i']
sys.exit(subprocess.call(cmd, cwd=HERE))
