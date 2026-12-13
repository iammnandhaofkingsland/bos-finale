"""The month in four sentences, in her language: what came in, how it compares, what to do first.
Used when she asks out loud ('is mahine ka hisaab') and by the play button on the report screen."""
from __future__ import annotations

from app.i18n.replies import fmt_inr

S = {
 "en": {"head_mtd": '{month} so far: sales ₹{sales}.', "proj_full": 'At this pace the month ends near ₹{amount} in sales and ₹{profit} profit, after rent and salaries.',
        "head": "{month}: sales ₹{sales}, profit ₹{profit} after expenses.",
        "up": "That is {pct}% more than the same days last month.", "down": "That is {pct}% less than the same days last month.",
        "flat": "About the same as last month.", "proj": "At this pace the month ends near ₹{amount}.",
        "owed": "Customers owe you ₹{amount}; {name} is the first to call.", "top": "Best seller: {item}.",
        "sites": "Sites used ₹{material} of material and ₹{labour} of labour this month.", "none": "No sales recorded for {month} yet."},
 "hi": {"head_mtd": '{month} अब तक: बिक्री ₹{sales}।', "proj_full": 'इसी रफ़्तार से महीना लगभग ₹{amount} बिक्री और किराया-तनख़्वाह के बाद ₹{profit} मुनाफ़े पर खत्म होगा।',
        "head": "{month}: बिक्री ₹{sales}, खर्च के बाद मुनाफ़ा ₹{profit}।",
        "up": "पिछले महीने के इन्हीं दिनों से {pct}% ज़्यादा।", "down": "पिछले महीने के इन्हीं दिनों से {pct}% कम।",
        "flat": "पिछले महीने जितना ही।", "proj": "इसी रफ़्तार से महीना लगभग ₹{amount} पर खत्म होगा।",
        "owed": "ग्राहकों पर ₹{amount} बाकी है; सबसे पहले {name} को फ़ोन कीजिए।", "top": "सबसे ज़्यादा बिका: {item}।",
        "sites": "इस महीने साइटों पर ₹{material} का माल और ₹{labour} की मज़दूरी लगी।", "none": "{month} की अभी कोई बिक्री दर्ज नहीं।"},
 "kn": {"head_mtd": '{month} ಇಲ್ಲಿಯವರೆಗೆ: ಮಾರಾಟ ₹{sales}.', "proj_full": 'ಇದೇ ವೇಗದಲ್ಲಿ ತಿಂಗಳು ಸುಮಾರು ₹{amount} ಮಾರಾಟ ಮತ್ತು ಬಾಡಿಗೆ-ಸಂಬಳದ ನಂತರ ₹{profit} ಲಾಭದೊಂದಿಗೆ ಮುಗಿಯುತ್ತದೆ.',
        "head": "{month}: ಮಾರಾಟ ₹{sales}, ಖರ್ಚಿನ ನಂತರ ಲಾಭ ₹{profit}.",
        "up": "ಕಳೆದ ತಿಂಗಳ ಇದೇ ದಿನಗಳಿಗಿಂತ {pct}% ಹೆಚ್ಚು.", "down": "ಕಳೆದ ತಿಂಗಳ ಇದೇ ದಿನಗಳಿಗಿಂತ {pct}% ಕಡಿಮೆ.",
        "flat": "ಕಳೆದ ತಿಂಗಳಷ್ಟೇ.", "proj": "ಇದೇ ವೇಗದಲ್ಲಿ ತಿಂಗಳು ಸುಮಾರು ₹{amount}ಕ್ಕೆ ಮುಗಿಯುತ್ತದೆ.",
        "owed": "ಗ್ರಾಹಕರಿಂದ ₹{amount} ಬಾಕಿ ಇದೆ; ಮೊದಲು {name} ಅವರಿಗೆ ಕರೆ ಮಾಡಿ.", "top": "ಹೆಚ್ಚು ಮಾರಾಟವಾದದ್ದು: {item}.",
        "sites": "ಈ ತಿಂಗಳು ಸೈಟ್‌ಗಳಲ್ಲಿ ₹{material} ಸಾಮಗ್ರಿ ಮತ್ತು ₹{labour} ಕೂಲಿ.", "none": "{month}ರಲ್ಲಿ ಇನ್ನೂ ಮಾರಾಟ ದಾಖಲಾಗಿಲ್ಲ."},
 "ta": {"head_mtd": '{month} இதுவரை: விற்பனை ₹{sales}.', "proj_full": 'இதே வேகத்தில் மாதம் சுமார் ₹{amount} விற்பனையுடன், வாடகை-சம்பளத்துக்குப் பின் ₹{profit} லாபத்துடன் முடியும்.',
        "head": "{month}: விற்பனை ₹{sales}, செலவுக்குப் பின் லாபம் ₹{profit}.",
        "up": "கடந்த மாதத்தின் அதே நாட்களை விட {pct}% அதிகம்.", "down": "கடந்த மாதத்தின் அதே நாட்களை விட {pct}% குறைவு.",
        "flat": "கடந்த மாதம் போலவே.", "proj": "இதே வேகத்தில் மாதம் சுமார் ₹{amount}ல் முடியும்.",
        "owed": "வாடிக்கையாளர்கள் ₹{amount} தர வேண்டும்; முதலில் {name} அவர்களை அழையுங்கள்.", "top": "அதிகம் விற்றது: {item}.",
        "sites": "இந்த மாதம் சைட்களில் ₹{material} பொருள், ₹{labour} கூலி.", "none": "{month}ல் இன்னும் விற்பனை பதிவாகவில்லை."},
 "te": {"head_mtd": '{month} ఇప్పటివరకు: అమ్మకాలు ₹{sales}.', "proj_full": 'ఇదే వేగంతో నెల దాదాపు ₹{amount} అమ్మకాలు, అద్దె-జీతాల తర్వాత ₹{profit} లాభంతో ముగుస్తుంది.',
        "head": "{month}: అమ్మకాలు ₹{sales}, ఖర్చుల తర్వాత లాభం ₹{profit}.",
        "up": "గత నెల ఇదే రోజులకంటే {pct}% ఎక్కువ.", "down": "గత నెల ఇదే రోజులకంటే {pct}% తక్కువ.",
        "flat": "గత నెల అంతే.", "proj": "ఇదే వేగంతో నెల దాదాపు ₹{amount}తో ముగుస్తుంది.",
        "owed": "కస్టమర్ల నుంచి ₹{amount} రావాలి; ముందుగా {name}కు ఫోన్ చేయండి.", "top": "ఎక్కువగా అమ్ముడైంది: {item}.",
        "sites": "ఈ నెల సైట్లలో ₹{material} సామగ్రి, ₹{labour} కూలీ.", "none": "{month}లో ఇంకా అమ్మకాలు నమోదు కాలేదు."},
 "ml": {"head_mtd": '{month} ഇതുവരെ: വിൽപ്പന ₹{sales}.', "proj_full": 'ഈ വേഗത്തിൽ മാസം ഏകദേശം ₹{amount} വിൽപ്പനയും വാടക-ശമ്പളം കഴിഞ്ഞ് ₹{profit} ലാഭവുമായി അവസാനിക്കും.',
        "head": "{month}: വിൽപ്പന ₹{sales}, ചെലവ് കഴിഞ്ഞ് ലാഭം ₹{profit}.",
        "up": "കഴിഞ്ഞ മാസത്തെ അതേ ദിവസങ്ങളേക്കാൾ {pct}% കൂടുതൽ.", "down": "കഴിഞ്ഞ മാസത്തെ അതേ ദിവസങ്ങളേക്കാൾ {pct}% കുറവ്.",
        "flat": "കഴിഞ്ഞ മാസത്തേത് പോലെ തന്നെ.", "proj": "ഈ വേഗത്തിൽ മാസം ഏകദേശം ₹{amount}ൽ അവസാനിക്കും.",
        "owed": "ഉപഭോക്താക്കളിൽ നിന്ന് ₹{amount} കിട്ടാനുണ്ട്; ആദ്യം {name}നെ വിളിക്കൂ.", "top": "ഏറ്റവും കൂടുതൽ വിറ്റത്: {item}.",
        "sites": "ഈ മാസം സൈറ്റുകളിൽ ₹{material} സാധനവും ₹{labour} കൂലിയും.", "none": "{month}ൽ ഇതുവരെ വിൽപ്പന രേഖപ്പെടുത്തിയിട്ടില്ല."},
 "mr": {"head_mtd": '{month} आतापर्यंत: विक्री ₹{sales}.', "proj_full": 'याच वेगाने महिना सुमारे ₹{amount} विक्री आणि भाडे-पगारानंतर ₹{profit} नफ्यावर संपेल.',
        "head": "{month}: विक्री ₹{sales}, खर्चानंतर नफा ₹{profit}.",
        "up": "मागील महिन्याच्या याच दिवसांपेक्षा {pct}% जास्त.", "down": "मागील महिन्याच्या याच दिवसांपेक्षा {pct}% कमी.",
        "flat": "मागील महिन्याइतकेच.", "proj": "याच वेगाने महिना सुमारे ₹{amount} वर संपेल.",
        "owed": "ग्राहकांकडून ₹{amount} येणे आहे; आधी {name} यांना फोन करा.", "top": "सर्वाधिक विकले: {item}.",
        "sites": "या महिन्यात साइटवर ₹{material} माल आणि ₹{labour} मजुरी.", "none": "{month} मध्ये अजून विक्री नोंदलेली नाही."},
 "bn": {"head_mtd": '{month} এ পর্যন্ত: বিক্রি ₹{sales}।', "proj_full": 'এই হারে মাস শেষ হবে প্রায় ₹{amount} বিক্রি আর ভাড়া-বেতনের পর ₹{profit} লাভে।',
        "head": "{month}: বিক্রি ₹{sales}, খরচের পর লাভ ₹{profit}।",
        "up": "গত মাসের একই দিনগুলোর চেয়ে {pct}% বেশি।", "down": "গত মাসের একই দিনগুলোর চেয়ে {pct}% কম।",
        "flat": "গত মাসের মতোই।", "proj": "এই হারে মাস শেষ হবে প্রায় ₹{amount}-এ।",
        "owed": "খদ্দেরদের কাছে ₹{amount} পাওনা; আগে {name}-কে ফোন করুন।", "top": "সবচেয়ে বেশি বিক্রি: {item}।",
        "sites": "এই মাসে সাইটে ₹{material} মাল আর ₹{labour} মজুরি।", "none": "{month}-এ এখনও বিক্রি লেখা হয়নি।"},
}
MONTHS = {
 "hi": ["जनवरी", "फ़रवरी", "मार्च", "अप्रैल", "मई", "जून", "जुलाई", "अगस्त", "सितंबर", "अक्टूबर", "नवंबर", "दिसंबर"],
 "mr": ["जानेवारी", "फेब्रुवारी", "मार्च", "एप्रिल", "मे", "जून", "जुलै", "ऑगस्ट", "सप्टेंबर", "ऑक्टोबर", "नोव्हेंबर", "डिसेंबर"],
 "kn": ["ಜನವರಿ", "ಫೆಬ್ರವರಿ", "ಮಾರ್ಚ್", "ಏಪ್ರಿಲ್", "ಮೇ", "ಜೂನ್", "ಜುಲೈ", "ಆಗಸ್ಟ್", "ಸೆಪ್ಟೆಂಬರ್", "ಅಕ್ಟೋಬರ್", "ನವೆಂಬರ್", "ಡಿಸೆಂಬರ್"],
 "ta": ["ஜனவரி", "பிப்ரவரி", "மார்ச்", "ஏப்ரல்", "மே", "ஜூன்", "ஜூலை", "ஆகஸ்ட்", "செப்டம்பர்", "அக்டோபர்", "நவம்பர்", "டிசம்பர்"],
 "te": ["జనవరి", "ఫిబ్రవరి", "మార్చి", "ఏప్రిల్", "మే", "జూన్", "జూలై", "ఆగస్టు", "సెప్టెంబర్", "అక్టోబర్", "నవంబర్", "డిసెంబర్"],
 "ml": ["ജനുവരി", "ഫെബ്രുവരി", "മാർച്ച്", "ഏപ്രിൽ", "മേയ്", "ജൂൺ", "ജൂലൈ", "ഓഗസ്റ്റ്", "സെപ്റ്റംബർ", "ഒക്ടോബർ", "നവംബർ", "ഡിസംബർ"],
 "bn": ["জানুয়ারি", "ফেব্রুয়ারি", "মার্চ", "এপ্রিল", "মে", "জুন", "জুলাই", "আগস্ট", "সেপ্টেম্বর", "অক্টোবর", "নভেম্বর", "ডিসেম্বর"],
}


