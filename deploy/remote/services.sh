#!/usr/bin/env bash
# Sihirbazin sectigi temel servisleri kurar; istek (parolalar) basestack.py request ile 0600 dosyaya yazilmistir.
set -euo pipefail
exec python3 "$(dirname "$0")/../../server/basestack.py" apply
