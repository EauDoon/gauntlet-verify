"""Prepare the two blind judging packets for a pair of UTF-8 text artifacts."""

import argparse
import hashlib
import json
import random
import shutil
import tempfile
from pathlib import Path


INSTRUCTIONS = (
    "One text is a shipped reference and one is an attempt to match it. "
    "Which is the attempt, A or B? Say if you cannot tell. "
    "Quote what gave it away. For each tell, distinguish craft that an edit "
    "could change from identity such as brand or age. State whether it bears "
    "on the named property."
)


def comparison_text(text):
    # Ignore editor conventions only for duplicate detection. Packets retain the source bytes.
    return text.removeprefix("\ufeff").replace("\r\n", "\n").replace("\r", "\n")


def prepare(reference, attempt, property_name, out_parent):
    if not property_name.strip():
        raise ValueError("name the single property to compare")
    texts = {}
    digests = {}
    for role, source in (("reference", reference), ("attempt", attempt)):
        raw = source.read_bytes()
        text = raw.decode("utf-8")
        if not text.removeprefix("\ufeff").strip():
            raise ValueError(f"the {role} is blank")
        texts[role] = text
        digests[role] = hashlib.sha256(raw).hexdigest()
    if comparison_text(texts["reference"]) == comparison_text(texts["attempt"]):
        raise ValueError("the two texts are identical apart from any UTF-8 marker or line-ending style")

    roles = ["reference", "attempt"]
    random.shuffle(roles)
    packets = {}
    positions = {}
    for filename in ("reader-1.json", "reader-2.json"):
        packets[filename] = {
            "property": property_name, "instructions": INSTRUCTIONS,
            "A": texts[roles[0]], "B": texts[roles[1]],
        }
        positions[filename] = "A" if roles[0] == "attempt" else "B"
        roles.reverse()
    packets["operator-key.json"] = {"sha256": digests, "attemptPosition": positions}

    folder = Path(tempfile.mkdtemp(prefix="judge-pair-", dir=out_parent)).resolve()
    try:
        for filename, data in packets.items():
            (folder / filename).write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    except BaseException:
        shutil.rmtree(folder)
        raise
    return folder


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", action="append", required=True, type=Path)
    parser.add_argument("--attempt", action="append", required=True, type=Path)
    parser.add_argument("--property", action="append", required=True, help="the single property the attempt should match")
    parser.add_argument("--out-parent", action="append", required=True, type=Path, help="existing directory for the new packet set")
    args = parser.parse_args()
    try:
        for option, values in vars(args).items():
            if len(values) != 1:
                raise ValueError(f"supply --{option.replace('_', '-')} only once")
        print(prepare(args.reference[0], args.attempt[0], args.property[0], args.out_parent[0]))
    except (OSError, ValueError) as error:
        parser.exit(1, f"judge packets: {error}\n")
