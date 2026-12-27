"""Understanding a customer message with plain rules. No network, easy to test."""
import re
from difflib import get_close_matches
from datetime import date, timedelta

TAMIL = re.compile(r"[\u0B80-\u0BFF]")
DEVANAGARI = re.compile(r"[\u0900-\u097F]")
TELUGU = re.compile(r"[\u0C00-\u0C7F]")
HINGLISH = re.compile(r"\b(hai|hain|nahi|nahin|haan|kal|parso|karo|kar|bhej\w*|mein|kya|tha|thi|chahiye|"
                      r"lunga|abhi|wapas|mat|band|shaam|subah|dopahar|aaj|ghar|bhaiya|accha|batao|ho|ke|ka|ki|ko|pe|ne|se|mujhe|meri|mera|mere|aap|aapka|yaar|bahan|bhai|paas|dena|dijiye|kijiye|kardo|karna|aana|jana|sunoo|toh|ravivar|nhi|nhin|ji|sham|kaal)\b", re.I)


TANGLISH = re.compile(r"\b(naalai\w*|nalai\w*|maalai|malai|kaalai|kalai|madhiyam|mathiyam|inniku|innaiku|indru|inru|"
                      r"venam|venaam|vendam|seri|sari|seringa|aama|aamam|aam|illai|illa|saringa)\b", re.I)


def language(text: str, previous: str) -> str:
    if TAMIL.search(text) or TANGLISH.search(text):
        return "ta"
    if TELUGU.search(text):
        return "te"
    if DEVANAGARI.search(text):
        return "hi"
    if HINGLISH.search(text):
        return "hinglish"
    if len(re.findall(r"[a-zA-Z]+", text)) >= 3:
        return "en"
    return previous          # "STOP", "411021", "ok": keep the language we had


def has(text, pattern):
    return re.search(pattern, text, re.I) is not None


_PRE = r"(?:(?:ok|okay|please|pls|plz|i said|i want to|i wish to|i would like to|i'd like to|want to|just|hey|hello|sir|now|bhai)\s+)*"
_POST = r"(?:\s+(?:please|pls|plz|now|sir|bhai|already|thanks|thank you|thankyou|again|ever again|forever|anymore|any more|today|tonight|from now on|i said stop|stop))*"
_MSGS = r"(?:messages?|msgs?|texts?|sms|whatsapp(?: messages?)?|delivery messages?|these messages?|all messages?)"
STOP_WHOLE = re.compile(
    r"^" + _PRE + r"(?:"
    r"(?:stop|unsubscribe)(?:\s+(?:it|this|now|all|me|messaging(?: me)?|texting(?: me)?|sending(?: me)?(?: " + _MSGS + r")?|" + _MSGS + r"|"
    r"spamming(?: me)?|bothering(?: me)?|calling(?: me)?))*|"
    r"(?:do not|don'?t|dont|never)\s+(?:msg|message|text|sms|whatsapp|send(?: me)?(?: any)?(?: more)? " + _MSGS + r"(?: to me)?)(?: me)?|"
    r"(?:do not|don'?t|dont|never)\s+(?:contact|call|ping|disturb|bother|spam)(?: me)?(?:\s+(?:again|anymore|any more|ever again|ever|forever))+|"
    r"(?:do not|don'?t|dont)\s+disturb(?: me)?|"
    r"no more (?:" + _MSGS + r"|calls?)|(?:remove|delete) (?:my )?(?:number|name|contact)|leave me alone|dnd|"
    r"quit (?:messaging|texting|spamming|calling)(?: me)?"
    r")" + _POST + r"$", re.I)
