#!/bin/sh
# Rebuild report/memo.pdf (from memo.md + results.md + assumptions.md) and report/deck.pdf (from src/deck.html).
# Documentation only: run.py never uses it.
# Needs pandoc and a Chromium/Chrome binary (set CHROME=/path/to/chrome if it is not on PATH).
set -e
cd "$(dirname "$0")"
CHROME=${CHROME:-$(command -v chromium || command -v google-chrome || echo /opt/pw-browsers/chromium)}
tmp=$(mktemp -d)
{ cat memo.md; printf '\n\n<div class="appendix"></div>\n\n# Appendix A\n\n'; sed '1s/^# /## /' results.md | sed '2,$s/^## /### /';
  printf '\n\n<div class="appendix"></div>\n\n# Appendix B\n\n'; sed '1s/^# /## /' assumptions.md | sed '2,$s/^## /### /'; } > "$tmp/memo.md"
pandoc "$tmp/memo.md" -s --metadata title="PS-02 memo" -c "$PWD/src/print.css" -o "$tmp/memo.html"
"$CHROME" --headless --no-sandbox --disable-gpu --no-pdf-header-footer --print-to-pdf="$PWD/memo.pdf" "file://$tmp/memo.html" 2>/dev/null
rm -rf "$tmp"
echo "wrote report/memo.pdf"
"$CHROME" --headless --no-sandbox --disable-gpu --no-pdf-header-footer --print-to-pdf="$PWD/deck.pdf" "file://$PWD/src/deck.html" 2>/dev/null
echo "wrote report/deck.pdf"
