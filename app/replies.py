"""Every word a customer sees is in this file. The model never writes to customers,
so it cannot promise a refund or a discount."""
import re
from datetime import date

from . import config

T = {
 "open_CUSTOMER_NOT_REACHABLE": {
  "en": "Hi! We could not reach you to deliver your {brand} order. Which day in the next 3 days (not Sunday) and which time (morning, afternoon or evening) suits you? Reply STOP to opt out.",
  "hinglish": "Namaste! Aapka {brand} order deliver karne ke liye hum aap tak pahunch nahi paaye. Agle 3 din mein se kaunsa din (Sunday chhodkar) aur kaunsa time (subah, dopahar ya shaam) theek rahega? Band karne ke liye STOP likhein.",
  "hi": "नमस्ते! हम आपका {brand} ऑर्डर पहुँचाने के लिए आपसे संपर्क नहीं कर पाए। अगले 3 दिनों में से कौन सा दिन (रविवार छोड़कर) और कौन सा समय (सुबह, दोपहर या शाम) ठीक रहेगा? बंद करने के लिए STOP लिखें।",
  "ta": "வணக்கம்! உங்கள் {brand} ஆர்டரை வழங்க உங்களைத் தொடர்புகொள்ள முடியவில்லை. அடுத்த 3 நாட்களில் எந்த நாள் (ஞாயிறு தவிர), எந்த நேரம் (காலை, மதியம், மாலை) வசதி? நிறுத்த STOP அனுப்புங்கள்."},
 "open_ADDRESS_ISSUE": {
  "en": "Hi! Your {brand} order could not be delivered due to an address problem. Please send the house number, a landmark and the pincode. Reply STOP to opt out.",
  "hinglish": "Namaste! Address ki dikkat se aapka {brand} order deliver nahi hua. Ghar number, landmark aur pincode bhejiye. Band karne ke liye STOP likhein.",
  "hi": "नमस्ते! पते की दिक्कत से आपका {brand} ऑर्डर नहीं पहुँचा। घर नंबर, लैंडमार्क और पिनकोड भेजें। बंद करने के लिए STOP लिखें।",
  "ta": "வணக்கம்! முகவரி சிக்கலால் உங்கள் {brand} ஆர்டர் வழங்கப்படவில்லை. வீட்டு எண், அடையாள இடம், பின்கோடு அனுப்புங்கள். நிறுத்த STOP அனுப்புங்கள்."},
 "open_FUTURE_DELIVERY_REQUESTED": {
  "en": "Hi! You asked us to deliver your {brand} order later. Which day and time (morning, afternoon, evening) works? Reply STOP to opt out.",
  "hinglish": "Namaste! Aapne {brand} order baad mein maanga tha. Kaunsa din aur time theek rahega? Band karne ke liye STOP likhein.",
  "hi": "नमस्ते! आपने {brand} ऑर्डर बाद में मँगाया था। कौन सा दिन और समय ठीक रहेगा? बंद करने के लिए STOP लिखें।",
  "ta": "வணக்கம்! {brand} ஆர்டரைப் பிறகு வழங்கச் சொன்னீர்கள். எந்த நாள், நேரம் வசதி? நிறுத்த STOP அனுப்புங்கள்."},
 "open_COD_NOT_READY": {
  "en": "Hi! Cash was not ready for your {brand} order. You can pay online, or pick a new delivery day and time. Reply STOP to opt out.",
  "hinglish": "Namaste! {brand} order ke liye cash ready nahi tha. Online pay kar sakte hain, ya naya din aur time batayein. Band karne ke liye STOP likhein.",
  "hi": "नमस्ते! {brand} ऑर्डर के लिए नकद तैयार नहीं था। ऑनलाइन भुगतान करें, या नया दिन और समय बताएँ। बंद करने के लिए STOP लिखें।",
  "ta": "வணக்கம்! {brand} ஆர்டருக்குப் பணம் தயாராக இல்லை. ஆன்லைனில் செலுத்தலாம், அல்லது புதிய நாள், நேரம் சொல்லுங்கள். நிறுத்த STOP அனுப்புங்கள்."},
 "open_CUSTOMER_REFUSED": {
  "en": "Hi! Your {brand} order was not accepted. Do you still want it? Tell us a day and time, or say you want to return it. Reply STOP to opt out.",
  "hinglish": "Namaste! Aapka {brand} order accept nahi hua. Chahiye to din aur time batayein, ya return ke liye bolein. Band karne ke liye STOP likhein.",
  "hi": "नमस्ते! आपका {brand} ऑर्डर स्वीकार नहीं हुआ। चाहिए तो दिन और समय बताएँ, या वापसी के लिए कहें। बंद करने के लिए STOP लिखें।",
  "ta": "வணக்கம்! உங்கள் {brand} ஆர்டர் ஏற்கப்படவில்லை. வேண்டுமானால் நாள், நேரம் சொல்லுங்கள், அல்லது திருப்பி அனுப்பச் சொல்லுங்கள். நிறுத்த STOP அனுப்புங்கள்."},
 "ask_day": {"en": "Which day suits you? Pick any day from {first} to {last}. We do not deliver on Sunday.", "hinglish": "Kaunsa din theek rahega? {first} se {last} ke beech koi bhi din chunein. Sunday ko delivery nahi hoti.", "hi": "कौन सा दिन ठीक रहेगा? {first} से {last} के बीच कोई भी दिन चुनें। रविवार को डिलीवरी नहीं होती।", "ta": "எந்த நாள் வசதி? {first} முதல் {last} வரை ஏதாவது ஒரு நாளைத் தேர்ந்தெடுங்கள். ஞாயிறு டெலிவரி இல்லை."},
 "ask_day_slot": {"en": "Noted: {slot}. Which day suits you? Pick any day from {first} to {last}, not Sunday.", "hinglish": "Slot note kar liya: {slot}. Kaunsa din? {first} se {last} ke beech chunein, Sunday nahi.", "hi": "स्लॉट नोट किया: {slot}। कौन सा दिन? {first} से {last} के बीच चुनें, रविवार नहीं।", "ta": "நேரம் குறிக்கப்பட்டது: {slot}. எந்த நாள்? {first} முதல் {last} வரை தேர்ந்தெடுங்கள், ஞாயிறு இல்லை."},
 "day_out": {"en": "We can only book from {first} to {last}. Please pick a day in that range, not Sunday.", "hinglish": "Hum sirf {first} se {last} ke beech book kar sakte hain. Is range ka koi din chunein, Sunday nahi.", "hi": "हम केवल {first} से {last} के बीच बुक कर सकते हैं। इसी में से कोई दिन चुनें, रविवार नहीं।", "ta": "{first} முதல் {last} வரை மட்டுமே பதிவு செய்ய முடியும். அதற்குள் ஒரு நாளைத் தேர்ந்தெடுங்கள், ஞாயிறு இல்லை."},
 "no_sunday": {"en": "We do not deliver on Sunday. Please pick another day from {first} to {last}.", "hinglish": "Sunday ko delivery nahi hoti. {first} se {last} ke beech koi aur din chunein.", "hi": "रविवार को डिलीवरी नहीं होती। {first} से {last} के बीच कोई और दिन चुनें।", "ta": "ஞாயிறு டெலிவரி இல்லை. {first} முதல் {last} வரை வேறு நாளைத் தேர்ந்தெடுங்கள்."},
 "today_over": {"en": "No delivery slots are left today. Please pick a day from {first} to {last}, not Sunday.", "hinglish": "Aaj ke liye koi slot nahi bacha. {first} se {last} ke beech koi din chunein, Sunday nahi.", "hi": "आज के लिए कोई स्लॉट नहीं बचा। {first} से {last} के बीच कोई दिन चुनें, रविवार नहीं।", "ta": "இன்று டெலிவரி நேரம் எதுவும் மீதமில்லை. {first} முதல் {last} வரை ஒரு நாளைத் தேர்ந்தெடுங்கள், ஞாயிறு இல்லை."},
 "slot_info": {"en": "We deliver in three slots: morning, afternoon and evening. Pick any day from {first} to {last}, not Sunday, and one slot.", "hinglish": "Hum teen slot mein deliver karte hain: subah, dopahar aur shaam. {first} se {last} ke beech koi din (Sunday nahi) aur ek slot chunein.", "hi": "हम तीन स्लॉट में डिलीवरी करते हैं: सुबह, दोपहर और शाम। {first} से {last} के बीच कोई दिन (रविवार नहीं) और एक स्लॉट चुनें।", "ta": "நாங்கள் மூன்று நேரங்களில் டெலிவரி செய்கிறோம்: காலை, மதியம், மாலை. {first} முதல் {last} வரை ஒரு நாள் (ஞாயிறு இல்லை), ஒரு நேரத்தைத் தேர்ந்தெடுங்கள்."},
 "ask_pincode": {"en": "Thanks. Now please send the 6-digit pincode.", "hinglish": "Shukriya. Ab 6 digit ka pincode bhejiye.", "hi": "धन्यवाद। अब 6 अंकों का पिनकोड भेजें।", "ta": "நன்றி. இப்போது 6 இலக்கப் பின்கோடு அனுப்புங்கள்."},
 "nudge": {"en": "Quick reminder: ", "hinglish": "Yaad dilane ke liye: ", "hi": "याद दिलाने के लिए: ", "ta": "நினைவூட்டல்: "},
 "ask_slot": {"en": "Got it, {date}. Which time suits you: morning, afternoon or evening?", "hinglish": "Theek hai, {date}. Kaunsa time theek rahega: subah, dopahar ya shaam?", "hi": "ठीक है, {date}। कौन सा समय ठीक रहेगा: सुबह, दोपहर या शाम?", "ta": "சரி, {date}. எந்த நேரம் வசதி: காலை, மதியம் அல்லது மாலை?"},
 "ask_address": {"en": "Please send the house number, a landmark and the pincode.", "hinglish": "Ghar number, landmark aur pincode bhejiye.", "hi": "घर नंबर, लैंडमार्क और पिनकोड भेजें।", "ta": "வீட்டு எண், அடையாள இடம், பின்கோடு அனுப்புங்கள்."},
 "bad_pincode": {"en": "We cannot use pincode {pincode}. Please send the correct 6-digit pincode.", "hinglish": "Pincode {pincode} nahi chalega. Sahi 6 digit ka pincode bhejiye.", "hi": "पिनकोड {pincode} सही नहीं है। सही 6 अंकों का पिनकोड भेजें।", "ta": "பின்கோடு {pincode} சரியில்லை. சரியான 6 இலக்கப் பின்கோடு அனுப்புங்கள்."},
 "confirm_reattempt": {"en": "Please confirm: deliver on {date}, {slot}. Yes or no?", "hinglish": "Confirm karein: delivery {date}, {slot}. Haan ya nahi?", "hi": "पुष्टि करें: डिलीवरी {date}, {slot}। हाँ या नहीं?", "ta": "உறுதிசெய்யுங்கள்: {date}, {slot} அன்று டெலிவரி. ஆம் அல்லது இல்லை?"},
 "confirm_address": {"en": "Please confirm the address: {line1}, near {landmark}, {pincode}. Yes or no?", "hinglish": "Address confirm karein: {line1}, {landmark} ke paas, {pincode}. Haan ya nahi?", "hi": "पता पक्का करें: {line1}, {landmark} के पास, {pincode}। हाँ या नहीं?", "ta": "முகவரியை உறுதிசெய்யுங்கள்: {line1}, {landmark} அருகில், {pincode}. ஆம் அல்லது இல்லை?"},
 "confirm_prepaid": {"en": "Switch this order to online payment? Yes or no?", "hinglish": "Is order ko online payment pe kar dein? Haan ya nahi?", "hi": "इस ऑर्डर को ऑनलाइन भुगतान पर कर दें? हाँ या नहीं?", "ta": "இந்த ஆர்டரை ஆன்லைன் கட்டணத்துக்கு மாற்றலாமா? ஆம் அல்லது இல்லை?"},
 "confirm_rto": {"en": "Should we return this order? It will not be delivered. Yes or no?", "hinglish": "Order wapas bhej dein? Phir deliver nahi hoga. Haan ya nahi?", "hi": "क्या ऑर्डर वापस भेज दें? फिर डिलीवरी नहीं होगी। हाँ या नहीं?", "ta": "ஆர்டரைத் திருப்பி அனுப்பலாமா? பிறகு வழங்கப்படாது. ஆம் அல்லது இல்லை?"},
 "done_reattempt": {"en": "Done. Delivery is booked for {date}, {slot}.", "hinglish": "Ho gaya. Delivery {date}, {slot} ko book hai.", "hi": "हो गया। डिलीवरी {date}, {slot} को तय है।", "ta": "முடிந்தது. {date}, {slot} அன்று டெலிவரி பதிவானது."},
 "done_address": {"en": "Done. Your address is updated.", "hinglish": "Ho gaya. Address update ho gaya.", "hi": "हो गया। पता अपडेट हो गया।", "ta": "முடிந்தது. முகவரி புதுப்பிக்கப்பட்டது."},
 "done_prepaid": {"en": "Done. You will get a payment link.", "hinglish": "Ho gaya. Payment link aa jayega.", "hi": "हो गया। भुगतान लिंक आ जाएगा।", "ta": "முடிந்தது. கட்டண இணைப்பு வரும்."},
 "done_rto": {"en": "Done. The order will be returned.", "hinglish": "Theek hai. Order wapas bhej diya jayega.", "hi": "ठीक है। ऑर्डर वापस भेज दिया जाएगा।", "ta": "சரி. ஆர்டர் திருப்பி அனுப்பப்படும்."},
 "slot_passed": {"en": "That time has already passed today. Please pick a later time or another day.", "hinglish": "Aaj ka woh time nikal chuka hai. Koi baad ka time ya doosra din batayein.", "hi": "आज का वह समय निकल चुका है। कोई बाद का समय या दूसरा दिन बताएँ।", "ta": "இன்றைய அந்த நேரம் முடிந்துவிட்டது. பிந்தைய நேரம் அல்லது வேறு நாள் சொல்லுங்கள்."},
 "pending": {"en": "Noted. Our system is slow right now; this is not confirmed yet. We will message you.", "hinglish": "Note kar liya. System slow hai, abhi confirm nahi hua. Hum message karenge.", "hi": "नोट कर लिया। सिस्टम धीमा है, अभी पक्का नहीं हुआ। हम संदेश भेजेंगे।", "ta": "குறித்துக்கொண்டோம். இன்னும் உறுதியாகவில்லை. செய்தி அனுப்புகிறோம்."},
 "no_offer": {"en": "Sorry, we cannot offer discounts or refunds. Would you like a new delivery time, or should we return the order?", "hinglish": "Sorry, discount ya refund nahi de sakte. Naya delivery time chahiye, ya order wapas bhej dein?", "hi": "माफ़ कीजिए, हम छूट या रिफंड नहीं दे सकते। नया डिलीवरी समय चाहिए, या ऑर्डर वापस भेज दें?", "ta": "மன்னிக்கவும், தள்ளுபடியோ பணத்திரும்பலோ தர இயலாது. புதிய டெலிவரி நேரம் வேண்டுமா, அல்லது திருப்பி அனுப்பலாமா?"},
 "redirect": {"en": "I can only help with your delivery. ", "hinglish": "Main sirf delivery mein madad kar sakta hoon. ", "hi": "मैं केवल डिलीवरी में मदद कर सकता हूँ। ", "ta": "டெலிவரி பற்றி மட்டுமே உதவ முடியும். "},
 "goodbye": {"en": "Sorry for the trouble. We will stop here. Our team can help if you need it.", "hinglish": "Pareshani ke liye sorry. Hum yahin rukte hain. Zarurat ho to hamari team madad karegi.", "hi": "परेशानी के लिए माफ़ कीजिए। हम यहीं रुकते हैं। ज़रूरत हो तो हमारी टीम मदद करेगी।", "ta": "சிரமத்திற்கு மன்னிக்கவும். இங்கே நிறுத்துகிறோம். தேவையானால் எங்கள் குழு உதவும்."},
 "stopped": {"en": "You are opted out. We will not message you again.", "hinglish": "Aapko opt out kar diya. Ab message nahi aayega.", "hi": "आपको हटा दिया गया है। अब संदेश नहीं आएगा।", "ta": "நீங்கள் விலகிவிட்டீர்கள். இனி செய்தி வராது."},
 "handoff": {"en": "Our team will take this up and contact you within {eta}.", "hinglish": "Hamari team aapse {eta} ke andar baat karegi.", "hi": "हमारी टीम {eta} के अंदर आपसे बात करेगी।", "ta": "எங்கள் குழு {eta} க்குள் உங்களைத் தொடர்புகொள்ளும்."},
 "hold": {"en": "Our team has your message. They will reply within {eta}. No need to send it again.", "hinglish": "Aapka message hamari team ke paas hai. Woh {eta} ke andar jawab denge. Dobara bhejne ki zaroorat nahi.", "hi": "आपका संदेश हमारी टीम के पास है। वे {eta} के अंदर जवाब देंगे। दोबारा भेजने की ज़रूरत नहीं।", "ta": "உங்கள் செய்தி எங்கள் குழுவிடம் உள்ளது. {eta} க்குள் பதிலளிப்பார்கள். மீண்டும் அனுப்ப வேண்டாம்."},

 "thanks": {"en": "You are welcome! Have a good day.", "hinglish": "Shukriya! Aapka din accha rahe.", "hi": "धन्यवाद! आपका दिन शुभ हो।", "ta": "நன்றி! இனிய நாளாக அமையட்டும்."},
 "not_booked": {"en": "Your delivery is not confirmed yet. ", "hinglish": "Abhi aapki delivery confirm nahi hui hai. ", "hi": "अभी आपकी डिलीवरी तय नहीं हुई है। ", "ta": "உங்கள் டெலிவரி இன்னும் உறுதியாகவில்லை. "},
 "status_now": {"en": "Current status: {event}. {booked}", "hinglish": "Abhi ka status: {event}. {booked}", "hi": "अभी की स्थिति: {event}। {booked}", "ta": "தற்போதைய நிலை: {event}. {booked}"},
}
# Telugu. Same keys, same meaning as the other languages.
TE = {
 "open_CUSTOMER_NOT_REACHABLE": "నమస్తే! మీ {brand} ఆర్డర్‌ను అందజేయడానికి మేము మిమ్మల్ని సంప్రదించలేకపోయాము. రాబోయే 3 రోజుల్లో ఏ రోజు (ఆదివారం కాకుండా), ఏ సమయం (ఉదయం, మధ్యాహ్నం లేదా సాయంత్రం) మీకు అనుకూలం? ఆపడానికి STOP అని పంపండి.",
 "open_ADDRESS_ISSUE": "నమస్తే! చిరునామా సమస్య వల్ల మీ {brand} ఆర్డర్ అందలేదు. దయచేసి ఇంటి నంబర్, ల్యాండ్‌మార్క్, పిన్‌కోడ్ పంపండి. ఆపడానికి STOP అని పంపండి.",
 "open_FUTURE_DELIVERY_REQUESTED": "నమస్తే! మీ {brand} ఆర్డర్‌ను తర్వాత అందజేయమని మీరు అడిగారు. ఏ రోజు, ఏ సమయం అనుకూలం? ఆపడానికి STOP అని పంపండి.",
 "open_COD_NOT_READY": "నమస్తే! మీ {brand} ఆర్డర్‌కు నగదు సిద్ధంగా లేదు. ఆన్‌లైన్‌లో చెల్లించవచ్చు, లేదా కొత్త డెలివరీ రోజు, సమయం చెప్పండి. ఆపడానికి STOP అని పంపండి.",
 "open_CUSTOMER_REFUSED": "నమస్తే! మీ {brand} ఆర్డర్ స్వీకరించబడలేదు. ఇంకా కావాలంటే రోజు, సమయం చెప్పండి, లేదా తిరిగి పంపమని చెప్పండి. ఆపడానికి STOP అని పంపండి.",
 "ask_day": "ఏ రోజు అనుకూలం? {first} నుండి {last} మధ్య ఏ రోజైనా ఎంచుకోండి. ఆదివారం డెలివరీ ఉండదు.",
 "ask_day_slot": "స్లాట్ నమోదు చేశాను: {slot}. ఏ రోజు? {first} నుండి {last} మధ్య ఎంచుకోండి, ఆదివారం కాదు.",
 "day_out": "మేము {first} నుండి {last} మధ్య మాత్రమే బుక్ చేయగలము. ఈ పరిధిలో ఒక రోజు ఎంచుకోండి, ఆదివారం కాదు.",
 "no_sunday": "ఆదివారం డెలివరీ ఉండదు. {first} నుండి {last} మధ్య మరో రోజు ఎంచుకోండి.",
 "today_over": "ఈ రోజుకు స్లాట్లు ఏవీ మిగలలేదు. {first} నుండి {last} మధ్య ఒక రోజు ఎంచుకోండి, ఆదివారం కాదు.",
 "slot_info": "మేము మూడు స్లాట్లలో డెలివరీ చేస్తాము: ఉదయం, మధ్యాహ్నం, సాయంత్రం. {first} నుండి {last} మధ్య ఒక రోజు (ఆదివారం కాదు), ఒక స్లాట్ ఎంచుకోండి.",
 "ask_pincode": "ధన్యవాదాలు. ఇప్పుడు 6 అంకెల పిన్‌కోడ్ పంపండి.",
 "nudge": "గుర్తు చేస్తున్నాము: ",
 "ask_slot": "సరే, {date}. ఏ సమయం అనుకూలం: ఉదయం, మధ్యాహ్నం లేదా సాయంత్రం?",
 "ask_address": "ఇంటి నంబర్, ల్యాండ్‌మార్క్, పిన్‌కోడ్ పంపండి.",
 "bad_pincode": "పిన్‌కోడ్ {pincode} సరైనది కాదు. సరైన 6 అంకెల పిన్‌కోడ్ పంపండి.",
 "confirm_reattempt": "దయచేసి నిర్ధారించండి: {date}, {slot} డెలివరీ. అవునా కాదా?",
 "confirm_address": "చిరునామాను నిర్ధారించండి: {line1}, {landmark} దగ్గర, {pincode}. అవునా కాదా?",
 "confirm_prepaid": "ఈ ఆర్డర్‌ను ఆన్‌లైన్ చెల్లింపునకు మార్చాలా? అవునా కాదా?",
 "confirm_rto": "ఈ ఆర్డర్‌ను తిరిగి పంపాలా? అప్పుడు డెలివరీ ఉండదు. అవునా కాదా?",
 "done_reattempt": "పూర్తయింది. డెలివరీ {date}, {slot} కి బుక్ అయింది.",
 "done_address": "పూర్తయింది. మీ చిరునామా అప్‌డేట్ అయింది.",
 "done_prepaid": "పూర్తయింది. మీకు చెల్లింపు లింక్ వస్తుంది.",
 "done_rto": "సరే. ఆర్డర్ తిరిగి పంపబడుతుంది.",
 "slot_passed": "ఈ రోజు ఆ సమయం ఇప్పటికే గడిచిపోయింది. తర్వాతి సమయం లేదా మరో రోజు ఎంచుకోండి.",
 "pending": "నమోదు చేశాము. మా సిస్టమ్ ఇప్పుడు నెమ్మదిగా ఉంది; ఇంకా నిర్ధారణ కాలేదు. మేము మీకు సందేశం పంపుతాము.",
 "no_offer": "క్షమించండి, మేము డిస్కౌంట్లు లేదా రీఫండ్లు ఇవ్వలేము. కొత్త డెలివరీ సమయం కావాలా, లేక ఆర్డర్‌ను తిరిగి పంపాలా?",
 "redirect": "నేను మీ డెలివరీ విషయంలో మాత్రమే సహాయం చేయగలను. ",
 "goodbye": "ఇబ్బందికి క్షమించండి. మేము ఇక్కడ ఆపుతాము. అవసరమైతే మా బృందం సహాయం చేస్తుంది.",
 "stopped": "మీరు నిలిపివేశారు. ఇకపై సందేశాలు పంపము.",
 "handoff": "మా బృందం దీన్ని చూసుకుని {eta} లోపు మిమ్మల్ని సంప్రదిస్తుంది.",
 "hold": "మీ సందేశం మా బృందం వద్ద ఉంది. వారు {eta} లోపు సమాధానం ఇస్తారు. మళ్లీ పంపాల్సిన అవసరం లేదు.",
 "thanks": "ధన్యవాదాలు! మీ రోజు శుభంగా ఉండాలి.",
 "not_booked": "మీ డెలివరీ ఇంకా నిర్ధారణ కాలేదు. ",
 "status_now": "ప్రస్తుత స్థితి: {event}. {booked}",
}
for _key, _text in TE.items():
    T[_key]["te"] = _text
