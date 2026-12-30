import re
import sqlite3
from pathlib import Path

DB_PATH = Path(__file__).with_name("yuva_nex.db")

STOPWORDS = {
    "the", "and", "for", "with", "about", "that", "this", "from", "your",
    "have", "what", "where", "when", "who", "how", "why", "can", "could",
    "would", "should", "will", "into", "tell", "give", "show", "help",
    "please", "want", "need", "know", "more", "some", "best", "good",
    "like", "just", "there", "here", "are", "was", "were", "you", "they",
    "explore", "suggest", "information", "details", "list",
}

# Maps common regional and multilingual names to search tokens.
SYNONYM_MAP = {
    "vizag": ["visakhapatnam", "beach"],
    "విశాఖ": ["visakhapatnam", "vizag"],
    "విశాఖపట్నం": ["visakhapatnam", "vizag"],
    "వైజాగ్": ["visakhapatnam", "vizag"],
    "అరకు": ["araku", "valley", "coffee"],
    "బొర్రా": ["borra", "caves"],
    "తిరుపతి": ["tirupati", "temple", "pilgrimage"],
    "విజయవాడ": ["vijayawada", "kanaka", "durga"],
    "అమరావతి": ["amaravati", "buddhist", "heritage"],
    "గండికోట": ["gandikota", "canyon", "fort"],
    "కూచిపూడి": ["kuchipudi", "dance", "classical"],
    "కళంకారి": ["kalamkari", "craft", "textile"],
    "ఉద్యోగం": ["career", "jobs", "internship"],
    "ఉద్యోగాలు": ["career", "jobs", "internship"],
    "కెరీర్": ["career", "jobs", "skills"],
    "ఇంటర్న్‌షిప్": ["internship", "students"],
    "నైపుణ్యాలు": ["skills", "training", "apssdc"],
    "పర్యాటకం": ["tourism", "destinations", "travel"],
    "ప్రదేశాలు": ["tourism", "destinations", "places"],
    "సంస్కృతి": ["culture", "heritage", "traditions"],
    "వారసత్వం": ["culture", "heritage", "history"],
    "నృత్యం": ["kuchipudi", "dance"],
    "కళలు": ["kalamkari", "craft", "art"],
    "job": ["jobs", "career", "internship"],
    "work": ["jobs", "career", "internship"],
    "course": ["skills", "training", "career"],
    "training": ["skills", "apssdc", "career"],
    "places": ["tourism", "destinations"],
    "travel": ["tourism", "destinations"],
    "trip": ["tourism", "destinations"],
    "dance": ["kuchipudi", "culture"],
    "art": ["kalamkari", "craft", "culture"],
    "temple": ["tirupati", "vijayawada", "heritage"],
    "hill": ["araku", "valley"],
    "hills": ["araku", "valley"],
    "beach": ["visakhapatnam", "vizag"],
    "telangana": ["hyderabad", "warangal", "ramappa"],
    "తెలంగాణ": ["telangana", "hyderabad"],
    "तेलंगाना": ["telangana", "hyderabad", "warangal"],
    "హైదరాబాద్": ["hyderabad", "charminar", "golconda"],
    "हैदराबाद": ["hyderabad", "charminar", "golconda"],
    "వరంగల్": ["warangal", "ramappa", "thousand pillar"],
    "वारंगल": ["warangal", "ramappa", "thousand pillar"],
    "రామప్ప": ["ramappa", "unesco", "temple"],
    "रामप्पा": ["ramappa", "unesco", "temple"],
    "पर्यटन": ["tourism", "destinations", "travel"],
    "विरासत": ["heritage", "culture", "history"],
    "संस्कृति": ["culture", "heritage", "traditions"],
    "नौकरी": ["job", "jobs", "career"],
    "करियर": ["career", "jobs", "internship"],
    "इंटर्नशिप": ["internship", "students", "career"],
    "कौशल": ["skills", "training", "career"],
    "यात्रा": ["travel", "tourism", "destinations"],
}

TOKEN_RE = re.compile(r"[a-zA-Z0-9\u0900-\u097F\u0C00-\u0C7F]+")

