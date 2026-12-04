#!/usr/bin/env python3
"""Parallel range-chunk downloader for range-capable HTTP servers.

Usage: pdl.py URL OUTFILE [TOTAL_SIZE] [PARTS]
Concurrent curl range chunks; merges partial data on timeout/failure;
resumes across restarts via OUTFILE.partN files.
"""
import os, subprocess, sys, concurrent.futures, time

url, out = sys.argv[1], sys.argv[2]
total = int(sys.argv[3]) if len(sys.argv) > 3 else None
parts = int(sys.argv[4]) if len(sys.argv) > 4 else 8
CURL_TIMEOUT = 7200  # generous; partials are merged on timeout anyway

def head_size():
    r = subprocess.run(["curl", "--noproxy", "*", "-sIL", url],
                       capture_output=True, text=True, timeout=60)
    for line in r.stdout.splitlines():
        if line.lower().startswith("content-length:"):
            return int(line.split(":")[1].strip())
    return None

if total is None:
    total = head_size()
    if not total:
        sys.exit("cannot determine size; pass TOTAL_SIZE")
print(f"total={total} bytes, {parts} parts", flush=True)

chunk = (total + parts - 1) // parts
ranges = [(i * chunk, min((i + 1) * chunk - 1, total - 1)) for i in range(parts)]

def part_size(part):
    return os.path.getsize(part) if os.path.exists(part) else 0

def fetch(i, start, end):
    part = f"{out}.part{i}"
    want = end - start + 1
    # salvage any leftover .new from a previous crashed run
    if os.path.exists(part + ".new") and not os.path.exists(part):
        os.rename(part + ".new", part)
    for attempt in range(15):
        have = part_size(part)
        if have >= want:
            return i, True
        s = start + have
        if have:
            print(f"  part{i}: resuming at {have}/{want}", flush=True)
        try:
            subprocess.run(["curl", "--noproxy", "*", "-sL", "-r", f"{s}-{end}",
                            "-o", part + ".new", url], timeout=CURL_TIMEOUT)
        except subprocess.TimeoutExpired:
            print(f"  part{i}: curl timeout, keeping partial", flush=True)
        if os.path.exists(part + ".new"):
            with open(part, "ab") as dst, open(part + ".new", "rb") as src:
                dst.write(src.read())
            os.remove(part + ".new")
        if part_size(part) >= want:
            return i, True
        time.sleep(10)
    return i, False

t0 = time.time()
with concurrent.futures.ThreadPoolExecutor(max_workers=parts) as ex:
    results = list(ex.map(lambda a: fetch(*a), [(i, s, e) for i, (s, e) in enumerate(ranges)]))

bad = [i for i, ok in results if not ok]
if bad:
    sys.exit(f"chunks incomplete: {bad}")

with open(out, "wb") as dst:
    for i in range(parts):
        with open(f"{out}.part{i}", "rb") as src:
            dst.write(src.read())
        os.remove(f"{out}.part{i}")
got = os.path.getsize(out)
print(f"DONE {out}: {got} bytes in {time.time()-t0:.0f}s")
if got != total:
    sys.exit(f"size mismatch: got {got}, want {total}")
