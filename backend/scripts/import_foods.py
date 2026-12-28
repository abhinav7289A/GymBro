"""Build app/data/foods.json from the Indian Nutrient Databank (INDB) repository.

Source: https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-
The repository has no licence file. The project owner chose to use it for this hackathon
demo with credit to the authors (see README). Files used:
- INDB.xlsx    recipes, nutrients per 100 g and per serving
- UK_fct.xlsx  McCance and Widdowson's CoFID 2021 rows included in the INDB repository
- US_fct.xlsx  USDA FoodData Central rows included in the INDB repository

Rules (backend.md):
- Values per 100 g are copied exactly, with the source row's code. Nothing is estimated.
  A food with a missing value ("N", "NA" or empty) is left out. "Tr" (trace) counts as 0.
- Unit weights taken from the source serving are marked from_source. Every other unit
  weight is marked from_source: false and listed in foods_review.md for a person to check.

Run from the backend folder:
    python scripts/import_foods.py                     # downloads the three files
    python scripts/import_foods.py --source-dir PATH   # uses files already downloaded
"""

import argparse
import json
import re
import sys
import urllib.request
import xml.etree.ElementTree as ET
import zipfile
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
OUT_FOODS = BACKEND_DIR / "app" / "data" / "foods.json"
OUT_REVIEW = BACKEND_DIR / "app" / "data" / "foods_review.md"
CACHE = BACKEND_DIR / "scripts" / ".cache"
RAW = "https://raw.githubusercontent.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-/main/"
FILES = {"INDB": "INDB.xlsx", "UK": "UK_fct.xlsx", "US": "US_fct.xlsx"}

SRC = "SRC"  # unit weight = the source's serving weight

# Standard household weights used when the source has no matching serving. All flagged.
KATORI = 150
GLASS = 250
CUP = 150