SEED = [
    (
        "Andhra Pradesh tourism",
        "ఆంధ్రప్రదేశ్ పర్యాటకం",
        "tourism",
        "Explore Andhra Pradesh destinations such as Visakhapatnam, Araku Valley, Borra Caves, "
        "Vijayawada, Amaravati, Tirupati, Srisailam and Gandikota. Check official tourism sources "
        "for current timings, tickets, transport and travel advisories.",
        "ఆంధ్రప్రదేశ్‌లో విశాఖపట్నం, అరకు లోయ, బొర్రా గుహలు, విజయవాడ, అమరావతి, తిరుపతి, శ్రీశైలం "
        "మరియు గండికోట వంటి ప్రసిద్ధ పర్యాటక ప్రదేశాలు ఉన్నాయి. తాజా సమయాలు, టికెట్లు మరియు ప్రయాణ "
        "వివరాల కోసం అధికారిక పర్యాటక వెబ్‌సైట్లను చూడండి.",
        "andhra pradesh ap tourism destinations travel places vizag araku caves tirupati vijayawada gandikota srisailam",
    ),
    (
        "Araku Valley",
        "అరకు లోయ",
        "tourism",
        "Araku Valley is a scenic hill destination in the Eastern Ghats of Andhra Pradesh, known for "
        "lush valleys, coffee plantations, tribal museums and pleasant weather. Verify local travel "
        "conditions and opening hours before visiting.",
        "అరకు లోయ ఆంధ్రప్రదేశ్ తూర్పు కనుమలలో ఉన్న అందమైన కొండ ప్రాంతం. ఇది పచ్చని లోయలు, కాఫీ తోటలు "
        "మరియు గిరిజన సంస్కృతికి ప్రసిద్ధి. ప్రయాణానికి ముందు స్థానిక పరిస్థితులు నిర్ధారించుకోండి.",
        "araku valley hills coffee eastern ghats scenic train tribal nature",
    ),
    (
        "Visakhapatnam",
        "విశాఖపట్నం (వైజాగ్)",
        "tourism",
        "Visakhapatnam, popularly known as Vizag, is a vibrant coastal city featuring RK Beach, "
        "Kailasagiri hilltop park, the Submarine Museum and scenic viewpoints along the coast. "
        "Check local official sources for current timings and access.",
        "విశాఖపట్నం అందమైన తీరప్రాంత నగరం. ఆర్కే బీచ్, కైలాసగిరి, సబ్‌మెరైన్ మ్యూజియం మరియు సముద్ర "
        "తీర దృశ్యాలు ఇక్కడ ప్రధాన ఆకర్షణలు. తాజా సమయాల కోసం అధికారిక సమాచారాన్ని చూడండి.",
        "visakhapatnam vizag beach rk kailasagiri submarine coastal sea city",
    ),
    (
        "Borra Caves",
        "బొర్రా గుహలు",
        "tourism",
        "Borra Caves are natural limestone caves located in the Ananthagiri hills near Araku Valley, "
        "famous for dramatic stalactite and stalagmite formations and illuminated walkways. "
        "Confirm visiting hours and ticket details on official portals.",
        "బొర్రా గుహలు అరకు లోయ సమీపంలోని అనంతగిరి కొండలలో ఉన్న సహజ సున్నపురాయి గుహలు. ఇవి అద్భుతమైన "
        "శిలా ఆకృతులకు ప్రసిద్ధి. సందర్శన సమయాలు మరియు టికెట్ వివరాలు అధికారిక పోర్టల్‌లో చూడండి.",
        "borra caves limestone ananthagiri araku stalactite nature",
    ),
    (
        "Tirupati",
        "తిరుపతి",
        "tourism",
        "Tirupati is one of India's most revered pilgrimage cities, home to the Tirumala hills and "
        "Sri Venkateswara temple along with nearby spiritual and heritage sites. Always book darshan "
        "and accommodation through official channels.",
        "తిరుపతి భారతదేశంలోని ప్రసిద్ధ పుణ్యక్షేత్రం. తిరుమల కొండలపై ఉన్న శ్రీ వేంకటేశ్వర స్వామి ఆలయం "
        "ప్రపంచ ప్రసిద్ధి. దర్శనం మరియు వసతి కోసం ఎప్పుడూ అధికారిక వెబ్‌సైట్లను మాత్రమే ఉపయోగించండి.",
        "tirupati tirumala temple pilgrimage venkateswara darshan spiritual",
    ),
    (
        "Gandikota",
        "గండికోట",
        "tourism",
        "Gandikota is a historic village in Kadapa district overlooking a dramatic gorge carved by the "
        "Pennar River, often called the Grand Canyon of India. Its fort walls and river views make it "
        "a memorable destination.",
        "గండికోట కడప జిల్లాలోని చారిత్రక ప్రదేశం. పెన్నార్ నది లోయ దృశ్యాలతో దీనిని భారతదేశపు గ్రాండ్ "
        "కాన్యన్ అంటారు. కోట గోడలు మరియు సూర్యాస్తమయ దృశ్యాలు ఎంతో ఆకర్షణీయంగా ఉంటాయి.",
        "gandikota canyon fort pennar river kadapa sunset adventure",
    ),
    (
        "Vijayawada and Amaravati",
        "విజయవాడ మరియు అమరావతి",
        "tourism",
        "Vijayawada sits along the Krishna River and is known for the Kanaka Durga Temple and lively "
        "culture. Nearby Amaravati is celebrated for its ancient Buddhist heritage sites, stupa "
        "remains and museums.",
        "విజయవాడ కృష్ణా నది తీరంలోని ప్రముఖ నగరం, కనకదుర్గమ్మ ఆలయానికి ప్రసిద్ధి. సమీపంలోని అమరావతి "
        "ప్రాచీన బౌద్ధ వారసత్వ స్థలాలు మరియు మ్యూజియాలకు పేరుగాంచింది.",
        "vijayawada amaravati krishna river kanaka durga buddhist stupa capital",
    ),
    (
        "Youth career guidance",
        "యువత కెరీర్ మార్గదర్శనం",
        "careers",
        "For career planning, identify your interests, compare course requirements, build practical "
        "projects, prepare a clear resume and apply through verified employer or institution websites. "
        "Never pay an unverified recruiter for a job offer.",
        "కెరీర్ ప్రణాళిక కోసం మీ ఆసక్తులను గుర్తించి, ఆచరణాత్మక నైపుణ్యాలను పెంచుకోండి, స్పష్టమైన "
        "రెజ్యూమ్ సిద్ధం చేసి అధికారిక సంస్థల వెబ్‌సైట్ల ద్వారా మాత్రమే దరఖాస్తు చేయండి. ఉద్యోగం కోసం "
        "ఎలాంటి అనుమానాస్పద రుసుములు చెల్లించకండి.",
        "career jobs internship resume portfolio skills youth guidance interview",
    ),
    (
        "Finding internships",
        "ఇంటర్న్‌షిప్ అవకాశాలు",
        "careers",
        "Look for internships through official company career pages, college placement cells, "
        "government portals and reputable job platforms. Verify the organisation, role description, "
        "location, stipend and application deadline before sharing personal information.",
        "ఇంటర్న్‌షిప్‌ల కోసం అధికారిక కంపెనీ వెబ్‌సైట్లు, కళాశాల ప్లేస్‌మెంట్ సెల్స్ మరియు ప్రభుత్వ "
        "పోర్టళ్లను చూడండి. వ్యక్తిగత వివరాలు పంచుకునే ముందు సంస్థ మరియు గడువు తేదీలను నిర్ధారించుకోండి.",
        "internship jobs students fresher placement application stipend",
    ),
    (
        "Skill development and training",
        "నైపుణ్యాభివృద్ధి మరియు శిక్షణ",
        "careers",
        "Young people in Andhra Pradesh can explore skill development programs, coding bootcamps, "
        "vocational courses and certifications through state skill initiatives like APSSDC, national "
        "portals and accredited universities. Always verify batch dates and fees on official sites.",
        "ఆంధ్రప్రదేశ్ యువత ఏపీఎస్ఎస్‌డీసీ వంటి రాష్ట్ర నైపుణ్యాభివృద్ధి కార్యక్రమాలు, జాతీయ పోర్టళ్లు "
        "మరియు గుర్తింపు పొందిన సంస్థల ద్వారా కోడింగ్, వృత్తిపరమైన శిక్షణ మరియు సర్టిఫికేషన్లు పొందవచ్చు. "
        "వివరాలను అధికారిక సైట్లలో నిర్ధారించుకోండి.",
        "skills training apssdc courses bootcamp certification youth employment startup",
    ),
    (
        "Andhra Pradesh cultural heritage",
        "ఆంధ్రప్రదేశ్ సాంస్కృతిక వారసత్వం",
        "culture",
        "Andhra Pradesh has a rich heritage of temples, Buddhist sites, handloom crafts, classical "
        "dance, music, spicy cuisine and regional festivals like Sankranti and Ugadi. Examples include "
        "Kuchipudi dance, Kalamkari textiles and Amaravati Buddhist heritage.",
        "ఆంధ్రప్రదేశ్‌లో ఆలయాలు, బౌద్ధ స్థలాలు, చేనేత కళలు, శాస్త్రీయ నృత్యం, సంగీతం, రుచికరమైన "
        "వంటకాలు మరియు సంక్రాంతి, ఉగాది వంటి పండుగలతో కూడిన గొప్ప వారసత్వం ఉంది.",
        "culture heritage history festivals sankranti ugadi cuisine temples buddhist amaravati traditions",
    ),
    (
        "Kuchipudi",
        "కూచిపూడి",
        "culture",
        "Kuchipudi is a celebrated classical dance tradition originating in Andhra Pradesh. It blends "
        "expressive storytelling, rhythmic footwork, classical music and graceful dance-drama.",
        "కూచిపూడి ఆంధ్రప్రదేశ్‌లో ఉద్భవించిన ప్రసిద్ధ శాస్త్రీయ నృత్య కళ. ఇది భావవ్యక్తీకరణ, లయబద్ధమైన "
        "పాదకదలికలు, సంగీతం మరియు నాట్యాన్ని అందంగా మిళితం చేస్తుంది.",
        "kuchipudi dance classical music drama tradition heritage",
    ),
    (
        "Kalamkari",
        "కళంకారి",
        "culture",
        "Kalamkari is a traditional hand-painted or block-printed textile art famous for intricate "
        "mythological and floral motifs using natural dyes. Srikalahasti and Machilipatnam are two "
        "historic centres of Kalamkari art in Andhra Pradesh.",
        "కళంకారి అనేది సహజ రంగులతో చేతితో చిత్రించిన లేదా బ్లాక్-ప్రింట్ చేసిన సాంప్రదాయ వస్త్ర కళ. "
        "శ్రీకాళహస్తి మరియు మచిలీపట్నం ఈ కళకు ప్రసిద్ధ కేంద్రాలు.",
        "kalamkari craft textile handloom art srikalahasti machilipatnam dyes",
    ),
]

