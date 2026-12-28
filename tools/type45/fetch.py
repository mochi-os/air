# SPDX-License-Identifier: AGPL-3.0-only
# This file is part of Mochi, licensed under the GNU AGPL v3 with the
# Mochi Application Interface Exception - see license.txt and license-exception.md.
#
# Checks HMS Defender's build's reference files (references.json) against their
# recorded hashes, and fetches into references/, which git ignores, those that
# are missing and have a url. An entry without a url is kept by hand (its site
# refuses a plain request, and nothing here works round that): `address` says
# where it came from. A photo's file must be a picture.
#
# usage: python3 -I fetch.py [ID ...]   (no IDs: every entry)
import hashlib
import json
import sys
import urllib.request
from pathlib import Path

HERE = Path(__file__).resolve().parent
CACHE = HERE / "references"
SIGNATURES = {".jpg": b"\xff\xd8\xff", ".jpeg": b"\xff\xd8\xff", ".png": b"\x89PNG\r\n\x1a\n", ".pdf": b"%PDF"}


def fault(entry, data):
	# What is wrong with a file's bytes, or None
	begins = SIGNATURES.get(Path(entry["file"]).suffix.lower())
	if begins and not data.startswith(begins):
		return "is not the kind of file its name says"
	if hashlib.sha256(data).hexdigest() != entry["sha256"]:
		return "differs from its recorded hash"
	return None


def main(names):
	entries = json.loads((HERE / "references.json").read_text())["references"]
	unknown = set(names) - {e["id"] for e in entries}
	if unknown:
		sys.exit(f"no such reference: {', '.join(sorted(unknown))}")
	failed = 0
	for e in entries:
		if names and e["id"] not in names:
			continue
		path = CACHE / e["file"]
		if path.exists():
			wrong = fault(e, path.read_bytes())
		elif not e.get("url"):
			wrong = f"is missing, and kept by hand only: {e['address']}"
		else:
			try:
				with urllib.request.urlopen(urllib.request.Request(e["url"], headers={"User-Agent": "Mozilla/5.0"}), timeout=60) as reply:
					data = reply.read()
				wrong = fault(e, data)
			except OSError as error:
				wrong = f"could not be fetched: {error}"
			if not wrong:
				path.parent.mkdir(parents=True, exist_ok=True)
				path.write_bytes(data)
				print(f"{e['id']} fetched")
		if wrong:
			failed += 1
			print(f"{e['id']} {wrong}")
	print(f"{failed} of {len(names) or len(entries)} wrong or missing")
	return bool(failed)


if __name__ == "__main__":
	sys.exit(main(sys.argv[1:]))
