#!/bin/bash
# Browser checks on a fresh throwaway sandbox (never on a workspace people use: the checks record things).
#
#   tests/browser/run.sh flows        every form and button, in English
#   tests/browser/run.sh languages    switching language; layout in Chinese and Spanish
#   tests/browser/run.sh pseudo       the test language on every screen: lists text that is not translatable yet
#   tests/browser/run.sh path/to/steps.json [keep]     "keep" reuses the sandbox of the previous run
#
# PORT and SANDBOX can be set in the environment. To see Chinese in screenshots on a machine without Chinese
# fonts, point FONTCONFIG_FILE at a font configuration that has one.
cd "$(dirname "$0")/../.." || exit 2
PORT=${PORT:-58767}; SANDBOX=${SANDBOX:-/tmp/adlab-check}
pid=$(ss -ltnp 2>/dev/null | grep ":$PORT " | sed -E 's/.*pid=([0-9]+).*/\1/'); [ -n "$pid" ] && kill "$pid"; sleep 0.5
if [ "$2" != "keep" ]; then
  rm -rf "$SANDBOX"
  python3 -m adlab demo --dir "$SANDBOX" --end 2026-11-16 >/dev/null 2>&1 || { echo "sandbox build failed"; exit 2; }
  printf '[general]\npseudo_language = true\n' > "$SANDBOX/config/settings.toml"   # also write the analysis in the test language
  python3 -m adlab --home "$SANDBOX" translate >/dev/null 2>&1
fi
(nohup python3 -m adlab --home "$SANDBOX" serve --port "$PORT" >/dev/null 2>&1 &)
for i in 1 2 3 4 5 6 7 8 9 10; do curl -s -o /dev/null "http://127.0.0.1:$PORT/api/data" && break; sleep 0.5; done
case "$1" in flows|languages|pseudo) steps=tests/browser/$1.json;; *) steps="$1";; esac
node tests/browser/drive.mjs "$steps" "http://127.0.0.1:$PORT"; code=$?
pid=$(ss -ltnp 2>/dev/null | grep ":$PORT " | sed -E 's/.*pid=([0-9]+).*/\1/'); [ -n "$pid" ] && kill "$pid"
exit $code
