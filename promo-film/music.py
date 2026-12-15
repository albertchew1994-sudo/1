"""Original score + sound design for the Albert Chew brand film.

Everything is synthesised here: felt piano (inharmonic partials, hammer-position
comb, two-stage decay, unison detune), string pad (band-limited wavetable saws,
detuned, slow breathing), sub bass, convolution reverb, and sound design synced
to the picture (snap ticks, counters, whooshes on wipes, riser, boom, chime).

75 BPM, 4/4: one bar = 3.2 s, and every scene cut in film.js sits on a bar line.
Output: audio/score.wav (48 kHz, stereo, float32).
"""
import json, numpy as np
from scipy.signal import fftconvolve
from scipy.io import wavfile

SR = 48000
DUR = 80.0
N = int(SR * DUR)
BAR, BEAT = 3.2, 0.8
rng = np.random.default_rng(20261215)
meta = json.load(open('audio/meta.json'))

def mtof(m): return 440.0 * 2 ** ((m - 69) / 12)
NOTE = {n: i for i, n in enumerate(['C', 'C#', 'D', 'D#', 'E', 'F', 'F#', 'G', 'G#', 'A', 'A#', 'B'])}
def M(s):  # 'F#5' -> midi
    name, octv = (s[:-1], int(s[-1]))
    return 12 * (octv + 1) + NOTE[name]

def stereo(): return np.zeros((N, 2), np.float64)
def add(buf, sig, t0, gain=1.0, pan=0.0):
    i0 = int(round(t0 * SR))
    if i0 >= N: return
    if i0 < 0: sig = sig[-i0:]; i0 = 0
    n = min(len(sig), N - i0)
    th = (pan + 1) * np.pi / 4
    if sig.ndim == 1:
        buf[i0:i0 + n, 0] += sig[:n] * gain * np.cos(th)
        buf[i0:i0 + n, 1] += sig[:n] * gain * np.sin(th)
    else:
        buf[i0:i0 + n] += sig[:n] * gain

def fft_filter(x, fn):
    """Zero-phase filter by frequency response fn(freqs) (works on 1-D or (n,2))."""
    X = np.fft.rfft(x, axis=0)
    f = np.fft.rfftfreq(x.shape[0], 1 / SR)
    h = fn(f)
    return np.fft.irfft(X * (h[:, None] if x.ndim == 2 else h), n=x.shape[0], axis=0)
lowpass = lambda fc, order=2: (lambda f: 1 / np.sqrt(1 + (f / fc) ** (2 * order)))
highpass = lambda fc, order=2: (lambda f: 1 / np.sqrt(1 + (fc / np.maximum(f, 1e-3)) ** (2 * order)))

# ─────────────────────────── instruments ───────────────────────────
TAB = 4096
def saw_table(f0, bright):
    K = int(max(1, min(48, 9000 / f0)))
    k = np.arange(1, K + 1)
    a = (1 / k) * np.exp(-(k * f0) / bright)
    x = np.arange(TAB) / TAB
    tab = (a[:, None] * np.sin(2 * np.pi * k[:, None] * x)).sum(0)
    return tab / np.abs(tab).max()

def pad_note(m, dur, att=1.6, rel=2.2, bright=2600, detune=6.0):
    f = mtof(m)
    n = int((dur + rel) * SR); t = np.arange(n) / SR
    tab = saw_table(f, bright)
    env = np.ones(n)
    a = t < att; env[a] = 0.5 - 0.5 * np.cos(np.pi * t[a] / att)
    r = t > dur; env[r] = np.cos(np.pi / 2 * np.clip((t[r] - dur) / rel, 0, 1)) ** 2
    env *= 1 + 0.08 * np.sin(2 * np.pi * 0.21 * t + rng.random() * 6)   # breathing
    out = np.zeros((n, 2))
    for cents, pan in ((-detune, -0.7), (0.0, 0.0), (detune, 0.7)):
        fr = f * 2 ** (cents / 1200) * (1 + 0.0018 * np.sin(2 * np.pi * (0.11 + rng.random() * 0.1) * t + rng.random() * 6))
        ph = (np.cumsum(fr) / SR + rng.random()) % 1.0
        idx = ph * TAB; i0 = idx.astype(np.int64); fr_ = idx - i0
        s = tab[i0 % TAB] * (1 - fr_) + tab[(i0 + 1) % TAB] * fr_
        th = (pan + 1) * np.pi / 4
        out[:, 0] += s * np.cos(th); out[:, 1] += s * np.sin(th)
    return out * env[:, None] / 3

