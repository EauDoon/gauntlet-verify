"""Prepare a blind comparison of two UTF-8 texts for one judge or a panel."""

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
    return prepare_bytes(reference.read_bytes(), attempt.read_bytes(), property_name, out_parent)


def prepare_bytes(reference, attempt, property_name, out_parent):
    if not property_name.strip():
        raise ValueError("name the single property to compare")
    texts = {}
    digests = {}
    for role, raw in (("reference", reference), ("attempt", attempt)):
        try:
            text = raw.decode("utf-8")
        except UnicodeDecodeError as error:
            raise ValueError(f"the {role} is not UTF-8 text (byte {error.start})") from None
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


def prepare_panel(reference, attempt, property_name, out_parent, count):
    return prepare_panel_bytes(reference.read_bytes(), attempt.read_bytes(), property_name, out_parent, count,
                               reference=reference, attempt=attempt)


def prepare_panel_bytes(reference_bytes, attempt_bytes, property_name, out_parent, count, **checks):
    # Single-pair users can still run judge_packets.py on its own.
    from judge_returns import panel_handoff, read_object, start, write_json

    checks["expected_property"] = property_name
    panel = Path(tempfile.mkdtemp(prefix="judge-panel-", dir=out_parent)).resolve()
    try:
        operator = panel / "operator"
        operator.mkdir()
        folders = []
        sessions = {}
        for number in range(1, count + 1):
            name = f"judge-{number}"
            pair = prepare_bytes(reference_bytes, attempt_bytes, property_name, operator).rename(operator / name)
            returns = start(pair, **checks).rename(pair / "returns")
            folders.append(returns)
            session, _ = read_object(returns / "session.json")
            sessions[name] = session["session"]

        # Recheck all inputs and session IDs together before issuing any reader folders.
        handoff = panel_handoff(folders, [], panel, expected_sessions=list(sessions.values()), **checks)
        handoff.rename(panel / "readers")
        write_json(operator / "sessions.json", sessions)
    except BaseException:
        shutil.rmtree(panel)
        raise
    return panel


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--reference", action="append", required=True, type=Path)
    parser.add_argument("--attempt", action="append", required=True, type=Path)
    parser.add_argument("--property", action="append", required=True, help="the single property the attempt should match")
    parser.add_argument("--out-parent", action="append", required=True, type=Path, help="existing directory for the new packet set")
    parser.add_argument("--judges", action="append", type=int, choices=(2, 3),
                        help="prepare a panel with separate sessions and reader folders (requires judge_returns.py)")
    args = parser.parse_args()
    try:
        for option, values in vars(args).items():
            if values is not None and len(values) != 1:
                raise ValueError(f"supply --{option.replace('_', '-')} only once")
        inputs = (args.reference[0], args.attempt[0], args.property[0], args.out_parent[0])
        print(prepare_panel(*inputs, args.judges[0]) if args.judges else prepare(*inputs))
    except (ImportError, OSError, ValueError) as error:
        parser.exit(1, f"judge packets: {error}\n")
