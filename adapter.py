"""Block mapping and incremental local inventory. No Comfy imports."""
import hashlib
import json
import re
from pathlib import Path
from collections import deque
from safetensors import safe_open

MAPS = Path(__file__).with_name("mapping")
BLOCK = re.compile(r"(?:^|[._])blocks[._](\d+)(?=[._])")


def block(key):
    if "llm_adapter" not in key:
        return BLOCK.search(key)


def mappings():
    graph = {}
    for path in sorted(MAPS.glob("expand_manifest_*.json")):
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        a, b = data["old_block_count"], data["new_block_count"]
        excluded = set(data["insertion_positions"])
        keep = tuple(i for i in range(b) if i not in excluded)
        if not (0 < a < b and len(keep) == a and len(excluded) == b-a):
            raise ValueError(f"Bad block map: {path.name}")
        if graph.setdefault(a, {}).setdefault(b, keep) != keep:
            raise ValueError(f"Conflicting map: {path.name}")
        graph.setdefault(b, {})
    return graph


def route(graph, source, target):
    low, high = sorted((source, target))
    queue = deque([(low, tuple(range(low)))])
    seen = set()
    while queue:
        size, ids = queue.popleft()
        if size == high:
            return dict(enumerate(ids)) if source <= target else dict(zip(ids, range(low)))
        if size not in seen:
            seen.add(size)
            for nxt, table in graph.get(size, {}).items():
                if nxt <= high:
                    queue.append((nxt, tuple(table[i] for i in ids)))
    raise ValueError(f"No Anima map for {source} -> {target}")


def indices(keys):
    return {int(m[1]) for k in keys if (m := block(k))}


def detect(keys, graph):
    ids = indices(keys)
    # A sparse adapter's last index alone is not reliable.
    return len(ids) if len(ids) in graph and ids == set(range(len(ids))) else None


def translate(sd, source, target, graph, reverse=False):
    if source > target and not reverse:
        raise ValueError(f"{source} -> {target} needs experimental_reverse (lossy)")
    table = route(graph, source, target)
    out = {}
    dropped = set()
    for key, tensor in sd.items():
        m = block(key)
        if m:
            i = int(m[1])
            if i >= source:
                raise ValueError(f"Block {i} outside declared {source} blocks")
            if i not in table:
                dropped.add(i)
                continue
            key = key[:m.start(1)] + str(table[i]) + key[m.end(1):]
        if key in out:
            raise ValueError(f"Duplicate target: {key}")
        out[key] = tensor
    if not indices(out):
        raise ValueError("No compatible diffusion blocks remain")
    return out, len(dropped), len(sd)-len(out)


def signature(path):
    stat = path.stat()
    return [stat.st_size, stat.st_mtime_ns]


def read_index(path):
    if not path.exists():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def sync(files, path, progress, verify=False):
    old = read_index(path)
    known = {v["sha256"]: v for v in old.values() if "sha256" in v}
    new = {}
    graph = mappings()
    counts = dict(scanned=0, skipped=0, errors=0, unknown=0)
    for i, file in enumerate(files):
        name = str(file)
        progress(i, len(files), file.name)
        try:
            sig = signature(file)
            prev = old.get(name, {})
            if not verify and prev.get("stat") == sig and "sha256" in prev:
                record = prev
                counts["skipped"] += 1
            else:
                digest = hashlib.sha256()
                with file.open("rb") as stream:
                    for part in iter(lambda: stream.read(4 << 20), b""):
                        digest.update(part)
                sha = digest.hexdigest()
                if sha in known:
                    record = dict(known[sha], stat=sig)
                else:
                    with safe_open(file, framework="numpy") as f:
                        keys = f.keys()
                        record = dict(stat=sig, sha256=sha, blocks=detect(keys, graph))
                if signature(file) != sig:
                    raise ValueError("File changed during scan")
                known[sha] = record
                counts["scanned"] += 1
            new[name] = record
            if not record["blocks"]:
                counts["unknown"] += 1
        except Exception as exc:
            new[name] = {"error": str(exc)}
            counts["errors"] += 1
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(new, ensure_ascii=False, indent=2), encoding="utf-8")
    tmp.replace(path)
    return counts
