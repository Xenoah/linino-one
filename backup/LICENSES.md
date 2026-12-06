# Third-party licenses (backup/)

> **Unofficial dump.** The firmware in this directory was read with avrdude from a privately owned Linino ONE.
> It is not affiliated with or endorsed by dog hunter, Linino.org, Arduino or any other rights holder, and comes
> with no warranty. **This directory (or the whole repository) may be removed or made private at any time without notice**,
> e.g. on request from a rights holder. Arduino, Linino and dog hunter names/trademarks belong to their owners.

The repository's MIT license does **not** apply to this directory.

| Component | Where | License | Upstream / notice |
|---|---|---|---|
| lininoIO / bathos-mcuio (app area 0x0000–0x6FFF) | `mcu_flash_original*.hex`, `source/bathos-mcuio-86083397a0b1.tar.gz` | GPL-2.0 (a few files GPL-2.0-or-later or public domain; see README) | https://github.com/linino/bathos-mcuio/commit/86083397a0b14814aea3250d280d3eb6bbff0b4c — `COPYING` inside the tarball |
| avr-libc (linked into the app with `-lc`) | inside the app binary | Modified BSD (3-clause) | `source/avr-libc-LICENSE.txt` |
| libgcc (linked into the app) | inside the app binary | GPL-3.0 with GCC Runtime Library Exception | https://www.gnu.org/licenses/gcc-exception-3.1.html |
| Arduino Caterina bootloader, Yun noblink (0x7000–0x7FFF) | `mcu_flash_original.hex`, `source/caterina/` | Dean Camera permissive license (HPND-style, "MIT-modified"); Makefile public domain | https://github.com/arduino/ArduinoCore-avr/tree/4d8d41e95cfd8e71a91f158841ef2b2097d033f2/bootloaders/caterina — notice at top of `source/caterina/Caterina.c` |
| LUFA-111009 (linked into the bootloader) | inside the bootloader binary | Dean Camera permissive license | `source/LUFA-111009-License.txt` |
| EEPROM dump | `mcu_eeprom_original.hex` | — (all 0xFF, no content) | — |

GPL-2.0 corresponding source for the app binary is provided in `source/` (upstream commit identified from the
version string embedded in the binary; a bit-exact rebuild has not been verified).

Details (in Japanese): [README.md](README.md)
