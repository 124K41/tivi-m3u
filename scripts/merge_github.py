import re, os, time, urllib.request
from concurrent.futures import ThreadPoolExecutor, as_completed

base = os.environ.get("WORK_DIR", os.getcwd())
src_dir = os.path.join(base, "github-src")

def parse_file(path):
    """Strict parser: only http(s) lines following an #EXTINF block count."""
    text = open(path, encoding="utf-8", errors="replace").read()
    lines = [l.strip() for l in text.replace("\r\n", "\n").replace("\r", "\n").split("\n")]
    out = []
    block = None
    for line in lines:
        if not line or line == "#EXTM3U":
            continue
        if line.startswith("#EXTINF"):
            block = [line]
            continue
        if line.startswith("#"):
            if block is not None:
                block.append(line)
            continue
        if line.startswith("http://") or line.startswith("https://"):
            if block is None:
                continue
            ua = ref = org = ""
            for b in block:
                m = re.match(r"^#EXTVLCOPT:http-user-agent=(.+)$", b)
                if m: ua = m.group(1)
                m = re.match(r"^#EXTVLCOPT:http-referrer=(.+)$", b)
                if m: ref = m.group(1)
                m = re.match(r"^#EXTVLCOPT:http-origin=(.+)$", b)
                if m: org = m.group(1)
            out.append((block, line, ua, ref, org))
            block = None
        else:
            block = None
    return out

seen = set()
channels = []
# 1. Base: server gabungan (first occurrence wins)
for block, url, ua, ref, org in parse_file(os.path.join(base, "GARUDATV_gabungan.m3u")):
    if url in seen:
        continue
    seen.add(url)
    channels.append((block, url, ua, ref, org))
print("base server:", len(channels))

# 2. GitHub sources, fokus sport + TV Indonesia
for name in ["id.m3u", "ind.m3u", "sports.m3u", "dhanytv-ott.m3u", "aptron-online-hd.m3u"]:
    items = parse_file(os.path.join(src_dir, name))
    added = 0
    for block, url, ua, ref, org in items:
        if url in seen:
            continue
        seen.add(url)
        channels.append((block, url, ua, ref, org))
        added += 1
    print(name, "entries:", len(items), "baru ditambahkan:", added)

print("TOTAL unik gabungan:", len(channels))
merged = ["#EXTM3U"]
for block, url, ua, ref, org in channels:
    merged.extend(block)
    merged.append(url)
open(os.path.join(base, "GARUDATV_gabungan.m3u"), "w", encoding="utf-8").write("\n".join(merged) + "\n")
print("gabungan tersimpan, bytes:", os.path.getsize(os.path.join(base, "GARUDATV_gabungan.m3u")))

# 3. Live check paralel (semua channel)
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