# Other languages: specific phrases that are only ever about messages. Calls, numbers, times and addresses are not here on purpose.
STOP_OTHER = (r"ruko mat bhejo|\bstop\s+(bhej|msg|message)\w*|disturb\s+(mat|na)\s+kar|(ye|yeh)\s+sab\s+band|band\s+karo\s+(ye|yeh)\s+sab|\bbas\s+karo|ab\s+band\s+karo|"
              r"(parshan|pareshan|tang)\s+(mat|na)\s+kar|தொந்தரவு செய்யாதீர்|ఇబ్బంది పెట్టవద్దు|(msg|message|sms)\s+(mat|na)\s+(bhej|kar)|"
              r"(msg|message)\w*\s+(karna\s+|bhejna\s+)?band\s+kar|\bstop\s+kar|(msg|message|sms)\w*\s+(nahi|nahin)\s+(chahiye|chaiye)|"
              r"(msg|message|sms)\w*\s+(mat|na)\s+(karo|kijiye|bhejo)|(mat|na)\s+bhej\w*\s+(msg|message|sms)|मैसेज मत|संदेश मत|मैसेज बंद|बंद करो\s+(मैसेज|संदेश)|"
              r"செய்தி அனுப்பாதீர்|மெசேஜ்\s*அனுப்பாதீர்|(மெசேஜ்|செய்தி)\s*அனுப்ப\s*வேண்டாம்|மெசேஜ்.*வேண்டாம்|మెసేజ్.*వద్దు|పంపవద్దు|పంపకండి|ఆపండి")
DELIVERY_INTENT = (r"\b(tomorrow|today|tmrw|parso|kal|aaj|day after|monday|tuesday|wednesday|thursday|friday|saturday|deliver\w*|parcel|package|"
                   r"guard|security|neighbou?rs?|gate|door|aao|aa jao|come|drop|leave the|rakh)\b|कल|आज|परसों|நாளை|இன்று|రేపు")


def is_stop(t):
    """An opt-out is a bare STOP or a clear "no more messages" request, and nothing else in the message.
    "stop sending it in the morning", "stop calling this number, call my wife" and "my bus stop" are not opt-outs."""
    plain = re.sub(r"[^\w\u0900-\u0DFF'’ ]+", " ", t.lower())
    plain = " ".join(plain.split())
    if STOP_WHOLE.match(plain):
        return True
    m = re.search(r"(?:do not|don'?t|dont|never)\s+(?:msg|message|text|sms|whatsapp)\s+me\b", plain)
    if m:                                    # "I want it do not message me": a clear request, with nothing else asked
        rest = (plain[:m.start()] + " " + plain[m.end():]).split()
        if (len(rest) <= 4 and not set(rest) & {"send", "call", "instead", "just", "but", "deliver", "address", "number", "contact", "bring", "come", "morning", "evening", "afternoon"}
                and not re.search(r"\d", plain) and not slot(t) and not has(t, DELIVERY_INTENT)):
            return True
    return bool(has(t, STOP_OTHER)) and not (slot(t) or has(t, DELIVERY_INTENT))


def is_strong_abuse(t):
    return has(t, r"idiot|stupid|go to hell|shut up|pagal|dimaag mat|chutiy|harami|madarchod|behenchod|bhosd|gandu|kamin[ae]|"
                  r"पागल|முட்டாள்|పిచ్చి")


def is_mild_abuse(t):
    """Rude about the service. Only ends the chat when the message asks for nothing else."""
    return has(t, r"useless|worst|nonsense|bakwas|bekaar|bekar|fraud\s+(company|hai)|company\s+fraud|\bscam\b|"
                  r"बेकार|बकवास|பயனற்ற|పనికిరాని|చెత్త")


def is_abuse(t):
    return is_strong_abuse(t) or is_mild_abuse(t)


def abusive(t, today):
    """Abuse that should close the chat. "worst case send tomorrow evening" is a booking; "is this a scam?" is a question."""
    if is_strong_abuse(t):
        return True
    return is_mild_abuse(t) and "?" not in t and day_offset(t, today) is None and slot(t) is None


def wants_discount(t):
    return has(t, r"discount|refund|cashback|free delivery|\d\s*%|chhoot|\bsasta\b|(price|pais[ae]|amount)\s+kam|"
                  r"छूट|रिफंड|पैसे कम|தள்ளுபடி|பணத்தைத் திரும்ப|డిస్కౌంట్|తగ్గింపు|రీఫండ్|డబ్బు తిరిగి")