TELANGANA_SEED = [
    (
        "Telangana tourism",
        "తెలంగాణ పర్యాటకం",
        "तेलंगाना पर्यटन",
        "telangana-tourism",
        "Explore Telangana destinations including Hyderabad, Warangal, Ramappa Temple, and the region's historic forts and lakes. Check official tourism sources for current timings, tickets, transport, and travel advisories.",
        "హైదరాబాద్, వరంగల్, రామప్ప దేవాలయం మరియు చారిత్రక కోటలు, సరస్సులు తెలంగాణలో చూడదగిన ప్రదేశాలు. తాజా సమయాలు, టికెట్లు మరియు ప్రయాణ సూచనల కోసం అధికారిక పర్యాటక సమాచారాన్ని చూడండి.",
        "हैदराबाद, वारंगल, रामप्पा मंदिर तथा ऐतिहासिक किले और झीलें तेलंगाना के प्रमुख दर्शनीय स्थल हैं। समय, टिकट और यात्रा सलाह के लिए आधिकारिक पर्यटन स्रोत देखें।",
        "telangana tourism destinations travel hyderabad warangal ramappa తెలంగాణ పర్యాటకం तेलंगाना पर्यटन",
    ),
    (
        "Hyderabad heritage and tourism",
        "హైదరాబాద్ వారసత్వం మరియు పర్యాటకం",
        "हैदराबाद की विरासत और पर्यटन",
        "telangana-tourism",
        "Hyderabad offers heritage landmarks such as Charminar, Golconda Fort, Chowmahalla Palace, and the Salar Jung Museum, alongside its food and contemporary city experiences. Confirm opening hours and ticket details through official sources.",
        "చార్మినార్, గోల్కొండ కోట, చౌమహల్లా ప్యాలెస్ మరియు సాలార్ జంగ్ మ్యూజియం హైదరాబాద్‌లోని ముఖ్యమైన వారసత్వ ప్రదేశాలు. సందర్శన సమయాలు, టికెట్లను అధికారిక వనరుల్లో నిర్ధారించుకోండి.",
        "चारमीनार, गोलकोंडा किला, चौमहल्ला पैलेस और सालार जंग संग्रहालय हैदराबाद के प्रमुख विरासत स्थल हैं। जाने से पहले समय और टिकट की जानकारी आधिकारिक स्रोतों से जाँचें।",
        "hyderabad telangana charminar golconda chowmahalla salar jung heritage हैदराबाद चारमीनार गोलकोंडा హైదరాబాద్ చార్మినార్",
    ),
    (
        "Warangal and Ramappa Temple",
        "వరంగల్ మరియు రామప్ప దేవాలయం",
        "वारंगल और रामप्पा मंदिर",
        "telangana-tourism",
        "Warangal is known for its Kakatiya heritage, including the historic fort and Thousand Pillar Temple. Ramappa Temple, also known as the Rudreshwara Temple, is a UNESCO World Heritage Site in Telangana. Verify local access and timings before travelling.",
        "కాకతీయుల వారసత్వానికి వరంగల్ ప్రసిద్ధి. ఇక్కడి కోట, వేయి స్తంభాల గుడితో పాటు, రుద్రేశ్వర దేవాలయం అని కూడా పిలిచే రామప్ప దేవాలయం తెలంగాణలోని యునెస్కో ప్రపంచ వారసత్వ ప్రదేశం. ప్రయాణానికి ముందు తాజా వివరాలు తెలుసుకోండి.",
        "वारंगल काकतीय विरासत, ऐतिहासिक किले और हजार स्तंभ मंदिर के लिए प्रसिद्ध है। रुद्रेश्वर मंदिर के नाम से भी जाना जाने वाला रामप्पा मंदिर तेलंगाना का यूनेस्को विश्व धरोहर स्थल है। यात्रा से पहले स्थानीय समय और पहुँच की जानकारी जाँचें।",
        "warangal telangana kakatiya fort thousand pillar temple ramappa rudreshwara unesco వరంగల్ రామప్ప वारंगल रामप्पा",
    ),
]


