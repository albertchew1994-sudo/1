# Albert Chew — brand film (80 s, bilingual, original score)

Everything here is code: the picture is drawn by a deterministic canvas engine,
the score is synthesised in Python, and ffmpeg muxes the two.

| File | What it does |
|---|---|
| `film.html`, `film.js` | Film engine. `renderAt(t)` draws any moment. `?w=1920&h=1080` → 16:9, `?w=1080&h=1920` → 9:16. Add `&play=1` to preview live in a browser, `&t=32` to jump. |
| `music.py` | Original score + sound design (felt piano, string pad, sub, convolution reverb, synced ticks/whooshes/boom/chime) → `audio/score.wav` |
| `render.mjs` | Playwright frame renderer (`stills`, `frames`, `meta`) |
| `encode.sh` | Frames + score → MP4 (two-pass loudness to −15 LUFS, BT.709) |
| `fetch_cjk.sh` | Re-subsets the Chinese fonts after any copy change |
| `site/` | The viewing page published as an artifact |
| `out/` | Final films |

## Rebuild

```bash
ln -sfn "$(npm root -g)/playwright" node_modules/playwright   # once
./fetch_cjk.sh                      # only if Chinese copy changed
node render.mjs meta 1920 1080 > audio/meta.json
python3 music.py
node render.mjs frames 1920 1080 /tmp/frames-L 30 4 && ./encode.sh /tmp/frames-L out/albert-chew-film-16x9.mp4
node render.mjs frames 1080 1920 /tmp/frames-P 30 4 && ./encode.sh /tmp/frames-P out/albert-chew-film-9x16.mp4
```

## Structure (75 BPM, every cut on a bar line — 1 bar = 3.2 s)

| Time | Scene |
|---|---|
| 0:00 | Floating numbers — 大多数人，只看见数字 |
| 0:09.6 | Numbers lock into a ledger — 我看见的，是结构 (DSR 71% flagged) |
| 0:16 | 当你问「我该怎么办？」— everyone has a product |
| 0:25.6 | Hard cut to navy — 我不先卖产品。我先给你方案。 |
| 0:32 | 债务重组 — balance curves, RM 96,300 interest saved (illustrative) |
| 0:41.6 | 保障缺口 — need vs have, including a "covered, no top-up" row |
| 0:48 | 企业诊断 — Python typing → monthly dashboard |
| 0:57.6 | 银行融资 — DSR gauge 71% → 46% |
| 1:04 | Credentials (navy) |
| 1:10.4 | 先看数字，再做决定 → lockup + contact |