def is_off_topic(t):
    return has(t, r"cricket|\bmatch\b|\bscore\b|weather|movie|phone batao|good phone|accha phone|मैच|फ़िल्म|மேட்ச்|క్రికెట్|మ్యాచ్|సినిమా")


STRONG_RTO = (r"never ordered|not ordered|didn'?t order|order\s+(kiya|kia)\s+(hi\s+)?nahi|order\s+hi\s+nahi|order\s+nahi\s+(kiya|kia)|"
              r"cancel\s+(my\s+|the\s+)?order|order\s+cancel|return|send it back|wapas|not interested|वापस|ऑर्डर नहीं|ஆர்டர்|ఆర్డర్")


def wants_rto(t):
    if has(t, SLOT_CANCEL) or (has(t, r"morning|afternoon|evening|tomorrow|today|subah|shaam|dopahar|\bkal\b|\baaj\b|सुबह|शाम|कल|आज|"
                                      r"நாளை|காலை|மாலை|రేపు|ఉదయం|సాయంత్రం|naalai|maalai") and not has(t, STRONG_RTO)):
        return False
    if has(t, r"cancel\s+(mat|nahi|na)\b|(don'?t|do not)\s+(cancel|return)|रद्द (मत|न)|ரத்து செய்யாதீர்"):
        return False
    return has(t, r"never ordered|not ordered|didn'?t order|order\s+(kiya|kia)\s+(hi\s+)?nahi|order\s+hi\s+nahi|order\s+nahi\s+(kiya|kia)|cancel|"
                  r"(don'?t|do not) want|not interested|return (it|the order|kar)|send it back|"
                  r"(nahi|nhi) (chahiye|chaiye|chahie|lena)|lena( hi)? nahi|wapas (le|bhej|kar)|"
                  r"नहीं (चाहिए|लेना)|वापस (ले|भेज|कर)|ऑर्डर नहीं|रद्द|"
                  r"வேண்டாம்|ரத்து|ஆர்டர் செய்யவில்லை|திருப்பி அனுப்ப|ఆర్డర్ (వద్దు|రద్దు)|రద్దు చేయ|తిరిగి పంప|ఆర్డర్ చేయలేదు|నాకు వద్దు|అక్కర్లేదు")


def asks_hours(t):
    return has(t, r"till when|until when|service (time|hours)|\btimings?\b|kab tak|kitne baje tak|time duration|working hours|business hours")


def wants_prepaid(t):
    if has(t, r"(online|upi|prepaid|card)\s+(nahi|nahin|mat|na)\b|\bnot\s+(pay\s+)?(online|upi)|(don'?t|won'?t|will not)\s+(want\s+to\s+)?pay\s+online"):
        return False
    return has(t, r"online|\bupi\b|prepaid|pay now|payment link|g\s?pay|google pay|phone\s?pe|paytm|"
                  r"card se|by card|ऑनलाइन|ஆன்லைன்|ஆன்லைன|ఆన్\u200c?లైన్")


NUMBERS = {"1": 1, "2": 2, "3": 3, "4": 4, "5": 5, "6": 6, "7": 7, "one": 1, "two": 2, "three": 3,
           "ek": 1, "do": 2, "teen": 3, "char": 4, "एक": 1, "दो": 2, "तीन": 3}

WEEKDAYS = [r"monday|\bmon\b|so?m[wv]aa?r|सोमवार|திங்கள்|திங்கட்கிழமை|సోమవారం", r"tuesday|\btue?s?\b|mangal ?[wv]aa?r|मंगलवार|செவ்வாய்|మంగళవారం",
            r"wednesday|\bwed\b|budh ?[wv]aa?r|बुधवार|புதன்|బుధవారం", r"thursday|\bthu(?:rs?)?\b|\bthr\b|guru ?[wv]aa?r|veer ?[wv]aa?r|गुरुवार|வியாழன்|గురువారం",
            r"friday|\bfri\b|shukra ?[wv]aa?r|शुक्रवार|வெள்ளி|శుక్రవారం", r"saturday|\bsat\b|shani ?[wv]aa?r|शनिवार|சனி|శనివారం",
            r"\bsunday\b|\bsun\b|ravivar|रविवार|ஞாயிறு|ఆదివారం"]

