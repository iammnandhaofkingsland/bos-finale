# -*- coding: utf-8 -*-
"""What BOS says on the machine floor, in eight languages, and the first safe step for each kind of fault.

The first step is deliberately generic and safe: stop, isolate, keep people away, wait for the technician. It is
the plant's standard first response, not a repair instruction."""
from __future__ import annotations

R = {
 "en": {"issue_logged": "{number} logged: {machine}, {category}, {severity}. {people} told just now. First: {step}",
        "issue_ack": "{number}: {who} is on it.",
        "issue_resolved": "{number} closed: {machine} is running again after {mins} min.",
        "issue_none": "There is no open issue on {machine}.",
        "floor_status": "{running} of {total} machines running, {open} open issues. Most urgent: {machine}, {category}.",
        "floor_clear": "All {total} machines running. No open issues.",
        "machine_state": "{machine}: {state}."},
 "hi": {"issue_logged": "{number} दर्ज: {machine}, {category}, {severity}। {people} को अभी बताया गया। पहले: {step}",
        "issue_ack": "{number}: {who} देख रहे हैं।",
        "issue_resolved": "{number} बंद: {machine} {mins} मिनट बाद फिर चालू।",
        "issue_none": "{machine} पर कोई खुली शिकायत नहीं है।",
        "floor_status": "{total} में से {running} मशीनें चल रही हैं, {open} शिकायतें खुली हैं। सबसे ज़रूरी: {machine}, {category}।",
        "floor_clear": "सभी {total} मशीनें चल रही हैं। कोई खुली शिकायत नहीं।",
        "machine_state": "{machine}: {state}।"},
 "kn": {"issue_logged": "{number} ದಾಖಲಾಗಿದೆ: {machine}, {category}, {severity}. {people} ಅವರಿಗೆ ಈಗಲೇ ತಿಳಿಸಲಾಗಿದೆ. ಮೊದಲು: {step}",
        "issue_ack": "{number}: {who} ನೋಡುತ್ತಿದ್ದಾರೆ.",
        "issue_resolved": "{number} ಮುಚ್ಚಲಾಗಿದೆ: {machine} {mins} ನಿಮಿಷದ ನಂತರ ಮತ್ತೆ ಓಡುತ್ತಿದೆ.",
        "issue_none": "{machine} ನಲ್ಲಿ ಯಾವುದೇ ತೆರೆದ ಸಮಸ್ಯೆ ಇಲ್ಲ.",
        "floor_status": "{total} ರಲ್ಲಿ {running} ಯಂತ್ರಗಳು ಓಡುತ್ತಿವೆ, {open} ಸಮಸ್ಯೆಗಳು ತೆರೆದಿವೆ. ತುರ್ತು: {machine}, {category}.",
        "floor_clear": "ಎಲ್ಲಾ {total} ಯಂತ್ರಗಳು ಓಡುತ್ತಿವೆ. ಯಾವುದೇ ತೆರೆದ ಸಮಸ್ಯೆ ಇಲ್ಲ.",
        "machine_state": "{machine}: {state}."},
 "ta": {"issue_logged": "{number} பதிவு: {machine}, {category}, {severity}. {people} இப்போதே தெரிவிக்கப்பட்டனர். முதலில்: {step}",
        "issue_ack": "{number}: {who} பார்க்கிறார்.",
        "issue_resolved": "{number} முடிந்தது: {machine} {mins} நிமிடத்துக்குப் பின் மீண்டும் ஓடுகிறது.",
        "issue_none": "{machine}-இல் திறந்த பிரச்சினை இல்லை.",
        "floor_status": "{total}-இல் {running} இயந்திரங்கள் ஓடுகின்றன, {open} பிரச்சினைகள் திறந்துள்ளன. அவசரம்: {machine}, {category}.",
        "floor_clear": "அனைத்து {total} இயந்திரங்களும் ஓடுகின்றன. திறந்த பிரச்சினை இல்லை.",
        "machine_state": "{machine}: {state}."},
 "te": {"issue_logged": "{number} నమోదు: {machine}, {category}, {severity}. {people} కి ఇప్పుడే తెలిపాం. ముందు: {step}",
        "issue_ack": "{number}: {who} చూస్తున్నారు.",
        "issue_resolved": "{number} ముగిసింది: {machine} {mins} నిమిషాల తర్వాత మళ్ళీ నడుస్తోంది.",
        "issue_none": "{machine} పై తెరిచి ఉన్న సమస్య లేదు.",
        "floor_status": "{total} లో {running} మెషిన్లు నడుస్తున్నాయి, {open} సమస్యలు తెరిచి ఉన్నాయి. అత్యవసరం: {machine}, {category}.",
        "floor_clear": "మొత్తం {total} మెషిన్లు నడుస్తున్నాయి. తెరిచి ఉన్న సమస్య లేదు.",
        "machine_state": "{machine}: {state}."},
 "ml": {"issue_logged": "{number} രേഖപ്പെടുത്തി: {machine}, {category}, {severity}. {people} ഇപ്പോൾ അറിയിച്ചു. ആദ്യം: {step}",
        "issue_ack": "{number}: {who} നോക്കുന്നു.",
        "issue_resolved": "{number} അടച്ചു: {machine} {mins} മിനിറ്റിന് ശേഷം വീണ്ടും ഓടുന്നു.",
        "issue_none": "{machine}-ൽ തുറന്ന പ്രശ്നമില്ല.",
        "floor_status": "{total}-ൽ {running} യന്ത്രങ്ങൾ ഓടുന്നു, {open} പ്രശ്നങ്ങൾ തുറന്നിരിക്കുന്നു. അടിയന്തരം: {machine}, {category}.",
        "floor_clear": "എല്ലാ {total} യന്ത്രങ്ങളും ഓടുന്നു. തുറന്ന പ്രശ്നമില്ല.",
        "machine_state": "{machine}: {state}."},
 "mr": {"issue_logged": "{number} नोंद: {machine}, {category}, {severity}. {people} यांना आत्ताच कळवले. आधी: {step}",
        "issue_ack": "{number}: {who} बघत आहेत.",
        "issue_resolved": "{number} बंद: {machine} {mins} मिनिटांनी पुन्हा चालू.",
        "issue_none": "{machine} वर कोणतीही उघडी तक्रार नाही.",
        "floor_status": "{total} पैकी {running} मशीन चालू, {open} तक्रारी उघड्या. सर्वात तातडीचे: {machine}, {category}.",
        "floor_clear": "सर्व {total} मशीन चालू. कोणतीही उघडी तक्रार नाही.",
        "machine_state": "{machine}: {state}."},
 "bn": {"issue_logged": "{number} নথিভুক্ত: {machine}, {category}, {severity}। {people}-কে এখনই জানানো হয়েছে। আগে: {step}",
        "issue_ack": "{number}: {who} দেখছেন।",
        "issue_resolved": "{number} বন্ধ: {machine} {mins} মিনিট পরে আবার চলছে।",
        "issue_none": "{machine}-এ কোনো খোলা সমস্যা নেই।",
        "floor_status": "{total}টির মধ্যে {running}টি মেশিন চলছে, {open}টি সমস্যা খোলা। সবচেয়ে জরুরি: {machine}, {category}।",
        "floor_clear": "সব {total}টি মেশিন চলছে। কোনো খোলা সমস্যা নেই।",
        "machine_state": "{machine}: {state}।"},
}