def piano(m, vel=0.6, length=7.0):
    """Felt piano: inharmonic partials, hammer comb, two-stage decay, 2-string unison."""
    f = mtof(m)
    tau0 = float(np.clip(3.2 * (261.6 / f) ** 0.6, 0.7, 9.0))
    n = int(min(length, tau0 * 5 + 0.5) * SR); t = np.arange(n) / SR
    B = 0.00028 * (f / 261.6) ** 0.4
    bright = 0.35 + 0.6 * vel
    s = np.zeros(n)
    for k in range(1, 19):
        fk = k * f * np.sqrt(1 + B * k * k)
        if fk > 12000: break
        ak = k ** -1.45 * np.exp(-(k - 1) * (1.25 - bright) * 0.30) * abs(np.sin(np.pi * k / 7.3)) + 1e-4
        tk = tau0 / (1 + 0.32 * (k - 1) ** 1.2)
        nk = min(n, int(tk * 6 * SR) + 1)
        tt = t[:nk]
        env = 0.62 * np.exp(-tt / (tk * 0.22)) + 0.38 * np.exp(-tt / tk)
        for det in (-0.55, 0.55):  # cents, two strings
            fd = fk * 2 ** (det / 1200)
            s[:nk] += 0.5 * ak * env * np.sin(2 * np.pi * fd * tt + rng.random() * 6.283)
    s *= 1 - np.exp(-t / 0.0035)                                  # felt attack
    thump = rng.standard_normal(min(n, int(0.05 * SR)))
    thump = fft_filter(thump, lowpass(260 + 500 * vel)) * np.exp(-np.arange(len(thump)) / SR / 0.012)
    s[:len(thump)] += thump * 0.10 * vel
    s = fft_filter(s, lowpass(2800 + 7000 * vel, 1))             # felt damping
    return s * (vel ** 1.5)

def sub(m, dur, att=0.35, rel=1.2):
    f = mtof(m); n = int((dur + rel) * SR); t = np.arange(n) / SR
    s = np.sin(2 * np.pi * f * t) + 0.22 * np.sin(4 * np.pi * f * t) + 0.06 * np.sin(6 * np.pi * f * t)
    env = np.ones(n); a = t < att; env[a] = np.sin(np.pi / 2 * t[a] / att) ** 2
    r = t > dur; env[r] = np.exp(-(t[r] - dur) / (rel / 4))
    return s * env

def thump(decay=0.32, f_hi=92, f_lo=44, click=0.25):
    n = int((decay * 6) * SR); t = np.arange(n) / SR
    fr = f_lo + (f_hi - f_lo) * np.exp(-t / 0.045)
    s = np.sin(2 * np.pi * np.cumsum(fr) / SR) * np.exp(-t / decay)
    c = rng.standard_normal(int(0.01 * SR)) * np.exp(-np.arange(int(0.01 * SR)) / SR / 0.0015)
    s[:len(c)] += fft_filter(c, lowpass(2500)) * click
    return s

def tick(f=2700, amp=1.0, decay=0.010):
    n = int(0.08 * SR); t = np.arange(n) / SR
    s = (np.sin(2 * np.pi * f * t) * np.exp(-t / decay) + 0.45 * np.sin(2 * np.pi * f * 1.62 * t) * np.exp(-t / (decay * 0.5))
         + 0.25 * rng.standard_normal(n) * np.exp(-t / 0.0018))
    return s * amp

