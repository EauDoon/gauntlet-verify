"""Prepare response forms for a blind text pair and interpret the returned picks."""

import argparse
import hashlib
import json
import os
import shutil
import sys
import tempfile
import uuid
from pathlib import Path
from typing import NamedTuple


PACKETS = ("reader-1.json", "reader-2.json")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def digest(data):
    return hashlib.sha256(data).hexdigest()


class RepeatedField(ValueError):
    """A repeated field makes the recorded reading ambiguous."""


def unique_fields(pairs):
    fields = {}
    for name, value in pairs:
        if name in fields:
            # A field name can contain reader text. Keep blind diagnostics generic.
            raise RepeatedField("repeated JSON field, keep one value per field")
        fields[name] = value
    return fields


def read_object(path):
    raw = path.read_bytes()
    value = json.loads(raw.decode("utf-8-sig"), object_pairs_hook=unique_fields)
    require(isinstance(value, dict), f"{path.name} must contain a JSON object")
    return value, digest(raw)


def check_options(reference=None, attempt=None, expected_property=None):
    require((reference is None) == (attempt is None), "supply --reference and --attempt together")
    if expected_property is not None:
        require(expected_property.strip(), "name the property to check")


def inspect_pair(pair, *, reference=None, attempt=None, expected_property=None):
    check_options(reference, attempt, expected_property)
    key, key_hash = read_object(pair / "operator-key.json")
    positions = key.get("attemptPosition")
    hashes = key.get("sha256")
    require(isinstance(positions, dict) and set(positions) == set(PACKETS)
            and [positions[name] for name in PACKETS] in (["A", "B"], ["B", "A"]), "invalid order in operator key")
    require(isinstance(hashes, dict) and set(hashes) == {"attempt", "reference"}
            and hashes["attempt"] != hashes["reference"], "invalid source hashes in operator key")
    if reference is not None:
        for role, path in (("reference", reference), ("attempt", attempt)):
            require(digest(path.read_bytes()) == hashes[role],
                    f"the current {role} differs from the text in the packets")
    packet_hashes = {}
    brief = None
    for name in PACKETS:
        packet, packet_hashes[name] = read_object(pair / name)
        require(all(isinstance(packet.get(k), str) for k in ("property", "instructions", "A", "B")),
                f"incomplete packet in {name}")
        slot = positions[name]
        other = "B" if slot == "A" else "A"
        require(digest(packet[slot].encode()) == hashes["attempt"]
                and digest(packet[other].encode()) == hashes["reference"], f"packet differs from operator key in {name}")
        current = (packet["property"], packet["instructions"])
        require(brief is None or current == brief, "the two readers have different briefs")
        brief = current
    if expected_property is not None:
        require(brief[0] == expected_property, "the comparison property differs from the one in the packets")
    return key, {"keySha256": key_hash, "packetSha256": packet_hashes}, brief


def print_text(text):
    # A Windows code page cannot hold every character in a comparison, and a
    # reply redirected to a file is read back as UTF-8.
    sys.stdout.reconfigure(encoding="utf-8")
    print(text)


def write_json(path, data):
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def blank_form(session, packet_hash):
    return {"session": session, "packetSha256": packet_hash, "pick": None, "observations": ""}


def start(pair, *, reference=None, attempt=None, expected_property=None):
    _, pins, _ = inspect_pair(pair, reference=reference, attempt=attempt, expected_property=expected_property)
    session = uuid.uuid4().hex
    folder = Path(tempfile.mkdtemp(prefix="returns-", dir=pair)).resolve()
    try:
        write_json(folder / "session.json", {"session": session, "inputs": pins})
        for i, name in enumerate(PACKETS, 1):
            write_json(folder / f"reply-{i}.json", blank_form(session, pins["packetSha256"][name]))
    except BaseException:
        shutil.rmtree(folder)
        raise
    return folder


def require_observations(notes, prefix=""):
    require(isinstance(notes, str) and notes.removeprefix("\ufeff").strip(), prefix + "include the reader's observations")


def read_handoff(packet_path, form_path, expected_session=None):
    packet, packet_hash = read_object(packet_path)
    form, _ = read_object(form_path)
    require(form.get("packetSha256") == packet_hash, "the return form does not belong to the packet you read")
    require(isinstance(form.get("session"), str) and form["session"], "the return form has no session")
    if expected_session is not None:
        require(form["session"] == expected_session, "use the return form from the requested session")
    require("pick" in form and form["pick"] is None and form.get("observations") == "", "use a blank return form")
    require(all(isinstance(packet.get(k), str) for k in ("property", "instructions", "A", "B")),
            "incomplete reader packet")
    return packet, form


