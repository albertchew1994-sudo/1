#!/usr/bin/env bash
# Subset Noto Serif SC / Noto Sans SC to exactly the CJK glyphs used in film.js
set -e
cd "$(dirname "$0")"
UA="Mozilla/5.0 (X11; Linux x86_64) AppleWebKit/537.36 (KHTML, like Gecko) Chrome/124.0 Safari/537.36"
CHARS=$(node -e '
const s=require("fs").readFileSync("film.js","utf8");
const set=new Set([...s].filter(c=>/[　-〿㐀-鿿＀-￯·—“”‘’]/.test(c)));
process.stdout.write([...set].join(""));')
echo "glyphs: ${#CHARS}"
ENC=$(node -e 'process.stdout.write(encodeURIComponent(process.argv[1]))' "$CHARS")
get() { # family weight outfile
  url=$(curl -s -A "$UA" "https://fonts.googleapis.com/css2?family=$1:wght@$2&text=$ENC" | grep -o 'https://[^)]*' | head -1)
  curl -s -o "fonts/$3" "$url"; echo "$3 $(stat -c%s fonts/$3)"
}
get "Noto+Serif+SC" 500 zhserif-500.woff2
get "Noto+Serif+SC" 700 zhserif-700.woff2
get "Noto+Sans+SC" 400 zhsans-400.woff2
get "Noto+Sans+SC" 500 zhsans-500.woff2