def noise_sweep(dur, f0, f1, q=0.55, shape='swell'):
    """Band-passed noise whose centre glides f0→f1 (STFT-domain), with an envelope."""
    n = int(dur * SR); x = rng.standard_normal(n + 4096)
    hop, win = 512, 2048
    out = np.zeros(n + 4096); w = np.hanning(win)
    freqs = np.fft.rfftfreq(win, 1 / SR)
    for i in range(0, n, hop):
        p = i / n; fc = f0 * (f1 / f0) ** p
        band = np.exp(-0.5 * (np.log2(np.maximum(freqs, 1) / fc) / q) ** 2)
        seg = np.fft.irfft(np.fft.rfft(x[i:i + win] * w) * band, n=win)
        out[i:i + win] += seg * w
    out = out[:n]; t = np.arange(n) / n
    if shape == 'swell': env = np.sin(np.pi * t) ** 2
    elif shape == 'rise': env = t ** 2.4 * (1 - np.clip((t - 0.985) / 0.015, 0, 1))
    else: env = np.ones(n)
    out = out * env
    return out / (np.abs(out).max() + 1e-9)

def bell(f, length=6.0):
    n = int(length * SR); t = np.arange(n) / SR; s = np.zeros(n)
    for r, a, d in ((0.5, 0.35, 3.5), (1.0, 1.0, 2.8), (2.0, 0.5, 1.8), (2.76, 0.35, 1.2), (4.07, 0.18, 0.7), (5.4, 0.1, 0.45)):
        s += a * np.sin(2 * np.pi * f * r * t + rng.random() * 6) * np.exp(-t / d)
    return s * (1 - np.exp(-t / 0.002))

def make_ir(sec=3.6, rt60=2.6, pre=0.022):
    n = int(sec * SR); t = np.arange(n) / SR
    ir = np.zeros((n, 2))
    for ch in range(2):
        x = rng.standard_normal(n)
        # frequency-dependent damping: blend bright→dark over time
        bright = fft_filter(x, lowpass(6500, 1)); dark = fft_filter(x, lowpass(1300, 1))
        mixw = np.exp(-t / 0.45)
        tail = (bright * mixw + dark * (1 - mixw)) * np.exp(-6.9 * t / rt60)
        tail[: int(pre * SR)] = 0
        for d, g in ((0.011, 0.5), (0.019, 0.35), (0.027, 0.3), (0.041, 0.22)):   # early reflections
            tail[int((d + 0.003 * ch) * SR)] += g
        ir[:, ch] = tail
    return ir / np.sqrt((ir ** 2).sum() / 2)

def reverb(x, ir, wet):
    out = np.zeros_like(x)
    for ch in range(2):
        out[:, ch] = fftconvolve(x[:, ch], ir[:, ch])[: x.shape[0]]
    return x * (1 - wet) + out * wet * 0.55

# ─────────────────────────── harmony ───────────────────────────
# (pad voicing, bass midi) per bar. 25 bars = 80 s.
CH = {
    'Bm9':      ([47, 54, 57, 61, 62], 35),
    'Gmaj7#11': ([43, 50, 54, 59, 61], 31),
    'Dmaj9':    ([50, 57, 61, 64, 66], 38),
    'Asus2':    ([45, 52, 59, 61, 64], 33),
    'Em9':      ([52, 55, 59, 62, 66], 40),
    'Gmaj7':    ([43, 50, 54, 59, 62], 31),
    'F#sus4':   ([54, 59, 61, 64], 42),
    'Gmaj9':    ([43, 50, 54, 57, 59, 62], 31),
    'D/F#':     ([50, 57, 62, 64, 66], 42),
    'D':        ([50, 57, 62, 64, 66], 38),
    'A/C#':     ([52, 57, 61, 64, 69], 37),
    'Bm7':      ([50, 54, 57, 62, 66], 35),
    'Gma7':     ([50, 54, 59, 62, 66], 31),
    'Em7':      ([50, 55, 59, 62, 67], 40),
    'A7sus4':   ([50, 55, 57, 62, 64], 33),
    'Asus4':    ([52, 57, 62, 64, 71], 33),
    'Dadd9':    ([50, 57, 62, 64, 66, 69], 38),
    'G/D':      ([50, 55, 59, 62, 66, 69], 38),
    'Dfin':     ([50, 57, 62, 66, 69], 38),
}
BARS = ['Bm9', 'Bm9', 'Gmaj7#11', 'Dmaj9', 'Asus2', 'Em9', 'Gmaj7', 'F#sus4', 'Gmaj9', 'D/F#',
        'D', 'A/C#', 'Bm7', 'Gma7', 'D', 'A/C#', 'Bm7', 'Gma7', 'Em7', 'A7sus4',
        'Gma7', 'Asus4', 'Dadd9', 'G/D', 'Dfin']