CATEGORY = {
 "en": {"safety": "safety", "electrical": "electrical fault", "breakdown": "breakdown", "leak": "leak", "heat": "overheating",
        "noise": "abnormal noise", "quality": "quality problem", "material": "material shortage", "other": "problem"},
 "hi": {"safety": "सुरक्षा", "electrical": "बिजली की खराबी", "breakdown": "मशीन बंद", "leak": "रिसाव", "heat": "ज़्यादा गरम",
        "noise": "अजीब आवाज़", "quality": "माल में खराबी", "material": "माल की कमी", "other": "समस्या"},
 "kn": {"safety": "ಸುರಕ್ಷತೆ", "electrical": "ವಿದ್ಯುತ್ ದೋಷ", "breakdown": "ಯಂತ್ರ ನಿಂತಿದೆ", "leak": "ಸೋರಿಕೆ", "heat": "ಅತಿ ಬಿಸಿ",
        "noise": "ಅಸಹಜ ಶಬ್ದ", "quality": "ಗುಣಮಟ್ಟ ದೋಷ", "material": "ಸಾಮಗ್ರಿ ಕೊರತೆ", "other": "ಸಮಸ್ಯೆ"},
 "ta": {"safety": "பாதுகாப்பு", "electrical": "மின் கோளாறு", "breakdown": "இயந்திரம் நின்றது", "leak": "கசிவு", "heat": "அதிக சூடு",
        "noise": "அசாதாரண சத்தம்", "quality": "தரக் குறைபாடு", "material": "பொருள் பற்றாக்குறை", "other": "பிரச்சினை"},
 "te": {"safety": "భద్రత", "electrical": "విద్యుత్ లోపం", "breakdown": "మెషిన్ ఆగింది", "leak": "లీక్", "heat": "అధిక వేడి",
        "noise": "అసాధారణ శబ్దం", "quality": "నాణ్యత లోపం", "material": "సరుకు కొరత", "other": "సమస్య"},
 "ml": {"safety": "സുരക്ഷ", "electrical": "വൈദ്യുത തകരാർ", "breakdown": "യന്ത്രം നിന്നു", "leak": "ചോർച്ച", "heat": "അമിത ചൂട്",
        "noise": "അസാധാരണ ശബ്ദം", "quality": "ഗുണനിലവാര പ്രശ്നം", "material": "സാധന ക്ഷാമം", "other": "പ്രശ്നം"},
 "mr": {"safety": "सुरक्षा", "electrical": "विजेचा बिघाड", "breakdown": "मशीन बंद", "leak": "गळती", "heat": "जास्त गरम",
        "noise": "विचित्र आवाज", "quality": "मालात दोष", "material": "मालाची कमतरता", "other": "समस्या"},
 "bn": {"safety": "নিরাপত্তা", "electrical": "বিদ্যুৎ ত্রুটি", "breakdown": "মেশিন বন্ধ", "leak": "লিক", "heat": "অতিরিক্ত গরম",
        "noise": "অস্বাভাবিক শব্দ", "quality": "মানের সমস্যা", "material": "মালের ঘাটতি", "other": "সমস্যা"},
}
SEVERITY = {
 "en": {"critical": "CRITICAL", "high": "high", "medium": "medium", "low": "low"},
 "hi": {"critical": "बहुत गंभीर", "high": "गंभीर", "medium": "मध्यम", "low": "कम"},
 "kn": {"critical": "ಅತಿ ತುರ್ತು", "high": "ತುರ್ತು", "medium": "ಮಧ್ಯಮ", "low": "ಕಡಿಮೆ"},
 "ta": {"critical": "மிக அவசரம்", "high": "அவசரம்", "medium": "நடுத்தரம்", "low": "குறைவு"},
 "te": {"critical": "అతి తీవ్రం", "high": "తీవ్రం", "medium": "మధ్యస్థం", "low": "తక్కువ"},
 "ml": {"critical": "അതീവ ഗുരുതരം", "high": "ഗുരുതരം", "medium": "ഇടത്തരം", "low": "കുറവ്"},
 "mr": {"critical": "अतिशय गंभीर", "high": "गंभीर", "medium": "मध्यम", "low": "कमी"},
 "bn": {"critical": "অত্যন্ত গুরুতর", "high": "গুরুতর", "medium": "মাঝারি", "low": "কম"},
}
STEP = {
 "en": {"safety": "press the emergency stop, move everyone away, use the extinguisher only if it is safe.",
        "electrical": "switch off the machine's isolator and do not touch the panel.",
        "breakdown": "press stop, lock the machine and put the red tag on it.",
        "leak": "stop the machine, put a tray under the leak and keep the floor dry.",
        "heat": "stop the machine and let it cool; do not open covers.",
        "noise": "slow down or stop the machine and keep hands away from moving parts.",
        "quality": "stop and keep the bad pieces aside with a tag.",
        "material": "finish the piece in hand and inform stores.",
        "other": "stop the machine if unsure and wait for the technician."},
 "hi": {"safety": "इमरजेंसी स्टॉप दबाइए, सबको दूर कीजिए, सुरक्षित हो तभी फ़ायर एक्सटिंग्विशर चलाइए।",
        "electrical": "मशीन का मेन स्विच बंद कीजिए, पैनल को मत छुइए।",
        "breakdown": "स्टॉप दबाइए, मशीन लॉक करके लाल टैग लगाइए।",
        "leak": "मशीन रोकिए, रिसाव के नीचे ट्रे रखिए, फ़र्श सूखा रखिए।",
        "heat": "मशीन रोककर ठंडी होने दीजिए, कवर मत खोलिए।",
        "noise": "मशीन धीमी या बंद कीजिए, हाथ चलते हिस्सों से दूर रखिए।",
        "quality": "रोकिए और खराब पीस टैग लगाकर अलग रखिए।",
        "material": "हाथ का पीस पूरा कीजिए और स्टोर को बताइए।",
        "other": "शक हो तो मशीन रोकिए और टेक्नीशियन का इंतज़ार कीजिए।"},
 "kn": {"safety": "ತುರ್ತು ನಿಲುಗಡೆ ಒತ್ತಿ, ಎಲ್ಲರನ್ನೂ ದೂರ ಸರಿಸಿ, ಸುರಕ್ಷಿತವಾಗಿದ್ದರೆ ಮಾತ್ರ ಅಗ್ನಿಶಾಮಕ ಬಳಸಿ.",
        "electrical": "ಯಂತ್ರದ ಮುಖ್ಯ ಸ್ವಿಚ್ ಆಫ್ ಮಾಡಿ, ಪ್ಯಾನೆಲ್ ಮುಟ್ಟಬೇಡಿ.",
        "breakdown": "ಸ್ಟಾಪ್ ಒತ್ತಿ, ಯಂತ್ರ ಲಾಕ್ ಮಾಡಿ ಕೆಂಪು ಟ್ಯಾಗ್ ಹಾಕಿ.",
        "leak": "ಯಂತ್ರ ನಿಲ್ಲಿಸಿ, ಸೋರಿಕೆಯ ಕೆಳಗೆ ತಟ್ಟೆ ಇಡಿ, ನೆಲ ಒಣಗಿರಲಿ.",
        "heat": "ಯಂತ್ರ ನಿಲ್ಲಿಸಿ ತಣ್ಣಗಾಗಲು ಬಿಡಿ; ಕವರ್ ತೆರೆಯಬೇಡಿ.",
        "noise": "ಯಂತ್ರ ನಿಧಾನಿಸಿ ಅಥವಾ ನಿಲ್ಲಿಸಿ, ಕೈಗಳನ್ನು ದೂರವಿಡಿ.",
        "quality": "ನಿಲ್ಲಿಸಿ, ಕೆಟ್ಟ ತುಂಡುಗಳನ್ನು ಟ್ಯಾಗ್ ಹಾಕಿ ಬೇರೆ ಇಡಿ.",
        "material": "ಕೈಯಲ್ಲಿರುವ ತುಂಡು ಮುಗಿಸಿ ಸ್ಟೋರ್‌ಗೆ ತಿಳಿಸಿ.",
        "other": "ಸಂದೇಹವಿದ್ದರೆ ಯಂತ್ರ ನಿಲ್ಲಿಸಿ ತಂತ್ರಜ್ಞರಿಗಾಗಿ ಕಾಯಿರಿ."},
 "ta": {"safety": "அவசர நிறுத்தத்தை அழுத்துங்கள், அனைவரையும் விலக்குங்கள், பாதுகாப்பானால் மட்டும் தீயணைப்பானைப் பயன்படுத்துங்கள்.",
        "electrical": "இயந்திரத்தின் மெயின் சுவிட்சை அணையுங்கள், பேனலைத் தொடாதீர்கள்.",
        "breakdown": "நிறுத்தி, இயந்திரத்தைப் பூட்டி சிவப்பு டேக் போடுங்கள்.",
        "leak": "இயந்திரத்தை நிறுத்தி, கசிவின் கீழ் தட்டு வையுங்கள், தரையை உலர வையுங்கள்.",
        "heat": "இயந்திரத்தை நிறுத்தி குளிர விடுங்கள்; மூடிகளைத் திறக்காதீர்கள்.",
        "noise": "இயந்திரத்தை மெதுவாக்குங்கள் அல்லது நிறுத்துங்கள், கைகளை விலக்கி வையுங்கள்.",
        "quality": "நிறுத்தி, கெட்ட துண்டுகளை டேக் போட்டு தனியாக வையுங்கள்.",
        "material": "கையில் உள்ள துண்டை முடித்து ஸ்டோருக்குத் தெரிவியுங்கள்.",
        "other": "சந்தேகமானால் இயந்திரத்தை நிறுத்தி தொழில்நுட்பரைக் காத்திருங்கள்."},
 "te": {"safety": "ఎమర్జెన్సీ స్టాప్ నొక్కండి, అందరినీ దూరం పంపండి, సురక్షితమైతేనే ఫైర్ ఎక్స్టింగ్విషర్ వాడండి.",
        "electrical": "మెషిన్ మెయిన్ స్విచ్ ఆపండి, ప్యానెల్ ముట్టుకోవద్దు.",
        "breakdown": "స్టాప్ నొక్కి, మెషిన్ లాక్ చేసి ఎర్ర ట్యాగ్ పెట్టండి.",
        "leak": "మెషిన్ ఆపి, లీక్ కింద ట్రే పెట్టండి, నేల పొడిగా ఉంచండి.",
        "heat": "మెషిన్ ఆపి చల్లబడనివ్వండి; కవర్లు తెరవవద్దు.",
        "noise": "మెషిన్ నెమ్మదించండి లేదా ఆపండి, చేతులు దూరంగా ఉంచండి.",
        "quality": "ఆపి, చెడ్డ ముక్కలను ట్యాగ్‌తో పక్కన పెట్టండి.",
        "material": "చేతిలోని ముక్క పూర్తి చేసి స్టోర్స్‌కు చెప్పండి.",
        "other": "అనుమానం ఉంటే మెషిన్ ఆపి టెక్నీషియన్ కోసం ఆగండి."},
 "ml": {"safety": "എമർജൻസി സ്റ്റോപ്പ് അമർത്തുക, എല്ലാവരെയും മാറ്റുക, സുരക്ഷിതമെങ്കിൽ മാത്രം എക്സ്റ്റിംഗ്വിഷർ ഉപയോഗിക്കുക.",
        "electrical": "യന്ത്രത്തിന്റെ മെയിൻ സ്വിച്ച് ഓഫ് ചെയ്യുക, പാനൽ തൊടരുത്.",
        "breakdown": "സ്റ്റോപ്പ് അമർത്തി, യന്ത്രം ലോക്ക് ചെയ്ത് ചുവന്ന ടാഗ് ഇടുക.",
        "leak": "യന്ത്രം നിർത്തി, ചോർച്ചയ്ക്ക് താഴെ ട്രേ വയ്ക്കുക, തറ ഉണക്കി വയ്ക്കുക.",
        "heat": "യന്ത്രം നിർത്തി തണുക്കാൻ അനുവദിക്കുക; കവർ തുറക്കരുത്.",
        "noise": "യന്ത്രം പതുക്കെയാക്കുക അല്ലെങ്കിൽ നിർത്തുക, കൈകൾ അകറ്റി വയ്ക്കുക.",
        "quality": "നിർത്തി, മോശം കഷണങ്ങൾ ടാഗ് ചെയ്ത് മാറ്റി വയ്ക്കുക.",
        "material": "കൈയിലുള്ള കഷണം പൂർത്തിയാക്കി സ്റ്റോറിനെ അറിയിക്കുക.",
        "other": "സംശയമുണ്ടെങ്കിൽ യന്ത്രം നിർത്തി ടെക്നീഷ്യനെ കാത്തിരിക്കുക."},
 "mr": {"safety": "इमर्जन्सी स्टॉप दाबा, सर्वांना दूर करा, सुरक्षित असेल तरच अग्निशामक वापरा.",
        "electrical": "मशीनचा मुख्य स्विच बंद करा, पॅनेलला हात लावू नका.",
        "breakdown": "स्टॉप दाबा, मशीन लॉक करून लाल टॅग लावा.",
        "leak": "मशीन थांबवा, गळतीखाली ट्रे ठेवा, फरशी कोरडी ठेवा.",
        "heat": "मशीन थांबवून थंड होऊ द्या; कव्हर उघडू नका.",
        "noise": "मशीन हळू करा किंवा थांबवा, हात हलत्या भागांपासून दूर ठेवा.",
        "quality": "थांबा आणि खराब पीस टॅग लावून बाजूला ठेवा.",
        "material": "हातातला पीस पूर्ण करा आणि स्टोअरला कळवा.",
        "other": "शंका असल्यास मशीन थांबवा आणि टेक्निशियनची वाट पाहा."},
 "bn": {"safety": "ইমার্জেন্সি স্টপ চাপুন, সবাইকে সরিয়ে দিন, নিরাপদ হলে তবেই অগ্নিনির্বাপক ব্যবহার করুন।",
        "electrical": "মেশিনের মেইন সুইচ বন্ধ করুন, প্যানেল ছোঁবেন না।",
        "breakdown": "স্টপ চাপুন, মেশিন লক করে লাল ট্যাগ লাগান।",
        "leak": "মেশিন থামান, লিকের নিচে ট্রে রাখুন, মেঝে শুকনো রাখুন।",
        "heat": "মেশিন থামিয়ে ঠান্ডা হতে দিন; কভার খুলবেন না।",
        "noise": "মেশিন ধীর করুন বা থামান, হাত চলমান অংশ থেকে দূরে রাখুন।",
        "quality": "থামুন, খারাপ পিস ট্যাগ লাগিয়ে আলাদা রাখুন।",
        "material": "হাতের পিসটি শেষ করে স্টোরকে জানান।",
        "other": "সন্দেহ হলে মেশিন থামান এবং টেকনিশিয়ানের অপেক্ষা করুন।"},
}
STATE = {
 "en": {"running": "running", "down": "stopped", "warning": "running with a warning", "maintenance": "under maintenance"},
 "hi": {"running": "चल रही है", "down": "बंद है", "warning": "चेतावनी के साथ चल रही है", "maintenance": "मेंटेनेंस में है"},
 "kn": {"running": "ಓಡುತ್ತಿದೆ", "down": "ನಿಂತಿದೆ", "warning": "ಎಚ್ಚರಿಕೆಯೊಂದಿಗೆ ಓಡುತ್ತಿದೆ", "maintenance": "ನಿರ್ವಹಣೆಯಲ್ಲಿದೆ"},
 "ta": {"running": "ஓடுகிறது", "down": "நின்றுள்ளது", "warning": "எச்சரிக்கையுடன் ஓடுகிறது", "maintenance": "பராமரிப்பில்"},
 "te": {"running": "నడుస్తోంది", "down": "ఆగి ఉంది", "warning": "హెచ్చరికతో నడుస్తోంది", "maintenance": "మెయింటెనెన్స్‌లో ఉంది"},
 "ml": {"running": "ഓടുന്നു", "down": "നിന്നിരിക്കുന്നു", "warning": "മുന്നറിയിപ്പോടെ ഓടുന്നു", "maintenance": "അറ്റകുറ്റപ്പണിയിൽ"},
 "mr": {"running": "चालू आहे", "down": "बंद आहे", "warning": "इशाऱ्यासह चालू आहे", "maintenance": "देखभालीत आहे"},
 "bn": {"running": "চলছে", "down": "বন্ধ আছে", "warning": "সতর্কতা নিয়ে চলছে", "maintenance": "রক্ষণাবেক্ষণে"},
}
EVENT = {
 "en": {"reported": "Reported", "notified": "Told", "acknowledged": "On it", "escalated": "Escalated", "resolved": "Fixed"},
 "hi": {"reported": "बताया गया", "notified": "सूचना भेजी", "acknowledged": "देख रहे हैं", "escalated": "ऊपर भेजा", "resolved": "ठीक हुआ"},
 "kn": {"reported": "ವರದಿ", "notified": "ತಿಳಿಸಲಾಗಿದೆ", "acknowledged": "ನೋಡುತ್ತಿದ್ದಾರೆ", "escalated": "ಮೇಲಕ್ಕೆ", "resolved": "ಸರಿಯಾಯಿತು"},
 "ta": {"reported": "புகார்", "notified": "தெரிவிக்கப்பட்டது", "acknowledged": "பார்க்கிறார்", "escalated": "மேலே அனுப்பப்பட்டது", "resolved": "சரியானது"},
 "te": {"reported": "నివేదిక", "notified": "తెలిపాం", "acknowledged": "చూస్తున్నారు", "escalated": "పైకి పంపాం", "resolved": "సరైంది"},
 "ml": {"reported": "റിപ്പോർട്ട്", "notified": "അറിയിച്ചു", "acknowledged": "നോക്കുന്നു", "escalated": "മുകളിലേക്ക്", "resolved": "ശരിയായി"},
 "mr": {"reported": "नोंद", "notified": "कळवले", "acknowledged": "बघत आहेत", "escalated": "वर पाठवले", "resolved": "दुरुस्त"},
 "bn": {"reported": "জানানো", "notified": "খবর দেওয়া", "acknowledged": "দেখছেন", "escalated": "উপরে পাঠানো", "resolved": "ঠিক হয়েছে"},
}
ROLE = {
 "en": {"operator": "Operator", "technician": "Technician", "supervisor": "Shift supervisor", "plant_head": "Plant head", "safety": "Safety officer"},
 "hi": {"operator": "ऑपरेटर", "technician": "टेक्नीशियन", "supervisor": "शिफ़्ट सुपरवाइज़र", "plant_head": "प्लांट हेड", "safety": "सेफ़्टी ऑफ़िसर"},
 "kn": {"operator": "ಆಪರೇಟರ್", "technician": "ತಂತ್ರಜ್ಞ", "supervisor": "ಶಿಫ್ಟ್ ಮೇಲ್ವಿಚಾರಕ", "plant_head": "ಪ್ಲಾಂಟ್ ಮುಖ್ಯಸ್ಥ", "safety": "ಸುರಕ್ಷತಾ ಅಧಿಕಾರಿ"},
 "ta": {"operator": "ஆபரேட்டர்", "technician": "தொழில்நுட்பர்", "supervisor": "ஷிப்ட் மேற்பார்வையாளர்", "plant_head": "ஆலைத் தலைவர்", "safety": "பாதுகாப்பு அலுவலர்"},
 "te": {"operator": "ఆపరేటర్", "technician": "టెక్నీషియన్", "supervisor": "షిఫ్ట్ సూపర్‌వైజర్", "plant_head": "ప్లాంట్ హెడ్", "safety": "సేఫ్టీ ఆఫీసర్"},
 "ml": {"operator": "ഓപ്പറേറ്റർ", "technician": "ടെക്നീഷ്യൻ", "supervisor": "ഷിഫ്റ്റ് സൂപ്പർവൈസർ", "plant_head": "പ്ലാന്റ് ഹെഡ്", "safety": "സേഫ്റ്റി ഓഫീസർ"},
 "mr": {"operator": "ऑपरेटर", "technician": "टेक्निशियन", "supervisor": "शिफ्ट सुपरवायझर", "plant_head": "प्लांट हेड", "safety": "सेफ्टी ऑफिसर"},
 "bn": {"operator": "অপারেটর", "technician": "টেকনিশিয়ান", "supervisor": "শিফট সুপারভাইজার", "plant_head": "প্ল্যান্ট হেড", "safety": "সেফটি অফিসার"},
}