def view(packet_path, form_path, expected_session=None):
    packet, _ = read_handoff(packet_path, form_path, expected_session)
    return "\n\n".join((packet["property"], packet["instructions"], "A", packet["A"], "B", packet["B"]))


def respond(packet_path, form_path, pick, notes_path, expected_session=None):
    _, form = read_handoff(packet_path, form_path, expected_session)
    notes = notes_path.read_bytes().decode("utf-8")
    require_observations(notes)
    return {"session": form["session"], "packetSha256": form["packetSha256"], "pick": pick, "observations": notes}


def save_reply(path, reply):
    # Publish only a complete reply. Two readers saving to the same path cannot overwrite each other.
    with tempfile.TemporaryDirectory(dir=path.parent) as folder:
        pending = Path(folder) / "reply.json"
        write_json(pending, reply)
        try:
            os.link(pending, path)
        except FileExistsError:
            raise ValueError(f"{path} already exists, choose a new reply filename") from None


def read_session(folder, *, expected_session=None, **checks):
    key, pins, brief = inspect_pair(folder.parent, **checks)
    session, _ = read_object(folder / "session.json")
    require(session.get("inputs") == pins and isinstance(session.get("session"), str) and session["session"],
            "the packet set differs from this return session")
    if expected_session is not None:
        require(session["session"] == expected_session, "return session differs from the expected session ID")
    return key, pins, brief, session["session"]


def reviewed_texts(folder, *, expected_session, expected_property=None):
    key, pins, _, _ = read_session(folder, expected_session=expected_session,
                                   expected_property=expected_property)
    return read_sources(folder, key, pins)


def read_sources(folder, key, pins):
    # Both orders were verified. Read one again and require the exact bytes just checked.
    name = PACKETS[0]
    packet, packet_hash = read_object(folder.parent / name)
    require(packet_hash == pins["packetSha256"][name], "packet changed during recovery")
    attempt = key["attemptPosition"][name]
    reference = "B" if attempt == "A" else "A"
    return packet[reference].encode(), packet[attempt].encode(), packet["property"]


def revised_bytes(attempt, earlier):
    from judge_packets import comparison_text

    revised = attempt.read_bytes()
    require(comparison_text(revised.decode()) != comparison_text(earlier.decode()),
            "the revised draft matches the earlier attempt")
    return revised


def revise(folder, parent, attempt, **checks):
    from judge_packets import prepare_bytes

    reference, earlier, prop = reviewed_texts(folder, **checks)
    pair = prepare_bytes(reference, revised_bytes(attempt, earlier), prop, parent)
    try:
        return start(pair, expected_property=prop)
    except BaseException:
        shutil.rmtree(pair)
        raise


def reviewed_panel(panel, roster, expected_property=None):
    folders, ids = prepared_panel(panel, roster)
    sessions = panel_sessions(folders, expected_sessions=ids, expected_property=expected_property)
    key, pins, _ = sessions[ids[0]]
    return read_sources(folders[0], key, pins), len(folders)


def revise_panel(panel, roster, parent, attempt, expected_property=None):
    from judge_packets import prepare_panel_bytes

    (reference, earlier, prop), count = reviewed_panel(panel, roster, expected_property)
    revised = revised_bytes(attempt, earlier)
    result = prepare_panel_bytes(reference, revised, prop, parent, count)
    try:
        require(attempt.read_bytes() == revised, "the draft changed during panel setup")
        return result
    except BaseException:
        shutil.rmtree(result)
        raise


def recover_sources(folder, parent, **checks):
    return write_sources(parent, reviewed_texts(folder, **checks))


def write_sources(parent, texts):
    reference, attempt, _ = texts
    out = Path(tempfile.mkdtemp(prefix="reviewed-texts-", dir=parent)).resolve()
    try:
        for role, raw in (("reference", reference), ("attempt", attempt)):
            (out / f"{role}.txt").write_bytes(raw)
    except BaseException:
        shutil.rmtree(out)
        raise
    return out


def write_missing(folder, out, session, pins, reads):
    for i, name in enumerate(PACKETS, 1):
        if name in reads:
            continue
        packet = (folder.parent / name).read_bytes()
        packet_hash = pins["packetSha256"][name]
        require(digest(packet) == packet_hash, f"{name} changed while preparing the handoff")
        reader = out / f"reader-{i}"
        reader.mkdir()
        (reader / name).write_bytes(packet)
        # The coordinator's copy may already contain a reader's observations.
        write_json(reader / f"reply-{i}.json", blank_form(session, packet_hash))


