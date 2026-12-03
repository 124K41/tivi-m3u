import re, json, time, urllib.request, urllib.parse, base64, subprocess, os, sys
from concurrent.futures import ThreadPoolExecutor, as_completed

code = os.environ.get("GARUDATV_CODE", "")
key = os.environ.get("GARUDATV_KEY", "")
if code and key:
    print("code dari secret GitHub, key len:", len(key))
else:
    BAT = os.path.expanduser("~/workspace/your_files/GARUDATV_ambil_url_hidup.bat")
    bat = open(BAT, encoding='utf-8', errors='replace').read()
    code = re.search(r'set\s+"CODE=([^"]+)"', bat).group(1)
    key = re.search(r"GetBytes\('([0-9a-f]{32})'\)", bat).group(1)
    print("code from bat:", code[:4] + "***", "key len:", len(key))
# 1. API
data = urllib.parse.urlencode({"code": code, "device_id": "probe", "device_name": "probe"}).encode()
req = urllib.request.Request("https://andratv.biz.id/api/api.php", data=data, headers={"Content-Type": "application/x-www-form-urlencoded", "User-Agent": "okhttp/4.12.0"}, method="POST")
with urllib.request.urlopen(req, timeout=60) as r:
    resp = json.load(r)
print("api:", resp.get("statusCode"), resp.get("responseCode"), resp.get("message"))
if not resp.get("statusCode"):
    print("API menolak, berhenti"); sys.exit(1)
sig = resp["data"]["signature"]
raw = base64.b64decode(sig)
keyhex = key.encode().hex()
p = subprocess.run(["openssl", "enc", "-aes-256-ecb", "-d", "-K", keyhex, "-nopad"], input=raw, capture_output=True)
out = p.stdout
pad = out[-1]
if 1 <= pad <= 16: out = out[:-pad]
d = json.loads(out)
print("expired:", d.get("expiredDate"), "info:", d.get("information"))
playlist = [x for x in d["playlist"] if x.get("status") is True and x.get("url")]
print("playlist aktif:", len(playlist))
for x in playlist: print(" -", x.get("name"), x["url"])
json.dump(d, open("/tmp/garudatv_decrypted_20261128.json", "w"), indent=2)

# 2. Download + merge dedup (strict: EXTINF block + http(s) url)
seen = set(); channels = []  # list of (block, url, ua, ref, org)
for item in playlist:
    url = item["url"]; name = item.get("name")
    try:
        rq = urllib.request.Request(url, headers={"User-Agent": "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"})
        with urllib.request.urlopen(rq, timeout=30) as r:
            text = r.read().decode('utf-8', 'replace')
    except Exception as e:
        print(name, "GAGAL unduh:", type(e).__name__, str(e)[:150]); continue
    lines = [l.strip() for l in text.replace('\r\n','\n').replace('\r','\n').split('\n')]
    block = None; src_total = 0; src_kept = 0
    for line in lines:
        if not line or line == '#EXTM3U': continue
        if line.startswith('#EXTINF'): block = [line]; continue
        if line.startswith('#'):
            if block is not None: block.append(line)
            continue
        if line.startswith('http://') or line.startswith('https://'):
            src_total += 1
            if block is None: continue
            if line in seen: block = None; continue
            seen.add(line)
            ua = ref = org = ''
            for b in block:
                m = re.match(r'^#EXTVLCOPT:http-user-agent=(.+)$', b)
                if m: ua = m.group(1)
                m = re.match(r'^#EXTVLCOPT:http-referrer=(.+)$', b)
                if m: ref = m.group(1)
                m = re.match(r'^#EXTVLCOPT:http-origin=(.+)$', b)
                if m: org = m.group(1)
            channels.append((block, line, ua, ref, org)); src_kept += 1; block = None
        else:
            block = None
    print(name, "stream:", src_total, "kept:", src_kept)
print("TOTAL unik:", len(channels))
base = os.environ.get("WORK_DIR", os.getcwd())
merged = ["#EXTM3U"]
for block, url, ua, ref, org in channels:
    merged.extend(block); merged.append(url)
open(os.path.join(base, "GARUDATV_gabungan.m3u"), "w", encoding="utf-8").write("\n".join(merged) + "\n")
print("gabungan tersimpan, bytes:", os.path.getsize(os.path.join(base, "GARUDATV_gabungan.m3u")))

# 3. Live check paralel
def check(idx_ch):
    idx, (block, url, ua, ref, org) = idx_ch
    headers = {"User-Agent": ua or "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"}
    if ref: headers["Referer"] = ref
    if org: headers["Origin"] = org
    last_err = None
    for _attempt in range(2):
        try:
            rq = urllib.request.Request(url, headers=headers, method="GET")
            with urllib.request.urlopen(rq, timeout=15) as r:
                try:
                    body = r.read(2048)
                except Exception:
                    body = b""
                if not (200 <= r.status < 400):
                    if r.status == 429 and _attempt == 0:
                        time.sleep(3)
                        continue
                    return idx, False, r.status, None
                clean = url.split("|")[0].lower()
                text = body.decode("utf-8", "replace").lstrip("\ufeff \t\r\n")
                if ".m3u8" in clean and not text.startswith("#EXTM3U"):
                    return idx, False, r.status, "isi bukan m3u8 (XML/MPD)"
                if ".mpd" in clean and "ContentProtection" in text:
                    return idx, False, r.status, "DRM (Widevine/PlayReady)"
                return idx, True, r.status, None
        except Exception as e:
            last_err = e
            code = getattr(e, "code", None)
            if code == 429 and _attempt == 0:
                time.sleep(3)
                continue
            if isinstance(e, (TimeoutError, urllib.error.URLError)) and _attempt == 0:
                time.sleep(3)
                continue
            return idx, False, code, type(e).__name__ + ": " + str(e)[:120]
    return idx, False, getattr(last_err, "code", None), type(last_err).__name__ + ": " + str(last_err)[:120]

live_idx = set(); errors = 0; first_err = None
with ThreadPoolExecutor(max_workers=10) as ex:
    futs = {ex.submit(check, (i, ch)): i for i, ch in enumerate(channels)}
    done = 0
    for fut in as_completed(futs):
        idx, ok, status, err = fut.result()
        done += 1
        if ok: live_idx.add(idx)
        elif err:
            errors += 1
            if first_err is None: first_err = err
        if done % 300 == 0: print(f"cek hidup: {done}/{len(channels)} selesai, hidup sejauh ini {len(live_idx)}")
print(f"LIVE: {len(live_idx)} / {len(channels)}, mati: {len(channels)-len(live_idx)}, error: {errors}, contoh error: {first_err}")
live_lines = ["#EXTM3U"]
for i, (block, url, ua, ref, org) in enumerate(channels):
    if i in live_idx:
        live_lines.extend(block); live_lines.append(url)
open(os.path.join(base, "GARUDATV_hidup.m3u"), "w", encoding="utf-8").write("\n".join(live_lines) + "\n")
print("hidup tersimpan, bytes:", os.path.getsize(os.path.join(base, "GARUDATV_hidup.m3u")))
