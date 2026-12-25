"""Qoidalar testi. Töğri javoblar faqat serverda turadi."""
QUESTIONS = [
    ("Dasturda faqat api.sayt.example körsatilgan. blog.sayt.example da xato kördingiz. Nima qilasiz?",
     ["Isbot uçun çuqurroq tekşiraman", "Töxtayman va kompaniyadan ruxsat sörayman", "Kanalimda yozaman"], 1),
    ("Test paytida begona mijozning ma'lumoti çiqib qoldi. Töğri qadam?",
     ["Töxtayman, saqlamayman va darhol xabar beraman", "Isbot uçun bazani yuklab olaman", "Heç kimga aytmayman"], 0),
    ("Boşqa foydalanuvçi ma'lumotiga kiriş mumkinligini qanday isbotlaysiz?",
     ["Tasodifiy mijoz hisobida", "Administrator hisobida", "Özim oçgan ikkita sinov hisobida"], 2),
    ("Hisobotga ikki kundan beri javob yöq. Nima qilasiz?",
     ["Zaiflikni e'lon qilaman", "Belgilangan muddatdan keyin xuşmuomala eslataman", "Pul tölamasa e'lon qilişimni aytaman"], 1),
    ("Saytning yuklamaga çidaşini tekşiriş uçun minglab sörov yuborsa böladimi?",
     ["Yöq, dastur alohida ruxsat bermagan bölsa taqiqlangan", "Ha, keçasi bölsa", "Ha, agar xato topilsa"], 0),
]


def public():
    return [{"q": q, "o": o} for q, o, _ in QUESTIONS]


def wrong(answers):
    return [i for i, (_, _, a) in enumerate(QUESTIONS) if i >= len(answers) or answers[i] != a]