# (id, dataset, code, text expected in the source name, names, variants, diet, default unit, units)
# diet is the strictest diet the food fits: vegan < vegetarian < eggetarian < non_vegetarian.
SELECTION = [
    # ---------- Breads, rice and breakfast ----------
    ("roti", "INDB", "ASC096", "Chapati", ("Roti", "रोटी", "রুটি"),
     ["chapati", "chapathi", "phulka", "fulka", "rotli", "चपाती", "फुलका", "চাপাটি"], "vegetarian", "piece", {"piece": SRC}),
    ("paratha", "INDB", "ASC097", "Plain parantha", ("Plain paratha", "सादा पराठा", "সাদা পরোটা"),
     ["paratha", "parantha", "parotta", "पराठा", "পরোটা"], "vegetarian", "piece", {"piece": SRC}),
    ("aloo-paratha", "INDB", "ASC098", "Potato parantha", ("Aloo paratha", "आलू पराठा", "আলু পরোটা"),
     ["aloo parantha", "alu paratha", "potato paratha"], "vegetarian", "piece", {"piece": SRC}),
    ("paneer-paratha", "INDB", "ASC105", "Paneer parantha", ("Paneer paratha", "पनीर पराठा", "পনির পরোটা"),
     ["paneer parantha"], "vegetarian", "piece", {"piece": SRC}),
    ("methi-paratha", "INDB", "BFP110", "Methi parantha", ("Methi paratha", "मेथी पराठा", "মেথি পরোটা"),
     ["methi parantha"], "vegetarian", "piece", {"piece": SRC}),
    ("makki-roti", "INDB", "ASC150", "Makki ki roti", ("Makki ki roti", "मक्के की रोटी", "ভুট্টার রুটি"),
     ["makki roti", "makke ki roti", "corn roti"], "vegetarian", "piece", {"piece": SRC}),
    ("rice", "INDB", "ASC113", "Boiled rice", ("Rice", "चावल", "ভাত"),
     ["chawal", "boiled rice", "plain rice", "steamed rice", "bhaat", "bhat", "भात", "চাল"], "vegan", "katori", {"katori": KATORI}),
    ("veg-pulao", "INDB", "ASC115", "Mixed vegetable pulao", ("Veg pulao", "वेज पुलाव", "ভেজ পোলাও"),
     ["pulao", "pulav", "pilaf", "vegetable pulao", "पुलाव", "পোলাও"], "vegetarian", "katori", {"katori": KATORI}),
    ("lemon-rice", "INDB", "ASC124", "Lemon rice", ("Lemon rice", "लेमन राइस", "লেবু ভাত"),
     ["chitranna", "pulihora", "nimbu chawal"], "vegetarian", "katori", {"katori": KATORI}),
    ("curd-rice", "INDB", "ASC126", "Curd rice", ("Curd rice", "दही चावल", "দই ভাত"),
     ["dahi chawal", "thayir sadam", "dahi bhaat"], "vegetarian", "katori", {"katori": KATORI}),
    ("veg-biryani", "INDB", "ASC123", "Vegetable biryani", ("Veg biryani", "वेज बिरयानी", "ভেজ বিরিয়ানি"),
     ["vegetable biryani", "biryani", "biriyani", "बिरयानी", "বিরিয়ানি"], "vegetarian", "katori", {"katori": KATORI}),
    ("mutton-biryani", "INDB", "ASC122", "Mutton biryani", ("Mutton biryani", "मटन बिरयानी", "মাটন বিরিয়ানি"),
     ["mutton biriyani", "gosht biryani"], "non_vegetarian", "katori", {"katori": KATORI}),
    ("khichdi", "INDB", "BFP144", "Plain khitchdi", ("Khichdi", "खिचड़ी", "খিচুড়ি"),
     ["khichri", "khichuri", "khichadi"], "vegetarian", "katori", {"katori": KATORI}),
    ("idli", "INDB", "ASC144", "Idli", ("Idli", "इडली", "ইডলি"),
     ["idly", "iddli"], "vegetarian", "piece", {"piece": SRC}),
    ("dosa", "INDB", "BFP148", "Plain dosa", ("Plain dosa", "सादा डोसा", "সাদা দোসা"),
     ["dosa", "dosai", "plain dosai", "डोसा", "দোসা"], "vegetarian", "piece", {"piece": SRC}),
    ("masala-dosa", "INDB", "ASC146", "Masala dosa", ("Masala dosa", "मसाला डोसा", "মশলা দোসা"),
     ["masala dosai"], "vegetarian", "piece", {"piece": SRC}),
    ("rava-dosa", "INDB", "ASC147", "Semolina dosa", ("Rava dosa", "रवा डोसा", "রাভা দোসা"),
     ["rawa dosa", "suji dosa"], "vegetarian", "piece", {"piece": SRC}),
    ("pesarattu", "INDB", "OSR103", "Pesarattu", ("Moong dosa (pesarattu)", "मूंग डोसा", "মুগ দোসা"),
     ["pesarattu", "moong dosa"], "vegetarian", "piece", {"piece": SRC}),
    ("poha", "INDB", "BFP045", "Vegetable poha", ("Poha", "पोहा", "চিঁড়ের পোলাও"),
     ["veg poha", "kanda poha", "aval", "chivda poha", "पोहे", "চিড়ে"], "vegetarian", "katori", {"katori": KATORI}),
    ("upma", "INDB", "BFP039", "Semolina upma", ("Upma", "उपमा", "উপমা"),
     ["rava upma", "suji upma", "uppittu"], "vegetarian", "katori", {"katori": KATORI}),
    ("besan-cheela", "INDB", "OSR100", "Gram flour chilla", ("Besan cheela", "बेसन चीला", "বেসনের চিলা"),
     ["cheela", "chilla", "besan chilla", "चीला"], "vegetarian", "piece", {"piece": SRC}),
    ("paneer-cheela", "INDB", "BFP047", "Paneer stuffed cheela", ("Paneer cheela", "पनीर चीला", "পনির চিলা"),
     ["paneer chilla"], "vegetarian", "piece", {"piece": SRC}),
    ("dhokla", "INDB", "ASC474", "Dhokla", ("Dhokla", "ढोकला", "ধোকলা"),
     ["khaman", "khaman dhokla"], "vegetarian", "piece", {"piece": SRC}),
    ("cornflakes-milk", "INDB", "ASC051", "Cornflakes with milk", ("Cornflakes with milk", "दूध के साथ कॉर्नफ्लेक्स", "দুধ দিয়ে কর্নফ্লেক্স"),
     ["cornflakes", "corn flakes"], "vegetarian", "katori", {"katori": KATORI}),
    ("white-bread", "UK", "U511", "Bread, white", ("White bread", "सफ़ेद ब्रेड", "সাদা পাউরুটি"),
     ["bread", "bread slice", "ब्रेड", "পাউরুটি", "pauruti"], "vegan", "piece", {"piece": 30}),
    ("brown-bread", "UK", "U501", "Bread, brown", ("Brown bread", "ब्राउन ब्रेड", "ব্রাউন পাউরুটি"),
     ["brown bread slice", "wheat bread"], "vegan", "piece", {"piece": 30}),
    ("oats", "UK", "A508", "Porridge oats", ("Oats", "ओट्स", "ওটস"),
     ["oatmeal", "porridge oats", "rolled oats"], "vegan", "cup", {"cup": 80, "tbsp": 10}),
    ("sandwich-cucumber", "INDB", "ASC025", "Cucumber sandwich", ("Cucumber sandwich", "खीरा सैंडविच", "শসার স্যান্ডউইচ"),
     ["veg sandwich", "sandwich", "सैंडविच", "স্যান্ডউইচ"], "vegetarian", "piece", {"piece": SRC}),
    ("egg-sandwich", "INDB", "ASC024", "Egg sandwich", ("Egg sandwich", "अंडा सैंडविच", "ডিমের স্যান্ডউইচ"),
     ["anda sandwich"], "eggetarian", "piece", {"piece": SRC}),

    # ---------- Dals and pulses ----------
    ("dal", "INDB", "ASC155", "Mixed dal", ("Dal", "दाल", "ডাল"),
     ["daal", "dhal", "mixed dal", "dal tadka", "tadka dal", "toor dal", "arhar dal", "masoor dal", "মসুর ডাল"], "vegetarian", "katori", {"katori": KATORI}),
    ("moong-dal", "INDB", "ASC151", "Washed moong dal", ("Moong dal", "मूंग दाल", "মুগ ডাল"),
     ["mung dal", "moong daal", "dhuli moong"], "vegetarian", "katori", {"katori": KATORI}),
    ("chana-dal", "INDB", "OSR142", "Split bengal gram dal", ("Chana dal", "चना दाल", "ছোলার ডাল"),
     ["channa dal", "cholar dal"], "vegetarian", "katori", {"katori": KATORI}),
    ("dal-makhani", "INDB", "OSR139", "Dal makhani", ("Dal makhani", "दाल मखनी", "ডাল মাখানি"),
     ["daal makhani", "maa ki dal"], "vegetarian", "katori", {"katori": KATORI}),
    ("dalma", "INDB", "OSR141", "Dalma", ("Dalma", "दालमा", "ডালমা"), [], "vegetarian", "katori", {"katori": KATORI}),
    ("sambar", "INDB", "ASC167", "Sambar", ("Sambar", "सांभर", "সাম্বার"),
     ["sambhar", "saambar"], "vegetarian", "katori", {"katori": KATORI}),
    ("rajma", "INDB", "ASC165", "Kidney bean curry", ("Rajma", "राजमा", "রাজমা"),
     ["rajmah", "rajma curry", "kidney beans"], "vegetarian", "katori", {"katori": KATORI}),
    ("chole", "INDB", "ASC162", "Chickpeas curry", ("Chole", "छोले", "ছোলে"),
     ["chhole", "chana masala", "chickpea curry", "kabuli chana", "छोले चने", "ছোলার তরকারি"], "vegetarian", "katori", {"katori": KATORI}),
    ("kala-chana", "INDB", "ASC161", "Black channa curry", ("Kala chana", "काला चना", "কালো ছোলা"),
     ["black chana", "kale chane"], "vegetarian", "katori", {"katori": KATORI}),
    ("sprouts-salad", "INDB", "ASC259", "Sprouted moong salad", ("Sprouts salad", "स्प्राउट्स सलाद", "অঙ্কুরিত মুগের স্যালাড"),
     ["sprouts", "moong sprouts", "ankurit moong", "अंकुरित मूंग"], "vegan", "katori", {"katori": KATORI}),

    # ---------- Vegetables ----------
    ("aloo-matar", "INDB", "ASC190", "Pea potato curry", ("Aloo matar", "आलू मटर", "আলু মটর"),
     ["aloo mutter", "alu matar"], "vegetarian", "katori", {"katori": KATORI}),
    ("aloo-gobhi", "INDB", "ASC171", "Potato cauliflower", ("Aloo gobi", "आलू गोभी", "আলু ফুলকপি"),
     ["aloo gobhi", "alu gobi", "gobi aloo"], "vegetarian", "katori", {"katori": KATORI}),
    ("aloo-sabzi", "INDB", "BFP239", "Potato curry", ("Aloo sabzi", "आलू की सब्ज़ी", "আলুর তরকারি"),
     ["aloo ki sabzi", "potato curry", "alur torkari", "sabzi", "सब्जी", "তরকারি"], "vegetarian", "katori", {"katori": KATORI}),
    ("aloo-methi", "INDB", "ASC175", "Potato fenugreek", ("Aloo methi", "आलू मेथी", "আলু মেথি"), [], "vegetarian", "katori", {"katori": KATORI}),
    ("matar-sabzi", "INDB", "ASC193", "Pea curry", ("Matar sabzi", "मटर की सब्ज़ी", "মটরশুঁটির তরকারি"),
     ["matar ki sabzi", "pea curry"], "vegetarian", "katori", {"katori": KATORI}),
    ("bhindi", "INDB", "BFP269", "Okra", ("Bhindi sabzi", "भिंडी", "ঢেঁড়স ভাজা"),
     ["bhindi", "okra", "bhindi fry", "ladies finger", "dherosh", "ঢেঁড়স"], "vegetarian", "katori", {"katori": KATORI}),
    ("baingan-bharta", "INDB", "ASC177", "Brinjal bhartha", ("Baingan bharta", "बैंगन का भर्ता", "বেগুন ভর্তা"),
     ["baingan bhartha", "begun bharta", "brinjal bharta"], "vegetarian", "katori", {"katori": KATORI}),
    ("cabbage-peas", "INDB", "ASC173", "Cabbage and peas", ("Cabbage peas sabzi", "पत्ता गोभी मटर", "বাঁধাকপি মটর"),
     ["patta gobhi", "bandh gobhi", "cabbage sabzi", "bandhakopi"], "vegetarian", "katori", {"katori": KATORI}),
    ("palak-aloo", "INDB", "BFP257", "Spinach and potato", ("Palak aloo", "पालक आलू", "পালং আলু"),
     ["aloo palak", "spinach potato"], "vegetarian", "katori", {"katori": KATORI}),

    # ---------- Paneer ----------
    ("palak-paneer", "INDB", "ASC215", "Spinach paneer", ("Palak paneer", "पालक पनीर", "পালং পনির"),
     ["saag paneer", "spinach paneer"], "vegetarian", "katori", {"katori": KATORI}),
    ("matar-paneer", "INDB", "ASC191", "Pea paneer curry", ("Matar paneer", "मटर पनीर", "মটর পনির"),
     ["mutter paneer", "paneer curry", "पनीर", "পনির"], "vegetarian", "katori", {"katori": KATORI}),
    ("kadhai-paneer", "INDB", "ASC226", "Kadhai Paneer", ("Kadhai paneer", "कड़ाही पनीर", "কড়াই পনির"),
     ["karahi paneer", "kadai paneer"], "vegetarian", "katori", {"katori": KATORI}),
    ("paneer-tikka", "INDB", "ASC381", "Paneer shaslik", ("Paneer tikka", "पनीर टिक्का", "পনির টিক্কা"),
     ["paneer shashlik"], "vegetarian", "katori", {"katori": KATORI}),

    # ---------- Eggs ----------
    ("egg", "INDB", "ASC058", "Poached egg", ("Egg, boiled or poached", "उबला अंडा", "সেদ্ধ ডিম"),
     ["egg", "eggs", "boiled egg", "poached egg", "anda", "ubla anda", "dim", "अंडा", "अंडे", "ডিম"], "eggetarian", "piece", {"piece": SRC}),
    ("egg-bhurji", "INDB", "ASC059", "Scrambled egg", ("Egg bhurji", "अंडा भुर्जी", "ডিমের ভুর্জি"),
     ["anda bhurji", "scrambled egg", "scrambled eggs"], "eggetarian", "piece", {"piece": SRC}),
    ("fried-egg", "INDB", "ASC057", "Fried Egg", ("Fried egg", "फ्राइड अंडा", "ডিম ভাজা"),
     ["egg fry", "half fry", "dim bhaja"], "eggetarian", "piece", {"piece": SRC}),
    ("egg-curry", "INDB", "BFP240", "Egg curry", ("Egg curry", "अंडा करी", "ডিমের কারি"),
     ["anda curry", "dimer kosha", "dimer dalna"], "eggetarian", "katori", {"katori": KATORI}),

    # ---------- Chicken, fish and meat ----------
    ("chicken-curry", "INDB", "ASC240", "Chicken curry", ("Chicken curry", "चिकन करी", "চিকেন কারি"),
     ["chicken", "murgh curry", "chicken masala", "चिकन", "চিকেন", "murgir jhol"], "non_vegetarian", "katori", {"katori": KATORI}),
    ("butter-chicken", "INDB", "ASC242", "Butter chicken", ("Butter chicken", "बटर चिकन", "বাটার চিকেন"),
     ["murgh makhani", "chicken makhani"], "non_vegetarian", "katori", {"katori": KATORI}),
    ("tandoori-chicken", "INDB", "ASC241", "Tandoori chicken", ("Tandoori chicken", "तंदूरी चिकन", "তন্দুরি চিকেন"),
     ["tandoori"], "non_vegetarian", "piece", {"piece": 100}),
    ("roast-chicken", "INDB", "BFP212", "Roast chicken", ("Roast chicken", "रोस्ट चिकन", "রোস্ট চিকেন"),
     ["grilled chicken", "chicken breast"], "non_vegetarian", "piece", {"piece": SRC}),
    ("chicken-pulao", "INDB", "BFP142", "Chicken pulao", ("Chicken pulao", "चिकन पुलाव", "চিকেন পোলাও"),
     ["chicken pulav"], "non_vegetarian", "katori", {"katori": KATORI}),
    ("fish-curry", "INDB", "ASC246", "Fish curry", ("Fish curry", "मछली करी", "মাছের ঝোল"),
     ["fish", "machli", "machli curry", "मछली", "মাছ"], "non_vegetarian", "katori", {"katori": KATORI}),
    ("bengali-fish-curry", "INDB", "BFP223", "Bengal fish curry", ("Bengali fish curry", "बंगाली मछली करी", "বাঙালি মাছের ঝোল"),
     ["macher jhol", "maacher jhol", "machher jhol", "fish jhol"], "non_vegetarian", "katori", {"katori": KATORI}),
    ("fish-tikka", "INDB", "ASC251", "Fish tikka", ("Fish tikka", "फिश टिक्का", "ফিশ টিক্কা"), [], "non_vegetarian", "piece", {"piece": SRC}),
    ("mutton-curry", "INDB", "ASC234", "Mutton do piaza", ("Mutton do pyaza", "मटन दो प्याज़ा", "মাটন দো পেঁয়াজা"),
     ["mutton curry", "mutton", "gosht", "मटन", "মাটন", "mangsho"], "non_vegetarian", "katori", {"katori": KATORI}),
    ("keema-matar", "INDB", "ASC229", "Pea keema curry", ("Keema matar", "कीमा मटर", "কিমা মটর"),
     ["keema", "kheema", "matar keema"], "non_vegetarian", "katori", {"katori": KATORI}),

    # ---------- Curd, sides and fruit ----------
    ("curd", "UK", "L520", "Yogurt, whole milk, plain", ("Curd (dahi)", "दही", "দই"),
     ["curd", "dahi", "yogurt", "yoghurt", "doi", "plain curd"], "vegetarian", "katori", {"katori": KATORI, "tbsp": 15}),
    ("raita", "INDB", "ASC273", "Cucumber raita", ("Cucumber raita", "खीरे का रायता", "শসার রায়তা"),
     ["raita", "kheera raita", "रायता", "রায়তা"], "vegetarian", "katori", {"katori": KATORI}),
    ("fruit-salad", "INDB", "ASC265", "Fruit salad", ("Fruit salad", "फ्रूट सलाद", "ফলের স্যালাড"),
     ["fruit chaat", "fruits", "phal"], "vegetarian", "katori", {"katori": KATORI}),
    ("banana", "UK", "E503", "Bananas, raw", ("Banana", "केला", "কলা"),
     ["kela", "kola", "bananas"], "vegan", "piece", {"piece": 150}),
    ("peanuts", "UK", "B505", "Peanuts, dry roasted", ("Roasted peanuts", "भुनी मूंगफली", "ভাজা চিনেবাদাম"),
     ["peanuts", "moongfali", "mungfali", "groundnuts", "chinabadam", "मूंगफली", "বাদাম"], "vegan", "tbsp", {"tbsp": 10, "katori": 70}),
    ("peanut-butter", "UK", "B504", "Peanut butter", ("Peanut butter", "पीनट बटर", "পিনাট বাটার"), [], "vegan", "tbsp", {"tbsp": 16}),
    ("mixed-nuts", "US", "H505", "MIXED NUTS", ("Mixed nuts", "मिक्स ड्राई फ्रूट्स", "মিক্সড বাদাম"),
     ["nuts", "dry fruits", "badam", "almonds", "cashews", "kaju", "ड्राई फ्रूट्स", "মেওয়া"], "vegan", "tbsp", {"tbsp": 10, "katori": 70}),

    # ---------- Drinks ----------
    ("chai", "INDB", "ASC001", "Hot tea", ("Tea (chai)", "चाय", "চা"),
     ["tea", "chai", "chaha", "masala chai", "milk tea", "cha"], "vegetarian", "cup", {"cup": CUP}),
    ("coffee", "INDB", "BFP008", "Steeped hot coffee", ("Coffee", "कॉफ़ी", "কফি"),
     ["hot coffee", "filter coffee", "kaapi"], "vegetarian", "cup", {"cup": CUP}),
    ("chaas", "INDB", "ASC022", "Lassi (salted)", ("Chaas (salted lassi)", "छाछ", "ঘোল"),
     ["chaas", "chhachh", "salted lassi", "buttermilk", "mattha", "majjige", "ghol", "নোনতা লস্যি"], "vegetarian", "glass", {"glass": GLASS}),
    ("sweet-lassi", "INDB", "ASC021", "Sweet Lassi", ("Sweet lassi", "मीठी लस्सी", "মিষ্টি লস্যি"),
     ["lassi", "लस्सी", "লস্যি"], "vegetarian", "glass", {"glass": GLASS}),
    ("lemonade", "INDB", "ASC008", "Lemonade", ("Nimbu pani", "नींबू पानी", "লেবুর জল"),
     ["lemonade", "nimbu paani", "shikanji", "lebu jol"], "vegan", "glass", {"glass": GLASS}),
    ("banana-shake", "INDB", "ASC016", "Banana milkshake", ("Banana shake", "बनाना शेक", "কলার মিল্কশেক"),
     ["banana milkshake", "kela shake"], "vegetarian", "glass", {"glass": GLASS}),

    # ---------- Fats and sweeteners ----------
    ("ghee", "UK", "T506", "Ghee, butter", ("Ghee", "घी", "ঘি"), ["desi ghee"], "vegetarian", "tsp", {"tsp": 5, "tbsp": 13}),
    ("butter", "UK", "T500", "Butter, salted", ("Butter", "मक्खन", "মাখন"),
     ["makhan", "amul butter"], "vegetarian", "tsp", {"tsp": 5, "tbsp": 14}),
    ("honey", "UK", "I507", "Honey", ("Honey", "शहद", "মধু"), ["shahad", "madhu"], "vegetarian", "tsp", {"tsp": 7, "tbsp": 21}),
    ("sugar", "UK", "I502", "Sugar, white", ("Sugar", "चीनी", "চিনি"), ["cheeni", "shakkar", "chini"], "vegan", "tsp", {"tsp": 4}),
]


