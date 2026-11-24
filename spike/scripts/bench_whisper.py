import sys, time, json, os, threading
os.environ["HF_HUB_OFFLINE"]="1"
import psutil
from faster_whisper import WhisperModel
src, out = sys.argv[1], sys.argv[2]
proc = psutil.Process(); peak=[0]; stop=[False]
def mon():
    while not stop[0]:
        peak[0]=max(peak[0],proc.memory_info().rss); time.sleep(0.2)
threading.Thread(target=mon,daemon=True).start()
t0=time.perf_counter()
m = WhisperModel("medium", device="cpu", compute_type="int8")
t1=time.perf_counter()
segs, info = m.transcribe(src, language="es", word_timestamps=True, vad_filter=False)
words=[]
for s in segs:
    for w in (s.words or []): words.append([w.word, round(w.start,2), round(w.end,2)])
t2=time.perf_counter(); stop[0]=True
r=dict(load_s=round(t1-t0,2), transcribe_s=round(t2-t1,2), audio_s=round(info.duration,2), rtf=round((t2-t1)/info.duration,3), words=len(words), peak_rss_mb=round(peak[0]/1e6), cpu_threads=os.cpu_count())
print(json.dumps(r))
json.dump(dict(result=r, words=words), open(out,"w",encoding="utf-8"), ensure_ascii=False)
