"""Spike G quality check: PSNR/SSIM and side-by-side PNGs for Real-ESRGAN (x2) and RIFE.

Sources (all local, nothing downloaded): skimage.data.astronaut (public-domain NASA portrait: face + skin), the beach photo
shipped in the Real-ESRGAN release (input2.jpg, natural texture), and frames of spike/media/clip_a.mp4 (synthetic test pattern).
Method: take a "ground truth" image, shrink it by 2 (area), upscale back with (a) Lanczos, (b) Real-ESRGAN fast, (c) Real-ESRGAN
photo, compare each with the ground truth. Plasticity proxy: variance of the Laplacian in the skin/texture crop, as a fraction of
the ground truth's (1.0 = same micro-contrast; clearly lower = smoothed/waxy; clearly higher = invented/oversharpened detail).
Run: python -I spike/scripts/g_calidad_quality.py
"""
import json
import os
import shutil
import subprocess
import sys
from pathlib import Path

import numpy as np
from PIL import Image
from skimage import data
from skimage.metrics import peak_signal_noise_ratio as psnr, structural_similarity as ssim
from scipy.ndimage import laplace

LA = Path(os.environ["LOCALAPPDATA"]) / "bmedit"
ESR = LA / "bin" / "realesrgan"
RIFE = LA / "bin" / "rife"
FFMPEG = str(LA / "bin" / "ffmpeg.exe")
HERE = Path(__file__).resolve().parent.parent
OUT = HERE / "out" / "calidad"
W = Path(os.environ["TEMP"]) / "bmedit-gq"
WG = Path(os.environ["TEMP"]) / "bmedit-g"
ENV = {k: os.environ[k] for k in ("SYSTEMROOT", "TEMP", "TMP", "LOCALAPPDATA", "USERPROFILE") if k in os.environ}
Q = Path(os.environ["TEMP"]) / "bmedit-cuarentena" / "g-calidad" / "esrgan" / "x"


def run(cmd, cwd):
    r = subprocess.run(cmd, cwd=cwd, env=ENV, capture_output=True, text=True)
    assert r.returncode == 0, r.stderr[-500:]


def esrgan(png_in: Path, png_out: Path, model: str):
    run([str(ESR / "realesrgan-ncnn-vulkan.exe"), "-i", str(png_in), "-o", str(png_out), "-n", model, "-s", "2",
         "-m", str(ESR / "models"), "-f", "png"], str(W))


def lap_var(a, box):
    y0, y1, x0, x1 = box
    g = np.asarray(Image.fromarray(a[y0:y1, x0:x1]).convert("L"), dtype=float)
    return float(laplace(g).var())


def metrics(gt, est, box):
    return {"psnr": round(psnr(gt, est, data_range=255), 2), "ssim": round(ssim(gt, est, channel_axis=2, data_range=255), 4),
            "hf_ratio": round(lap_var(est, box) / max(lap_var(gt, box), 1e-9), 2)}


def sbs(path, imgs, labels, crop=None, zoom=1):
    tiles = []
    for im in imgs:
        a = im if crop is None else im[crop[0]:crop[1], crop[2]:crop[3]]
        p = Image.fromarray(a)
        if zoom != 1:
            p = p.resize((p.width * zoom, p.height * zoom), Image.NEAREST)
        tiles.append(p)
    h = max(t.height for t in tiles)
    canvas = Image.new("RGB", (sum(t.width for t in tiles) + 8 * (len(tiles) - 1), h), (255, 255, 255))
    x = 0
    for t in tiles:
        canvas.paste(t, (x, 0))
        x += t.width + 8
    canvas.save(path)
    print("saved", path.name, labels)


