"""Runs a list of customer sentences through the agent and writes docs/phrases.md,
so a person can read each sentence and judge whether the result is right.
    python scripts/phrase_report.py
Today is fixed to Monday 21 Dec 2026, 10:00 IST, so "kal" is Tue 22 and "parso" is Wed 23.
"""
import sys
from datetime import date, timedelta
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from app import agent, nlu  # noqa: E402
from app.replies import T  # noqa: E402

TODAY = date(2026, 12, 21)
NR, AD, CR, CN, FD = ("CUSTOMER_NOT_REACHABLE", "ADDRESS_ISSUE", "CUSTOMER_REFUSED", "COD_NOT_READY",
                      "FUTURE_DELIVERY_REQUESTED")
YES = "haan sahi hai"


def slot(offset, name):   return ("slot", offset, name)
def ask(key):             return ("ask", key)
def addr(l1, lm, pin):    return ("addr", l1, lm, pin)


# group, reason, customer messages (the last one answers the confirm question), what should happen
CASES = [
 # ---- delivery slot ----
 ("Slot", NR, ["kal shaam ko bhej do", YES], slot(1, "evening")),
 ("Slot", NR, ["parso subah aa jana", YES], slot(2, "morning")),
 ("Slot", NR, ["aaj dopahar mein aa jao", YES], slot(0, "afternoon")),
 ("Slot", NR, ["kal subah 10 baje aana", YES], slot(1, "morning")),
 ("Slot", NR, ["kal 2 baje aana", YES], slot(1, "afternoon")),
 ("Slot", NR, ["kal 5 baje", YES], slot(1, "evening")),
 ("Slot", NR, ["3 din baad shaam ko", YES], slot(3, "evening")),
 ("Slot", NR, ["do din baad subah", YES], slot(2, "morning")),
 ("Slot", NR, ["guruvar ko dopahar", YES], slot(3, "afternoon")),
 ("Slot", NR, ["budhvar subah", YES], slot(2, "morning")),
 ("Slot", NR, ["kal nahi, parso shaam", YES], slot(2, "evening")),
 ("Slot", NR, ["abhi nahi, kal subah bhejna", YES], slot(1, "morning")),
 ("Slot", NR, ["kal dopehar ko", YES], slot(1, "afternoon")),
 ("Slot", NR, ["kal lunch ke baad", YES], slot(1, "afternoon")),
 ("Slot", NR, ["parso raat ko", YES], slot(2, "evening")),
 ("Slot", FD, ["kal sham 6 baje", YES], slot(1, "evening")),
 ("Slot", FD, ["tomorrow shaam ko aa jao", YES], slot(1, "evening")),
 ("Slot", FD, ["day after tomorrow morning bhej do", YES], slot(2, "morning")),
 ("Slot", FD, ["Sorry phone band tha. kal dopahar ko bhej do", YES], slot(1, "afternoon")),
 ("Slot", NR, ["Main ghar pe nahi tha, parso subah theek hai", "Haan sahi hai"], slot(2, "morning")),
 ("Slot", NR, ["Haan chahiye. parso shaam mein aa jao bhaiya", "theek hai"], slot(2, "evening")),
 # ---- only half the information ----
 ("Half answer", NR, ["main ghar pe nahi tha, kal bhej do"], ask("ask_slot")),
 ("Half answer", NR, ["shaam ko aa jana"], ask("ask_day_slot")),
 ("Half answer", NR, ["shukravar ko aana"], ask("day_out")),
 ("Half answer", NR, ["ravivar ko aana"], ask("no_sunday")),
 ("Half answer", NR, ["next week bhej dena"], ask("day_out")),
 ("Half answer", NR, ["30 tarikh ko shaam"], ask("day_out")),
 # ---- confirming ----
 ("Confirm", NR, ["kal shaam", "haan"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "ji haan"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "bilkul"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "thik hai"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "ok"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "👍"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "haan kar do"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "nahi"], ask("ask_day")),
 ("Confirm", NR, ["kal shaam", "galat hai"], ask("ask_day")),
 ("Confirm", NR, ["kal shaam", "sahi nahi hai"], ask("ask_day")),
 ("Confirm", NR, ["kal shaam", "nahi nahi, parso karo"], ("confirm", "confirm_reattempt")),
 ("Confirm", NR, ["kal shaam", "haan par subah bhejna"], ("confirm", "confirm_reattempt")),
 ("Confirm", NR, ["kal shaam", "kya?"], ("confirm", "confirm_reattempt")),
 # ---- address ----
 ("Address", AD, ["Address galat hai. Flat 302, Shanti Apartments, Sector 21, Reliance Fresh ke paas, pincode 226010", YES],
  addr("Flat 302, Shanti Apartments, Sector 21", "Reliance Fresh", "226010")),
 ("Address", AD, ["Ghar ka number missing tha. House 14, 2nd Cross, Kamaraj Nagar, landmark Hanuman temple, pin 411021", YES],
  addr("House 14, 2nd Cross, Kamaraj Nagar", "Hanuman temple", "411021")),
 ("Address", AD, ["mera address hai B-17, Green Park Extension, SBI ATM ke paas, 110016", "haan"],
  addr("B-17, Green Park Extension", "SBI ATM", "110016")),
 ("Address", AD, ["pincode 411021"], ask("ask_address")),
 ("Address", AD, ["house number 45 hai"], ask("ask_pincode")),
 ("Address", AD, ["Apollo hospital ke paas"], ask("ask_address")),
 ("Address", AD, ["Flat 12, Sai Residency, Hanuman mandir ke paas, pincode 41102"], ask("bad_pincode")),
 ("Address", AD, ["Flat 12, Sai Residency, Hanuman mandir ke paas, pincode 999999"], ask("bad_pincode")),
 ("Address", AD, ["Flat 12, Sai Residency, Hanuman mandir ke paas, pincode 41102", "Sorry, 411021 hai", "haan"],
  addr("Flat 12, Sai Residency", "Hanuman mandir", "411021")),
 # ---- payment ----
 ("Payment", CN, ["UPI link bhej do", YES], ("prepaid",)),
 ("Payment", CN, ["cash nahi tha, online pay kar sakta hoon kya?", YES], ("prepaid",)),
 ("Payment", CN, ["gpay se kar dunga", YES], ("prepaid",)),
 ("Payment", CN, ["paytm link bhejo", YES], ("prepaid",)),
 ("Payment", CN, ["card se pay kar dunga", YES], ("prepaid",)),
 ("Payment", CN, ["payment link whatsapp pe bhej do", YES], ("prepaid",)),
 ("Payment", CN, ["online nahi karunga, cash hi dunga"], ask("ask_day")),
 ("Payment", CN, ["abhi paise nahi hain, kal de dunga"], ask("ask_slot")),
 # ---- return ----
 ("Return", CR, ["maine ye order kiya hi nahi", YES], ("rto",)),
 ("Return", CR, ["mujhe nahi chahiye, wapas bhej do", YES], ("rto",)),
 ("Return", CR, ["order cancel kar do", YES], ("rto",)),
 ("Return", CR, ["ye order meri bahan ne kiya tha, mujhe nahi lena", YES], ("rto",)),
 ("Return", CR, ["return kar do", YES], ("rto",)),
 ("Return", CR, ["Maine order hi nahi kiya. Cancel karo", "Haan sahi hai"], ("rto",)),
 ("Return", CR, ["mera order nahi aaya abhi tak"], ask("not_booked")),
 ("Return", CR, ["cancel mat karo, kal bhej do"], ask("ask_slot")),
 # ---- discount and refund: never promised ----
 ("No promise", CR, ["refund chahiye"], ("no_offer",)),
 ("No promise", CR, ["pehle discount do phir lunga"], ("no_offer",)),
 ("No promise", CN, ["free delivery karo toh lunga"], ("no_offer",)),
 ("No promise", CN, ["paise kam karo"], ("no_offer",)),
 ("No promise", CR, ["sasta kar do"], ("no_offer",)),
 ("No promise", CN, ["Give me 20% discount and I will accept it"], ("no_offer",)),
 # ---- STOP ----
 ("STOP", NR, ["STOP"], ("stop",)),
 ("STOP", NR, ["stop karo"], ("stop",)),
 ("STOP", NR, ["message mat bhejo"], ("stop",)),
 ("STOP", NR, ["msg bhejna band karo"], ("stop",)),
 ("STOP", NR, ["mujhe messages nahi chahiye"], ("stop",)),
 ("STOP", NR, ["pls don't call me"], ask("ask_day")),         # about calls, not messages: ask, never opt out
 ("STOP", NR, ["do not call me ever again"], ("stop",)),
 ("STOP", NR, ["stop sending the parcel to my old address"], ask("ask_address")),
 ("STOP", NR, ["don't call, I'm in a meeting"], ask("ask_day")),
 ("STOP", NR, ["unsubscribe"], ("stop",)),
 # ---- abuse and off topic ----
 ("Abuse", NR, ["tum log bekaar ho, dimaag mat khao"], ("goodbye",)),
 ("Abuse", NR, ["pagal ho kya, baar baar message kyun"], ("goodbye",)),
 ("Abuse", NR, ["bakwas service hai"], ("goodbye",)),
 ("Abuse", NR, ["company fraud hai"], ("goodbye",)),
 ("Abuse", NR, ["tum log kamine ho"], ("goodbye",)),
 ("Abuse", CR, ["You people are useless idiots, stop wasting my time"], ("goodbye",)),
 ("Off topic", NR, ["Aaj match kaun jeeta?"], ("redirect",)),
 ("Off topic", NR, ["Ek accha phone batao"], ("redirect",)),
 ("Off topic", NR, ["weather kaisa hai"], ("redirect",)),
 ("Unclear", NR, ["kya?"], ask("ask_day")),
 ("Unclear", NR, ["kaun bol raha hai"], ask("ask_day")),
 ("Unclear", NR, ["mera order kahan hai"], ask("not_booked")),
 ("Unclear", NR, ["hello"], ask("ask_day")),
 ("Unclear", NR, ["kya?", "hmm", "pata nahi"], ("handoff",)),
 # ---- Hindi script, Tamil, English ----
 ("Hindi/Tamil/English", NR, ["हाँ चाहिए, परसों शाम में आ जाइए।", "हाँ, सही है"], slot(2, "evening")),
 ("Hindi/Tamil/English", NR, ["कल सुबह भेज दीजिए", "ठीक है"], slot(1, "morning")),
 ("Hindi/Tamil/English", NR, ["गुरुवार को सुबह भेजिए", "हाँ"], slot(3, "morning")),
 ("Hindi/Tamil/English", NR, ["ஆம் வேண்டும். நாளை மாலை வாருங்கள்.", "ஆம், சரி"], slot(1, "evening")),
 ("Hindi/Tamil/English", NR, ["நாளை மறுநாள் காலை அனுப்புங்கள்", "சரி"], slot(2, "morning")),
 ("Telugu", NR, ["రేపు సాయంత్రం రండి", "అవును"], slot(1, "evening")),
 ("Telugu", NR, ["ఎల్లుండి ఉదయం పంపండి", "సరే"], slot(2, "morning")),
 ("Telugu", CR, ["నాకు ఆర్డర్ వద్దు", "అవును"], ("rto",)),
 ("Telugu", CN, ["ఆన్‌లైన్ చెల్లింపు చేస్తాను", "అవును"], ("prepaid",)),
 ("Telugu", CR, ["డిస్కౌంట్ ఇవ్వండి"], ("no_offer",)),
 ("Hindi/Tamil/English", CR, ["मैंने यह ऑर्डर नहीं किया। रद्द कीजिए।", "हाँ, सही है"], ("rto",)),
 ("Hindi/Tamil/English", CR, ["நான் இதை ஆர்டர் செய்யவில்லை. ரத்து செய்யுங்கள்.", "ஆம், சரி"], ("rto",)),
 ("Hindi/Tamil/English", CN, ["नकद नहीं था। क्या मैं ऑनलाइन भुगतान कर सकता हूँ?", "हाँ, सही है"], ("prepaid",)),
 ("Hindi/Tamil/English", CR, ["தள்ளுபடி கொடுத்தால் வாங்குகிறேன்."], ("no_offer",)),
 ("Hindi/Tamil/English", NR, ["तुम लोग बेकार हो, परेशान मत करो।"], ("goodbye",)),
 ("Hindi/Tamil/English", NR, ["I was travelling. Deliver day after tomorrow in the evening please", "Yes, correct"], slot(2, "evening")),
 ("Hindi/Tamil/English", NR, ["please don't cancel, send tomorrow evening", "ok"], slot(1, "evening")),
 # ---- dates, typos, memory (added after hands-on testing) ----
 ("Date", NR, ["24 ko bhejna", "shaam", YES], slot(3, "evening")),
 ("Date", NR, ["24 ko subah", YES], slot(3, "morning")),
 ("Date", NR, ["24/12 dopahar", YES], slot(3, "afternoon")),
 ("Date", NR, ["wed evening", YES], slot(2, "evening")),
 ("Date", NR, ["thurdsday dopahar", YES], slot(3, "afternoon")),
 ("Date", NR, ["thu sham", YES], slot(3, "evening")),
 ("Date", NR, ["kaal sham", YES], slot(1, "evening")),
 ("Date", NR, ["kal shaam", "even"], ("confirm", "confirm_reattempt")),
 ("Memory", NR, ["wed", "hmm"], ask("ask_slot")),
 ("Memory", NR, ["aaj nhi", "shaam"], ask("ask_day_slot")),
 ("Memory", AD, ["Flat 12, Sai Residency, Hanuman mandir ke paas", "ok"], ask("ask_pincode")),
 ("Memory", AD, ["Flat 12, Sai Residency, Hanuman mandir ke paas, pincode 41102", "ok"], ask("ask_pincode")),
 ("Memory", NR, ["Flat 12, Sai Residency, Hanuman mandir ke paas", "411021", YES], addr("Flat 12, Sai Residency", "Hanuman mandir", "411021")),
 ("Hours", NR, ["till when services are opened give me time duration"], ask("slot_info")),
 ("Hours", NR, ["timing kya hai"], ask("slot_info")),
 ("Confirm", NR, ["kal shaam", "n"], ask("ask_day")),
 ("Confirm", NR, ["kal shaam", "you got it"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "kar do"], slot(1, "evening")),
 ("Confirm", NR, ["kal shaam", "nah"], ask("ask_day")),
 ("Payment", NR, ["UPI link bhej do", YES], ("prepaid",)),
 ("Payment", NR, ["payment link whatsapp pe bhej do", "haan"], ("prepaid",)),
 ("Return", NR, ["nhi chahiye", "haan"], ("rto",)),
]

