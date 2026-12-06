# Linino ONE MCU firmware archive

> [!WARNING]
> **非公式の吸い出しです。** このディレクトリのファームウェアは、個人が所有する Linino ONE 実機から avrdude で読み出したもので、
> dog hunter / Linino.org / Arduino を含む権利者・メーカーとは一切関係がなく、承認も受けていません。
> 内容の正確性・動作は保証しません。書き込みは自己責任で行ってください。
> **権利者からの要請などにより、このディレクトリ（または本リポジトリ）を予告なく削除・非公開にすることがあります。**
>
> *Unofficial dump. Read from a privately owned Linino ONE; not affiliated with or endorsed by dog hunter, Linino.org,
> Arduino or any other rights holder. No warranty. May be removed or made private at any time without notice.*

Linino ONE（dog hunter / Linino.org）の ATmega32u4 に工場出荷時から入っていたファームウェアの吸い出しと、その出所・ソース・ライセンスの記録。
Linino.org のサービス（`download.linino.org` のパッケージ配布など）は終了しているため、アーカイブとして残す。

**このディレクトリはリポジトリ全体の MIT ライセンスの対象外。** 各ファームウェアはそれぞれの権利者のライセンスに従う（一覧: [LICENSES.md](LICENSES.md)）。
Arduino、Linino、dog hunter 等の名称・商標は各権利者に帰属する。

## 吸い出したファイル

2026-12-06、avrdude（avr109 / Caterina 経由）で読み出し。2回読み出して一致を確認済み。

| ファイル | 範囲 | 内容 |
|---|---|---|
| `mcu_flash_original.hex` | 0x0000–0x7FFF（32KB 全域） | アプリ領域 + ブートローダ |
| `mcu_flash_original_app.hex` | 0x0000–0x6FFF | アプリ領域のみ（復元用。`../restore_original.py` が使う） |
| `mcu_eeprom_original.hex` | EEPROM 1KB | 全バイト 0xFF（未使用。著作物を含まない） |

## アプリ領域（0x0000–0x6D37）: lininoIO / bathos-mcuio