# ---------- Reading .xlsx with the standard library ----------
NS = "{http://schemas.openxmlformats.org/spreadsheetml/2006/main}"


def _col(ref: str) -> int:
    n = 0
    for ch in re.match(r"[A-Z]+", ref).group():
        n = n * 26 + ord(ch) - 64
    return n - 1


def read_xlsx(path: Path) -> list[dict]:
    with zipfile.ZipFile(path) as z:
        shared = []
        if "xl/sharedStrings.xml" in z.namelist():
            for si in ET.fromstring(z.read("xl/sharedStrings.xml")).iter(NS + "si"):
                shared.append("".join(t.text or "" for t in si.iter(NS + "t")))
        rows = []
        for row in ET.fromstring(z.read("xl/worksheets/sheet1.xml")).iter(NS + "row"):
            values = {}
            for c in row.findall(NS + "c"):
                v = c.find(NS + "v")
                if v is not None:
                    values[_col(c.get("r"))] = shared[int(v.text)] if c.get("t") == "s" else v.text
                else:
                    inline = c.find(NS + "is")
                    if inline is not None:
                        values[_col(c.get("r"))] = "".join(t.text or "" for t in inline.iter(NS + "t"))
            rows.append(values)
    header = [rows[0].get(i) for i in range(max(rows[0]) + 1)]
    return [{header[i]: r.get(i) for i in range(len(header))} for r in rows[1:]]


