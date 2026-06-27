#!/usr/bin/env python3
"""Resolve each leader's headshot URL (Wikipedia -> ECI fallback) and cache it into the
profile JSON's `photo_url`. Run after adding/renaming leaders. Network is hit ONCE here,
not per API request. Run from repo root:

  python -u backend/scripts/resolve_leader_photos.py            # fill only missing photo_url
  python -u backend/scripts/resolve_leader_photos.py --force    # re-resolve all
"""
import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from backend.layer3_leader import photos, profiles  # noqa: E402

logging.basicConfig(level=logging.INFO, format="%(levelname)s %(name)s: %(message)s")
log = logging.getLogger("resolve_leader_photos")


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--force", action="store_true", help="re-resolve even if photo_url is already set")
    args = ap.parse_args()

    pdir = profiles.profiles_dir()
    updated = 0
    for path in sorted(pdir.glob("*.json")):
        data = json.loads(path.read_text(encoding="utf-8"))
        name = data.get("name")
        if not name:
            continue
        if data.get("photo_url") and not args.force:
            log.info("%s: photo_url already set, skipping", data.get("leader_id"))
            continue
        url = photos.resolve_photo_url(name)
        data["photo_url"] = url
        path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        log.info("%s -> %s", data.get("leader_id"), url or "(none — initials fallback)")
        if url:
            updated += 1

    profiles.load_profiles.cache_clear()  # drop the lru cache so the API serves fresh URLs
    print(f"\nresolved photos for {updated} leader(s)")


if __name__ == "__main__":
    main()