def handoff(folder, *, received=(), **checks):
    _, pins, _, session, reads = validate_replies(folder, received, label="--received", **checks)
    require(len(reads) < len(PACKETS), "both replies have arrived, use collect")
    out = Path(tempfile.mkdtemp(prefix="handoff-", dir=folder)).resolve()
    try:
        write_missing(folder, out, session, pins, reads)
    except BaseException:
        shutil.rmtree(out)
        raise
    return out


def read_answer(path, position):
    try:
        reply, _ = read_object(path)
    except OSError as error:
        raise ValueError(f"{position}: {error.strerror}") from None
    except RepeatedField as error:
        raise ValueError(f"{position}: {error}") from None
    except (json.JSONDecodeError, UnicodeDecodeError):
        raise ValueError(f"{position}: invalid JSON") from None
    except ValueError:
        raise ValueError(f"{position}: expected a JSON object") from None
    return reply


def validate_group(pins, session, paths, label="reply"):
    answers = ((i, read_answer(path, f"{label} {i}")) for i, path in enumerate(paths, 1))
    return validate_answers(pins, session, answers, label)


def validate_answers(pins, session_id, answers, label="--reply"):
    by_hash = {value: name for name, value in pins["packetSha256"].items()}
    reads = {}
    first = {}
    for number, reply in answers:
        prefix = f"{label} {number}: "
        require(reply.get("session") == session_id, prefix + "reply belongs to another return session")
        pin = reply.get("packetSha256")
        require(isinstance(pin, str) and pin in by_hash, prefix + "reply refers to a different packet")
        name = by_hash[pin]
        if name in reads:
            raise ValueError(prefix + f"same packet as {label} {first[name]}")
        pick = reply.get("pick")
        observations = reply.get("observations")
        require(pick in ("A", "B", "unsure"), prefix + "pick must be A, B or unsure")
        require_observations(observations, prefix)
        first[name] = number
        reads[name] = (pick, observations)
    return reads


def inbox_id(readings):
    # Judge order determines handoff folders. File order and JSON formatting do not.
    return digest(json.dumps(readings, sort_keys=True, separators=(",", ":")).encode())


def validate_replies(folder, replies, *, label="reply", expected_inbox=None, **checks):
    key, pins, brief, session_id = read_session(folder, **checks)
    reads = validate_group(pins, session_id, replies, label)
    if expected_inbox is not None:
        require(inbox_id([(session_id, pins, reads)]) == expected_inbox,
                "replies differ from the checked inbox, run check again")
    return key, pins, brief, session_id, reads


def check(folder, replies, *, pin_inbox=False, additions=(), **checks):
    require(1 <= len(replies) <= 2, "check one or two replies")
    if additions:
        require(len(replies) == len(additions) == 1, "supply one earlier reply and one --add-reply")
        require(checks.get("expected_inbox"), "use --add-reply with --expect-inbox")
    _, pins, _, session, reads = validate_replies(folder, replies, **checks)
    if additions:
        # Keep the exact reading that matched the earlier pin, even if its file changes.
        new = validate_group(pins, session, additions, label="--add-reply")
        require(reads.keys().isdisjoint(new), "--add-reply refers to the same packet as the earlier reply")
        reads.update(new)
        pin_inbox = True
    result = progress(reads)
    if pin_inbox:
        result["inboxId"] = inbox_id([(session, pins, reads)])
    return result


def progress(reads):
    return {"received": [name for name in PACKETS if name in reads],
            "missing": [name for name in PACKETS if name not in reads]}


def collect(folder, replies, **checks):
    require(len(replies) == 2, "collect both replies")
    key, _, brief, session, reads = validate_replies(folder, replies, **checks)
    return report(key, session, brief[0], reads)


def prepared_panel(panel, retained):
    operator = panel / "operator"
    roster, _ = read_object(operator / "sessions.json")
    names = [f"judge-{n}" for n in range(1, len(roster) + 1)]
    require(len(roster) in (2, 3) and set(roster) == set(names)
            and all(isinstance(value, str) and value for value in roster.values()), "invalid panel roster")
    require({p.name for p in operator.glob("judge-*") if p.is_dir()} == set(names),
            "panel folders differ from the roster")
    if retained is not None:
        expected, _ = read_object(retained)
        require(roster == expected, "panel differs from the retained roster")
    return [operator / name / "returns" for name in names], [roster[name] for name in names]


