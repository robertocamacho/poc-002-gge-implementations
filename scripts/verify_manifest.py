"""Check that implementations/ is a byte-identical copy of the frozen snapshots listed in MANIFEST.json.

  python3 scripts/verify_manifest.py

For every implementation: the set of files equals the manifest, every file has its recorded SHA-256, and the
snapshot_id recomputes as SHA-256 of json.dumps(files, sort_keys=True), the rule used when the snapshot was frozen.
Exit status 0 only if everything matches. Standard library only.
"""
import hashlib, json, sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
manifest = json.loads((ROOT / "MANIFEST.json").read_text())
ok = True
for item in manifest["implementations"]:
    base = ROOT / item["path"]
    on_disk = {str(p.relative_to(base)) for p in base.rglob("*") if p.is_file()}
    listed = set(item["files"])
    bad = [f for f in sorted(listed & on_disk) if hashlib.sha256((base / f).read_bytes()).hexdigest() != item["files"][f]]
    sid = hashlib.sha256(json.dumps(item["files"], sort_keys=True).encode()).hexdigest()
    good = on_disk == listed and not bad and sid == item["snapshot_id"] and len(listed) == item["file_count"]
    ok &= good
    print(f"{'PASS' if good else 'FAIL'} {item['id']}: {len(on_disk)} files, snapshot {item['snapshot_id'][:16]}"
          + (f"; missing {sorted(listed - on_disk)}" if listed - on_disk else "")
          + (f"; extra {sorted(on_disk - listed)}" if on_disk - listed else "")
          + (f"; hash mismatch {bad}" if bad else "")
          + ("" if sid == item["snapshot_id"] else "; snapshot_id mismatch"))
sys.exit(0 if ok else 1)