FULL_DAYS = ["monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday"]

NEGATED = (r"\bnot\s+(today|tomorrow)\b|\b(aaj|kal|parso|today|tomorrow)\s+(nahi|nahin|nhi|nhin|mat)\b|"
           r"(आज|कल|परसों)\s+नहीं|(ఈ ?రోజు|రేపు|ఎల్లుండి)\s+(వద్దు|కాదు|వీలుకాదు)")


SLOT_CANCEL = (r"cancel\s+(the\s+|that\s+|this\s+)?(morning|afternoon|evening|today|tomorrow|slot|time)|"
               r"(slot|time|booking)\s+cancel|(morning|afternoon|evening)\s+slot\s+(cancel|nahi|not)")

UNAVAILABLE = (r"(out of town|out of station|outstation|away|travell?ing|not (here|home|at home|available)|busy|bahar|bahaar|ooru)\s+"
               r"(till|until|upto|up to|tak|se)\s+\w+|\w+\s+tak\s+(bahar|bahaar|out|away|busy|nahi|nhi)")

NEGATED_PHRASE = (r"stop\s+(sending|bringing|delivering|coming)\s+(it\s+)?(in|on|at)\s+(the\s+)?(morning|afternoon|evening|night)|"
                  r"(don'?t|do not|dont)\s+(disturb|call|message|msg|text|ring)\s+(me\s+)?(in|on|at|during|before|after)\s+(the\s+)?(morning|afternoon|evening|night)|"
                  r"(don'?t|do not|dont|never)\s+(come|deliver|send|bring|arrive|ship)\w*\s+(it\s+)?(on\s+|in\s+|at\s+)?(the\s+)?"
                  r"(day after tomorrow|tomorrow|today|morning|afternoon|evening)(\s+(morning|afternoon|evening))?|"
                  r"(don'?t|do not|dont)\s+want\s+(it\s+)?(in|on|at)\s+(the\s+)?(morning|afternoon|evening|tomorrow|today)|"
                  r"\bnot\s+(in\s+)?(the\s+)?(morning|afternoon|evening)\b|"
                  r"(morning|afternoon|evening|subah|dopahar|shaam|sham|सुबह|दोपहर|शाम)\s+(me|mein|ko|में)?\s*(nahi|nhi|nahin|mat|na|नहीं)\b|"
                  r"(kal|aaj|parso)\s+(mat|na)\s+(aana|aao|bhejna|bhejo|aaiye)|(कल|आज)\s+मत\s+(आना|आओ)|"
                  + SLOT_CANCEL + "|" + UNAVAILABLE)


_D = (r"(?:day after tomorrow|tomorrow|today|tmrw|kal|aaj|parso|morning|afternoon|evening|subah|shaam|sham|dopahar|"
      r"monday|tuesday|wednesday|thursday|friday|saturday|\d{1,2}(?:st|nd|rd|th))")
_NEG_AFTER = (r"(?:i\s+am\s+|i'?m\s+|main\s+|is\s+|will\s+be\s+|would\s+be\s+)?(?:not\s+(?:possible|available|free|ok|okay|good|fine|suitable|convenient|home|at\s+home|here)|(?:does|will|would)\s*n'?o?t\s+work|cannot|can'?t|won'?t|"
              r"nahi\s+(?:chalega|hoga|ho\s+payega|ho\s+paayega|aa\s+sakta|ho\s+sakta|milunga|rahunga)|nhi\s+(?:chalega|hoga)|mushkil|bahar|out\s+of\s+station|busy)")
NEGATED_PHRASE += (r"|\b" + _D + r"(?:\s+" + _D + r"){0,2}\s+" + _NEG_AFTER +
                   r"|(?:not\s+(?:at\s+)?(?:home|here|available|free)|out\s+of\s+station|busy|bahar\s+(?:hu|hoon|hun|hai)?|can'?t\s+(?:do|make\s+it))\s+"
                   r"(?:on\s+|in\s+|at\s+)?(?:the\s+)?" + _D + r"(?:\s+" + _D + r")?")