def panel_sessions(folders, *, expected_sessions=None, **checks):
    require(2 <= len(folders) <= 3, "supply two or three judges")
    if expected_sessions is not None:
        require(len(expected_sessions) == len(folders), "supply one --expect-session per --judge in judge order")
    check_options(**checks)
    pair_numbers = {}
    session_numbers = {}
    sessions = {}
    comparison = None
    for number, folder in enumerate(folders, 1):
        label = f"--judge {number}"
        pair = folder.resolve().parent
        if pair in pair_numbers:
            raise ValueError(f"{label}: same packet pair as --judge {pair_numbers[pair]}")
        try:
            expected = expected_sessions[number - 1] if expected_sessions is not None else None
            key, pins, brief, session = read_session(folder, expected_session=expected, **checks)
        except OSError as error:
            if error.filename and Path(error.filename) in (checks.get("reference"), checks.get("attempt")):
                raise
            raise ValueError(f"{label}: {error.strerror}") from None
        except ValueError as error:
            raise ValueError(f"{label}: {error}") from None
        if session in session_numbers:
            raise ValueError(f"{label}: same return session as --judge {session_numbers[session]}")
        current = {**key["sha256"], "property": brief[0], "instructions": brief[1]}
        if comparison is None:
            comparison = current
        elif comparison != current:
            fields = ", ".join(name for name in current if comparison[name] != current[name])
            raise ValueError(f"--judge 1 and {label} differ on {fields}")
        pair_numbers[pair] = number
        session_numbers[session] = number
        sessions[session] = (key, pins, brief)
    return sessions


class RoutedJudge(NamedTuple):
    key: dict
    session: str
    property_name: str
    reads: dict
    reply_numbers: list
    pins: dict


def panel_inbox_id(judges):
    return inbox_id([(j.session, j.pins, j.reads) for j in judges])


def route_panel(folders, replies, *, expected_inbox=None, all_errors=False, **checks):
    sessions = panel_sessions(folders, **checks)
    # Keep the supplied file numbers so coordinators can group replies without reading them.
    capacity = len(sessions) * len(PACKETS)
    inbox = {session: {} for session in sessions}
    # One extra file is enough to locate a duplicate or an invalid reply, even in a larger inbox.
    paths = replies if all_errors else replies[:capacity + 1]
    errors = []
    first = {}
    for number, path in enumerate(paths, 1):
        try:
            reply = read_answer(path, f"--reply {number}")
            session = reply.get("session")
            require(isinstance(session, str) and session in inbox, f"--reply {number}: reply belongs to another panel")
            if all_errors:
                # Check each file independently so a bad reading cannot hide a later correction.
                pins = sessions[session][1]
                packet = reply.get("packetSha256")
                if packet in pins["packetSha256"].values():
                    original = first.setdefault((session, packet), number)
                    if original != number:
                        errors.append(f"--reply {number}: same packet as --reply {original}")
                validate_answers(pins, session, [(number, reply)])
            inbox[session][number] = reply
        except ValueError as error:
            if not all_errors:
                raise
            errors.append(str(error))
    if errors:
        raise ValueError("\n".join(errors))

    judges = []
    for session, (key, pins, brief) in sessions.items():
        answers = inbox[session]
        reads = validate_answers(pins, session, answers.items())
        judges.append(RoutedJudge(key, session, brief[0], reads, list(answers), pins))
    require(len(replies) <= capacity, "too many replies for the panel")
    if expected_inbox is not None:
        require(panel_inbox_id(judges) == expected_inbox, "panel differs from the checked inbox, run panel-check again")
    return judges


def panel_check(folders, replies, *, show_routing=False, pin_inbox=False, additions=(), **checks):
    if additions:
        expected = checks.pop("expected_inbox", None)
        require(expected, "use --add-reply with --expect-inbox")
        routed = route_panel(folders, [*replies, *additions], **checks)
        # Project the retained subset from the same validated readings. Never reopen a reply.
        prior = [(j.session, j.pins, {name: reading for (name, reading), number in
                                     zip(j.reads.items(), j.reply_numbers) if number <= len(replies)})
                 for j in routed]
        require(inbox_id(prior) == expected, "earlier replies differ from the checked inbox")
        pin_inbox = True
    else:
        routed = route_panel(folders, replies, **checks)
    judges = []
    for judge in routed:
        row = {**progress(judge.reads), "replyNumbers": judge.reply_numbers}
        if show_routing:
            # Both are in submission order. The public received list is in packet order.
            row["replyByPacket"] = dict(zip(judge.reads, judge.reply_numbers))
        judges.append(row)
    result = {"complete": all(not judge["missing"] for judge in judges), "judges": judges}
    if pin_inbox:
        result["inboxId"] = panel_inbox_id(routed)
    return result