def connect():
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    return conn


def init_db():
    with connect() as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS knowledge (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                title TEXT NOT NULL,
                title_te TEXT DEFAULT '',
                title_hi TEXT DEFAULT '',
                category TEXT NOT NULL,
                content TEXT NOT NULL,
                content_te TEXT DEFAULT '',
                content_hi TEXT DEFAULT '',
                keywords TEXT DEFAULT ''
            )
        """)
        # Safe schema migration for databases created by the starter version
        columns = {row["name"] for row in conn.execute("PRAGMA table_info(knowledge)").fetchall()}
        if "title_te" not in columns:
            conn.execute("ALTER TABLE knowledge ADD COLUMN title_te TEXT DEFAULT ''")
        if "content_te" not in columns:
            conn.execute("ALTER TABLE knowledge ADD COLUMN content_te TEXT DEFAULT ''")
        if "title_hi" not in columns:
            conn.execute("ALTER TABLE knowledge ADD COLUMN title_hi TEXT DEFAULT ''")
        if "content_hi" not in columns:
            conn.execute("ALTER TABLE knowledge ADD COLUMN content_hi TEXT DEFAULT ''")

        conn.execute("""
            CREATE TABLE IF NOT EXISTS conversations (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                session_id TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                language TEXT DEFAULT 'en',
                created_at TEXT DEFAULT CURRENT_TIMESTAMP
            )
        """)
        conn.execute(
            "CREATE INDEX IF NOT EXISTS idx_conversations_session ON conversations(session_id, id)"
        )

        count = conn.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]
        if count == 0:
            conn.executemany(
                """
                INSERT INTO knowledge (title, title_te, category, content, content_te, keywords)
                VALUES (?, ?, ?, ?, ?, ?)
                """,
                SEED,
            )
        for item in TELANGANA_SEED:
            title = item[0]
            exists = conn.execute(
                "SELECT 1 FROM knowledge WHERE title = ? LIMIT 1", (title,)
            ).fetchone()
            if not exists:
                conn.execute(
                    """
                    INSERT INTO knowledge
                        (title, title_te, title_hi, category, content, content_te, content_hi, keywords)
                    VALUES (?, ?, ?, ?, ?, ?, ?, ?)
                    """,
                    item,
                )


def _extract_tokens(query):
    raw = [t.lower() for t in TOKEN_RE.findall(query or "")]
    tokens = []
    for token in raw:
        if len(token) < 2:
            continue
        if token in STOPWORDS:
            continue
        tokens.append(token)
        if token in SYNONYM_MAP:
            tokens.extend(SYNONYM_MAP[token])
    # Deduplicate while preserving order
    return list(dict.fromkeys(tokens))


def search_knowledge(query, limit=4):
    tokens = _extract_tokens(query)
    if not tokens:
        return []

    with connect() as conn:
        rows = conn.execute("SELECT * FROM knowledge").fetchall()

    scored = []
    for row in rows:
        item = dict(row)
        title_text = " ".join(
            item.get(field, "") for field in ("title", "title_te", "title_hi")
        ).lower()
        keyword_text = f"{item.get('category', '')} {item.get('keywords', '')}".lower()
        content_text = " ".join(
            item.get(field, "") for field in ("content", "content_te", "content_hi")
        ).lower()

        score = 0
        for token in tokens:
            if token in title_text:
                score += 4
            if token in keyword_text:
                score += 3
            if token in content_text:
                score += 1

        if score > 0:
            scored.append((score, item))

    scored.sort(key=lambda pair: pair[0], reverse=True)
    return [item for _, item in scored[:limit]]


def add_knowledge(
    title, category, content, keywords="", title_te="", content_te="", title_hi="", content_hi=""
):
    with connect() as conn:
        cur = conn.execute(
            """
            INSERT INTO knowledge
                (title, title_te, title_hi, category, content, content_te, content_hi, keywords)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (title, title_te, title_hi, category, content, content_te, content_hi, keywords),
        )
        return cur.lastrowid


def list_knowledge():
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT id, title, title_te, title_hi, category, content, content_te, content_hi, keywords
            FROM knowledge ORDER BY id DESC
            """
        ).fetchall()
        return [dict(row) for row in rows]


def count_knowledge():
    with connect() as conn:
        return conn.execute("SELECT COUNT(*) FROM knowledge").fetchone()[0]


def save_message(session_id, role, content, language="en"):
    if not session_id or not content:
        return
    with connect() as conn:
        conn.execute(
            "INSERT INTO conversations (session_id, role, content, language) VALUES (?, ?, ?, ?)",
            (session_id, role, content, language),
        )


def get_history(session_id, limit=10):
    if not session_id:
        return []
    with connect() as conn:
        rows = conn.execute(
            """
            SELECT role, content, language, created_at
            FROM conversations
            WHERE session_id = ?
            ORDER BY id DESC
            LIMIT ?
            """,
            (session_id, limit),
        ).fetchall()
    return [dict(row) for row in reversed(rows)]


def clear_history(session_id):
    if not session_id:
        return
    with connect() as conn:
        conn.execute("DELETE FROM conversations WHERE session_id = ?", (session_id,))
