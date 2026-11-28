#!/usr/bin/env bash
# Rebuild the demo from scratch, fully offline on macOS:
#   1. synthesize Portuguese speech with a deliberate retake and long pauses (macOS `say`)
#   2. transcribe it with word timestamps (mlx-whisper, large-v3-turbo)
#   3. plan the edit and render before/after with padcut_core
# Requirements: macOS, ffmpeg, mlx-whisper (pip install mlx-whisper).
set -euo pipefail
cd "$(dirname "$0")"
FONT=/System/Library/Fonts/Supplemental/Arial.ttf

say -v Luciana -r 165 -o fala.aiff "Bom dia. Hoje eu quero falar de preço. [[slnc 900]] \
O cliente não compra [[slnc 2000]] O cliente não compra o produto, ele compra o resultado. [[slnc 1600]] \
E isso, [[slnc 500]] isso muda tudo na hora de cobrar. [[slnc 1400]] Você já fez essa conta?"
ffmpeg -v error -y -i fala.aiff -ar 16000 -ac 1 fala.wav

mlx_whisper --model mlx-community/whisper-large-v3-turbo --language pt --word-timestamps True \
  --output-format json --output-dir asr fala.wav > /dev/null
DUR=$(ffprobe -v error -show_entries format=duration -of csv=p=0 fala.wav)
python3 - "$DUR" <<'PY'
import json, sys
d = json.load(open('asr/fala.json'))
words = [{'word': w['word'].strip(), 'start': round(w['start'], 3), 'end': round(w['end'], 3)}
         for s in d['segments'] for w in s['words']]
json.dump({'duration': round(float(sys.argv[1]), 3),
           'source': 'macOS say (voice Luciana) -> mlx-whisper large-v3-turbo, word timestamps',
           'words': words}, open('transcript.json', 'w'), ensure_ascii=False, indent=1)
PY

# "before" video: scrolling spectrogram + source timecode (the timecode jumps in the edited output)
cat > demo.filter <<F
[0:a]showspectrum=s=640x320:slide=scroll:mode=combined:color=fire:scale=log:legend=0,pad=720:720:40:200:color=0x14110F,
drawtext=fontfile=${FONT}:text='padcut-core demo':x=40:y=70:fontsize=40:fontcolor=0xF4EFEA,
drawtext=fontfile=${FONT}:text='source time':x=40:y=560:fontsize=24:fontcolor=0x9D9D9F,
drawtext=fontfile=${FONT}:text='%{pts\:hms}':x=40:y=600:fontsize=40:fontcolor=0xFF7900[v]
F
ffmpeg -v error -y -i fala.wav -filter_complex_script demo.filter -map "[v]" -map 0:a \
  -c:v libx264 -pix_fmt yuv420p -crf 26 -r 30 -c:a aac -b:a 96k -shortest before.mp4

cd ../..
python3 -m padcut_core examples/demo/transcript.json --retakes --rhythm dynamic \
  --title "Demo: real ASR output, dynamic rhythm, retakes on" \
  --json examples/demo/plan.json --svg docs/timeline.svg \
  --render examples/demo/before.mp4 examples/demo/after.mp4