def month_name(month: str, lang: str) -> str:
    y, m = month.split("-")
    names = MONTHS.get(lang)
    if names:
        return f"{names[int(m) - 1]} {y}"
    import calendar
    return f"{calendar.month_name[int(m)]} {y}"


def summary(r: dict, lang: str) -> str:
    s = S.get(lang, S["en"])
    mon = month_name(r["month"], lang)
    h = {x["key"]: x for x in r["headline"]}
    if not h["sales"]["value"]:
        return s["none"].format(month=mon)
    if r.get("projection"):
        out = [s["head_mtd"].format(month=mon, sales=fmt_inr(h["sales"]["value"]))]
    else:
        out = [s["head"].format(month=mon, sales=fmt_inr(h["sales"]["value"]), profit=fmt_inr(h["net_profit"]["value"]))]
    ch = h["sales"]["change"]
    if ch is not None and abs(ch) > 300:
        pass                         # last month was barely recorded: "+1054%" would mislead, so say nothing
    elif ch is None or abs(ch) < 3:
        out.append(s["flat"])
    else:
        out.append(s["up" if ch > 0 else "down"].format(pct=abs(round(ch))))
    if r.get("projection"):
        out.append(s["proj_full"].format(amount=fmt_inr(r["projection"]["sales"]), profit=fmt_inr(r["projection"]["net_profit"])))
    sp = r.get("special") or {}
    if sp.get("kind") == "projects" and (sp.get("material_month") or sp.get("labour_month")):
        out.append(s["sites"].format(material=fmt_inr(sp["material_month"]), labour=fmt_inr(sp["labour_month"])))
    elif r.get("top_items"):
        out.append(s["top"].format(item=r["top_items"][0]["item"]))
    cr = r.get("credit") or {}
    if cr.get("receivable") and cr.get("chase"):
        out.append(s["owed"].format(amount=fmt_inr(cr["receivable"]), name=cr["chase"][0]["name"]))
    return " ".join(out).replace("₹-", "−₹")