### 特定
- バイナリ内の文字列: `lininoIO: git 8608339 built lun 2014-10-13 11:33:47 colosimo@...`、`__bathos_free_buffer`、`mcuio: ...`
- USB ディスクリプタ: Manufacturer `Dog Hunter` / Product `Linino` / Serial `00000`（VID:PID `2A03:0001`）
- 対応するソース: **[linino/bathos-mcuio](https://github.com/linino/bathos-mcuio) コミット [`86083397a0b1`](https://github.com/linino/bathos-mcuio/commit/86083397a0b14814aea3250d280d3eb6bbff0b4c)**
  （2014-10-12, Aurelio Colosimo, "tasks/yun-gpios.cfg: gpio mapping labels made coherent with Linino One"）。fork 元 [ciminaghi/bathos-mcuio](https://github.com/ciminaghi/bathos-mcuio) にも同コミットあり
- 役割: BATHOS（小さなベアメタルOS）上で mcuio プロトコルを動かし、MCU の GPIO / ADC / PWM / I²C（ビットバング: SDA=D2, SCL=D3）を Linux 側（AR9331）へ公開。USB シリアルは Linux コンソールの中継
- ビルド設定は `configs/yun_defconfig`（`CONFIG_MCUIO_GPIO_MAP_YUN`, `CONFIG_MCUIO_BITBANG_I2C_SDA=17/SCL=16` など。実機で gpio117=D2, gpio116=D3 を確認）

### ライセンス（2026-12-06 再調査）
| 対象 | ライセンス | 根拠 |
|---|---|---|
| bathos-mcuio 全体 | **GPL-2.0** | リポジトリ直下 `COPYING`（GPLv2 全文）、GitHub の判定も GPL-2.0。ほとんどのファイルは個別ヘッダなし＝直下の COPYING に従う |
| `lib/udelay.c` | GPL-2.0-or-later | ヘッダ「Copyright (C) 2013 CERN ... GPL, version 2 or any later version」 |
| `pp_printf/printf.c`, `vsprintf-none.c`, `vsprintf-xint.c`, `Makefile` | Public domain | ヘッダ「Alessandro Rubini for CERN, 2011 -- public domain」 |
| `pp_printf/vsprintf-full.c` | GPL-2.0 | 旧 Linux カーネル由来（Linus Torvalds 1991, 1992） |
| `scripts/kconfig/*` | GPL-2.0 | Linux カーネルの kconfig 由来（ビルドツール。バイナリには入らない） |

→ バイナリ全体としては **GPL-2.0** として扱う。

リンクされるツールチェーンのライブラリ（`arch-atmega/Makefile` の `-nostdlib ... -lc` と、トップ `Makefile` の libgcc）:
- **avr-libc**: Modified BSD License（3条項）。バイナリ再配布時は著作権表示と条項の同梱が必要 → 全文を `source/avr-libc-LICENSE.txt` に同梱
  （2014年当時の avr-libc 版は特定できていない。同梱したのは現行版 `avrdudes/avr-libc@86f504ec` の LICENSE で、条項は同一の Modified BSD）
- **libgcc**: GPL-3.0 + GCC Runtime Library Exception。例外により、生成物の配布条件は制約されない

### GPL-2.0 の対応
GPL-2.0 のバイナリを再配布するため、対応するソースを同梱している:
`source/bathos-mcuio-86083397a0b1.tar.gz`（上記コミットの GitHub tarball。GitHub の archive と中身 253 ファイルが一致することを確認済み）。

このバイナリを上記ソースから再ビルドしてバイト一致するかは未確認（2014年当時の avr-gcc / avr-libc とビルド環境が必要）。バイナリ内のバージョン文字列がこのコミットを指していることを根拠にしている。

## ブートローダ（0x7000–0x7FFF）: Arduino Caterina（Yun, noblink）

### 特定
- バイナリ内の文字列: `CATERINA`、USB ディスクリプタ `Arduino Yun` / `Arduino LLC`（ブートローダ時 VID:PID `2341:0041`）
- **Arduino 公式の [`Caterina-Yun-noblink.hex`](https://github.com/arduino/ArduinoCore-avr/blob/4d8d41e95cfd8e71a91f158841ef2b2097d033f2/bootloaders/caterina/Caterina-Yun-noblink.hex) とバイト単位で完全一致**（4029 バイト）
  - 同じ場所にある `Caterina-LininoOne.hex` とは一致しない
- ソース: [arduino/ArduinoCore-avr `bootloaders/caterina`](https://github.com/arduino/ArduinoCore-avr/tree/4d8d41e95cfd8e71a91f158841ef2b2097d033f2/bootloaders/caterina)（LUFA-111009 を使ってビルド）

### ライセンス（2026-12-06 再調査）
| 対象 | ライセンス | 根拠 |
|---|---|---|
| `Caterina.c/.h`, `Descriptors.c/.h` | Dean Camera の permissive license（HPND 系、"MIT-modified" とも呼ばれる） | 各ファイル冒頭。Debian の arduino-core-avr パッケージも "MIT-modified" と記載 |
| `Makefile` | Public domain | 冒頭「Released to the Public Domain」 |
| LUFA-111009（リンクされるライブラリ部分） | 同系統の Dean Camera の permissive license | [abcminiuser/lufa `LUFA-111009`](https://github.com/abcminiuser/lufa/blob/LUFA-111009/LUFA/License.txt) の `LUFA/License.txt` → `source/LUFA-111009-License.txt` に同梱 |
| ArduinoCore-avr リポジトリ全体 | LGPL-2.1+（Debian の分類での包括指定） | Caterina のファイルには上記の個別ライセンスが優先 |

条件は「著作権表示と許諾文・免責文を全コピーと付属文書に残す」「作者名を宣伝に使わない」。
許諾文の全文は `source/caterina/Caterina.c` 冒頭と `source/LUFA-111009-License.txt`。

```
Copyright 2011  Dean Camera (dean [at] fourwalledcubicle [dot] com)

Permission to use, copy, modify, distribute, and sell this software and its
documentation for any purpose is hereby granted without fee, provided that the
above copyright notice appear in all copies and that both that the copyright
notice and this permission notice and warranty disclaimer appear in supporting
documentation, and that the name of the author not be used in advertising or
publicity pertaining to distribution of the software without specific, written
prior permission.

The author disclaim all warranties with regard to this software, including all
implied warranties of merchantability and fitness. In no event shall the author
be liable for any special, indirect or consequential damages or any damages
whatsoever resulting from loss of use, data or profits, whether in an action of
contract, negligence or other tortious action, arising out of or in connection
with the use or performance of this software.
```

## 同梱ソース（`source/`）

| パス | 出所 | 一致確認 |
|---|---|---|
| `bathos-mcuio-86083397a0b1.tar.gz` | GitHub API tarball `linino/bathos-mcuio@86083397a0b1` | GitHub archive と展開後の中身が一致 |
| `caterina/*` | `arduino/ArduinoCore-avr@4d8d41e9`（`.source-commit`） | git blob ハッシュが上流と一致（改行・文字コード変換なし） |
| `LUFA-111009-License.txt` | `abcminiuser/lufa@LUFA-111009` の `LUFA/License.txt` | raw ダウンロード |
| `avr-libc-LICENSE.txt` | `avrdudes/avr-libc@86f504ec` の `LICENSE` | raw ダウンロード |

## 書き戻し

```
python ../restore_original.py
```

アプリ領域だけを書く（ブートローダは触らない）。詳細は `../README.md`。