def labels(lang: str) -> dict:
    pick = lambda t: t.get(lang, t["en"])   # noqa: E731
    return {"category": pick(CATEGORY), "severity": pick(SEVERITY), "state": pick(STATE), "event": pick(EVENT), "role": pick(ROLE)}


FLOOR_WORD = {"en": "the floor", "hi": "फ़्लोर", "kn": "ಫ್ಲೋರ್", "ta": "தளம்", "te": "ఫ్లోర్", "ml": "ഫ്ലോർ", "mr": "फ्लोअर", "bn": "ফ্লোর"}
AND = {"en": " and ", "hi": " और ", "kn": " ಮತ್ತು ", "ta": " மற்றும் ", "te": " మరియు ", "ml": " ഒപ്പം ", "mr": " आणि ", "bn": " ও "}


def lab(table: dict, lang: str, key: str) -> str:
    return table.get(lang, table["en"]).get(key) or table["en"].get(key, key)


def people_text(names: list[str], lang: str) -> str:
    if len(names) <= 1:
        return "".join(names)
    return ", ".join(names[:-1]) + AND.get(lang, " and ") + names[-1]


CARD = {
 "en": {"issue": "Issue logged", "issue_ack": "On it", "issue_fixed": "Fixed", "floor": "Machine floor"},
 "hi": {"issue": "शिकायत दर्ज", "issue_ack": "देख रहे हैं", "issue_fixed": "ठीक हुआ", "floor": "मशीन फ़्लोर"},
 "kn": {"issue": "ಸಮಸ್ಯೆ ದಾಖಲು", "issue_ack": "ನೋಡುತ್ತಿದ್ದಾರೆ", "issue_fixed": "ಸರಿಯಾಯಿತು", "floor": "ಯಂತ್ರ ಮಹಡಿ"},
 "ta": {"issue": "பிரச்சினை பதிவு", "issue_ack": "பார்க்கிறார்", "issue_fixed": "சரியானது", "floor": "இயந்திரத் தளம்"},
 "te": {"issue": "సమస్య నమోదు", "issue_ack": "చూస్తున్నారు", "issue_fixed": "సరైంది", "floor": "మెషిన్ ఫ్లోర్"},
 "ml": {"issue": "പ്രശ്നം രേഖപ്പെടുത്തി", "issue_ack": "നോക്കുന്നു", "issue_fixed": "ശരിയായി", "floor": "യന്ത്ര ഫ്ലോർ"},
 "mr": {"issue": "तक्रार नोंदली", "issue_ack": "बघत आहेत", "issue_fixed": "दुरुस्त", "floor": "मशीन फ्लोअर"},
 "bn": {"issue": "সমস্যা নথিভুক্ত", "issue_ack": "দেখছেন", "issue_fixed": "ঠিক হয়েছে", "floor": "মেশিন ফ্লোর"},
}


def install() -> None:
    from app.i18n import replies as main
    for lang, table in R.items():
        main.R.setdefault(lang, {}).update(table)
    for lang, table in CARD.items():
        main.CARD_TITLE.setdefault(lang, {}).update(table)


install()
