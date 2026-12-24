"""Mix CC0 SFX (Snowchip pack, CC0) into the generated music, each on its impact frame.
Re-muxes the existing video stream with the new audio. Frame times = gf / 24 s."""
import wave, numpy as np, subprocess, build_ad as b
SR = 44100; FPS = 24
S = 'sfx_wav/'
def load(name):
    with wave.open(S + name + '.wav') as w:
        x = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2) / 32768.0
    return x
def contact(y0, floor, delay, n):
    ys = b.sim(y0, floor, delay, n)
    for i in range(1, len(ys)):
        if ys[i] >= floor - 0.01 and ys[i-1] < floor - 0.01 or (i > delay and ys[i] == floor and ys[i-1] != floor):
            return i
    return None
ev = []  # (frame, sample, gain)
ev += [(56, 'land_01', 0.9)]                      # "Christmas" slam
c = contact(-400, 880, 30, 48); ev += [(36 + c, 'land_01', 0.7)] if c else []  # wreath lands
ev += [(84, 'bell_ding_01', 0.5), (84, 'sleigh_bells_01', 0.5)]  # drop at 3.5 s
ev += [(110, 'land_01', 1.0)]                     # desk jolt
for dl, fl in [(0, 1190), (6, 1270), (8, 1290), (10, 1400), (4, 1420), (12, 1470), (14, 1480)]:
    c = contact(-420, fl, dl, 36)
    if c: ev.append((84 + c, 'land_01', 0.55))
ev += [(120, 'sparkle_01', 0.5)]                  # jolt becomes burst
for i in range(4): ev.append((288 + 9 + i * 3, 'ui_click_01', 0.5))  # skill cards land
for i in range(2):
    c = contact(-200, 1250 + i * 120, 16 + i * 4, 48)
    if c: ev.append((312 + c, 'land_01', 0.5))   # chips drop
ev += [(360, 'land_01', 0.9), (362, 'land_01', 0.6)]   # ONE / FUTURE slam
ev += [(444 + 8, 'ui_confirm_01', 0.6)]          # JAN 2027 card
ev += [(504 + 20 + 12, 'pickup_coin_01', 0.5)]  # coin settles
ev += [(612 + 14, 'sparkle_01', 0.6), (612 + 22, 'ui_confirm_01', 0.6)]
for k in [504, 528, 540, 564, 576, 600]: ev.append((k, 'ui_click_01', 0.5))  # hero hard cuts
ev += [(612, 'bell_ding_01', 0.6)]                # end card resolve
mus, _ = None, None
with wave.open('out/music.wav') as w:
    m = np.frombuffer(w.readframes(w.getnframes()), '<i2').reshape(-1, 2) / 32768.0
out = m.copy()
for f, name, g in ev:
    x = load(name) * g
    i = int(f / FPS * SR)
    L = min(len(x), len(out) - i)
    out[i:i+L] += x[:L]
pk = np.max(np.abs(out)); out = out / pk * 0.89 if pk > 0.89 else out  # keep peaks below -1 dBFS
pcm = (np.clip(out, -1, 1) * 32767).astype('<i2')
with wave.open('out/music_sfx.wav', 'wb') as w:
    w.setnchannels(2); w.setsampwidth(2); w.setframerate(SR); w.writeframes(pcm.tobytes())
print('events', len(ev), 'pre-peak', round(pk, 3))
print(sorted(set((f, n) for f, n, g in ev))[:60])
