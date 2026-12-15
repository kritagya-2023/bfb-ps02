#!/bin/sh
# Rebuild docs/guide/beginner_guide.pdf from chapters/*.md, figures/*.svg, title.html and guide.css.
# Documentation only: run.py never uses it. Same toolchain as report/build_pdfs.sh:
# needs pandoc and a Chromium/Chrome binary (set CHROME=/path/to/chrome if it is not on PATH).
set -e
cd "$(dirname "$0")"
CHROME=${CHROME:-$(command -v chromium || command -v google-chrome || echo /opt/pw-browsers/chromium)}
tmp=$(mktemp -d)
# chapters are read in file-name order (00_..., 01_..., ...)
for f in chapters/*.md; do cat "$f"; printf '\n\n'; done > "$tmp/guide.md"
pandoc "$tmp/guide.md" -f markdown -s --toc --toc-depth=2 --metadata title="PS-02 beginner guide" \
  -B title.html -c "$PWD/guide.css" --resource-path="$PWD" -o "$PWD/.guide.html"
"$CHROME" --headless --no-sandbox --disable-gpu --no-pdf-header-footer --print-to-pdf="$PWD/beginner_guide.pdf" \
  "file://$PWD/.guide.html" 2>/dev/null
rm -rf "$tmp" "$PWD/.guide.html"
echo "wrote docs/guide/beginner_guide.pdf"
