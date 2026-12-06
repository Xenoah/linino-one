#!/bin/sh
# Deploy Linino Control Center to the board over SSH (host alias "linino" in ~/.ssh/config).
# Usage: sh deploy.sh [host]
set -e
H=${1:-linino}
cd "$(dirname "$0")"

ssh "$H" 'mkdir -p /usr/lib/linino-cc/www /etc/linino-cc'
ssh "$H" 'cat > /usr/lib/linino-cc/server.py'       < server.py
ssh "$H" 'cat > /usr/lib/linino-cc/www/index.html'  < www/index.html
ssh "$H" 'cat > /etc/init.d/linino-cc && chmod +x /etc/init.d/linino-cc' < linino-cc.init
ssh "$H" 'cat > /etc/avahi/services/linino-cc.service' < linino-cc.service
ssh "$H" 'python -c "import py_compile; py_compile.compile(\"/usr/lib/linino-cc/server.py\", doraise=True)" \
  && /etc/init.d/linino-cc enable \
  && (/etc/init.d/linino-cc stop 2>/dev/null; sleep 1; /etc/init.d/linino-cc start) \
  && (/etc/init.d/avahi-daemon reload 2>/dev/null || true) \
  && echo "deployed: http://$(uci get system.@system[0].hostname).local:8080"'
