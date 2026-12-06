#!/usr/bin/env bash
# Dizustu sunucu: kapak kapaninca ve bosta kalinca uyumasin.
#   lid.sh status   {"on": true|false, "laptop": true|false}
#   lid.sh on | off
set -euo pipefail
ROOT="${YT_ROOT:-}"
CONF="$ROOT/etc/systemd/logind.conf.d/99-nextloom.conf"
TARGETS=(sleep.target suspend.target hibernate.target hybrid-sleep.target)
case "${1:-}" in
  status)
    state="$(systemctl is-enabled sleep.target 2>/dev/null || true)"
    on=false; if [ -f "$CONF" ] && [ "$state" = masked ]; then on=true; fi
    laptop=false
    if compgen -G "$ROOT/sys/class/power_supply/BAT*" >/dev/null || [ -d "$ROOT/proc/acpi/button/lid" ]; then laptop=true; fi
    echo "{\"on\": $on, \"laptop\": $laptop}" ;;
  on)
    sudo -n mkdir -p "$(dirname "$CONF")"
    printf '[Login]\nHandleLidSwitch=ignore\nHandleLidSwitchExternalPower=ignore\nHandleLidSwitchDocked=ignore\n' | sudo -n tee "$CONF" >/dev/null
    sudo -n systemctl mask "${TARGETS[@]}"
    sudo -n systemctl kill -s HUP systemd-logind   # yeniden baslatmak masaustu oturumunu kapatabilir
    echo "Acik: kapak kapaninca sunucu calismaya devam eder." ;;
  off)
    sudo -n rm -f "$CONF"
    sudo -n systemctl unmask "${TARGETS[@]}"
    sudo -n systemctl kill -s HUP systemd-logind
    echo "Kapali: sistemin varsayilan uyku davranisi geri geldi." ;;
  *) echo "kullanim: lid.sh status|on|off" >&2; exit 2 ;;
esac