# pad level per bar: quiet open → impact → drive → swell → resolve
PADLV = [0.62, 0.68, 0.72, 0.78, 0.78, 0.7, 0.7, 0.74, 0.95, 0.85,
         0.62, 0.62, 0.64, 0.64, 0.66, 0.66, 0.68, 0.68, 0.7, 0.74,
         0.85, 0.95, 0.8, 0.72, 0.7]

pad, pno, low, perc, sfx = stereo(), stereo(), stereo(), stereo(), stereo()
pad_pre, pno_pre = stereo(), stereo()   # everything before the thesis cut; silenced at 25.6

# pad: chords crossfade (attack overlaps previous release)
for b, name in enumerate(BARS):
    voic, _ = CH[name]
    t0 = b * BAR
    dur = BAR if b < 24 else DUR - t0 - 0.2
    if b == 7:  # F#sus4 → F#7 on beat 3 (A#3 replaces B3)
        for m in voic:
            mm = m if m != 59 else None
            if mm is None:
                add(pad_pre, pad_note(59, BAR / 2, att=1.2, rel=0.6), t0, PADLV[b] * 0.2)
                add(pad_pre, pad_note(58, BAR / 2, att=0.4), t0 + BAR / 2, PADLV[b] * 0.2)
            else:
                add(pad_pre, pad_note(m, dur, att=1.2 if b else 3.0), t0, PADLV[b] * 0.2)
        continue
    for m in voic:
        add(pad_pre if b < 8 else pad, pad_note(m, dur, att=(3.2 if b == 0 else 0.25 if b == 8 else 1.2)), t0 - (0 if b in (0, 8) else 0.35), PADLV[b] * 0.2)
# breath before the thesis: pre-cut material fades 24.7→25.45 and stays silent (applied after reverb)
tt = np.arange(N) / SR
duck = np.cos(np.pi / 2 * np.clip((tt - 24.7) / 0.75, 0, 1)) ** 2

# sub bass from the thesis onward (+ low drone at the open)
for b, name in enumerate(BARS):
    _, bass = CH[name]
    if b < 3: continue
    lv = 0.0 if b < 8 else 0.42 if b in (8, 9) else 0.30 if b < 20 else 0.38 if b < 22 else 0.33
    if b in (5, 6, 7): lv = 0.12
    dur = BAR if b < 24 else DUR - b * BAR - 0.3
    if lv: add(low, sub(bass - 12 if bass >= 40 else bass, dur, att=0.05 if b == 8 else 0.3), b * BAR, lv)
add(low, sub(35 - 12 + 12, 9.4, att=3.0, rel=1.0), 0.0, 0.16)  # B1 drone under the opening

# ── piano writing ──
def P_(note, bar, beat, vel, pan=0.0, length=7.0):
    t0 = bar * BAR + beat * BEAT
    add(pno_pre if t0 < 25.5 else pno, piano(M(note) if isinstance(note, str) else note, vel, length), t0, 1.0, pan)

# S1: sparse high fragments (questions in the dark)
for bar, beat, n, v in ((0, 1.0, 'F#5', .40), (0, 2.5, 'C#5', .34), (1, 0.0, 'D5', .38), (1, 2.0, 'A4', .32),
                        (2, 0.5, 'B4', .38), (2, 2.0, 'F#5', .34), (2, 3.0, 'C#5', .30)):
    P_(n, bar, beat, v, pan=rng.uniform(-.3, .3))
# S2 (9.6): numbers lock in → rolled Dmaj9, then a short rising answer
for i, n in enumerate(['D3', 'A3', 'E4', 'F#4', 'C#5']):
    P_(n, 3, 0.0 + i * 0.045, .5 - i * .03, pan=-.2 + i * .1)
for bar, beat, n, v in ((3, 2.0, 'A4', .34), (3, 3.0, 'B4', .3), (4, 0.0, 'C#5', .36), (4, 1.5, 'E5', .3), (4, 3.0, 'C#5', .24)):
    P_(n, bar, beat, v)