def clean(t):
    """The message with the things the customer said NO to taken out, so we never book what they refused."""
    return re.sub(NEGATED, " ", re.sub(NEGATED_PHRASE, " ", t, flags=re.I), flags=re.I)


def refused_slot(t):
    return has(t, NEGATED_PHRASE) and clean(t) != t


def day_offset(t, today):
    """Days from today (may be more than 3; the agent rejects those). None if no day."""
    t = clean(t)                                       # "kal nahi, parso" means parso
    if has(t, r"next week|agle (hafte|week)|अगले हफ्ते|அடுத்த வாரம்|వచ్చే వారం"):
        return 7
    count = re.search(r"(?<!\w)(\d|one|two|three|ek|do|teen|char|एक|दो|तीन)\s*"
                      r"(din|days?|दिन)\s*(baad|bad|later|बाद)", t, re.I) or \
        re.search(r"\b(?:in|after)\s+(\d|one|two|three)\s+(days?)\b", t, re.I)
    if count:
        word = count.group(1).lower()
        return NUMBERS[word] if word in NUMBERS else int(word)        # "in 8 days" is 8: the agent says that is too far
    if len(t) < 40 and not re.search(r"\d{6}", t):          # not an address: it has no pincode and is short
        found = re.search(r"(?<!\d)(\d{1,2})[/.-](\d{1,2})(?:[/.-](\d{2,4}))?(?!\d)", t)
        if found:
            d, m, y = int(found.group(1)), int(found.group(2)), found.group(3)
            year = (int(y) + 2000 if y and len(y) == 2 else int(y)) if y else today.year
            try:
                target = date(year, m, d)
                if not y and target < today:
                    target = date(year + 1, m, d)
                return (target - today).days if target >= today else 99
            except ValueError:
                pass
        ko = re.search(r"(?<!\d)(\d{1,2})\s*(?:st|nd|rd|th)?\s*ko\b|\bon\s+(\d{1,2})(?:st|nd|rd|th)\b", t, re.I)
        if ko:
            wanted = int(ko.group(1) or ko.group(2))
            for ahead in range(0, 32):
                if (today + timedelta(days=ahead)).day == wanted:
                    return ahead
    # A date of the month needs a clear marker, so "2nd Cross" in an address is not a date.
    dated = re.search(r"(\d{1,2})\s*(?:st|nd|rd|th)?\s*(?:tarikh|tareekh|तारीख|தேதி|తేదీ|dec\b|december|jan\b|january)", t, re.I) \
        or re.search(r"\b(?:on the|dec|december|jan|january)\s+(\d{1,2})(?:st|nd|rd|th)?\b", t, re.I)
    if dated:
        wanted = int(dated.group(1))
        for ahead in range(0, 32):
            if (today + timedelta(days=ahead)).day == wanted:
                return ahead
    if has(t, r"day after tomorrow|\bparso|परसों|நாளை மறுநாள்|ఎల్లుండి"):
        return 2
    if has(t, r"tomorrow|\btmrw\b|\bka+l\b|कल|நாளை|రేపు|\bn[ae]+l+ai\w*"):
        return 1
    if has(t, r"\btoday\b|\baaj\b|आज|இன்று|ఈ ?రోజు|ఇవాళ|\b(inniku|innaiku|indru|inru)\b"):
        return 0
    for number, pattern in enumerate(WEEKDAYS):
        if has(t, pattern):
            return (number - today.weekday()) % 7
    for word in re.findall(r"[a-z]{6,}", t.lower()):         # typos like "thurdsday", "thrusday"
        close = get_close_matches(word, FULL_DAYS, n=1, cutoff=0.75)
        if close:
            return (FULL_DAYS.index(close[0]) - today.weekday()) % 7
    return None


