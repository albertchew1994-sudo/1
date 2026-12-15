#!/usr/bin/env bash
# encode.sh FRAMEDIR OUT.mp4  — frames (f00000.png…) + audio/score.wav → H.264/AAC MP4
set -euo pipefail
cd "$(dirname "$0")"
FR=$1; OUT=$2
# 1) two-pass loudness: measure, then normalise linearly to -15 LUFS / -1.5 dBTP
J=$(ffmpeg -hide_banner -i audio/score.wav -af loudnorm=I=-15:TP=-1.5:LRA=11:print_format=json -f null - 2>&1 | sed -n '/^{/,/^}/p')
g() { echo "$J" | python3 -c "import json,sys;print(json.load(sys.stdin)['$1'])"; }
AF="loudnorm=I=-15:TP=-1.5:LRA=11:measured_I=$(g input_i):measured_TP=$(g input_tp):measured_LRA=$(g input_lra):measured_thresh=$(g input_thresh):offset=$(g target_offset):linear=true,aresample=48000"
# 2) picture: BT.709, faint temporal luma grain (fights banding after platform re-encodes)
ffmpeg -hide_banner -loglevel error -stats -y \
  -framerate 30 -i "$FR/f%05d.png" -i audio/score.wav \
  -vf "noise=c0s=3:c0f=t,scale=out_color_matrix=bt709:out_range=tv,format=yuv420p" \
  -c:v libx264 -preset slow -crf 19 -profile:v high -tune film -g 60 \
  -colorspace bt709 -color_primaries bt709 -color_trc bt709 \
  -af "$AF" -c:a aac -b:a 256k -ar 48000 \
  -t 80 -movflags +faststart "$OUT"
ffprobe -v error -show_entries format=duration,size,bit_rate -of default=nw=1 "$OUT"
