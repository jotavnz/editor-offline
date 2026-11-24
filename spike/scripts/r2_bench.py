"""R2 bench: DeepFilterNet vs ffmpeg afftdn on synthetic voice + ffmpeg-generated noise.
Run: python -I spike/scripts/r2_bench.py   (paths below are the dedicated bmedit tools)
Work files go to %TEMP%/bmedit-cuarentena/r2/work (outside git)."""
import os, subprocess, time, wave, json, hashlib
import numpy as np

LA = os.path.join(os.environ["LOCALAPPDATA"], "bmedit", "bin")
FF = os.path.join(LA, "ffmpeg.exe")
DFN = os.path.join(LA, "deep-filter-0.5.6-x86_64-pc-windows-msvc.exe")
DFN_SHA = "75e11fa16445f560cb6b021521ddb89e89270d13b83089705d98776f58fd7915"
MEDIA = os.path.join(os.path.dirname(__file__), "..", "media")
W = os.path.join(os.environ["TEMP"], "bmedit-cuarentena", "r2", "work")
os.makedirs(W, exist_ok=True)
SR = 48000

def run(args, **kw):
    return subprocess.run(args, check=True, capture_output=True, text=True, **kw)

def ff(*a):
    return run([FF, "-nostdin", "-hide_banner", "-loglevel", "error", "-y", *a])

def rd(p):
    with wave.open(p) as w:
        assert w.getframerate() == SR and w.getnchannels() == 1, (p, w.getframerate(), w.getnchannels())
        return np.frombuffer(w.readframes(w.getnframes()), np.int16).astype(np.float64) / 32768

def wr(p, x):
    with wave.open(p, "wb") as w:
        w.setnchannels(1); w.setsampwidth(2); w.setframerate(SR)
        w.writeframes((np.clip(x, -1, 1) * 32767).astype(np.int16).tobytes())