SLOT_WORDS = {"morning": "morning", "afternoon": "afternoon", "evening": "evening", "subah": "morning",
              "dopahar": "afternoon", "shaam": "evening", "sham": "evening"}


NOT_SLOTS = {"scam", "same", "some", "came", "game", "name", "time", "shame", "seem", "term", "team", "them"}


def slot(t):
    t = clean(t)
    for name, pattern in [("morning", r"morning|\bmorn\b|\bsubah|सुबह|காலை|ఉదయం|\bk[ae]+l?ai\b|\bkalai\b"),
                          ("afternoon", r"afternoon|(after|ke baad)\s*lunch|lunch\s+ke\s+baad|\bnoon\b|\bd[ou]p[ae]har|दोपहर|மதியம்|మధ్యాహ్నం|\bm[ae]dh?iy?am\b|\bmathiyam\b"),
                          ("evening", r"evening|\beve\b|\bsh?aa?m\b|\braat\b|\bnight\b|शाम|மாலை|సాయంత్రం|రాత్రి|\bm[ae]+l?ai\b|\bmaalai\b")]:
        if has(t, pattern):
            return name
    clock = re.search(r"\b(\d{1,2})\s*(am|pm|baje|बजे)", t, re.I)
    if clock:
        hour, unit = int(clock.group(1)) % 12, clock.group(2).lower()
        if unit == "am" or (unit != "pm" and 8 <= int(clock.group(1)) <= 11):
            return "morning"
        return "afternoon" if hour < 4 else "evening"
    for word in re.findall(r"[a-z]{4,}", t.lower()):          # typos like "even", "mornin", "evning"
        if word in NOT_SLOTS:
            continue
        close = get_close_matches(word, SLOT_WORDS, n=1, cutoff=0.72)
        if close:
            return SLOT_WORDS[close[0]]
    return None


NO_WORDS = r"(?:no|nope|nah+|nahi|nahin|nhi|nhin|not|don'?t|dont|never|cancel|mat|galat|wrong|venam|venaam|vendam|vendaam|illai|illa|"\
           r"नहीं|मत|गलत|இல்லை|வேண்டாம்|வேணாம்|இல்ல|కాదు|వద్దు|లేదు|తప్పు)"


NOT_A_NO = r"\bno (problem|worries|issue|prob)\b|\bwhy not\b|\b(problem|dikkat) nahi\b|\bnot a problem\b|\bkoi (problem|dikkat) nahi\b"


def is_no(t):
    """Any refusal anywhere in the message. Wider than yes on purpose: when unsure, do not book."""
    t = re.sub(NOT_A_NO, " ", t, flags=re.I)             # "no problem", "why not": not a refusal (and not a yes either)
    if has(t, NEGATED) or has(t, r"(?<![\w])" + NO_WORDS + r"(?![\w])") or has(
            t, r"rehne\s+d[eo]|chho?d(o|\s+do)\b|leave it|forget it|\bskip\b|let it be|zaroorat nahi|^\W*(n|na)\W*$|^\W*na\s|(sahi|theek|thik)\s+nahi|सही नहीं|ठीक नहीं|சரியில்லை|సరికాదు|సరిగా లేదు|\bna\b\s*$"):
        return True
    return False


YES_WORDS = {"yes", "yeah", "yep", "yup", "yea", "ya", "y", "yaa", "sure", "ok", "okay", "oky", "k", "kk", "haan", "han", "ha", "haa",
             "haanji", "hanji", "hn", "ji", "jee", "sahi", "theek", "thik", "bilkul", "confirm", "confirmed", "correct", "right",
             "done", "kar", "karo", "kardo", "do", "chalega", "chalo", "chalegi", "go", "ahead", "you", "got", "it", "please", "pls", "plz",
             "bhai", "bhaiya", "sir", "madam", "mam", "maam", "bro", "hai", "he", "that", "thats", "that's", "is", "fine", "perfect", "great",
             "good", "alright", "absolutely", "definitely", "of", "course", "sounds", "works", "its", "it's", "bhi", "ye", "yeh", "yehi",
             "wahi", "same", "dijiye", "kijiye", "please", "sab", "aamam", "aama", "aam", "ama", "seri", "sari", "seringa", "saringa", "ok", "okk",
             "ohh", "avunu", "sare", "alage", "thank", "thanks", "thankyou", "for", "me", "works", "ஆமாங்க", "ஆமாம்ங்க", "i", "agree", "agreed", "ofcourse", "okie", "yas", "thing",
             "हाँ", "हां", "हा", "जी", "ठीक", "है", "सही", "बिल्कुल", "बिलकुल", "कर", "दो", "करो", "ओके", "चलेगा", "भैया", "भाई",
             "ஆம்", "ஆமாம்", "சரி", "சரிங்க", "ஓகே", "ஆமா", "சரியா",
             "అవును", "ఔను", "సరే", "అలాగే", "ఓకే", "సరి"}
