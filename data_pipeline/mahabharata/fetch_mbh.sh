#!/bin/bash
# Usage: fetch_mbh.sh <mahabharata_dir>
M="$1"
for n in $(seq -w 0 18); do
  [ -s "$M/raw/smith/MBh$n.txt" ] || curl -sfL -m 120 "https://bombay.indology.info/mahabharata/text/UD/MBh$n.txt" -o "$M/raw/smith/MBh$n.txt" || echo "fail smith $n"
  [ -s "$M/raw/supp/Supp$n.txt" ] || curl -sfL -m 120 "https://bombay.indology.info/mahabharata/apps/UD/Supp$n.txt" -o "$M/raw/supp/Supp$n.txt" || echo "fail supp $n"
  sleep 0.5
done
[ -s "$M/raw/sarit/mahabharata-devanagari.xml" ] || curl -sfL -m 600 https://raw.githubusercontent.com/sarit/SARIT-corpus/master/mahabharata-devanagari.xml -o "$M/raw/sarit/mahabharata-devanagari.xml" || echo "fail sarit"
for f in sa_harivaMza.txt; do [ -s "$M/raw/gretil_hv/$f" ] || curl -sfL -m 120 https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/plaintext/$f -o "$M/raw/gretil_hv/$f" || echo "fail $f"; done
for f in sa_harivaMza-app1.txt; do [ -s "$M/raw/gretil_hv/$f" ] || curl -sfL -m 120 https://gretil.sub.uni-goettingen.de/gretil/corpustei/transformations/plaintext/$f -o "$M/raw/gretil_hv/$f" || echo "fail $f"; done
# Gita Press Sanskrit + Hindi, 6 volumes, OCR text only (licence unconfirmed: personal use only)
H="$M/raw/translations/gitapress_hi"; mkdir -p "$H"
for n in 1 2 3 4 5 6; do
  [ -s "$H/vol${n}_djvu.txt" ] && continue
  if curl -sfL -m 600 -A "generic-research-client/1.0" "https://archive.org/download/mahabharata-by-gita-press-in-hindi-and-sanskrit/Mahabharata%20Volume%20${n}_djvu.txt" -o "$H/vol${n}_djvu.txt.part"
  then mv "$H/vol${n}_djvu.txt.part" "$H/vol${n}_djvu.txt"; else echo "fail gitapress_hi vol $n"; rm -f "$H/vol${n}_djvu.txt.part"; fi
  sleep 1
done
echo done