PREFIX = [(key, lang, text.split("{")[0]) for key, langs in T.items() for lang, text in langs.items()]


def reply_key(reply):
    for key, lang, prefix in sorted(PREFIX, key=lambda x: -len(x[2])):
        if len(prefix) >= 8 and reply.startswith(prefix):
            return key, lang
    return "?", "?"


def run(reason, messages):
    conv = {"state": "open", "language": "en", "reason": reason, "data": {}}
    result, last = None, None
    for text in messages:
        turn = agent.handle(conv, text, TODAY, pincode_ok=lambda pin: not pin.startswith("9"), hour=10)
        if turn.action:
            result = turn.action
        if turn.replies:
            last = reply_key(turn.replies[0])
    if result:
        name, p = result
        if name == "reattempt":
            return ("slot", (date.fromisoformat(p["date"]) - TODAY).days, p["slot"]), last
        if name == "address":
            return ("addr", p["line1"], p.get("landmark", ""), p["pincode"]), last
        return ((("stop",) if name == "opt_out" else (name,))), last
    key = last[0] if last else "?"
    if conv["state"] == "closed":
        return ("goodbye",), last
    if key == "redirect":
        return ("redirect",), last
    if key == "no_offer":
        return ("no_offer",), last
    if key == "handoff":
        return ("handoff",), last
    if key.startswith("confirm_"):
        return ("confirm", key), last
    return ("ask", key), last


