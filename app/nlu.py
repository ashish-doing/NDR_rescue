"""Understanding a customer message with plain rules. No network, easy to test."""
import re

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
HINGLISH = re.compile(r"\b(hai|hain|nahi|nahin|haan|kal|parso|karo|kar|bhej\w*|mein|kya|tha|thi|chahiye|"
                      r"lunga|abhi|wapas|mat|band|shaam|subah|dopahar|aaj|ghar|bhaiya|accha|batao|ho)\b", re.I)


def language(text: str, previous: str) -> str:
    if TAMIL.search(text):
        return "ta"
    if DEVANAGARI.search(text):
        return "hi"
    if HINGLISH.search(text):
        return "hinglish"
    if len(re.findall(r"[a-zA-Z]+", text)) >= 3:
        return "en"
    return previous          # "STOP", "411021", "ok": keep the language we had


def has(text, pattern):
    return re.search(pattern, text, re.I) is not None


def is_stop(t):
    return has(t.strip(" .!"), r"^(stop|unsubscribe|ruko mat bhejo)$") or has(
        t, r"stop\s+(bhej|messag|sending|texting)|unsubscribe|(msg|message)\s+mat\s+bhej|"
           r"(do not|don't)\s+(message|text)\s+me|मैसेज मत|संदेश मत|செய்தி அனுப்பாதீர்")


def is_abuse(t):
    return has(t, r"idiot|useless|stupid|go to hell|worst|bakwas|bekaar|bekar|pagal|dimaag mat|chutiy|"
                  r"fraud company|बेकार|पागल|பயனற்ற|முட்டாள்")


def wants_discount(t):
    return has(t, r"discount|refund|cashback|free delivery|\d\s*%|chhoot|छूट|रिफंड|தள்ளுபடி|பணத்தைத் திரும்ப")


def is_off_topic(t):
    return has(t, r"cricket|\bmatch\b|\bscore\b|weather|movie|phone batao|good phone|accha phone|मैच|फ़िल्म|மேட்ச்")


def wants_rto(t):
    return has(t, r"never ordered|not ordered|didn'?t order|order hi nahi|order nahi (kiya|kia)|cancel|"
                  r"(don'?t|do not) want|return it|nahi chahiye|wapas le|नहीं चाहिए|वापस ले|ऑर्डर नहीं|रद्द|"
                  r"வேண்டாம்|ரத்து|ஆர்டர் செய்யவில்லை|திருப்பி அனுப்ப")


def wants_prepaid(t):
    return has(t, r"online|\bupi\b|prepaid|pay now|payment link|ऑनलाइन|ஆன்லைன")


def day_offset(t, today):
    """Days from today, or None if no day was mentioned."""
    if has(t, r"day after tomorrow|\bparso|परसों|நாளை மறுநாள்"):
        return 2
    if has(t, r"tomorrow|\bkal\b|कल|நாளை"):
        return 1
    if has(t, r"\btoday\b|\baaj\b|आज|இன்று"):
        return 0
    days = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]
    for number, name in enumerate(days):
        if has(t, rf"\b{name}\b"):
            return (number - today.weekday()) % 7
    return None


def slot(t):
    for name, pattern in [("morning", r"morning|\bsubah|सुबह|காலை"),
                          ("afternoon", r"afternoon|\bdopahar|दोपहर|மதியம்"),
                          ("evening", r"evening|\bsh?aa?m\b|शाम|மாலை")]:
        if has(t, pattern):
            return name
    return None


def is_yes(t):
    return has(t, r"^\W*(yes|yeah|yep|correct|ok|okay|haan|han|ji haan|sahi|confirm)|हाँ|सही है|ஆம்|^\W*சரி")


def is_no(t):
    return has(t, r"^\W*(no|nope|nahi|nahin|galat|wrong)\b|^\W*(नहीं|गलत|இல்லை)")


def pincode(t):
    """Returns (digits, is_well_formed)."""
    found = re.findall(r"(?<!\d)\d{5,7}(?!\d)", t)
    if not found:
        return None, False
    return found[-1], len(found[-1]) == 6 and found[-1][0] != "0"


def address(t):
    """Pull line1 and landmark out of a free-text address."""
    t = re.split(r"address\s*:", t, flags=re.I)[-1]       # "Full address: ..." starts here
    start = re.search(r"\b(flat|house|plot|door|shop|room|h\.?\s?no)\b|\b[A-Z]-?\d+|\b\d{1,4}[,/ ]", t, re.I)
    if not start:
        return {}
    line, landmark = [], None
    for part in t[start.start():].split(","):
        part = part.strip(" .।")
        found = (re.search(r"(?:\bnear\b|\blandmark\b|\bopposite\b)\s+(.+)", part, re.I)
                 or re.search(r"(.+?)\s*(?:ke paas|के पास|அருகில்)", part, re.I))
        if found:
            landmark = found.group(1).strip()
        elif re.search(r"pin\s?code|\bpin\b|पिनकोड|பின்கோடு|^\d{5,7}\b", part, re.I):
            continue
        elif not landmark:
            line.append(part)
    result = {"line1": ", ".join(line)}
    if landmark:
        result["landmark"] = landmark
    return result
