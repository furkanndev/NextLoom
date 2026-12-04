#!/bin/sh
# Kopan Wi-Fi'yi yeniden baglar (nextloom-wifi.timer dakikada bir calistirir).
# Gerekce: el sikisma bir kez yarim kalinca NetworkManager "parola yanlis" sanip denemeyi birakir.
# Yalnizca "disconnected" durumundaki Wi-Fi aygitina, kayitli ve otomatik baglanan aglari dener.
command -v nmcli >/dev/null 2>&1 || exit 0
export LC_ALL=C
nmcli -t -f DEVICE,TYPE,STATE device 2>/dev/null | while IFS=: read -r dev type state; do
  [ "$type" = wifi ] && [ "$state" = disconnected ] || continue
  nmcli -t -f UUID,TYPE,AUTOCONNECT,DEVICE connection show 2>/dev/null | while IFS=: read -r uuid ctype auto active; do
    [ "$ctype" = 802-11-wireless ] && [ "$auto" = yes ] && [ -z "$active" ] || continue
    bound=$(nmcli -g connection.interface-name connection show uuid "$uuid" </dev/null 2>/dev/null)
    [ -z "$bound" ] || [ "$bound" = "$dev" ] || continue
    nmcli -w 30 connection up uuid "$uuid" ifname "$dev" </dev/null >/dev/null 2>&1 && break
  done
done
exit 0
