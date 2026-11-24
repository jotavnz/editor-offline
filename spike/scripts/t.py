import sys, subprocess, time, psutil
label=sys.argv[1]; cmd=sys.argv[2:]
t=time.perf_counter(); p=subprocess.Popen(cmd,stdout=subprocess.DEVNULL,stderr=open("out/last.err","w"))
ps=psutil.Process(p.pid); peak=0
while p.poll() is None:
    try:
        peak=max(peak,sum(c.memory_info().rss for c in [ps]+ps.children(recursive=True)))
    except Exception: pass
    time.sleep(0.2)
print(f"{label} | rc={p.returncode} | wall={time.perf_counter()-t:.2f}s | peakRSS={peak/1e6:.0f}MB")
