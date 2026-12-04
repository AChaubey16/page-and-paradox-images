"""Generate images with Cloudflare Workers AI for every prompt file in prompts/.
Skips images that already exist, so re-runs only fill gaps."""
import os, json, base64, glob, time, urllib.request, urllib.error
ACC = os.environ["CF_ACCOUNT_ID"]; TOK = os.environ["CF_API_TOKEN"]
MODEL = os.environ.get("CF_IMAGE_MODEL") or "@cf/black-forest-labs/flux-1-schnell"
W, H = int(os.environ.get("IMG_W", 1280)), int(os.environ.get("IMG_H", 720))
URL = f"https://api.cloudflare.com/client/v4/accounts/{ACC}/ai/run/{MODEL}"
def _post(body, ctype):
    req = urllib.request.Request(URL, data=body, headers={"Authorization": f"Bearer {TOK}", "Content-Type": ctype})
    try:
        with urllib.request.urlopen(req, timeout=180) as r:
            return r.headers.get("Content-Type", ""), r.read()
    except urllib.error.HTTPError as e:
        raise RuntimeError(f"HTTP {e.code}: {e.read()[:400]!r}")
def _decode(ct, data):
    if "json" in ct:
        j = json.loads(data)
        if not j.get("success", True): raise RuntimeError(j.get("errors"))
        res = j.get("result") or {}
        return base64.b64decode(res["image"] if isinstance(res, dict) else res)
    return data
SIZE = (W, H)
def run(prompt, seed):
    # FLUX.2 models on Workers AI take multipart form-data; older models take JSON.
    if "flux-2" in MODEL:
        b = "----pp" + str(int(time.time() * 1000))
        fields = {"prompt": prompt, "width": str(SIZE[0]), "height": str(SIZE[1]), "seed": str(seed)}
        parts = "".join(f"--{b}\r\nContent-Disposition: form-data; name=\"{k}\"\r\n\r\n{v}\r\n" for k, v in fields.items())
        return _decode(*_post((parts + f"--{b}--\r\n").encode(), f"multipart/form-data; boundary={b}"))
    # flux-1-schnell takes JSON and always returns a square 1024x1024 image (no width/height).
    return _decode(*_post(json.dumps({"prompt": prompt, "steps": 8, "seed": seed}).encode(), "application/json"))
fails = 0
STOP = False
os.makedirs("logs", exist_ok=True); LOG = open("logs/last-run.txt", "w")
def log(*a):
    m = " ".join(str(x) for x in a); print(m); LOG.write(m + "\n"); LOG.flush()
log("model", MODEL, W, H, "account id set:", bool(ACC), "token set:", bool(TOK))
for pf in sorted(glob.glob("prompts/*.json")):
    spec = json.load(open(pf)); book = os.path.splitext(os.path.basename(pf))[0]
    os.makedirs(f"images/{book}", exist_ok=True)
    for i, sc in enumerate(spec["scenes"]):
        out = f"images/{book}/{sc['id']}.jpg"
        if STOP: break
        if os.path.exists(out) and os.path.getsize(out) > 1000: continue
        prompt = sc["prompt"] + ". " + spec["style"]
        SIZE = (sc.get("w", spec.get("w", W)), sc.get("h", spec.get("h", H)))
        for attempt in range(3):
            try:
                data = run(prompt, sc.get("seed", 1000 + i))
                if len(data) < 1000: raise RuntimeError("empty image")
                open(out, "wb").write(data); log("ok", out); break
            except Exception as e:
                log("retry", out, attempt, str(e)[:300])
                if "daily free allocation" in str(e): log("STOP: daily Cloudflare limit reached"); fails += 1; STOP = True; break
                time.sleep(5 * (attempt + 1))
        else:
            fails += 1
log("failures:", fails)
