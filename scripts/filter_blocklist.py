"""Buang URL di blocklist_quality.txt dari file m3u (dipakai daily_update.sh)."""
import os
import sys
bad = set(l.strip() for l in open(os.path.join(os.path.dirname(os.path.abspath(__file__)), "blocklist_quality.txt"), encoding="utf-8") if l.strip())
for path in sys.argv[1:]:
    lines = open(path, encoding="utf-8").read().splitlines()
    out, removed = [], 0
    i = 0
    while i < len(lines):
        if lines[i].startswith("#EXTINF"):
            j = i + 1
            url = None
            while j < len(lines) and not lines[j].startswith("http"):
                j += 1
            if j < len(lines):
                url = lines[j].strip()
            if url and url in bad:
                removed += 1
                i = j + 1
                continue
        out.append(lines[i]); i += 1
    open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(path, "blocklist dibuang:", removed)
