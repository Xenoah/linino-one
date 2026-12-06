# Linino ONE

## 状態（2026-12-06）
- Linux側（AR9331 / Linino lininoIO 2014-10）: 工場出荷リセット後、Wi-Fi子機モードで自宅ルーターに接続
  - `linino.local`（mDNS）/ IPはルーターのDHCPで取得, Web :80 / SSH :22
  - Linino側DHCPサーバーは無効（`dhcp.lan.ignore=1`）
  - 接続失敗時は起動時の `wifi-live-or-reset` が約60秒後にAPモード（192.168.240.1）へ自動復帰
  - タイムゾーン JST（`Asia/Tokyo`）、NTPで時刻同期
- MCU側（ATmega32u4）: 元のファーム（lininoIO: Linuxコンソール中継 + GPIO/ADC/PWMをLinuxへ公開）に復元済み
  - `blink/` は動作確認済み（D13 LED 点滅 + シリアルに `blink N`）。**書くとlininoIOもコンソールも消える**（Control Centerが動かなくなる）

## SSH
```
ssh linino
```
- `~/.ssh/config` の `Host linino` → `linino.local`（mDNS）, root, 鍵 `~/.ssh/linino_rsa`（鍵認証）
- Dropbear 2011.54 のため旧アルゴリズム（ssh-rsa / dh-group14-sha1 / hmac-sha1）を config で許可している
- 公開鍵は本体の `/etc/dropbear/authorized_keys`（工場リセットすると消える）

## Linino Control Center（`control-center/`）
本体上で動くWebコンソール: **http://linino.local:8080**（同じLANのスマホからも可）
- システム監視（CPU/メモリ/Wi-Fi信号/通信速度/Flash）＋ グラフ
- アナログ A0–A5 ライブグラフ（5Hz, 最大10分, CSV出力）・高速キャプチャ（約300 S/s）
- デジタル D2–D13: IN / OUT / PWM（D3,D5,D6,D9,D10,D11）切替・トグル・スライダー
- オンボード: WLANボタン状態、D13 LED、USB LED（Linux側）
- オートメーション: 「もし〈A0–A5/Dピン/ボタン/CPU/Wi-Fi信号/時刻〉が〈条件〉なら〈セット/トグル/PWM/点滅/モールス/ログ〉」
  ＋「PWMをアナログ値に追従」。アナログ条件はヒステリシス10カウント付き。200msごとに評価
- モールス送信（D13 / USB LED）、Wi-Fiスキャン、I²Cスキャン（SDA=D2, SCL=D3）、イベントログ

構成:
| 本体のパス | 中身 |
|---|---|
| `/usr/lib/linino-cc/server.py` | Python 2.7 サーバ（サンプラー・ルールエンジン・HTTP API） |
| `/usr/lib/linino-cc/www/index.html` | UI（単一HTML、外部依存なし） |
| `/etc/init.d/linino-cc` | 自動起動（START=99） |
| `/etc/linino-cc/config.json` | ピン設定とルール（変更から10秒以内に保存） |
| `/etc/avahi/services/linino-cc.service` | mDNSで `_http._tcp:8080` を広告 |

更新: `cd control-center && sh deploy.sh`（Git Bash）
操作: `ssh linino /etc/init.d/linino-cc restart|stop|start`
API: `GET /api/state`, `/api/history?since=`, `/api/capture?ch=A0&n=500`, `/api/wifiscan`, `/api/i2cscan` /
`POST /api/pin {pin,mode,value,duty}`, `/api/rules {rules:[...]}`, `/api/morse {text,pin}`, `/api/blink {pin,n}`

注意:
- 認証なし。LAN内の誰でもピンを操作できる
- 何も繋いでいないピンはノイズで値がふらつく（ADC ≈ 500前後、デジタル入力は HIGH）
- D3 は I²C の SCL と兼用。I²Cセンサーを使うときは D3 を PWM にしない
- WLANボタンの長押し（5秒以上）はWi-Fi設定リセット

## COMポート
| ファーム | USB ID | ポート |
|---|---|---|
| 元のファーム（Linuxコンソール中継） | 2A03:0001 | COM17 |
| Arduinoスケッチ（Blink等） | 2A03:8001 | COM19 |
| ブートローダ（Caterina, 約8秒） | — | COM18 |

## Blink を書き込む
```
cd blink
pio run -t upload
```

## 元のファームに戻す
```
python restore_original.py
```
- 2026-12-06 に実際に復元して動作確認済み
- avrdude は日本語を含む絶対パスを開けないため、スクリプトは相対パス + cwd で渡している
- ブートローダに入りっぱなし（アプリ領域が空、COM18 / 2341:0041）の状態からでも書ける
- MCUを書き換えると、Linuxが動いたままだとカーネルに `mcuio-hc ... unexpected reply` が出続ける → Linux側を `reboot` すれば直る
`backup/` の中身:
- `mcu_flash_original.hex` … 32KB 全域（ブートローダ含む、再読込で一致確認済み）
- `mcu_flash_original_app.hex` … 0x0000–0x6FFF のみ（復元用、ブートローダは触らない）
- `mcu_eeprom_original.hex` … EEPROM 1KB
- `source/` … 吸い出したファームのソース（アーカイブ）
- 中身の特定結果とライセンスは [backup/README.md](backup/README.md)
  - アプリ領域 = lininoIO（[linino/bathos-mcuio](https://github.com/linino/bathos-mcuio) `8608339`, GPL-2.0）
  - ブートローダ = Arduino 公式 `Caterina-Yun-noblink.hex` と完全一致（LUFA / Dean Camera の permissive license）

> [!WARNING]
> `backup/` のファームウェアは**非公式の吸い出し**で、権利者・メーカーとは無関係・無承認。**予告なく削除・非公開にすることがあります。**

## ライセンス
[MIT](LICENSE)。ただし `backup/` は対象外で、各ファームウェアのライセンス（GPL-2.0 / avr-libc BSD / LUFA 系 permissive）に従う。一覧は [backup/LICENSES.md](backup/LICENSES.md)。