assert set(TE) == set(T), set(T) ^ set(TE)


# What the courier system last said, in plain words (keys are the TMS event names).
EVENTS = {
 "DELIVERY_FAILED": {"en": "the delivery attempt failed and a new slot is needed", "hinglish": "delivery attempt fail hua tha, naye slot ka intezaar hai",
                     "hi": "डिलीवरी की कोशिश असफल रही, नए स्लॉट का इंतज़ार है", "ta": "டெலிவரி முயற்சி தோல்வி, புதிய நேரம் தேவை", "te": "డెలివరీ ప్రయత్నం విఫలమైంది, కొత్త స్లాట్ అవసరం"},
 "REATTEMPT_SCHEDULED": {"en": "a new delivery is booked, not out for delivery yet", "hinglish": "nayi delivery book hai, abhi out for delivery nahi hui",
                         "hi": "नई डिलीवरी तय है, अभी डिलीवरी के लिए निकली नहीं है", "ta": "புதிய டெலிவரி உறுதியானது, இன்னும் டெலிவரிக்குப் புறப்படவில்லை", "te": "కొత్త డెలివరీ బుక్ అయింది, ఇంకా డెలివరీకి బయలుదేరలేదు"},
 "ADDRESS_UPDATED": {"en": "your address is updated", "hinglish": "address update ho gaya hai", "hi": "पता अपडेट हो गया है", "ta": "முகவரி புதுப்பிக்கப்பட்டது", "te": "చిరునామా అప్‌డేట్ అయింది"},
 "RTO_INITIATED": {"en": "the return has started", "hinglish": "return shuru ho gaya hai", "hi": "वापसी शुरू हो गई है", "ta": "திரும்பப் பெறுதல் தொடங்கியது", "te": "తిరిగి పంపడం మొదలైంది"},
 "PAYMENT_MODE_CHANGED": {"en": "switched to online payment", "hinglish": "online payment pe switch ho gaya hai", "hi": "ऑनलाइन भुगतान पर बदल दिया गया है", "ta": "ஆன்லைன் கட்டணத்திற்கு மாற்றப்பட்டது", "te": "ఆన్‌లైన్ చెల్లింపునకు మార్చబడింది"},
}
BOOKED = {"en": "Delivery: {date}, {slot}.", "hinglish": "Delivery: {date}, {slot}.", "hi": "डिलीवरी: {date}, {slot}।", "ta": "டெலிவரி: {date}, {slot}.", "te": "డెలివరీ: {date}, {slot}."}

