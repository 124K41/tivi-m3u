"""Buang channel dewasa/seksualitas dari file m3u. Cocokkan kata utuh pada
nama channel dan group-title saja (bukan URL/logo, supaya tidak salah
buang channel bola yang namanya mengandung 'vs'). Argumen: file m3u."""
import re, sys

PAT = re.compile(
    r"\b(porn|xxx|adult|erotic|brazzers|playboy|hustler|penthouse|pornhub|"
    r"xvideos|redtube|onlyfans|nude|nsfw)\b",
    re.I,
)

for path in sys.argv[1:]:
    lines = open(path, encoding="utf-8").read().splitlines()
    out = []
    removed = []
    i = 0
    while i < len(lines):
        line = lines[i]
        if line.startswith("#EXTINF"):
            name = line.rsplit(",", 1)[-1].strip()
            grp = re.search(r'group-title="([^"]*)"', line)
            g = grp.group(1) if grp else ""
            if PAT.search(name) or PAT.search(g):
                removed.append(name)
                # lewati blok ini sampai URL-nya
                i += 1
                while i < len(lines) and not lines[i].startswith("http"):
                    i += 1
                i += 1  # lewati URL
                continue
        out.append(line)
        i += 1
    open(path, "w", encoding="utf-8").write("\n".join(out) + "\n")
    print(path, "channel dewasa dibuang:", len(removed), removed)