# S3: the question — patient repeated F#4, darker
for bar in (5, 6, 7):
    for beat in range(4):
        P_('F#4' if bar < 7 else 'F#4', bar, beat, .18 + (.05 if beat == 0 else 0), pan=.15)
for bar, beat, n, v in ((5, 0.0, 'B3', .32), (6, 0.0, 'G3', .32), (7, 0.0, 'F#3', .36), (7, 2.0, 'E4', .26)):
    P_(n, bar, beat, v)
# S4 (25.6): impact — low G octave + chord; (28.8): D/F# with the melody resolving up
for n, v in (('G1', .95), ('G2', .85), ('D3', .7), ('B3', .62), ('F#4', .5)):
    P_(n, 8, 0.0, v, length=9)
for bar, beat, n, v in ((8, 2.0, 'D5', .34), (8, 3.0, 'B4', .3), (9, 0.0, 'A4', .42), (9, 1.0, 'F#5', .40), (9, 2.0, 'E5', .34), (9, 3.0, 'A5', .38)):
    P_(n, bar, beat, v)
for n in ('F#2', 'D3', 'A3', 'E4'):
    P_(n, 9, 0.0, .5)
# S5–S8 (bars 10–19): flowing eighth-note arpeggios over the progression
PATTERN = [0, 2, 4, 1, 3, 5, 2, 4]
for b in range(10, 22):
    voic, bass = CH[BARS[b]]
    tones = sorted(set([x + 12 for x in voic] + [x + 24 for x in voic if x + 24 <= 83]))
    tones = [x for x in tones if 59 <= x <= 83][:7]
    cres = 1.0 + (0.18 if b >= 20 else 0.0) + 0.02 * (b - 10)
    for i in range(8):
        n = tones[PATTERN[i] % len(tones)]
        v = (0.30 if i % 4 == 0 else 0.22 if i % 2 == 0 else 0.18) * cres
        P_(n, b, i * 0.5, min(v, .5), pan=-.35 + .1 * (i % 8), length=4.5)
    P_(bass + 12, b, 0.0, .42)  # left hand
    if b >= 20:  # 16th-note shimmer in the build
        for i in range(8):
            P_(tones[(PATTERN[i] + 3) % len(tones)] + 12 if tones[(PATTERN[i] + 3) % len(tones)] + 12 <= 88 else tones[-1], b, i * 0.5 + 0.25, .14, pan=.3)
# a melody line across S5–S8 (top voice)
MEL = [(10, 0, 'F#5'), (10, 2, 'E5'), (11, 0, 'E5'), (11, 2, 'C#5'), (12, 0, 'D5'), (12, 2, 'F#5'), (13, 0, 'B4'),
       (14, 0, 'A5'), (14, 2, 'F#5'), (15, 0, 'G5'), (15, 2, 'E5'), (16, 0, 'F#5'), (16, 2, 'D5'), (17, 0, 'D5'), (17, 2, 'B4'),
       (18, 0, 'B4'), (18, 2, 'D5'), (19, 0, 'E5'), (19, 2, 'D5'), (20, 0, 'F#5'), (20, 2, 'A5'), (21, 0, 'B5'), (21, 2, 'A5')]
for bar, beat, n in MEL: P_(n, bar, beat, .40, pan=.05)
# S10 (70.4): resolution + closing melody; final chord at 76.8
for i, n in enumerate(['D2', 'A2', 'F#3', 'E4', 'A4']): P_(n, 22, i * 0.06, .55 - i * .04, length=9)
for bar, beat, n, v in ((22, 1.0, 'F#5', .36), (22, 2.0, 'E5', .32), (22, 3.0, 'D5', .34), (23, 0.0, 'B4', .3), (23, 1.5, 'D5', .3), (23, 2.5, 'A4', .26)):
    P_(n, bar, beat, v)
for i, n in enumerate(['D2', 'A2', 'D3', 'F#3', 'A3', 'E4', 'F#4', 'D5']): P_(n, 24, i * 0.035, .52 - i * .025, length=9)

