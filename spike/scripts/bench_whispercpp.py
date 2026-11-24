import sys, time, subprocess, psutil, os
exe, model, wav, outbase = sys.argv[1:5]; extra = sys.argv[5:]
cmd = [exe, "-m", model, "-f", wav, "-l", "es", "-ojf", "-of", outbase] + extra
t0 = time.perf_counter()
p = subprocess.Popen(cmd, stdout=subprocess.DEVNULL, stderr=open(outbase + ".log", "w", encoding="utf-8"))
ps = psutil.Process(p.pid); peak = 0
while p.poll() is None:
    try: peak = max(peak, ps.memory_info().rss)
    except Exception: pass
    time.sleep(0.2)
print(f"{os.path.basename(outbase)} wall={time.perf_counter()-t0:.1f}s peak_rss_mb={peak/1e6:.0f} rc={p.returncode}")
