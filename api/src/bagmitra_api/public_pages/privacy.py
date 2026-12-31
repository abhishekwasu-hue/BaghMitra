"""Privacy policy text (Marathi first, English), built on docs/legal/DATA_INVENTORY.md.

Every statement here must match the code; items that depend on the live configuration are
marked "if turned on". The 30-day window (for requests by email and for the sign-in account
when no service role key is set) and the contact setting are defaults (OPEN_QUESTIONS
Q50-Q52). Change the text and LAST_UPDATED together.
"""

from __future__ import annotations

from html import escape

from bagmitra_api.public_pages.entity import CIN, LEGAL_NAME, REGISTERED_ADDRESS

LAST_UPDATED = {"mr": "३१ डिसेंबर २०२६", "en": "31 December 2026"}
DELETION_DAYS = {"mr": "३० दिवसांत", "en": "within 30 days"}

_IF = {"mr": "चालू केले असल्यास", "en": "if turned on"}


def _if(lang: str) -> str:
    return f'<span class="if">{_IF[lang]}</span>'


def contact_line(lang: str, email: str) -> str:
    if email:
        safe = escape(email)
        label = "ईमेल" if lang == "mr" else "Email"
        return f'<p>{label}: <a href="mailto:{safe}">{safe}</a></p>'
    if lang == "mr":
        return "<p>गोपनीयतेसाठीचा संपर्क ईमेल अजून इथे प्रसिद्ध केलेला नाही; तो लवकरच याच पानावर दिसेल.</p>"
    return (
        "<p>The privacy contact email is not published here yet; it will appear on this page.</p>"
    )


def grievance_line(lang: str, name: str, contact: str) -> str:
    """The grievance officer set on the server (MARKET_LINK_GRIEVANCE_NAME / _CONTACT, Q166).
    Empty name: nothing is shown."""
    if not name.strip():
        return ""
    who = escape(name.strip())
    reach = escape(contact.strip())
    if lang == "mr":
        tail = f", संपर्क: {reach}" if reach else ""
        return f"<p>तक्रार अधिकारी: {who}{tail}</p>"
    tail = f", contact: {reach}" if reach else ""
    return f"<p>Grievance Officer: {who}{tail}</p>"


_MARATHI_DIGITS = str.maketrans("0123456789", "०१२३४५६७८९")


