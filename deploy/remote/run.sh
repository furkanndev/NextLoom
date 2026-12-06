#!/usr/bin/env bash
# Uzun surecek adimlari systemd isi olarak calistirir; SSH ya da panel kapansa da surer.
#   run.sh start <is> <betik> [arg...]    (is zaten suruyorsa cikis 3)
#   run.sh status <is>                    tek satir JSON
set -euo pipefail
DIR="${NL_JOBS:-$HOME/nextloom/jobs}"
CMD="${1:-}"; JOB="${2:-}"
[[ "$JOB" =~ ^[a-z]+$ ]] || { echo "gecersiz is adi" >&2; exit 2; }
LOG="$DIR/$JOB.log"; RC="$DIR/$JOB.rc"
running() { systemctl is-active --quiet "nl-$JOB" 2>/dev/null; }
case "$CMD" in
  start)
    SCRIPT="${3:?betik yolu gerekli}"; shift 3
    running && { echo "is zaten suruyor" >&2; exit 3; }
    for other in update docker panel restore firewall services; do   # apt, panel ve konteynerler uzerinde yarismasinlar
      if [ "$other" != "$JOB" ] && systemctl is-active --quiet "nl-$other" 2>/dev/null; then
        echo "Baska bir adim hala suruyor: $other. Bitmesini bekleyin." >&2; exit 5
      fi
    done
    mkdir -p "$DIR"; chmod 700 "$DIR"; rm -f "$RC"; : > "$LOG"
    sudo -n systemd-run --quiet --collect --unit="nl-$JOB" -p User="$(id -un)" -p WorkingDirectory="$HOME" --setenv=HOME="$HOME" --setenv=USER="$(id -un)" \
      bash -c 'l="$1"; r="$2"; shift 2; bash "$@" >"$l" 2>&1; echo $? >"$r"' _ "$LOG" "$RC" "$SCRIPT" "$@" ;;
  status)
    state=none; rc=null
    if running; then state=running
    elif [ -s "$RC" ]; then rc="$(cat "$RC")"; if [ "$rc" = 0 ]; then state=done; else state=error; fi
    elif [ -f "$LOG" ]; then state=error
    fi
    { [ -f "$LOG" ] && grep -vE 'Downloading|Extracting|Waiting|Verifying|Pulling fs' "$LOG" | tail -n 40; true; } |
      python3 -c 'import json,sys; s,r=sys.argv[1:3]; print(json.dumps({"state":s,"rc":None if r=="null" else int(r),"log":sys.stdin.buffer.read().decode("utf-8","replace")}))' "$state" "$rc" ;;
  *) echo "kullanim: run.sh start|status <is> ..." >&2; exit 2 ;;
esac
