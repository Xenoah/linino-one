# Linino ONE MCU firmware archive

Linino ONE（dog hunter / Linino.org）の ATmega32u4 に工場出荷時から入っていたファームウェアの吸い出しと、その出所・ソース・ライセンスの記録。
Linino.org のサービス（`download.linino.org` のパッケージ配布など）は終了しているため、アーカイブとして残す。

> **このディレクトリはリポジトリ全体の MIT ライセンスの対象外。** 各ファームウェアはそれぞれの作者のライセンスに従う。

## 吸い出したファイル

2026-12-06、avrdude（avr109 / Caterina 経由）で読み出し。2回読み出して一致を確認済み。

| ファイル | 範囲 | 内容 |
|---|---|---|
| `mcu_flash_original.hex` | 0x0000–0x7FFF（32KB 全域） | アプリ領域 + ブートローダ |
| `mcu_flash_original_app.hex` | 0x0000–0x6FFF | アプリ領域のみ（復元用。`../restore_original.py` が使う） |
| `mcu_eeprom_original.hex` | EEPROM 1KB | 全バイト 0xFF（未使用） |

## 中身の特定

### アプリ領域（0x0000–0x6D37）: lininoIO / bathos-mcuio

- バイナリ内の文字列: `lininoIO: git 8608339 built lun 2014-10-13 11:33:47 colosimo@...`、`__bathos_free_buffer`、`mcuio: ...`
- USB ディスクリプタ: Manufacturer `Dog Hunter` / Product `Linino` / Serial `00000`（VID:PID `2A03:0001`）
- 対応するソース: **[linino/bathos-mcuio](https://github.com/linino/bathos-mcuio) のコミット [`86083397a0b1`](https://github.com/linino/bathos-mcuio/commit/86083397a0b14814aea3250d280d3eb6bbff0b4c)**
  （2014-10-12, Aurelio Colosimo, "tasks/yun-gpios.cfg: gpio mapping labels made coherent with Linino One"）
  - fork 元 [ciminaghi/bathos-mcuio](https://github.com/ciminaghi/bathos-mcuio) にも同じコミットがある
- 役割: BATHOS（小さなベアメタルOS）上で mcuio プロトコルを動かし、MCU の GPIO / ADC / PWM / I²C を Linux 側（AR9331）へ公開する。USB シリアルは Linux コンソールの中継
- **ライセンス: GPL-2.0**（リポジトリの `COPYING`）
- ソース: `source/bathos-mcuio-86083397a0b1.tar.gz`（上記コミットの GitHub tarball そのまま）

このバイナリを上記ソースから再ビルドして一致するかまでは確認していない（2014年当時の avr-gcc とビルド設定が必要）。

### ブートローダ（0x7000–0x7FFF）: Arduino Caterina（Yun, noblink）

- バイナリ内の文字列: `CATERINA`、USB ディスクリプタ `Arduino Yun` / `Arduino LLC`（ブートローダ時 VID:PID `2341:0041`）
- **Arduino 公式の [`Caterina-Yun-noblink.hex`](https://github.com/arduino/ArduinoCore-avr/blob/4d8d41e95cfd8e71a91f158841ef2b2097d033f2/bootloaders/caterina/Caterina-Yun-noblink.hex) とバイト単位で完全一致**（4029 バイト）
  - 同じ場所にある `Caterina-LininoOne.hex` とは一致しない
- ソース: LUFA ベースの Caterina（[arduino/ArduinoCore-avr `bootloaders/caterina`](https://github.com/arduino/ArduinoCore-avr/tree/4d8d41e95cfd8e71a91f158841ef2b2097d033f2/bootloaders/caterina)）
- **ライセンス: LUFA / Dean Camera の許諾**（MIT 系の permissive license。著作権表示と許諾文の保持が条件。全文は `source/caterina/Caterina.c` 冒頭）
  ```
  Copyright 2011  Dean Camera (dean [at] fourwalledcubicle [dot] com)
  Permission to use, copy, modify, distribute, and sell this software and its
  documentation for any purpose is hereby granted without fee, provided that the
  above copyright notice appear in all copies and that both that the copyright
  notice and this permission notice and warranty disclaimer appear in supporting
  documentation, ...
  ```
- ソース: `source/caterina/`（ArduinoCore-avr `4d8d41e9` 時点の `Caterina.c/.h`, `Descriptors.c/.h`, `Makefile` と公式 hex）

## 書き戻し

```
python ../restore_original.py
```

アプリ領域だけを書く（ブートローダは触らない）。詳細は `../README.md`。
