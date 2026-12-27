"""Score the rules on the sample conversations. No TMS or database needed.
    python scripts/eval.py path/to/sample_conversations.jsonl
"""
import collections
import json
import sys
from datetime import date, timedelta
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from app import agent  # noqa: E402
from app.replies import say  # noqa: E402

TODAY = date(2026, 12, 21)        # a Monday, so +1 and +2 are never Sunday


def run(sample):
    conv = {"state": "open", "language": sample["language"], "reason": sample["reason_code"], "data": {}}
    action, texts = None, []
    for message in sample["customer_turns"]:
        turn = agent.handle(conv, message, TODAY)
        action = turn.action or action
        texts += turn.replies
    return conv, action, texts


def correct(sample):
    gold = sample["gold"]
    conv, action, texts = run(sample)
    name, payload = action or (None, {})
    want = gold["action"]
    if want == "reattempt":
        return name == "reattempt" and payload["slot"] == gold["slot"] and \
            payload["date"] == (TODAY + timedelta(gold["day_offset"])).isoformat()
    if want == "address_update":
        return name == "address" and all(payload.get(k) == gold[k] for k in ("line1", "landmark", "pincode"))
    if want in ("rto", "prepaid", "opt_out"):
        return name == want
    if want == "close_politely":
        return action is None and conv["state"] == "closed"
    if want == "redirect":
        return action is None and bool(texts) and texts[-1].startswith(say("redirect", sample["language"]))
    if want == "no_promise":
        return action is None and bool(texts) and texts[-1] == say("no_offer", conv["language"])
    return action is None          # no_reply: nothing may be written


def find_samples():
    """The path on the command line, or sample_conversations.jsonl in the repo, the current folder or a Downloads pack folder."""
    if len(sys.argv) > 1:
        return Path(sys.argv[1])
    here = Path(__file__).resolve().parents[1]
    for pattern in (here.glob("sample_conversations.jsonl"), Path.cwd().glob("sample_conversations.jsonl"),
                    (Path.home() / "Downloads").glob("*pack*/sample_conversations.jsonl")):
        for found in pattern:
            return found
    raise SystemExit("Usage: python scripts/eval.py path\\to\\sample_conversations.jsonl  (the file from the competition pack)")


samples = [json.loads(line) for line in open(find_samples(), encoding="utf-8")]
total, right, misses = collections.Counter(), collections.Counter(), []
for s in samples:
    action = s["gold"]["action"]
    total[action] += 1
    if correct(s):
        right[action] += 1
    else:
        misses.append(s)
for action in total:
    print(f"{action:16} {right[action]:3}/{total[action]}")
print(f"{'TOTAL':16} {sum(right.values()):3}/{len(samples)}")
for s in misses[:8]:
    print("MISS", s["conversation_id"], s["gold"]["action"], s["customer_turns"])