# ── percussion: a soft heartbeat under the service scenes ──
for b in range(10, 22):
    add(perc, thump(), b * BAR, 0.34 if b < 20 else 0.42)
    if b >= 14: add(perc, thump(decay=0.22), b * BAR + 2 * BEAT, 0.16 if b < 20 else 0.24)

# ─────────────────────────── sound design ───────────────────────────
# S1 low bloom from silence
add(sfx, fft_filter(noise_sweep(4.0, 120, 380, q=1.0), lowpass(500)), 0.0, 0.10)
# S2 snap ticks — one per value locking into the ledger
for i, ts in enumerate(meta['snaps']):
    add(sfx, tick(2500 + 140 * (i % 5), 0.55, 0.009), ts - 0.012, 0.22, pan=-0.5 + i / len(meta['snaps']))
add(sfx, thump(decay=0.18, f_hi=140, f_lo=70, click=0.6), meta['snaps'][-1] + 0.02, 0.18)
# DSR flagged (12.7)
add(sfx, tick(1500, 0.8, 0.02), 12.72, 0.14, pan=0.25)
# reply moments in S3: three soft low pings
for i, ts in enumerate((19.0, 19.95, 20.9)):
    add(sfx, piano(M('B2') + (0, 3, 5)[i], 0.25, 2.5), ts, 0.5, pan=(-0.4, 0.4, 0.0)[i])
# riser into the thesis: reversed reverb'd chord + noise rise, cut dead at 25.56
IR = make_ir()
chord = np.zeros(int(4.5 * SR))
for n in ('G2', 'D3', 'B3', 'F#4', 'A4'):
    p = piano(M(n), 0.6, 4.5); chord[:len(p)] += p
rev = fftconvolve(chord, IR[:, 0])[: int(4.0 * SR)]
rev = rev[::-1][-int(2.1 * SR):]
rev *= np.linspace(0, 1, len(rev)) ** 1.6
rev[-int(0.02 * SR):] *= np.linspace(1, 0, int(0.02 * SR))
add(sfx, rev / np.abs(rev).max(), 25.56 - 2.1, 0.30)
add(sfx, noise_sweep(1.95, 250, 5200, q=0.5, shape='rise'), 25.56 - 1.95, 0.075)
# impact at 25.6: boom + rumble
add(sfx, thump(decay=1.1, f_hi=78, f_lo=40, click=0.3), 25.6, 0.6)
rum = fft_filter(rng.standard_normal(int(3 * SR)), lowpass(140)) * np.exp(-np.arange(int(3 * SR)) / SR / 0.7)
add(sfx, rum / np.abs(rum).max(), 25.6, 0.16)
# wipes: whoosh travelling left→right (pan sweep)
def whoosh(t0, dur, gain):
    w = noise_sweep(dur, 300, 2600, q=0.6)
    n = len(w); pan = np.linspace(-0.8, 0.8, n); th = (pan + 1) * np.pi / 4
    st = np.stack([w * np.cos(th), w * np.sin(th)], 1)
    add(sfx, st, t0, gain)
whoosh(31.45, 1.0, 0.09); whoosh(63.45, 1.0, 0.09)
# S5 counters: ticks that slow down with the ease-out
def counter_ticks(t0, t1, n, f, g):
    for i in range(1, n + 1):
        ts = t0 + (t1 - t0) * (1 - (1 - i / n) ** (1 / 3))
        add(sfx, tick(f, 0.6, 0.006), ts, g * (0.6 + 0.4 * (1 - i / n)), pan=-0.2)
counter_ticks(36.0, 38.4, 26, 3100, 0.12)
counter_ticks(37.6, 38.6, 8, 2300, 0.12)
counter_ticks(52.6, 55.2, 18, 3300, 0.07)
# S6 gap reveals: soft clay-coloured ping per gap
for i in range(2): add(sfx, piano(M('E5') - 2 * i, 0.3, 3), 42.4 + i * 0.45 + 1.8, 0.5, pan=0.4)
add(sfx, bell(mtof(M('A5')), 3.0), 42.4 + 0.9 + 1.6, 0.05, pan=0.4)  # covered ✓
# S7 typing: quiet keys
tk = 49.25
while tk < 53.0:
    add(sfx, fft_filter(tick(4200 + rng.uniform(-600, 600), 0.4, 0.004), highpass(1500)), tk, 0.045, pan=-0.45)
    tk += rng.uniform(0.045, 0.11)