def frames_db(x, n=SR // 50):
    k = len(x) // n
    r = np.sqrt(np.mean(x[:k * n].reshape(k, n) ** 2, axis=1) + 1e-12)
    return 20 * np.log10(r)

def rms_db(x): return 20 * np.log10(np.sqrt(np.mean(x ** 2) + 1e-12))

def align(ref, x):
    # compensate any fixed delay (filters add latency) via FFT cross-correlation on the first 20 s
    m = min(len(ref), len(x), SR * 20)
    a, b = ref[:m], x[:m]
    n = 1 << (2 * m - 1).bit_length()
    cc = np.fft.irfft(np.fft.rfft(b, n) * np.conj(np.fft.rfft(a, n)), n)
    lag = int(np.argmax(np.concatenate([cc[-2400:], cc[:2400]]))) - 2400
    if lag > 0: x = x[lag:]
    elif lag < 0: x = np.concatenate([np.zeros(-lag), x])
    n = min(len(ref), len(x)); return ref[:n], x[:n]

def metrics(clean, out):
    clean, out = align(clean, out)
    fc = frames_db(clean); n = len(fc)
    sp = fc > (np.percentile(fc, 95) - 25)       # speech frames
    pause = fc < -70                              # digital silence in the clean voice
    fo = frames_db(out)[:n]
    k = SR // 50
    err = (out[:n * k] - clean[:n * k]).reshape(n, k)
    sn = clean[:n * k].reshape(n, k)
    snr = 10 * np.log10(np.sum(sn[sp] ** 2) / (np.sum(err[sp] ** 2) + 1e-12))
    return {"pause_level_dBFS": round(float(np.mean(fo[pause])), 1) if pause.any() else None,
            "speech_snr_dB": round(float(snr), 1), "speech_frames": int(sp.sum()), "pause_frames": int(pause.sum())}

def astats_floor(p):
    r = subprocess.run([FF, "-nostdin", "-hide_banner", "-i", p, "-af", "astats=metadata=0:reset=0", "-f", "null", "-"],
                       capture_output=True, text=True)
    d = {}
    for line in r.stderr.splitlines():
        for key in ("RMS trough dB", "Noise floor dB", "RMS level dB"):
            if key in line and key not in d: d[key] = line.split(":")[-1].strip()
    return d

assert hashlib.sha256(open(DFN, "rb").read()).hexdigest() == DFN_SHA
cases = [("voz_a", 0, 60), ("voz_b", 30, 60)]
noises = {  # name -> (ffmpeg anoisesrc color, target SNR dB, hum)
    "hiss_pink_10dB": ("pink", 10, False),
    "street_brown_5dB": ("brown", 5, False),
    "hum60_white_15dB": ("white", 15, True),
}
results = []
for cname, ss, dur in cases:
    clean_p = os.path.join(W, f"{cname}_clean48.wav")
    ff("-ss", str(ss), "-t", str(dur), "-i", os.path.join(MEDIA, cname + ".wav"), "-ar", str(SR), "-ac", "1", "-c:a", "pcm_s16le", clean_p)
    clean = rd(clean_p)
    fc = frames_db(clean); sp_rms = 20 * np.log10(np.sqrt(np.mean((clean.reshape(-1)[:len(fc) * (SR // 50)].reshape(len(fc), -1)[fc > np.percentile(fc, 95) - 25]) ** 2)))
    for nname, (color, snr_t, hum) in noises.items():
        nz_p = os.path.join(W, f"noise_{color}.wav")
        ff("-f", "lavfi", "-i", f"anoisesrc=color={color}:sample_rate={SR}:duration={dur}:amplitude=0.5:seed=7", "-c:a", "pcm_s16le", nz_p)
        nz = rd(nz_p)[:len(clean)]
        if hum:
            t = np.arange(len(nz)) / SR
            h = np.sin(2 * np.pi * 60 * t) + 0.5 * np.sin(2 * np.pi * 120 * t) + 0.25 * np.sin(2 * np.pi * 180 * t)
            nz = nz * 0.6 + h / np.sqrt(np.mean(h ** 2)) * np.sqrt(np.mean(nz ** 2)) * 0.8
        nz = nz * 10 ** ((sp_rms - snr_t - rms_db(nz)) / 20)
        noisy = np.clip(clean[:len(nz)] + nz, -1, 1)
        base = f"{cname}_{nname}"
        noisy_p = os.path.join(W, base + "_noisy.wav"); wr(noisy_p, noisy)
        row = {"clip": cname, "noise": nname, "dur_s": dur, "speech_rms_dBFS": round(sp_rms, 1)}
        row["noisy"] = {**metrics(clean, noisy), **astats_floor(noisy_p)}
        variants = {
            "dfn": [DFN, "-D", "-o", os.path.join(W, "dfn"), noisy_p],
            "dfn_pf": [DFN, "-D", "--pf", "-o", os.path.join(W, "dfn_pf"), noisy_p],
        }
        for v, cmd in variants.items():
            os.makedirs(os.path.join(W, v), exist_ok=True)
            t0 = time.perf_counter(); r = run(cmd); el = time.perf_counter() - t0
            op = os.path.join(W, v, os.path.basename(noisy_p))
            row[v] = {**metrics(clean, rd(op)), **astats_floor(op), "seconds": round(el, 2), "x_realtime": round(dur / el, 1)}
        # ffmpeg baseline chain
        ap = os.path.join(W, base + "_afftdn.wav")
        t0 = time.perf_counter()
        ff("-i", noisy_p, "-af", "highpass=f=80,afftdn=nr=18:nf=-35:tn=1", ap)
        el = time.perf_counter() - t0
        row["afftdn"] = {**metrics(clean, rd(ap)), **astats_floor(ap), "seconds": round(el, 2), "x_realtime": round(dur / el, 1)}
        results.append(row); print(json.dumps(row), flush=True)
json.dump(results, open(os.path.join(W, "r2_results.json"), "w"), indent=1)