def panel_handoff(folders, replies, parent, **checks):
    routed = route_panel(folders, replies, **checks)
    require(any(len(j.reads) < len(PACKETS) for j in routed), "all replies have arrived, use panel")
    out = Path(tempfile.mkdtemp(prefix="panel-handoff-", dir=parent)).resolve()
    try:
        for number, (folder, judge) in enumerate(zip(folders, routed), 1):
            if len(judge.reads) == len(PACKETS):
                continue
            dest = out / f"judge-{number}"
            dest.mkdir()
            write_missing(folder, dest, judge.session, judge.pins, judge.reads)
    except BaseException:
        shutil.rmtree(out)
        raise
    return out


def panel(groups, *, replies=None, **checks):
    if replies is not None:
        require(all(len(group) == 1 for group in groups), "with --reply, supply only the session after each --judge")
        routed = route_panel([group[0] for group in groups], replies, **checks)
        require(all(len(j.reads) == len(PACKETS) for j in routed),
                "both replies are required for every judge, use panel-check to see missing packets")
        return {"judges": [report(j.key, j.session, j.property_name, j.reads) for j in routed]}

    require("expected_inbox" not in checks, "use --reply with --expect-inbox")
    require(all(len(group) == 3 for group in groups), "supply a session and two replies per judge or use --reply")
    sessions = panel_sessions([group[0] for group in groups], **checks)
    judges = []
    for number, (session, (_, first, second)) in enumerate(zip(sessions, groups), 1):
        key, pins, brief = sessions[session]
        reads = validate_group(pins, session, (first, second), f"--judge {number} reply")
        judges.append(report(key, session, brief[0], reads))
    return {"judges": judges}


def check_ceiling(rounds, stalled, max_rounds, max_tokens, first_cost):
    token_mode = max_tokens is not None
    limit = max_tokens if token_mode else max_rounds
    estimate = first_cost if token_mode else 1
    spent = count = 0
    binding = []
    reason = None
    while True:
        if count == stalled:
            reason = "stall"
            break
        if max_rounds is not None and count >= max_rounds:
            binding.append("rounds")
        if token_mode and spent + estimate > max_tokens:
            binding.append("tokens")
        if binding:
            reason = "ceiling"
            break
        if count == len(rounds):
            break
        estimate = rounds[count]["tokens"] if token_mode else 1
        spent += estimate
        count += 1
    result = {"unit": "tokens" if token_mode else "rounds", "limit": limit, "spent": spent,
              "nextCost": estimate, "eligibleRounds": count, "stopReason": reason}
    if token_mode and max_rounds is not None:
        result.update(roundLimit=max_rounds, binding=binding)
    return result


def trajectory(path, *, max_rounds=None, max_tokens=None, first_cost=None):
    require((max_tokens is None) == (first_cost is None), "use --max-tokens and --first-cost together")
    bounded = max_rounds is not None or max_tokens is not None
    history = json.loads(path.read_text(encoding="utf-8-sig"), object_pairs_hook=unique_fields)
    require(isinstance(history, list) and (history or bounded), "supply a list of rounds, empty only with a ceiling")
    required = {"snapshot", "critic", "craft"}
    if max_tokens is not None:
        required.add("tokens")
    seen = set()
    rounds = []
    for number, row in enumerate(history, 1):
        # A measured cost may stay in the history when only rounds are capped.
        require(isinstance(row, dict) and required <= set(row) <= required | {"tokens"},
                f"round {number}: supply " + ", ".join(sorted(required)))
        if "tokens" in row:
            require(type(row["tokens"]) is int and row["tokens"] > 0,
                    f"round {number}: supply a positive measured token count")
        name = row["snapshot"]
        require(isinstance(name, str) and name.strip() and name not in seen,
                f"round {number}: supply a distinct snapshot ID")
        seen.add(name)
        for field in ("critic", "craft"):
            value = row[field]
            if field == "craft" and value is None:
                continue  # No judge ran in this round.
            require(type(value) is int and value >= 0, f"round {number}: invalid {field} count")
        rounds.append(dict(row))
    # A missing verdict is not zero tells. A tell stays open until a later verdict drops
    # it, and drafts before the first verdict are charged the tells that verdict found.
    open_tells = next((row["craft"] for row in rounds if row["craft"] is not None), 0)
    previous = judged = stalled = None
    flat = 0
    for number, row in enumerate(rounds, 1):
        if row["craft"] is not None:
            open_tells = row["craft"]
        row["total"] = total = row["critic"] + open_tells
        row["delta"] = None if previous is None else total - previous
        previous = total
        if row["craft"] is not None:
            # Only verdicts can stall the loop, and the first one is the baseline.
            flat = flat + 1 if judged is not None and total >= judged else 0
            if stalled is None and flat == 2:
                stalled = number
            judged = total
    # Keep later entries visible without letting them replace an eligible snapshot.
    result = {"rounds": rounds, "stalledAt": stalled}
    eligible = rounds[:stalled]
    if bounded:
        ceiling = check_ceiling(rounds, stalled, max_rounds, max_tokens, first_cost)
        result["ceiling"] = ceiling
        eligible = rounds[:ceiling["eligibleRounds"]]
    # Light seats one judge, once the critic's findings stop dropping, so only a loop with
    # no verdict yet can owe one. Judging the latest draft finishes its round, so a round
    # ceiling allows it. It costs tokens, so a token ceiling does not.
    out_of_tokens = (max_tokens is not None and result["ceiling"]["stopReason"] == "ceiling"
                     and "tokens" in result["ceiling"].get("binding", ["tokens"]))
    if judged is None and len(eligible) == len(rounds) > 1 and not out_of_tokens and (
            rounds[-1]["delta"] >= 0 or rounds[-1]["critic"] == 0):
        result["judgeDue"] = True
    best = min((row["total"] for row in eligible), default=None)
    result["bestSnapshots"] = [row["snapshot"] for row in eligible if row["total"] == best]
    return result