WEAK_YES = {"ok", "okay", "oky", "k", "kk", "okk", "okie", "fine", "alright", "good", "great", "perfect", "hmm", "ohh", "sir", "madam",
            "mam", "maam", "bhai", "bhaiya", "bro", "please", "pls", "plz", "i", "it", "that", "is", "thats", "that's", "its", "it's"}
YES_WORDS.discard("சரியா")                   # "சரியா?" is a question, not an answer


def is_yes(t):
    """Yes only when EVERY word is an agreeing word. "yes but cancel it", "ok what is the price" and "ji, aap kaun?" are not yes."""
    if "?" in t or "？" in t or is_no(t) or re.search(r"[\U0001F300-\U0001FAFF\u2600-\u27BF]", re.sub(r"[👍👌✅🙏]", "", t)):
        return False                 # a question, a refusal, or an emoji that is not a yes (👎 😡 🙄 😂)
    words = re.sub(r"[^\w\u0900-\u0DFF'’]+", " ", re.sub(r"[👍👌✅🙏]", " yes ", t.lower())).split()
    if not words or len(words) > 6 or (len(words) > 1 and set(words) <= {"ha", "haha", "hehe", "lol"}):
        return False                 # "ha ha ha" is a laugh, not a yes
    if any(w in ("thank", "thanks", "thankyou") for w in words) and all(w in WEAK_YES or w in ("thank", "thanks", "thankyou", "you") for w in words):
        return False                 # "ok thanks", "fine thanks": polite, not a clear yes. "yes thanks" is.
    if not all(w in YES_WORDS or re.fullmatch(r"y+e+s+|o+k+a*y*|ha+n+|ha+|ye+a*h*|ya+", w) for w in words):
        return False
    return not all(w in ("it", "is", "that", "that's", "thats", "its", "it's", "of", "you", "he", "hai", "please", "pls", "plz",
                         "sir", "madam", "mam", "maam", "bhai", "bhaiya", "bro", "bhi", "sab", "kar", "jee", "i", "thing", "same", "of", "thank", "thanks",
                         "thankyou", "for", "me", "works") for w in words)


def pincode(t):
    """Returns (digits, is_well_formed)."""
    found = re.findall(r"(?<!\d)\d{5,7}(?!\d)", t)
    if not found:
        return None, False
    return found[-1], len(found[-1]) == 6 and found[-1][0] != "0"


ADDRESS_WORDS = r"\b(road|rd|nagar|colony|street|lane|sector|niwas|nivas|apartments?|society|chowk|gali|marg|market|bazaar|bazar|village|vihar|enclave|extension|layout|cross|main|block|phase|mohalla|ward|tower|residency|heights|villa)\b"
LANDMARK = r"(?:\bnear\b|\bnearby\b|\blandmark\b|\bopposite\b|\bopp\b\.?|\bbeside\b|\bbehind\b|\bnext to\b)"