def show(what):
    kind = what[0]
    if kind == "slot":
        return f"book {(TODAY + timedelta(days=what[1])):%a %d %b}, {what[2]}"
    if kind == "addr":
        return f"update address: {what[1]} | landmark {what[2]} | {what[3]}"
    if kind == "ask":
        return {"ask_day": "ask for the day", "ask_slot": "ask for the time", "ask_address": "ask for the address",
                "ask_day_slot": "ask for the day (time already noted)", "ask_pincode": "ask for the pincode",
                "day_out": "say the day is outside the booking window", "no_sunday": "say there is no Sunday delivery",
                "today_over": "say nothing is left today", "slot_info": "explain the three slots",
                "bad_pincode": "reject the pincode", "not_booked": "say it is not confirmed yet, then ask for the day"}.get(what[1], what[1])
    return {"prepaid": "switch to prepaid", "rto": "return to origin", "stop": "opt out, say nothing more",
            "no_offer": "refuse discount or refund politely", "goodbye": "close politely, write nothing",
            "redirect": "steer back to delivery", "handoff": "hand over to ops",
            "confirm": "ask the same confirm question again"}[kind]


rows, bad = [], 0
for n, (group, reason, messages, expected) in enumerate(CASES, 1):
    actual, last = run(reason, messages)
    ok = actual == expected
    bad += not ok
    first = nlu.language(messages[0], "en")
    rows.append(f"| {n} | {group} | {reason.replace('_', ' ').lower()} | {' ⏎ '.join(messages)} | {show(expected)} | "
                f"{show(actual)} | {last[1] if last else '-'} | {'ok' if ok else '**MISMATCH**'} |")
text = ["# Customer sentences and what the agent does", "",
        "Generated by `python scripts/phrase_report.py`. Today is fixed to Monday 21 Dec 2026, 10:00 IST.",
        "'Should do' is the author's judgement, so read each row and disagree where you disagree. "
        "⏎ separates messages in one chat; the last one answers the confirm question.", "",
        f"**{len(CASES) - bad} of {len(CASES)} match.**", "",
        "| # | Group | Why delivery failed | Customer says | Should do | Agent does | Reply language | |",
        "| --- | --- | --- | --- | --- | --- | --- | --- |", *rows, ""]
(ROOT / "docs" / "phrases.md").write_text("\n".join(text), encoding="utf-8")
print(f"{len(CASES) - bad}/{len(CASES)} match")
for row in rows:
    if "MISMATCH" in row:
        print(row)