def compact_panel(result):
    # panel_sessions verified that these fields match for every judge.
    judges = result["judges"]
    return {"property": judges[0]["property"], "sha256": judges[0]["sha256"],
            "judges": [{"session": j["session"], "reads": j["reads"], "orderCheck": j["orderCheck"]}
                       for j in judges]}


def report(key, session, prop, reads):
    results = []
    for name in PACKETS:
        pick, observations = reads[name]
        source = "undetermined"
        if pick != "unsure":
            source = "attempt" if pick == key["attemptPosition"][name] else "reference"
        results.append({"packet": name, "pick": pick, "source": source, "observations": observations})
    first, second = results
    if "undetermined" in (first["source"], second["source"]):
        order_check = {"pattern": "inconclusive"}
    elif first["source"] == second["source"]:
        order_check = {"pattern": "same-source", "source": first["source"]}
    else:
        # The packet order is reversed, so different texts mean the same slot was picked twice.
        order_check = {"pattern": "same-position", "position": first["pick"]}
    return {"session": session, "property": prop, "sha256": key["sha256"], "reads": results,
            "orderCheck": order_check}


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    trend = commands.add_parser("trajectory", help="track open findings and identify a two-round stall")
    trend.add_argument("history", type=Path, help="JSON array of snapshot, critic and craft counts")
    trend.add_argument("--max-rounds", action="append", type=int,
                       help="written ceiling in rounds. Combine with --max-tokens to stop at either limit")
    trend.add_argument("--max-tokens", action="append", type=int,
                       help="token ceiling, requires tokens in each row and --first-cost. "
                            "With both limits, binding lists the limits preventing another round")
    trend.add_argument("--first-cost", action="append", type=int, help="estimated token cost before round one")
    starter = commands.add_parser("start", help="create two response forms inside an existing pair")
    starter.add_argument("pair", type=Path)
    identifier = commands.add_parser("session-id", help="check the selected session and print its ID for the readers")
    identifier.add_argument("session", type=Path)
    recover = commands.add_parser("recover-sources", help="restore the two original texts for the operator")
    revision = commands.add_parser("revise", help="start a fresh session with the earlier reference and property")
    next_panel = commands.add_parser("panel-revise", help="start a new panel from the retained comparison")
    recover_panel = commands.add_parser("panel-recover", help="restore both texts after checking the whole panel")
    for command in (next_panel, recover_panel):
        command.add_argument("--panel-dir", action="append", required=True, type=Path)
        command.add_argument("--expect-roster", action="append", required=True, type=Path)
    for command in (revision, next_panel):
        command.add_argument("--attempt", action="append", type=Path, required=True, help="revised draft")
    for command in (recover, revision):
        command.add_argument("session", type=Path)
        command.add_argument("--expect-session", action="append", required=True, metavar="ID",
                             help="match the session ID retained when issuing the forms")
    for command in (recover, revision, next_panel, recover_panel):
        command.add_argument("--out-parent", action="append", required=True, type=Path)
        command.add_argument("--property", action="append", help="check the exact earlier property")
    export = commands.add_parser("handoff", help="prepare separate reader folders for an existing session")
    export.add_argument("session", type=Path)
    export.add_argument("--received", action="append", default=[], type=Path, metavar="REPLY",
                        help="skip the reader who supplied this completed reply")
    viewer = commands.add_parser("view", help="check a packet and blank form before reading the blind comparison")
    answer = commands.add_parser("respond", help="check a received packet against its form and prepare a reply")
    for command in (viewer, answer):
        command.add_argument("packet", type=Path)
        command.add_argument("form", type=Path)
    answer.add_argument("--pick", action="append", required=True, choices=("A", "B", "unsure"))
    answer.add_argument("--notes", action="append", required=True, type=Path, help="UTF-8 file containing your observations")
    answer.add_argument("--out", action="append", type=Path, help="save the reply to a new file instead of printing it")
    checker = commands.add_parser("check", help="validate one or both replies without showing picks")
    checker.add_argument("session", type=Path)
    checker.add_argument("replies", type=Path, nargs="+")
    checker.add_argument("--add-reply", action="append", type=Path, default=[], metavar="FILE",
                         help="check one new reading against the earlier reply and its --expect-inbox ID")
    reader = commands.add_parser("collect", help="interpret the two completed forms in either order")
    reader.add_argument("session", type=Path)
    reader.add_argument("replies", type=Path, nargs=2)
    group = commands.add_parser("panel", help="collect two or three judges for the same comparison")
    group.add_argument("--compact", action="count", default=0,
                       help="print one shared property and source hash pair, keeping all readings")
    group.add_argument("--judge", action="append", nargs="+", type=Path, metavar="PATH",
                       help="SESSION with --reply, or SESSION FIRST SECOND for grouped replies")
    group.add_argument("--reply", action="append", type=Path, metavar="FILE", help="one reply in any order, repeat for each file")
    pending = commands.add_parser("panel-check", help="route panel replies without showing picks")
    for command in (checker, pending):
        command.add_argument("--pin-inbox", action="count", default=0, help="include an ID for the checked readings")
    for command in (checker, reader, export):
        command.add_argument("--expect-inbox", action="append", metavar="ID", help="match replies saved by check --pin-inbox")
    pending.add_argument("--add-reply", action="append", type=Path, default=[], metavar="FILE",
                         help="extend the inbox in --expect-inbox with new readings after the --reply files")
    pending.add_argument("--all-errors", action="count", default=0,
                         help="check every supplied reply and list all conflicting files and invalid readings")
    pending.add_argument("--show-routing", action="count", default=0,
                         help="show the reply number for each received packet")
    resend = commands.add_parser("panel-handoff", help="prepare reader folders only for missing panel replies")
    resend.add_argument("--out-parent", action="append", required=True, type=Path, help="existing output directory")
    for command in (pending, resend):
        command.add_argument("--judge", action="append", type=Path, metavar="SESSION")
        command.add_argument("--reply", action="append", default=[], type=Path, metavar="FILE")
    for command in (viewer, answer, export, checker, reader):
        command.add_argument("--expect-session", action="append", metavar="ID", help="match the retained session ID")
    for command in (group, pending, resend):
        command.add_argument("--panel-dir", action="append", type=Path, metavar="DIR",
                             help="use all judges in a panel created with --judges instead of listing --judge")
        command.add_argument("--expect-roster", action="append", type=Path, metavar="FILE",
                             help="check --panel-dir against a separately retained sessions.json")
        command.add_argument("--expect-inbox", action="append", metavar="ID",
                             help="match the panel and readings saved by panel-check --pin-inbox (use --reply)")
        command.add_argument("--expect-session", action="append", metavar="ID",
                             help="supply one retained session ID per --judge, in judge order")
    for command in (starter, identifier, export, checker, reader, group, pending, resend):
        command.add_argument("--reference", action="append", type=Path, help="check the reference together with --attempt")
        command.add_argument("--attempt", action="append", type=Path, help="check the draft together with --reference")
        command.add_argument("--property", action="append", help="check the exact comparison property in both packets")
    args = parser.parse_args()
    try:
        expected = None
        if args.command in ("view", "respond", "handoff", "check", "collect", "recover-sources", "revise") and args.expect_session:
            require(len(args.expect_session) == 1, "supply --expect-session only once")
            expected = args.expect_session[0]
        if args.command in ("recover-sources", "revise", "panel-revise", "panel-recover"):
            require(len(args.out_parent) == 1, "supply --out-parent only once")
            require(not args.property or len(args.property) == 1, "supply --property only once")
            checks = dict(expected_session=expected, expected_property=args.property[0] if args.property else None)
            if args.command == "panel-recover":
                require(len(args.panel_dir) == len(args.expect_roster) == 1,
                        "supply --panel-dir and --expect-roster once each")
                texts, _ = reviewed_panel(args.panel_dir[0], args.expect_roster[0], checks["expected_property"])
                print(write_sources(args.out_parent[0], texts))
            elif args.command == "panel-revise":
                require(len(args.panel_dir) == len(args.expect_roster) == len(args.attempt) == 1,
                        "supply --panel-dir, --expect-roster and --attempt once each")
                print(revise_panel(args.panel_dir[0], args.expect_roster[0], args.out_parent[0],
                                   args.attempt[0], checks["expected_property"]))
            elif args.command == "revise":
                require(len(args.attempt) == 1, "supply --attempt once")
                print(revise(args.session, args.out_parent[0], args.attempt[0], **checks))
            else:
                print(recover_sources(args.session, args.out_parent[0], **checks))
        elif args.command == "trajectory":
            options = {}
            for name in ("max_rounds", "max_tokens", "first_cost"):
                values = getattr(args, name)
                if values:
                    require(len(values) == 1 and values[0] > 0,
                            f"supply --{name.replace('_', '-')} once with a positive integer")
                    options[name] = values[0]
            print(json.dumps(trajectory(args.history, **options), indent=2))
        elif args.command == "view":
            print_text(view(args.packet, args.form, expected))
        elif args.command == "respond":
            require(len(args.pick) == len(args.notes) == 1, "supply --pick and --notes only once each")
            reply = respond(args.packet, args.form, args.pick[0], args.notes[0], expected)
            if args.out:
                require(len(args.out) == 1, "supply --out only once")
                save_reply(args.out[0], reply)
            else:
                print_text(json.dumps(reply, ensure_ascii=False, indent=2))
        else:
            checks = {}
            if args.command in ("panel", "panel-check", "panel-handoff"):
                if args.panel_dir:
                    require(len(args.panel_dir) == 1 and not args.judge and not args.expect_session,
                            "supply one --panel-dir without --judge or --expect-session")
                    retained = args.expect_roster or [None]
                    require(len(retained) == 1, "supply --expect-roster only once")
                    folders, args.expect_session = prepared_panel(args.panel_dir[0], retained[0])
                    args.judge = [[folder] for folder in folders] if args.command == "panel" else folders
                else:
                    require(not args.expect_roster, "use --expect-roster with --panel-dir")
                    require(args.judge, "supply --panel-dir or --judge")
                checks["expected_sessions"] = args.expect_session
            elif expected is not None:
                checks["expected_session"] = expected
            if getattr(args, "expect_inbox", None):
                require(len(args.expect_inbox) == 1, "supply --expect-inbox only once")
                checks["expected_inbox"] = args.expect_inbox[0]
            if args.command in ("check", "panel-check"):
                require(args.pin_inbox <= 1, "supply --pin-inbox only once")
                checks["pin_inbox"] = bool(args.pin_inbox)
            for option in ("reference", "attempt", "property"):
                values = getattr(args, option)
                if values:
                    require(len(values) == 1, f"supply --{option} only once")
                    checks["expected_property" if option == "property" else option] = values[0]
            if args.command == "start":
                print(start(args.pair, **checks))
            elif args.command == "handoff":
                print(handoff(args.session, received=args.received, **checks))
            elif args.command == "panel-handoff":
                require(len(args.out_parent) == 1, "supply --out-parent only once")
                print(panel_handoff(args.judge, args.reply, args.out_parent[0], **checks))
            elif args.command == "panel-check":
                require(args.show_routing <= 1, "supply --show-routing only once")
                require(args.all_errors <= 1, "supply --all-errors only once")
                result = panel_check(args.judge, args.reply, show_routing=args.show_routing,
                                     all_errors=bool(args.all_errors), additions=args.add_reply, **checks)
                print(json.dumps(result, indent=2))
            elif args.command == "panel":
                require(args.compact <= 1, "supply --compact only once")
                result = panel(args.judge, replies=args.reply, **checks)
                if args.compact:
                    print_text(json.dumps(compact_panel(result), ensure_ascii=False, separators=(",", ":")))
                else:
                    print_text(json.dumps(result, ensure_ascii=False, indent=2))
            elif args.command == "session-id":
                _, _, _, session_id = read_session(args.session, **checks)
                print(session_id)
            elif args.command == "check":
                print(json.dumps(check(args.session, args.replies, additions=args.add_reply, **checks), indent=2))
            else:
                print_text(json.dumps(collect(args.session, args.replies, **checks), ensure_ascii=False, indent=2))
    except (ValueError, OSError, ImportError) as error:
        parser.exit(1, f"judge returns: {error}\n")