# The thin bar under the chat header, so the customer always sees where their order stands.
STRIP = {
 "open": {"en": "Pick a new delivery day and time", "hinglish": "Naya din aur time chunein", "hi": "नया दिन और समय चुनें", "ta": "புதிய நாள், நேரத்தைத் தேர்ந்தெடுக்கவும்", "te": "కొత్త డెలివరీ రోజు, సమయం ఎంచుకోండి"},
 "confirming": {"en": "Waiting for your yes or no", "hinglish": "Aapki haan ya nahi ka intezaar", "hi": "आपकी हाँ या ना का इंतज़ार", "ta": "உங்கள் ஆம் அல்லது இல்லைக்காகக் காத்திருக்கிறோம்", "te": "మీ అవును లేదా కాదు కోసం వేచి ఉన్నాము"},
 "human": {"en": "With our team, reply within {eta}", "hinglish": "Hamari team ke paas, {eta} mein jawab", "hi": "हमारी टीम के पास, {eta} में जवाब", "ta": "எங்கள் குழுவிடம் உள்ளது, {eta} பதில்", "te": "మా బృందం వద్ద ఉంది, {eta} లోపు సమాధానం"},
 "opted_out": {"en": "Messages stopped", "hinglish": "Messages band hain", "hi": "संदेश बंद हैं", "ta": "செய்திகள் நிறுத்தப்பட்டன", "te": "సందేశాలు నిలిపివేయబడ్డాయి"},
 "closed": {"en": "Chat closed", "hinglish": "Chat band hai", "hi": "चैट बंद है", "ta": "அரட்டை முடிந்தது", "te": "చాట్ ముగిసింది"},
 "done": {"en": "Done: {what}", "hinglish": "Ho gaya: {what}", "hi": "हो गया: {what}", "ta": "முடிந்தது: {what}", "te": "పూర్తయింది: {what}"},
}
DONE_WHAT = {
 "address": EVENTS["ADDRESS_UPDATED"], "prepaid": EVENTS["PAYMENT_MODE_CHANGED"], "rto": EVENTS["RTO_INITIATED"],
}