def number(value) -> float | None:
    """A source value as a number. Trace is 0; missing or unknown is None."""
    if value is None:
        return None
    text = str(value).strip()
    if text in ("Tr", "tr"):
        return 0.0
    try:
        return float(text)
    except ValueError:
        return None


FIELDS = {"kcal": "energy_kcal", "protein": "protein_g", "carbs": "carb_g", "fat": "fat_g", "fibre": "fibre_g"}


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    parser.add_argument("--source-dir", type=Path, help="Folder with INDB.xlsx, UK_fct.xlsx and US_fct.xlsx")
    args = parser.parse_args()

    folder = args.source_dir or CACHE
    folder.mkdir(parents=True, exist_ok=True)
    tables = {}
    for key, name in FILES.items():
        path = folder / name
        if not path.exists():
            print(f"Downloading {name} ...")
            urllib.request.urlretrieve(RAW + name, path)
        tables[key] = {row["food_code"]: row for row in read_xlsx(path) if row.get("food_code")}

    foods, skipped, flagged = [], [], []
    seen_ids, seen_keys = set(), {}
    for food_id, dataset, code, expect, names, variants, diet, default_unit, units in SELECTION:
        row = tables[dataset].get(code)
        if row is None or expect.lower() not in (row.get("food_name") or "").lower():
            raise SystemExit(f"{food_id}: {dataset} {code} not found or name changed ({row and row.get('food_name')})")
        per_100g = {k: number(row.get(col)) for k, col in FIELDS.items()}
        missing = [k for k, v in per_100g.items() if v is None]
        if missing:
            skipped.append(f"{food_id} ({dataset} {code}): missing {', '.join(missing)}")
            continue

        serving = None
        if dataset == "INDB":
            s_kcal = number(row.get("unit_serving_energy_kcal"))
            if s_kcal and per_100g["kcal"]:
                serving = round(s_kcal / per_100g["kcal"] * 100, 1)
        unit_list = []
        for unit, grams in units.items():
            if grams == SRC:
                if serving is None:
                    raise SystemExit(f"{food_id}: no source serving weight")
                unit_list.append({"unit": unit, "grams": serving, "from_source": True,
                                  "source_serving": row.get("servings_unit")})
            else:
                unit_list.append({"unit": unit, "grams": float(grams), "from_source": False})
                flagged.append((food_id, names[0], unit, grams))
        unit_list.append({"unit": "gram", "grams": 1.0, "from_source": True})
        if default_unit not in units:
            raise SystemExit(f"{food_id}: default unit {default_unit} has no weight")

        # Names and variants must not point at two different foods.
        assert food_id not in seen_ids, food_id
        seen_ids.add(food_id)
        for key in [*names, *variants]:
            k = key.strip().lower()
            if k in seen_keys and seen_keys[k] != food_id:
                raise SystemExit(f"'{key}' is used by both {seen_keys[k]} and {food_id}")
            seen_keys[k] = food_id

        foods.append({
            "id": food_id,
            "names": {"en": names[0], "hi": names[1], "bn": names[2]},
            "variants": variants,
            "diet": diet,
            "default_unit": default_unit,
            "units": unit_list,
            "per_100g": {k: round(v, 2) for k, v in per_100g.items()},
            "source": {"dataset": dataset, "code": code, "name": row.get("food_name").strip()},
        })

    OUT_FOODS.write_text(json.dumps({
        "source": {
            "INDB": "Indian Nutrient Databank, https://github.com/lindsayjaacks/Indian-Nutrient-Databank-INDB-",
            "UK": "McCance and Widdowson's CoFID 2021, as included in the INDB repository",
            "US": "USDA FoodData Central, as included in the INDB repository",
            "note": "Values per 100 g copied from the source rows. Unit weights marked from_source: false are household estimates.",
        },
        "foods": foods,
    }, ensure_ascii=False, indent=1) + "\n", encoding="utf-8")

    lines = [
        "# Food data to check",
        "",
        "Made by `scripts/import_foods.py`. Nutrition per 100 g is copied from the source. A person should check the items below.",
        "",
        "## Unit weights that don't come from the source",
        "",
        "| Food | Unit | Grams |",
        "|---|---|---|",
        *[f"| {name} (`{fid}`) | {unit} | {grams} |" for fid, name, unit, grams in flagged],
        "",
        "## Notes",
        "",
        "- `egg` uses INDB's poached egg row (ASC058) for both boiled and poached eggs. INDB's boiled egg row (ASC056) gives 45 kcal per 100 g and 151 g per egg, which looks wrong.",
        "- `banana` comes from CoFID's \"weighed with skin\" row, so its piece weight (150 g) must also include the skin.",
        "- Plain milk is not in INDB, CoFID or USDA rows in the repository, so it is left out. Tea, coffee, lassi and shakes include milk.",
        "- Fried snacks (samosa, pakora, poori) are left out: their INDB values per 100 g look too high (often 600+ kcal).",
        "- `dal` uses the mixed dal recipe (ASC155) for generic dal, toor dal and masoor dal.",
        "- `mutton-curry` uses mutton do piaza (ASC234) for generic mutton curry.",
        "- Bengali and Hindi names need a check by a fluent speaker.",
    ]
    if skipped:
        lines += ["", "## Left out because a value is missing", "", *[f"- {s}" for s in skipped]]
    OUT_REVIEW.write_text("\n".join(lines) + "\n", encoding="utf-8")

    print(f"Wrote {len(foods)} foods to {OUT_FOODS.relative_to(BACKEND_DIR)}")
    print(f"{len(flagged)} unit weights flagged in {OUT_REVIEW.relative_to(BACKEND_DIR)}")
    for s in skipped:
        print("Left out:", s)
    return 0


if __name__ == "__main__":
    sys.exit(main())