def _mr(
    email: str,
    retention_days: int,
    photo_days: int,
    grievance: str,
    market_days: int = 180,
) -> str:
    i = _if("mr")
    market_days_mr = str(market_days).translate(_MARATHI_DIGITS)
    retention_days_mr = str(retention_days).translate(_MARATHI_DIGITS)
    photo_days_mr = str(photo_days).translate(_MARATHI_DIGITS)
    return f"""
<h2 id="mr-about">१. हे धोरण कशाबद्दल</h2>
<p>बागमित्र हे संत्रा आणि मोसंबी बागायतदारांसाठी बागेच्या नोंदींचे ॲप आहे. हे धोरण ॲप आणि
त्याचा सर्व्हर तुमची कोणती माहिती घेतात, ती कुठे ठेवतात, कोणाला जाते आणि तुमचे हक्क काय
आहेत ते सांगते. हे भारताच्या डिजिटल वैयक्तिक डेटा संरक्षण कायदा २०२३ (DPDP) नुसार आहे.</p>
<p><b>बागमित्र कोण चालवते:</b> {LEGAL_NAME} (CIN {CIN}), नोंदणीकृत कार्यालय:
{REGISTERED_ADDRESS}. DPDP कायद्यानुसार तुमच्या माहितीची जबाबदार "डेटा फिड्युशियरी"
(Data Fiduciary) ही कंपनी आहे. या धोरणात "आम्ही" म्हणजे ही कंपनी.</p>

<h2 id="mr-collect">२. आम्ही कोणती माहिती घेतो आणि का</h2>
<h3>खाते</h3>
<ul><li>मोबाइल नंबर (OTP ने लॉगिन) किंवा Google खाते. लॉगिन Supabase Auth करते; Google लॉगिनमध्ये
Google त्याच्या संमती-पानावर दाखवलेली माहिती (उदा. नाव, ईमेल) Supabase Auth ला देते. बागमित्रचा
सर्व्हर फक्त खात्याचा ओळख-क्रमांक आणि (असल्यास) मोबाइल नंबर वापरतो.</li></ul>
<h3>प्रोफाइल</h3>
<ul><li>नाव, भाषा, गाव, तालुका, जिल्हा, संपर्क नंबर (ऐच्छिक), आणि तुमच्या संमती: नोंदी साठवण्याची
संमती आणि WhatsApp सूचनांची संमती (ऐच्छिक). बागमित्र अजून WhatsApp संदेश पाठवत नाही; तुमची
निवड फक्त साठवली जाते.</li>
<li>जिल्हा आणि बागांचे पीक व क्षेत्र वापरून सरकारी सूचना तुमच्यासाठी निवडल्या जातात.</li></ul>
<h3>बागेच्या नोंदी (तुम्ही लिहिता त्या)</h3>
<ul><li>बाग: नाव, पीक, जात, क्षेत्र, झाडे, अंतर, सिंचन, पाण्याचा स्रोत, माती, बागेचे ठिकाण (GPS
बिंदू) आणि सीमा.</li>
<li>बहार, कामे व आठवणी, फवारणी, खते, पाणी, काढणी, मजूर (मजुराचे नाव, मजुरी, उचल), खर्च,
विक्री (व्यापाऱ्याचे नाव, वजन, दर, पैसे मिळाले का), पाहणी नोंदी, पीक विमा नोंद (विमा कंपनी,
पॉलिसी क्रमांक, रक्कम), माती/पाणी/पान तपासणीचे आकडे.</li>
<li>का: ॲप चालवण्यासाठी, तुमच्या दुसऱ्या फोनवर नोंदी दिसण्यासाठी आणि बॅकअपसाठी.</li></ul>
<h3>फोटो आणि फाइल</h3>
<ul><li>पाहणीचे फोटो, आणि फवारणी नोंद किंवा खर्चासोबत ठेवलेले कृषी केंद्राच्या बिलांचे फोटो,
फोनवरच राहतात. फोटो बॅकअप {i}: ते खाजगी Supabase Storage मध्ये जातात (Wi-Fi वर; तुम्ही
निवडल्यास मोबाइल डेटावरही). फोटो उघडण्याचा दुवा काही मिनिटांत आणि पाठवण्याचा दुवा दोन तासांत
संपतो. नोंद काढल्यावर तिचा फोटो फोनवरून जातो; बॅकअप घेतलेली प्रत खाते काढल्यावर पुसली
जाते.</li>
<li>रोग/कीड ओळखण्यासाठी पाठवलेला पिकाचा फोटो {i}: आधी ठिकाण, वेळ व फोनची माहिती (EXIF)
काढली जाते, मग AI सेवा (Anthropic) तो फोटो तपासते. रोग ओळख सुधारण्यासाठी फोटो व निकाल खाजगी
साठवणीत ठेवले जातात; आमचे तज्ञ ते तपासू शकतात. नोंदणीची संमती यासाठी लागू; प्रत्येक फोटोसाठी
परवानगी पुन्हा विचारली जात नाही.</li>
<li>कृषी केंद्राच्या बिलाचा फोटो, तुम्ही तो वाचायला निवडल्यास {i}: आधी EXIF काढली जाते, मग फक्त
बिल वाचण्यासाठी तो AI सेवेकडे (Anthropic) जातो. वाचण्यासाठी पाठवलेला फोटो व वाचलेली माहिती
सर्व्हरवर ठेवली जात नाही; मर्यादा मोजण्यासाठी फक्त वाचल्याची वेळ राहते. नोंदीसोबत ठेवलेला बिलाचा
फोटो फक्त फोटो बॅकअप चालू असल्यास, वर सांगितल्याप्रमाणे बॅकअप होतो. नोंदणीची संमती यासाठी
लागू.</li>
<li>पीक-नुकसान दाव्याचे फोटो, टिपा, तपासणी अहवालाच्या फाइल आणि योजनेच्या कागदपत्रांच्या खुणा फक्त
फोनवरच राहतात.</li></ul>
<h3>बाजार जोडणी (माल विक्री; वापरल्यासच)</h3>
<ul><li>बागायतदाराने विक्रीसाठी दाखवलेला माल (लॉट): पीक, जात, टन, दर्जा, काढणीचा काळ, स्वतःचा
अपेक्षित दर (ऐच्छिक), प्रोफाइलमधील गाव/तालुका/जिल्हा, आणि ॲपच्या कॅमेऱ्याने घेतलेले ३ ते ८ फोटो
त्यांच्या वेळेसह व GPS बिंदूसह. साठवण्यापूर्वी फोटोतील EXIF काढली जाते. GPS बिंदू फक्त फोटो
नकाशावरील बागेतच घेतले का हे तपासण्यासाठी वापरले जातात.</li>
<li>पडताळलेल्या व्यापारी/मध्यस्थांना लॉटमध्ये फक्त तुमचे पहिले नाव, पीक, जात, बागेचे एकर, टन,
दर्जा, फोटो, काढणीचा काळ आणि जिल्हा दिसतो; फोन, गाव, बाग किंवा GPS दिसत नाही.</li>
<li>तुम्ही एखाद्या व्यापाऱ्याची मागणी (interest) स्वीकारल्यावर: त्या व्यापाऱ्याला (आणि त्यात
नाव असलेल्या मध्यस्थाला) तुमचे नाव, प्रोफाइलचा फोन, गाव, तालुका, जिल्हा, बागेचे नाव आणि बागेचा
नकाशावरील बिंदू दिसतो; तुम्हाला त्यांचे नाव व फोन दिसतो.</li>
<li>व्यापारी, निर्यातदार, मध्यस्थ आणि सेवा देणारे नोंदणी करतात तेव्हा: नाव, फर्म, संपर्क फोन
(पडताळणीनंतर लॉगिन केलेल्या वापरकर्त्यांना दिसतो; नोंदणीपूर्वी हे सांगितले जाते), गावे/बाजार,
तालुका, जिल्हा, पिके किंवा सेवा क्षेत्र, नोंदणी क्रमांक (GSTIN, APMC, FSSAI, IEC, APEDA) आणि
कागदपत्रांचे फोटो (EXIF काढून) आमच्या हाताने तपासणीसाठी, आणि फसवणूक टाळण्यासाठी नोंदणीच्या वेळी
एकदाच अचूक GPS ठिकाण. अचूक बिंदू फक्त आमचे admin आणि तुम्ही पाहू शकता; इतरांना फक्त ठिकाणाचे नाव
व तारीख दिसते.</li>
<li>मूल्यांकन (स्टार व खुणा, मजकूर नाही), तक्रारी व त्यांचे फोटो (EXIF काढून), ब्लॉक, अटी
स्वीकारल्याची वेळ; एका फोनवरील दोन खात्यांनी एकमेकांना मूल्यांकन देऊ नये म्हणून फोनच्या push
token ची ओळख-खूण (hash, token नाही).</li>
<li>विक्री हंगाम पॅकेजसाठी तुम्ही ॲपबाहेर (UPI/रोख/बँक) केलेल्या देयकाची नोंद आमचे admin करतात:
रक्कम, पद्धत, देयक संदर्भ (UTR), तारीख, मुदत, पावती क्रमांक.</li></ul>
<h3>ठिकाण (location)</h3>
<ul><li>फक्त तुम्ही बागेचे ठिकाण/सीमा नोंदवता, दाव्याचा फोटो जोडता, बाजार जोडणीसाठी लॉटचा फोटो
घेता किंवा व्यापारी/मध्यस्थ/सेवा देणारे म्हणून नोंदणी करता तेव्हाच वाचले जाते. पार्श्वभूमीत ठिकाण
पाहिले जात नाही.</li></ul>
<h3>आवाज</h3>
<ul><li>आवाजाने लिहिताना फोनची स्वतःची बोलणे-ओळख सेवा (बहुतेक Android फोनवर Google ची) आवाजाचे
अक्षरात रूपांतर करते; ती सेवा तिच्या नियमांनुसार आवाज ऑनलाइन प्रक्रिया करू शकते. बागमित्रच्या
सर्व्हरला आवाज मिळत नाही. मोठ्याने वाचणे फोनवरच होते.</li></ul>
<h3>इतर</h3>
<ul><li>"संदेश तपासा": चिकटवलेला मजकूर अधिकृत सूचनांशी जुळवण्यासाठी सर्व्हरला जातो आणि कुठेही
साठवला जात नाही; फक्त त्याची लांबी आणि निकाल log मध्ये नोंदतो.</li>
<li>सरकारी सूचना पाहिली / बाजूला केली / आठवण हवी, आणि सूचना-वेळेच्या पसंती.</li>
<li>लेख किंवा उत्तर वाचून तुम्ही दिलेला प्रतिसाद (उदा. 👍 उपयोगी): तुमच्या खात्यासोबत साठवला
जातो; फक्त एकूण संख्या वापरली जाते, कोणी काय निवडले ते दाखवले जात नाही. खाते काढल्यावर पुसला जातो.</li>
<li>Push सूचना {i}: फोनचा push token (Firebase Cloud Messaging), म्हणजे हवामान धोका सूचना
आणि सरकारी योजनांच्या आठवणी फोनवर येतात. साइन-आउट केल्यावर किंवा खाते काढल्यावर token काढला
जातो. कामांच्या आठवणी फोनवरच ठरतात.</li>
<li>सर्व्हर log: प्रत्येक विनंतीची वेळ, मार्ग, निकाल आणि लागलेला वेळ — सुरक्षा आणि अडचणी
शोधण्यासाठी. IP पत्ता, query आणि नोंदींचा मजकूर log मध्ये नसतो. Log ला आकाराची मर्यादा आहे
(प्रत्येक सेवेसाठी सुमारे ५० MB); त्यापुढे जुने log आपोआप पुसले जातात. त्रुटी अहवाल सेवा
(Sentry) {i}: त्रुटींची माहिती तिथे जाते.</li>
<li>"अभिप्राय द्या": तुम्ही पाठवा दाबल्यावरच प्रकार (अडचण/सूचना/प्रश्न), लिहिलेला किंवा बोललेला
मजकूर, ॲपची आवृत्ती, फोनचे मॉडेल आणि (ऐच्छिक) screenshot (EXIF काढून) जातो. खाते काढल्यावर पुसला
जातो.</li>
<li>फोनवरचा छोटा log फोनवरच राहतो; तुम्ही "Logs पाठवा" दाबल्यासच तुम्ही निवडलेल्या ॲपने
जातो.</li>
<li>योजना (plan) आणि तिची मुदत. बागमित्र कार्ड किंवा बँक तपशील घेत नाही.</li></ul>

<h2 id="mr-where">३. माहिती कुठे ठेवली जाते</h2>
<ul><li>आधी तुमच्या फोनवर (ॲप ऑफलाइन चालते); इंटरनेट मिळाल्यावर ॲप नोंदी आपोआप सर्व्हरला पाठवते.</li>
<li>Supabase चा डेटाबेस (PostgreSQL) — आमच्या सेटअप मार्गदर्शकानुसार मुंबई (ap-south-1) भागात.
सर्व्हरवरचा स्वतंत्र डेटाबेस {i}: बागमित्रच्या भाड्याच्या सर्व्हरवर (VPS), Supabase ऐवजी.</li>
<li>फोटो बॅकअप {i}: खाजगी Supabase Storage.</li>
<li>डेटाबेसचा रोजचा बॅकअप: बागमित्रच्या सर्व्हरवर, १४ दिवस ठेवला जातो. फोनवरची माहिती Google
च्या Android बॅकअपमध्ये जात नाही.</li></ul>

<h2 id="mr-share">४. माहिती कोणाला जाते</h2>
<p>आम्ही तुमची माहिती विकत नाही आणि जाहिरातींसाठी वापरत नाही. फक्त या सेवा आमच्यासाठी काम
करतात:</p>
<ul><li><b>Supabase</b>: लॉगिन, डेटाबेस, फोटो साठवण.</li>
<li><b>SMS सेवा</b> (Supabase मध्ये निवडलेली): OTP पाठवण्यासाठी तुमचा नंबर.</li>
<li><b>Google</b>: Google लॉगिन (तुम्ही निवडल्यास); फोनची बोलणे-ओळख; push {i}.</li>
<li><b>Open-Meteo</b>: हवामानासाठी बागेचे ठिकाण सुमारे १ किमी पर्यंत गोल करून पाठवले जाते; नाव
किंवा नंबर नाही.</li>
<li><b>data.gov.in</b> (Agmarknet): बाजारभाव आणण्यासाठी फक्त पिकाचे नाव; तुमची माहिती नाही.</li>
<li><b>Anthropic</b> (AI) {i}: सरकारी GR/परिपत्रकाचा मजकूर, तपासणीचा पिकाचा फोटो आणि वाचायचा
बिलाचा फोटो (EXIF शिवाय); नाव, नंबर किंवा बागेचे ठिकाण नाही.</li>
<li><b>Sentry</b> {i}: त्रुटी अहवाल. <b>सर्व्हर भाड्याने देणारी कंपनी</b>: API चालवण्यासाठी.</li>
<li><b>बागमित्रचे इतर वापरकर्ते</b> (बाजार जोडणी वापरल्यासच): फक्त वर "बाजार जोडणी" मध्ये
सांगितलेली माहिती, सांगितलेल्या व्यक्तींना.</li>
<li>कायद्याने बंधनकारक असल्यासच सरकारी यंत्रणांना.</li></ul>

<h2 id="mr-keep">५. किती काळ ठेवतो</h2>
<ul><li>खाते चालू आहे तोपर्यंत. ॲपमध्ये नोंद काढल्यावर सर्व्हर ती "काढलेली" म्हणून खूण ठेवतो (इतर
फोनवरूनही ती जावी म्हणून) आणि sync साठी बदलांचा इतिहास ठेवतो. इतिहासातील बदलांचा मजकूर
{retention_days_mr} दिवसांनंतर पुसला जातो; त्यानंतर फक्त त्याची ओळख-खूण (hash) आणि आकार राहतो. सर्व्हरने
नाकारलेल्या बदलांचा मजकूर ठेवला जात नाही; फक्त त्याची ओळख-खूण (hash) आणि आकार.</li>
<li>तपासणीचे पिकाचे फोटो व निकाल: तपासणीपासून {photo_days_mr} दिवस ठेवले जातात, नंतर आपोआप
पुसले जातात. त्याआधी निकालाच्या पानावरील 'हा फोटो हटवा' बटणाने फोटो पुसता येतो; खाते काढल्यावर सर्व पुसले
जातात.</li>
<li>खाते काढल्यावर (ॲपमधून किंवा विनंतीने) सर्व्हरवरच्या नोंदी, इतिहास, फोनची नोंदणी, सूचनांच्या
खुणा आणि बॅकअप घेतलेले फोटो लगेच पुसले जातात. लॉगिन खाते (Supabase Auth) आपोआप किंवा
{DELETION_DAYS["mr"]} आम्ही हाताने काढतो. आमच्या रोजच्या डेटाबेस बॅकअपमधील प्रत १४ दिवसांत
संपते; होस्टिंग सेवेच्या स्वतःच्या बॅकअपमधील प्रत त्यांच्या मुदतीनंतर संपते. सर्व्हरवर फक्त
"एक खाते काढले" अशी, कोणतीही वैयक्तिक माहिती नसलेली नोंद राहते.</li>
<li>बाजार जोडणी: खाते काढल्यावर तुमची बाजार जोडणीतील माहिती लगेच लपवली जाते (दाखवलेले लॉट मागे
घेतले जातात) आणि {market_days_mr} दिवसांनंतर पुसली जाते (प्रोफाइल, पडताळणीच्या नोंदी व कागदपत्रे,
नोंदणीचे ठिकाण, तक्रारी, ब्लॉक, लॉट व त्यांचे फोटो). ही माहिती पुसली जात नाही: तुम्ही दिलेले व
तुम्हाला मिळालेले मूल्यांकन (नावाशिवाय दिसते), आधीच झालेली ओळख (introduction) इतर
व्यक्तीच्या नोंदीत (त्या लॉटचे फोटो व मजकूर पुसून), admin च्या कारवाईची नोंद (फक्त खाते
क्रमांक), फोनच्या push token ची ओळख-खूण आणि हंगाम पॅकेज देयकांच्या नोंदी.</li>
<li>योजनेच्या (plan) देयकांच्या नोंदी (कार्ड किंवा बँक तपशील नसलेल्या) हिशोबासाठी ठेवल्या
जातात.</li>
<li>Sign out केल्यावर नोंदी फोनवर राहतात; त्याच फोनवर दुसरे खाते सुरू केल्यास (सर्व नोंदी
पाठवून झाल्या असतील तर) आधीच्या खात्याच्या नोंदी आणि फोटो फोनवरून काढले जातात.</li></ul>

<h2 id="mr-rights">६. तुमचे हक्क</h2>
<ul><li><b>पाहणे:</b> तुमच्या सर्व नोंदी ॲपमध्ये दिसतात; हिशोब CSV आणि अहवाल PDF म्हणून शेअर
करता येतात. सर्व्हरवरच्या माहितीची प्रत ईमेलने मागता येते; ती आम्ही हाताने तयार करून
पाठवतो.</li>
<li><b>दुरुस्ती:</b> ॲपमध्ये नोंद आणि प्रोफाइल बदला.</li>
<li><b>पुसणे:</b> ॲपमधूनच खाते काढा, किंवा खाली दिलेल्या पद्धतीने विनंती करा.</li>
<li><b>संमती मागे घेणे:</b> WhatsApp संमती प्रोफाइलमध्ये बंद करता येते. नोंदी साठवण्याची संमती
ॲप चालण्यासाठी लागते; ती मागे घ्यायची असल्यास खाते पुसण्याची विनंती करा.</li>
<li><b>तक्रार आणि नामनिर्देशन:</b> तक्रार किंवा तुमच्या वतीने हक्क वापरणारी व्यक्ती नेमण्यासाठी
आम्हाला लिहा. समाधान न झाल्यास भारताच्या डेटा संरक्षण मंडळाकडे (Data Protection Board of India)
तक्रार करता येते.</li></ul>

<h2 id="mr-delete">७. खाते आणि माहिती पुसणे</h2>
<p><b>ॲपमधून:</b> प्रोफाइल → "माझे खाते आणि माहिती काढून टाका" → पुष्टीसाठी दिलेला शब्द
लिहा. सर्व्हरवरची माहिती आणि फोटो लगेच पुसले जातात, मग या फोनवरच्या नोंदी व फोटो पुसून ॲप
लॉगआउट होते. हे परत आणता येत नाही.</p>
<p><b>ॲप नसल्यास:</b> खालील संपर्कावर लिहा: लॉगिनचा मोबाइल नंबर किंवा Google ईमेल द्या. आम्ही
खात्री करून {DELETION_DAYS["mr"]} खाते आणि सर्व्हरवरची माहिती पुसतो आणि तसे कळवतो.</p>
<p>ॲप uninstall केल्यावरही फोनवरची माहिती जाते (ती Android बॅकअपमध्ये जात नाही).</p>

<h2 id="mr-children">८. मुले</h2>
<p>बागमित्र प्रौढ बागायतदारांसाठी आहे; १८ वर्षांखालील मुलांसाठी नाही. मुलाची माहिती नोंदली
गेली असल्यास कळवा, आम्ही ती पुसू.</p>

<h2 id="mr-security">९. सुरक्षा</h2>
<ul><li>ॲप आणि सर्व्हरमधील सर्व संवाद HTTPS ने. प्रत्येक विनंतीचा लॉगिन token तपासला जातो.</li>
<li>प्रत्येक खाते फक्त स्वतःच्या नोंदी पाहू/बदलू शकते (बाजार जोडणीत वर सांगितलेली माहिती
सोडून): सर्व्हर कोड प्रत्येक नोंदीचा मालक तपासतो. डेटाबेसचा थेट प्रवेश (Supabase Data API)
ॲपच्या लॉगिनसाठी पूर्ण बंद आहे; row-level
security हे आणखी एक संरक्षण म्हणून चालू आहे.</li>
<li>फोटो खाजगी साठवणीत, थोड्या वेळासाठीच्या दुव्यांनी. सर्व्हरच्या गुप्त चाव्या ॲपमध्ये नसतात.</li></ul>

<h2 id="mr-ai">१०. AI ने लिहिलेली माहिती</h2>
<p>या ॲपमधील बातम्या, लेख आणि ज्ञान लेख AI च्या मदतीने लिहिलेले आहेत. AI चूक करू शकते. कोणतीही
कृती (अर्ज, फवारणी, खर्च, विक्री) करण्यापूर्वी अधिकृत शासन निर्णय (GR) / संबंधित अधिकृत पोर्टल
किंवा कृषी तज्ज्ञांकडून माहिती तपासून घ्या. या माहितीतील चुकीमुळे झालेल्या नुकसानीस BaagMitra
जबाबदार राहणार नाही.</p>

<h2 id="mr-changes">११. बदल</h2>
<p>हे धोरण बदलल्यास नवीन मजकूर आणि "शेवटचा बदल" तारीख याच पानावर दिसेल.</p>

<h2 id="mr-contact">१२. संपर्क</h2>
{contact_line("mr", email)}
{grievance}
<p class="note">शेवटचा बदल: {LAST_UPDATED["mr"]}</p>
"""


