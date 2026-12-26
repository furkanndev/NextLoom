#!/usr/bin/env bash
# ufw: kurallari goster; SSH ve panel erisimi garanti edilerek etkinlestir.
#   firewall.sh show | enable <istemci-ip>
set -euo pipefail
PATH="$PATH:/usr/sbin:/sbin"   # Debian'da normal kullanicinin yolunda yoktur (ufw, ifup)
die() { echo "HATA: $*" >&2; exit 1; }
PANEL_PORT="${HLP_PUBPORT:-18000}"
case "${1:-}" in
  show) command -v ufw >/dev/null || { echo "ufw kurulu degil; acarken kurulacak."; exit 0; }
        sudo -n ufw show added ;;
  enable)
    CLIENT="${2:-}"
    python3 -c 'import ipaddress,sys; ipaddress.ip_address(sys.argv[1])' "$CLIENT" 2>/dev/null || die "Istemci adresi gecersiz."
    command -v ufw >/dev/null || sudo -n env DEBIAN_FRONTEND=noninteractive apt-get install -y ufw
    SSH_PORT="$(sudo -n sshd -T 2>/dev/null | awk '$1=="port"{print $2; exit}' || true)"
    RULES="$(sudo -n ufw show added)"
    # Bu bilgisayar sunucuyla ayni agdaysa tum ev agina izin ver (IP'si degisse de kilitlenmesin)
    FROM="$(ip -o -4 addr show scope global 2>/dev/null | awk '{print $4}' | python3 -c '
import ipaddress, sys
client = ipaddress.ip_address(sys.argv[1])
for line in sys.stdin:
    net = ipaddress.ip_interface(line.strip()).network
    if client in net and net.prefixlen >= 16:
        print(net); break
' "$CLIENT" || true)"
    [ -n "$FROM" ] || FROM="$CLIENT"
    PORTS=("${SSH_PORT:-22}" "$PANEL_PORT")
    if systemctl is-enabled --quiet cockpit.socket 2>/dev/null; then PORTS+=(9090); fi
    for port in "${PORTS[@]}"; do
      if ! RULES="$RULES" python3 - "$CLIENT" "$port" <<'PY'
import ipaddress, os, re, sys
client, port = ipaddress.ip_address(sys.argv[1]), sys.argv[2]
for line in os.environ["RULES"].splitlines():
    line = line.split(" comment ")[0]
    if not line.startswith("ufw allow") or " proto udp" in line or line.endswith("/udp"):
        continue
    names = [port, port + "/tcp"] + (["OpenSSH", "ssh"] if port == "22" else [])
    words = line.split()[2:]
    m = re.search(r" from (\S+) to any port (\d+)", line)
    if m:
        if m.group(2) == port and (m.group(1) == "any" or client in ipaddress.ip_network(m.group(1), strict=False)):
            sys.exit(0)
    elif len(words) == 1 and words[0] in names:
        sys.exit(0)
sys.exit(1)
PY
      then
        echo "Kural ekleniyor: $FROM -> $port/tcp"
        sudo -n ufw allow from "$FROM" to any port "$port" proto tcp
      fi
    done
    sudo -n ufw --force enable
    sudo -n ufw status verbose
    ;;
  *) die "kullanim: firewall.sh show|enable <ip>" ;;
esac