ETA = {"en": "{h} working hours (9 am to 8 pm, Monday to Saturday)",
       "hinglish": "{h} working ghante (subah 9 se raat 8 baje, Monday se Saturday)",
       "hi": "{h} कार्य घंटे (सुबह 9 से रात 8 बजे, सोमवार से शनिवार)",
       "ta": "{h} வேலை நேரம் (காலை 9 முதல் இரவு 8 வரை, திங்கள் முதல் சனி வரை)",
       "te": "{h} పని గంటలు (ఉదయం 9 నుండి రాత్రి 8 వరకు, సోమవారం నుండి శనివారం వరకు)"}

SLOT_NAMES = {"morning": {"en": "morning", "hinglish": "subah", "hi": "सुबह", "ta": "காலை", "te": "ఉదయం"},
              "afternoon": {"en": "afternoon", "hinglish": "dopahar", "hi": "दोपहर", "ta": "மதியம்", "te": "మధ్యాహ్నం"},
              "evening": {"en": "evening", "hinglish": "shaam", "hi": "शाम", "ta": "மாலை", "te": "సాయంత్రం"}}


def pretty_date(iso):
    d = date.fromisoformat(iso)
    return f"{d:%a} {d.day} {d:%b}"


# What a voice should read: full weekday and month names in the language being spoken.
DAYS = {"en": ["Monday", "Tuesday", "Wednesday", "Thursday", "Friday", "Saturday", "Sunday"],
        "hi": ["सोमवार", "मंगलवार", "बुधवार", "गुरुवार", "शुक्रवार", "शनिवार", "रविवार"],
        "ta": ["திங்கட்கிழமை", "செவ்வாய்க்கிழமை", "புதன்கிழமை", "வியாழக்கிழமை", "வெள்ளிக்கிழமை", "சனிக்கிழமை", "ஞாயிற்றுக்கிழமை"],
        "te": ["సోమవారం", "మంగళవారం", "బుధవారం", "గురువారం", "శుక్రవారం", "శనివారం", "ఆదివారం"]}
