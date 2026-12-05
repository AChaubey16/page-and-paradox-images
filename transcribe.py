import glob,json,os
from faster_whisper import WhisperModel
m=WhisperModel(os.environ.get("WHISPER_MODEL","small.en"),device="cpu",compute_type="int8")
os.makedirs("timings",exist_ok=True)
for f in sorted(glob.glob("audio/*.ogg")):
    out="timings/"+os.path.basename(f)[:-4]+".json"
    if os.path.exists(out):continue
    segs,_=m.transcribe(f,word_timestamps=True,vad_filter=False,beam_size=5)
    W=[[w.word.strip(),round(w.start,3),round(w.end,3)] for s in segs for w in s.words]
    json.dump(W,open(out,"w"));print(out,len(W),flush=True)