add(sfx, tick(1800, 0.8, 0.03), 52.0, 0.10)  # dashboard appears
# S8 gauge: detents as the needle passes each 10 %
def back(x): c1 = 1.25; c3 = c1 + 1; return 1 + c3 * (x - 1) ** 3 + c1 * (x - 1) ** 2
def io3(x): return 4 * x ** 3 if x < .5 else 1 - (-2 * x + 2) ** 3 / 2
ts = np.linspace(0, 1, 2000)
up = 0.71 * np.array([back(x) for x in ts]); dn = 0.71 + (0.46 - 0.71) * np.array([io3(x) for x in ts])
for arr, t0, t1 in ((up, 58.4, 59.5), (dn, 60.0, 61.8)):
    zone = np.floor(arr * 10)
    for j in np.nonzero(np.diff(zone))[0]:
        add(sfx, tick(2000, 0.7, 0.007), t0 + (t1 - t0) * ts[j], 0.12, pan=0.35)
add(sfx, bell(mtof(M('D6')), 3.0), 61.6, 0.06, pan=0.35)  # within range
# S9 build: airy swell into the resolution
add(sfx, noise_sweep(4.6, 400, 7000, q=0.8, shape='rise'), 70.38 - 4.6, 0.03)
# lockup chime
add(sfx, bell(mtof(M('D6')), 6.0), 74.75, 0.11)
add(sfx, bell(mtof(M('A6')), 5.0), 74.80, 0.05, pan=0.3)

# ─────────────────────────── mix ───────────────────────────
pad = fft_filter(pad, lambda f: lowpass(5200)(f) * highpass(90, 1)(f))
pno = fft_filter(pno, highpass(45, 1))
low = fft_filter(low, lowpass(220))
pad_pre = fft_filter(pad_pre, lambda f: lowpass(5200)(f) * highpass(90, 1)(f))
pno_pre = fft_filter(pno_pre, highpass(45, 1))
pad_w = reverb(pad, IR, 0.55) + reverb(pad_pre, IR, 0.55) * duck[:, None]
pno_w = reverb(pno, IR, 0.38) + reverb(pno_pre, IR, 0.38) * duck[:, None]
sfx_w = reverb(sfx, IR, 0.28)
perc = fft_filter(perc, lowpass(900))

def rms(x): return np.sqrt(np.mean(x ** 2) + 1e-12)
for name, x in (('pad', pad_w), ('piano', pno_w), ('bass', low), ('perc', perc), ('sfx', sfx_w)):
    print(f'{name:6s} rms {20*np.log10(rms(x)):6.1f} dBFS  peak {20*np.log10(np.abs(x).max()+1e-12):6.1f}')

mix = pad_w * 1.0 + pno_w * 2.4 + low * 0.22 + perc * 1.0 + sfx_w * 1.0
# master tone: clear the sub-sonic mud, gentle air shelf for small speakers
mix = fft_filter(mix, lambda f: highpass(34, 2)(f) * (1 + 0.9 * (f / (f + 3500.0))) / (1 + 0.25 * np.exp(-((np.log2(np.maximum(f, 1) / 180.0)) ** 2) / 0.5)))
# fades
t = np.arange(N) / SR
mix *= np.clip(t / 0.05, 0, 1)[:, None]
fo = t > 78.6; mix[fo] *= (np.cos(np.pi / 2 * np.clip((t[fo] - 78.6) / 1.4, 0, 1)) ** 2)[:, None]
# gentle glue: soft knee saturation above -6 dBFS after normalising peaks to 0.9
mix /= np.abs(mix).max() / 0.9
mix = np.where(np.abs(mix) > 0.5, np.sign(mix) * (0.5 + 0.5 * np.tanh((np.abs(mix) - 0.5) / 0.5)), mix)
mix /= np.abs(mix).max() / 0.89
print(f'mix    rms {20*np.log10(rms(mix)):6.1f} dBFS')
wavfile.write('audio/score.wav', SR, mix.astype(np.float32))
print('wrote audio/score.wav', mix.shape[0] / SR, 's')