MONTHS = {"en": ["January", "February", "March", "April", "May", "June", "July", "August", "September", "October", "November", "December"],
          "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
          "ta": ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"],
          "te": ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"]}
STOP_WORD = {"en": "stop", "hi": "स्टॉप", "ta": "ஸ்டாப்", "te": "స్టాప్"}
VOICE_LANG = {"en": "en-IN", "hi": "hi-IN", "ta": "ta-IN", "te": "te-IN"}


def spoken_date(iso, lang):
    d = date.fromisoformat(iso)
    return f"{DAYS[lang][d.weekday()]} {d.day} {MONTHS[lang][d.month - 1]}"


class Said(str):
    """A customer sentence plus how to say it aloud. Shown text and spoken text can differ:
    Hinglish is spoken with the Hindi wording so a Hindi voice reads it naturally."""
    def __new__(cls, text, speech=None, vlang=None):
        obj = super().__new__(cls, text)
        obj.speech = text if speech is None else speech
        obj.vlang = vlang
        return obj

    def __add__(self, other):
        return Said(str(self) + str(other), self.speech + getattr(other, "speech", str(other)), self.vlang or getattr(other, "vlang", None))

    def __radd__(self, other):
        return Said(str(other) + str(self), getattr(other, "speech", str(other)) + self.speech, self.vlang)


def spoken_lang(lang):
    return "hi" if lang == "hinglish" else (lang if lang in VOICE_LANG else "en")


def tidy_speech(text, sl):
    """Pincodes digit by digit, STOP as a word, so nothing is read out as a big number or spelled out."""
    text = re.sub(r"(?<!\d)\d{6}(?!\d)", lambda m: " ".join(m.group()), text)
    if sl == "en":
        text = re.sub(r"\b(\d{1,2})\s?am\b", r"\1 in the morning", text)
        text = re.sub(r"\b(\d{1,2})\s?pm\b", lambda m: m.group(1) + (" in the afternoon" if int(m.group(1)) < 6 or m.group(1) == "12" else " in the evening"), text)
    return text.replace("STOP", STOP_WORD[sl])


def render(template_for, lang, values):
    """Fill a template for display (lang) and for speaking. Returns Said."""
    lang = lang if lang in ETA else "en"
    sl = spoken_lang(lang)
    shown, said = dict(values), dict(values)
    shown["eta"] = ETA[lang].format(h=config.REPLY_ETA_HOURS)
    said["eta"] = ETA[sl].format(h=config.REPLY_ETA_HOURS)
    for k, v in values.items():
        if isinstance(v, str) and re.fullmatch(r"\d{4}-\d{2}-\d{2}", v):
            shown[k], said[k] = pretty_date(v), spoken_date(v, sl)
        elif k == "slot" and v in SLOT_NAMES:
            shown[k], said[k] = SLOT_NAMES[v][lang], SLOT_NAMES[v][sl]
    return Said(template_for(lang).format(**shown), tidy_speech(template_for(sl).format(**said), sl), VOICE_LANG[sl])


def say(key, lang, **values):
    """Dates arrive as 2026-12-23 and slots as 'evening'; customers see 'Wed 23 Dec' and 'shaam'."""
    row = T[key]
    return render(lambda l: row.get(l, row["en"]), lang, values)


def status_now(lang, timeline, booked):
    """Plain-words status from the courier system's own timeline. Nothing here is guessed."""
    lang = lang if lang in ETA else "en"
    sl = spoken_lang(lang)
    latest = max(timeline, key=lambda e: str(e.get("at", ""))) if timeline else None
    code = latest.get("event") if latest else None
    if booked and code in (None, "DELIVERY_FAILED"):        # our own booking is newer than the failed attempt
        code = {"reattempt": "REATTEMPT_SCHEDULED", "address": "ADDRESS_UPDATED", "prepaid": "PAYMENT_MODE_CHANGED", "rto": "RTO_INITIATED"}.get(booked[0], code)

    def build(l, spoken):
        event = EVENTS.get(code, {}).get(l) or EVENTS["DELIVERY_FAILED"][l]
        line = ""
        if booked and booked[0] == "reattempt":
            when = spoken_date(booked[1]["date"], l) if spoken else pretty_date(booked[1]["date"])
            line = BOOKED[l].format(date=when, slot=SLOT_NAMES[booked[1]["slot"]][l])
        return T["status_now"][l].format(event=event, booked=line).strip()

    return Said(build(lang, False), tidy_speech(build(sl, True), sl), VOICE_LANG[sl])


def strip(state, lang, booked=None):
    """Short line for the bar under the chat header."""
    lang = lang if lang in ETA else "en"
    if state == "resolved":
        name, payload = booked or (None, {})
        if name == "reattempt":
            what = BOOKED[lang].format(date=pretty_date(payload["date"]), slot=SLOT_NAMES[payload["slot"]][lang]).rstrip(".।").replace(": ", " ", 1)
            return STRIP["done"][lang].format(what=what)
        if name in DONE_WHAT:
            return STRIP["done"][lang].format(what=DONE_WHAT[name][lang])
        return ""
    row = STRIP.get(state)
    return row[lang].format(eta=ETA[lang].split(" (")[0].format(h=config.REPLY_ETA_HOURS)) if row else ""