def still_test(name, gt, box, crop, zoom):
    small = np.asarray(Image.fromarray(gt).resize((gt.shape[1] // 2, gt.shape[0] // 2), Image.BOX))
    d = W / name
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir(parents=True)
    Image.fromarray(small).save(d / "low.png")
    lan = np.asarray(Image.fromarray(small).resize((gt.shape[1], gt.shape[0]), Image.LANCZOS))
    res = {"lanczos": metrics(gt, lan, box)}
    outs = {"lanczos": lan}
    for tag, model in (("esrgan_fast", "realesr-animevideov3-x2"), ("esrgan_photo", "realesrgan-x4plus")):
        esrgan(d / "low.png", d / f"{tag}.png", model)
        o = np.asarray(Image.open(d / f"{tag}.png").convert("RGB"))
        outs[tag] = o
        res[tag] = metrics(gt, o, box)
    res["groundtruth_hf"] = round(lap_var(gt, box), 1)
    sbs(OUT / f"sbs_{name}.png", [gt, outs["lanczos"], outs["esrgan_fast"], outs["esrgan_photo"]],
        ["original", "lanczos", "esrgan fast", "esrgan photo"], crop=crop, zoom=zoom)
    return res


def rife_test():
    """Skip every other frame of 90 consecutive 1080p frames, let RIFE invent them, compare with the real ones."""
    src = WG / "a1080"
    frames = sorted(src.glob("*.png"))[:120]
    ind = W / "rife_in"
    shutil.rmtree(ind, ignore_errors=True)
    ind.mkdir()
    for i, f in enumerate(frames[0::2]):
        shutil.copy(f, ind / f"{i:05d}.png")
    od = W / "rife_out"
    shutil.rmtree(od, ignore_errors=True)
    od.mkdir()
    run([str(RIFE / "rife-ncnn-vulkan.exe"), "-i", str(ind), "-o", str(od), "-m", str(RIFE / "rife-v4.6"), "-n", str(2 * 60), "-f", "%08d.png"], str(W))
    outs = sorted(od.glob("*.png"))
    ps_r, ps_b, ss_r, ss_b = [], [], [], []
    for k in range(1, 58):                        # inventions sit between kept frames 2k and 2k+2 => real frame 2k+1
        gt = np.asarray(Image.open(frames[2 * k + 1]).convert("RGB"))
        mid = np.asarray(Image.open(outs[2 * k + 1]).convert("RGB"))
        a = np.asarray(Image.open(frames[2 * k]).convert("RGB")).astype(float)
        b = np.asarray(Image.open(frames[2 * k + 2]).convert("RGB")).astype(float)
        blend = ((a + b) / 2).astype(np.uint8)
        ps_r.append(psnr(gt, mid, data_range=255)); ps_b.append(psnr(gt, blend, data_range=255))
        ss_r.append(ssim(gt, mid, channel_axis=2, data_range=255)); ss_b.append(ssim(gt, blend, channel_axis=2, data_range=255))
    k = 30
    gt = np.asarray(Image.open(frames[2 * k + 1]).convert("RGB"))
    mid = np.asarray(Image.open(outs[2 * k + 1]).convert("RGB"))
    a = np.asarray(Image.open(frames[2 * k]).convert("RGB"))
    b = np.asarray(Image.open(frames[2 * k + 2]).convert("RGB"))
    blend = ((a.astype(float) + b.astype(float)) / 2).astype(np.uint8)
    # crop around the moving diagonal bar / dots (upper middle)
    sbs(OUT / "sbs_rife_synthetic.png", [a, gt, mid, blend], ["frame t", "REAL t+1", "RIFE t+1", "blend t+1"], crop=(300, 800, 400, 900))
    return {"rife_psnr": round(float(np.mean(ps_r)), 2), "blend_psnr": round(float(np.mean(ps_b)), 2),
            "rife_ssim": round(float(np.mean(ss_r)), 4), "blend_ssim": round(float(np.mean(ss_b)), 4), "pairs": len(ps_r)}


def video_frame_test():
    """Synthetic clip: 1080p original frame vs Lanczos and ESRGAN from the 720p version."""
    n = 150
    gt = np.asarray(Image.open(WG / "a1080" / f"{n:05d}.png").convert("RGB"))
    low = Image.open(WG / "a720" / f"{n:05d}.png").convert("RGB")
    d = W / "vf"
    shutil.rmtree(d, ignore_errors=True)
    d.mkdir()
    low.save(d / "low.png")
    esrgan(d / "low.png", d / "up.png", "realesr-animevideov3-x2")
    up = Image.open(d / "up.png").convert("RGB").resize((1080, 1920), Image.LANCZOS)
    lan = low.resize((1080, 1920), Image.LANCZOS)
    box = (1200, 1680, 670, 940)            # checkerboard + noise block
    res = {"lanczos": metrics(gt, np.asarray(lan), box), "esrgan_fast": metrics(gt, np.asarray(up), box)}
    sbs(OUT / "sbs_synthetic_checker.png", [gt, np.asarray(lan), np.asarray(up)], ["original 1080", "lanczos", "esrgan"], crop=(1200, 1450, 670, 940), zoom=2)
    return res


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    W.mkdir(exist_ok=True)
    res = {}
    astro = data.astronaut()                                   # 512x512 RGB: face and skin
    res["astronaut_face"] = still_test("astronaut_face", astro, (30, 150, 170, 290), (20, 180, 150, 320), 3)
    res["astronaut_full"] = still_test("astronaut_full", astro, (0, 512, 0, 512), None, 1)
    beach = np.asarray(Image.open(Q / "input2.jpg").convert("RGB"))
    res["beach_sand_cliff"] = still_test("beach", beach, (120, 250, 0, 256), None, 2)
    res["synthetic_frame"] = video_frame_test()
    res["rife"] = rife_test()
    (OUT / "quality.json").write_text(json.dumps(res, indent=1))
    print(json.dumps(res, indent=1))


if __name__ == "__main__":
    main()
