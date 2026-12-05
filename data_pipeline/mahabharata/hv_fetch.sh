#!/usr/bin/env bash
# Download the Harivamsha translations (untrusted data; nothing is executed). Usage: hv_fetch.sh sources/mahabharata
# Gita Press Hindi OCR (archive.org; uploader's label CC BY-NC-ND 4.0, rights unconfirmed) and M. N. Dutt's 1897
# English (Project Gutenberg 61937, public domain in the US). The mirror can be very slow: downloads resume.
set -euo pipefail
root="${1:?usage: hv_fetch.sh <mahabharata dir>}"
hi="$root/raw/translations/gitapress_hv_hi"; en="$root/raw/translations/dutt_hv"
mkdir -p "$hi" "$en"
UA="text-fetch/1.0"

fetch() {  # url file expected_bytes
  local i
  for i in $(seq 1 30); do
    [ -f "$2" ] && [ "$(stat -c %s "$2")" -ge "$3" ] && break
    curl -sSL -C - --max-time 600 -A "$UA" -o "$2" "$1" || sleep 5
  done
  [ "$(stat -c %s "$2")" -eq "$3" ] || { echo "incomplete or changed: $2" >&2; return 1; }
}

curl -sSL -A "$UA" -o "$hi/metadata.json" https://archive.org/metadata/harivansh-puran-gita-press
fetch "https://archive.org/download/harivansh-puran-gita-press/Harivansh%20Puran%20-%20Gita%20Press_djvu.txt" \
  "$hi/harivansh_djvu.txt" 11009621
# the zip is a third of the size of the plain file; only the one expected member is read out of it
fetch "https://gutenberg.pglaf.org/6/1/9/3/61937/61937-0.zip" "$en/61937-0.zip" 653162
python3 -I -c 'import sys,zipfile; d=zipfile.ZipFile(sys.argv[1]).read("61937-0.txt"); assert len(d)==1859515; open(sys.argv[2],"wb").write(d)' \
  "$en/61937-0.zip" "$en/61937-0.txt"
