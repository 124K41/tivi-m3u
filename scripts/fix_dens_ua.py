"""Tambah header browser (User-Agent + Referer/Origin dens.tv) ke channel
dens.tv yang belum punya #EXTVLCOPT:http-user-agent, supaya VLC tidak
ditolak server dengan 403. Dipakai harian setelah merge, dan bisa dijalankan
manual. Argumen: daftar file m3u."""
import sys

UA = "Mozilla/5.0 (Windows NT 10.0; Win64; x64)"

for path in sys.argv[1:]:
    lines = open(path, encoding="utf-8").read().splitlines()
    out = []
    fixed = 0
    for l in lines:
        if l.startswith("http") and "dens.tv" in l:
            block_start = None
            for j in range(len(out) - 1, -1, -1):
                if out[j].startswith("#EXTINF"):
                    block_start = j
                    break
                if out[j].startswith("#EXTM3U"):
                    break
            block = out[block_start:] if block_start is not None else []
            if not any("http-user-agent" in b for b in block):
                out.append(f"#EXTVLCOPT:http-user-agent={UA}")
                out.append("#EXTVLCOPT:http-referrer=https://www.dens.tv/")
                out.append("#EXTVLCOPT:http-origin=https://www.dens.tv")
                fixed += 1
        out.append(l)
    open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(path, "dens diperbaiki:", fixed)