def _en(
    email: str,
    retention_days: int,
    photo_days: int,
    grievance: str,
    market_days: int = 180,
) -> str:
    i = _if("en")
    return f"""
<h2 id="en-about">1. About this policy</h2>
<p>BaagMitra is an orchard record app for santra (orange) and mosambi (sweet lime) growers. This
policy explains what the app and its server collect, where it is stored, who receives it and
what your rights are, following India's Digital Personal Data Protection Act, 2023 (DPDP).</p>
<p><b>Who runs BaagMitra:</b> {LEGAL_NAME} (CIN {CIN}), registered office:
{REGISTERED_ADDRESS}. This company is the Data Fiduciary for your data under the DPDP Act.
"We" in this policy means this company.</p>

<h2 id="en-collect">2. What we collect and why</h2>
<h3>Account</h3>
<ul><li>Your mobile number (sign-in by OTP) or your Google account. Sign-in is handled by Supabase
Auth; with Google sign-in, Google shares the details shown on its consent screen (such as name
and email) with Supabase Auth. BaagMitra's server uses only the account id and, if present, the
mobile number.</li></ul>
<h3>Profile</h3>
<ul><li>Name, language, village, taluka, district, an optional contact number, and your consents:
storing your records, and (optional) WhatsApp reminders. BaagMitra does not send WhatsApp messages
yet; your choice is only saved.</li>
<li>Your district and your plots' crop and area are used to pick the government notices meant
for you.</li></ul>
<h3>Orchard records (what you enter)</h3>
<ul><li>Plots: name, crop, variety, area, trees, spacing, irrigation, water source, soil, the plot
location (a GPS point) and boundary.</li>
<li>Bahar cycles, tasks and reminders, sprays, fertiliser inputs, irrigation, harvest, labour
(worker name, wage, advance), expenses, sales (buyer name, quantity, rate, payment status),
scouting notes, crop insurance policy (insurer, policy number, amounts), soil / water / leaf
test values.</li>
<li>Why: to run the app, show your records on your other phones, and keep a backup.</li></ul>
<h3>Photos and files</h3>
<ul><li>Scouting photos, and agri-input shop bill photos kept with a spray record or an expense,
stay on your phone. Photo backup {i}: they are uploaded to a private Supabase Storage bucket (on
Wi-Fi, or on mobile data if you allow it). A link to open a photo expires within minutes; a link
to upload one expires within two hours. Deleting a record removes its photo from the phone; a
backed-up copy is erased with the account.</li>
<li>A crop photo you send to identify a disease or pest {i}: its location, time and phone
details (EXIF) are removed first, then an AI service (Anthropic) analyses it. The photo and
result are kept in private storage to improve disease identification; our experts may check
them. Your signup consent covers this; it is not asked again for each photo.</li>
<li>A photo of an agri-input shop bill, when you choose to read it {i}: its EXIF details are
removed first, then it is sent to an AI service (Anthropic) only to read the bill. The photo
sent for reading and what is read from it are not kept on the server; only the time of the read
is kept, to count the limits. A bill photo kept with a record is backed up only when photo
backup is on, as described above. Your signup consent covers this.</li>
<li>Crop-loss claim photos and notes, lab report files and the scheme document ticks stay on
your phone only.</li></ul>
<h3>Market link (selling your harvest; only if you use it)</h3>
<ul><li>A lot a grower offers for sale: crop, variety, tonnes, quality, harvest window, your own
asking rate (optional), the village / taluka / district from your profile, and 3 to 8 photos
taken in the app camera with their time and GPS point. Photo details (EXIF) are removed before
storing. The GPS points are used only to check that the photos were taken in your mapped
plot.</li>
<li>Verified traders and brokers see only your first name, crop, variety, orchard acres,
tonnes, quality, photos, harvest window and district of a lot; never your phone, village, plot
or GPS.</li>
<li>When you accept a trader's interest: that trader (and the broker named in it) sees your
name, profile phone, village, taluka, district, plot name and the plot's map pin; you see
their name and phone.</li>
<li>When a trader, exporter, broker or service provider registers: name, firm, contact phone
(shown to signed-in users once verified; you are told this before you submit), villages /
markets, taluka, district, crops or service areas, registration numbers (GSTIN, APMC, FSSAI,
IEC, APEDA) and document photos (EXIF removed) for our manual check, and one precise GPS
reading at registration, to prevent fraud. The exact point is seen only by our admin and by
you; others see the place name and date.</li>
<li>Ratings (stars and tags, no text), reports and their photos (EXIF removed), blocks, and
when you accepted the terms; a fingerprint (hash, not the token) of your phone's push token,
so two accounts on one phone cannot rate each other.</li>
<li>For a season sale package, our admin records the payment you made outside the app (UPI,
cash or bank): amount, method, payment reference (UTR), date, validity and receipt
number.</li></ul>
<h3>Location</h3>
<ul><li>Read only when you mark a plot location or boundary, add a claim photo, take a lot photo
for the market link, or register as a trader, broker or service provider. There is no
background tracking.</li></ul>
<h3>Voice</h3>
<ul><li>Voice typing uses your phone's own speech service (on most Android phones, Google's),
which may process the audio online under its own terms. BaagMitra's server never receives audio.
Reading aloud happens on the phone.</li></ul>
<h3>Other</h3>
<ul><li>"Check a message": the pasted text is sent to our server to compare with official
notices and is not stored anywhere; only its length and the result are logged.</li>
<li>Which government notices you saw, dismissed or asked to be reminded of, and your
notification preferences.</li>
<li>The reaction you give after reading an article or an answer (for example 👍 useful):
stored with your account; only the totals are used, who chose what is never shown. Erased
with the account.</li>
<li>Push alerts {i}: your phone's push token (Firebase Cloud Messaging), so weather risk
alerts and government scheme reminders reach your phone. It is removed when you sign out or
delete your account. Task reminders are scheduled on the phone.</li>
<li>Server logs: time, path, result and duration of each request, for security and
troubleshooting. They do not contain your IP address, query strings or record contents. Logs
are capped in size (about 50 MB per service); older lines are deleted automatically. Error
reporting (Sentry) {i}: receives error details.</li>
<li>"Give feedback": only when you tap Send, the kind (problem / suggestion / question), the
typed or spoken text, the app version, the phone model and an optional screenshot (EXIF
removed). Erased with the account.</li>
<li>A small log on the phone stays there unless you tap "Send logs" and pick an app.</li>
<li>Your plan and its period. BaagMitra does not collect card or bank details.</li></ul>

<h2 id="en-where">3. Where it is stored</h2>
<ul><li>First on your phone (the app works offline); the app sends your records to the server on
its own whenever it is online.</li>
<li>In a Supabase PostgreSQL database, in the Mumbai (ap-south-1) region per our setup guide. The
server's own database {i}: on BaagMitra's rented server (VPS) instead.</li>
<li>Photo backup {i}: private Supabase Storage.</li>
<li>Nightly database backups: on BaagMitra's server, kept for 14 days. Data on the phone is not
included in Google's Android backup.</li></ul>

<h2 id="en-share">4. Who receives it</h2>
<p>We do not sell your data or use it for advertising. Only these services process it for us:</p>
<ul><li><b>Supabase</b>: sign-in, database, photo storage.</li>
<li><b>SMS provider</b> (chosen in Supabase): your number, to send the OTP.</li>
<li><b>Google</b>: Google sign-in (if you choose it); the phone's speech service; push {i}.</li>
<li><b>Open-Meteo</b>: for weather, the plot location rounded to about 1 km; no name or
number.</li>
<li><b>data.gov.in</b> (Agmarknet): only crop names, to fetch mandi prices; none of your
data.</li>
<li><b>Anthropic</b> (AI) {i}: the text of government GRs and circulars, crop photos sent
for analysis and bill photos sent to be read (without EXIF); no name, number or plot
location.</li>
<li><b>Sentry</b> {i}: error reports. <b>The server hosting company</b>: to run the API.</li>
<li><b>Other BaagMitra users</b> (only if you use the market link): only what section 2
"Market link" describes, to the people it names.</li>
<li>Government authorities only where the law requires it.</li></ul>

<h2 id="en-keep">5. How long we keep it</h2>
<ul><li>While your account is active. When you delete a record in the app, the server keeps a
"deleted" mark (so it disappears from your other phones too) and a history of changes used for
sync. The contents of a change in that history are erased after {retention_days} days; only a
fingerprint (hash) and its size remain. For a change the server rejects, only a fingerprint (hash)
and its size are kept, not its contents.</li>
<li>Analysed crop photos and results: kept for {photo_days} days from the analysis, then
deleted automatically; earlier with the "Delete this photo" button on the result, and all
with the account.</li>
<li>When the account is deleted (in the app or on request), the server records, history,
registered devices, notice marks and backed-up photos are erased at once. The sign-in account
(Supabase Auth) is removed automatically, or by us by hand {DELETION_DAYS["en"]}. Copies in our
nightly database backups expire within 14 days; copies in the hosting service's own backups
expire on its schedule. The server keeps only a record that "an account was deleted", with no
personal data.</li>
<li>Market link: when the account is deleted, your market-link data is hidden at once (offered
lots are withdrawn) and erased after {market_days} days (profiles, verification records and
documents, the registration location, reports, blocks, lots and their photos). Not erased:
ratings you gave and received (shown without a name), an introduction already made, in the
other person's records (with that lot's photos and text removed), the log of admin actions
(account id only), the fingerprint of your phone's push token, and season package payment
records.</li>
<li>Records of plan payments (with no card or bank details) are kept for accounting.</li>
<li>Signing out keeps the records on the phone. If another account signs in on the same phone
(after everything was sent), the previous account's records and photos are removed from the
phone.</li></ul>

<h2 id="en-rights">6. Your rights</h2>
<ul><li><b>Access:</b> all your records are visible in the app; accounts can be shared as CSV and
reports as PDF. You can ask by email for a copy of what the server holds; we prepare it by hand
and send it to you.</li>
<li><b>Correction:</b> edit records and your profile in the app.</li>
<li><b>Erasure:</b> delete the account in the app, or ask as described below.</li>
<li><b>Withdrawing consent:</b> turn off the WhatsApp consent in Profile. Consent to store
records is needed for the app to work; to withdraw it, ask for your account to be deleted.</li>
<li><b>Grievance and nomination:</b> write to us to raise a grievance or to nominate a person to
exercise your rights. If not resolved, you may complain to the Data Protection Board of
India.</li></ul>

<h2 id="en-delete">7. Deleting your account and data</h2>
<p><b>In the app:</b> Profile → "Delete my account and data" → type the word shown to confirm.
Your server data and photos are erased at once; then the records and photos on this phone are
removed and the app signs out. This cannot be undone.</p>
<p><b>Without the app:</b> write to the contact below with the mobile number or Google email you
sign in with. After confirming it is you, we erase the account and its server data
{DELETION_DAYS["en"]} and tell you.</p>
<p>Uninstalling the app also removes the data on the phone (it is not included in Android
backup).</p>

<h2 id="en-children">8. Children</h2>
<p>BaagMitra is meant for adult growers, not for children under 18. If a child's data was
entered, tell us and we will delete it.</p>

<h2 id="en-security">9. Security</h2>
<ul><li>All traffic between the app and the server uses HTTPS; every request's sign-in token is
verified.</li>
<li>Each account can read and change only its own records (apart from what the market link
shows, as described in section 2): the server code checks the owner of every record. Direct
database access (the Supabase Data API) is closed to app sign-ins;
row-level security stays on as a further guard.</li>
<li>Photos are in private storage behind short-lived links. Server secrets are never in the
app.</li></ul>

<h2 id="en-ai">10. AI-written information</h2>
<p>The news, articles and knowledge articles in this app are written with the help of AI. AI can
make mistakes. Before any action (an application, a spray, an expense, a sale), check the
information against the official government resolution (GR) / the relevant official portal or
with an agriculture expert. BaagMitra is not responsible for any loss caused by a mistake in this
information.</p>

<h2 id="en-changes">11. Changes</h2>
<p>If this policy changes, the new text and its "last updated" date appear on this page.</p>

<h2 id="en-contact">12. Contact</h2>
{contact_line("en", email)}
{grievance}
<p class="note">Last updated: {LAST_UPDATED["en"]}</p>
"""


def section(  # noqa: PLR0913 - one value per setting the text names
    lang: str,
    email: str,
    retention_days: int,
    photo_days: int = 730,
    grievance_officer: tuple[str, str] = ("", ""),
    market_days: int = 180,
) -> str:
    """One language's full policy as a `<section>` (anchor `#mr` or `#en`).
    `retention_days`: SYNC_PAYLOAD_RETENTION_DAYS (LD-09); `photo_days`:
    PHOTO_AI_RETENTION_DAYS (Q135); `grievance_officer`: (name, contact) from
    MARKET_LINK_GRIEVANCE_NAME / _CONTACT (Q166); `market_days`:
    MARKET_LINK_ERASE_AFTER_DAYS (Q68)."""
    write = _mr if lang == "mr" else _en
    grievance = grievance_line(lang, *grievance_officer)
    body = write(email, retention_days, photo_days, grievance, market_days)
    return f'<section id="{lang}" lang="{lang}">{body}</section>'