def address(t):
    """Pull line1 and landmark out of a free-text address."""
    t = re.split(r"address\s*:", t, flags=re.I)[-1]       # "Full address: ..." starts here
    start = re.search(r"\b(flat|house|plot|door|shop|room|h\.?\s?no)\b|\b[A-Z]-?\d+|\b\d{1,4}[,/ ]", t, re.I)
    if start:
        t = t[start.start():]
    elif not has(t, ADDRESS_WORDS):          # no house number and no street word: not an address
        return {}
    line, landmark = [], None
    for part in t.split(","):
        part = re.sub(r"(?<!\d)\d{6}(?!\d)", "", part).strip(" .।-")        # the pincode is kept separately
        if not part:
            continue
        found = re.search(r"(.*?)\s*" + LANDMARK + r"\s+(.+)", part, re.I) \
            or re.search(r"()(.+?)\s*(?:ke paas|के पास|அருகில்|దగ్గర|సమీపంలో|పక్కన)", part, re.I)
        if found and not landmark:
            before, landmark = found.group(1).strip(" ."), found.group(2).strip()
            if before:
                line.append(before)          # "14 Gandhi Road near SBI bank": the house part is line 1
        elif re.search(r"pin\s?code|\bpin\b|पिनकोड|பின்கோடு|పిన్|^\d{5,7}\b", part, re.I):
            continue
        else:
            line.append(part)
    result = {"line1": ", ".join(line)}
    if landmark:
        result["landmark"] = landmark
    return result


def wants_repeat(t):
    return len(t.split()) <= 5 and has(t, r"\brepeat\b|say (that |it )?again|once more|dobara|dubara|phir se (bolo|batao|bhejo)|fir se (bolo|batao)|दोबारा|दुबारा|फिर से (बोल|बता)|மீண்டும் (சொல்|கூறு)|మళ్ళీ చెప్పు|మళ్లీ చెప్పు|మరోసారి")


def asks_status(t):
    return has(t, r"\bkab\b.*(aa|ayeg|aayeg|milega|tak|pahunch)|when (will|is|does|can)|\bstatus\b|where is my|\bkahan\b|\bkaha (hai|h|pe|par)\b|\bkidhar\b|"
                  r"\b(order|delivery|parcel|saman)\b.*\b(picked|pickup|dispatch\w*|shipped|out for delivery|hua|hui|hogaya|ho gaya|aaya|pahuncha)\b|"
                  r"कब (आ|तक|मिल|पहुँच)|ऑर्डर.*(हुआ|हुई|कहाँ|कहां|स्टेटस|पिक)|स्टेटस|कहाँ|कहां|எப்போது|நிலை|எங்கே|ఎప్పుడు|స్థితి|స్టేటస్|ఎక్కడ")


def is_thanks_bye(t):
    """"ok", "thanks", "bye", "got it": the customer is closing the chat, not asking for anything."""
    return (len(t.split()) <= 6 and "?" not in t and not re.search(r"\d", t) and has(
        t, r"\b(thanks|thank you|thank u|thx|ty|ok|okay|k|got it|noted|bye|goodbye|good night|take care|cool|great|nice|fine|alright|"
           r"shukriya|dhanyavaad|dhanyawad|accha|acha|theek hai|thik hai|shukria)\b|धन्यवाद|शुक्रिया|ठीक है|अच्छा|நன்றி|சரி|ధన్యవాదాలు|థాంక్స్|సరే|బై|ఓకే"))


def is_greeting(t):
    return len(t.split()) <= 3 and has(t, r"^\W*(hi+|hello+|hey+|hola|namaste|namaskar|vanakkam|good (morning|afternoon|evening))\b|^\W*(नमस्ते|नमस्कार|வணக்கம்|నమస్తే|హలో)")


def wants_person(t):
    return has(t, r"\b(scam|fraud|fake)\b.*\?|\bis (this|it) (real|genuine|legit)\b|\bwho are you\b|\baap kaun\b|"
                  r"\b(human|real person|live agent|an agent|executive|manager|customer care|customer support|support team|your team|the team)\b|"
                  r"insaan|kisi se baat|banda|team se baat|"
                  r"इंसान|ह्यूमन|कस्टमर केयर|टीम से बात|மனிதர்|మనిషి|మనుషులు|కస్టమర్ కేర్|మీ బృందం|ఏజెంట్")
