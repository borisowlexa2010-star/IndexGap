# -*- coding: utf-8 -*-
"""
Размеченный корпус для проверок содержания: что обязано сработать и что — нет.

Бренд выдуман (Lumenly, настольная лампа Arc), домены — `.example`, тексты
написаны для этого корпуса. Каждый случай — одна страница (или группа страниц
для проверок, которые сравнивают страницы между собой) и ожидание по одному
коду находки: `expect=True` — код обязан стоять на странице, `False` — не
обязан стоять. Отрицательные случаи — чистый человеческий текст, в том числе
с законными повторами, цитатами, таблицами, списками и числами в местных
записях: `1 234,5`, `1,234.5`, `1.234,5`, арабско-индийские цифры, деванагари,
полноширинные цифры, даты в местном формате.

Корпус читает `tests/test_133_content_quality.py`; он же собирает из случаев
сайты и прогоняет на них `indexgap check`.
"""

# ── чистый текст на пятнадцати языках ──────────────────────────────────────
# (title, h1, абзацы). Первый абзац без цифр: на нём строятся случаи сверки
# фактов, где лишнее число было бы своей находкой.

CLEAN = {
    "en": ("Lumenly Arc desk lamp — warm light for late reading",
           "Lumenly Arc desk lamp",
           ["The Arc is a desk lamp with a weighted brass base and a linen shade. It gives a "
            "warm, even light that does not glare on glossy pages, and the arm folds flat when "
            "you need the desk for something else.",
            "We tested it for three months in a small studio flat. The dimmer has five steps, "
            "the cable is two metres long, and the bulb can be replaced without tools. "
            "Customers mostly buy it for reading corners and bedside tables."]),
    "ru": ("Настольная лампа Lumenly Arc — тёплый свет для чтения",
           "Настольная лампа Lumenly Arc",
           ["Arc — настольная лампа с тяжёлым латунным основанием и льняным абажуром. Она даёт "
            "ровный тёплый свет, который не бликует на глянцевых страницах, а кронштейн "
            "складывается, когда стол нужен для другого дела.",
            "Мы пользовались ею три месяца в небольшой квартире-студии. У диммера пять "
            "ступеней, шнур длиной два метра, а лампочку можно поменять без инструментов. "
            "Чаще всего её берут для уголка чтения и прикроватной тумбочки."]),
    "uk": ("Настільна лампа Lumenly Arc — тепле світло для читання",
           "Настільна лампа Lumenly Arc",
           ["Arc — настільна лампа з важкою латунною основою та лляним абажуром. Вона дає "
            "рівне тепле світло, яке не відблискує на глянцевому папері, а кронштейн "
            "складається, коли стіл потрібен для іншої справи.",
            "Ми користувалися нею три місяці в невеликій квартирі-студії. Димер має п’ять "
            "ступенів, шнур завдовжки два метри, а лампочку можна замінити без інструментів. "
            "Найчастіше її купують для куточка читання або приліжкової тумбочки."]),
    "de": ("Lumenly Arc Schreibtischlampe – warmes Licht zum Lesen",
           "Lumenly Arc Schreibtischlampe",
           ["Die Arc ist eine Schreibtischlampe mit einem schweren Messingfuß und einem "
            "Leinenschirm. Sie spendet ein warmes, gleichmäßiges Licht, das auf glänzendem "
            "Papier nicht blendet, und der Arm lässt sich flach zusammenklappen.",
            "Wir haben sie drei Monate lang in einer kleinen Einzimmerwohnung benutzt. Der "
            "Dimmer hat fünf Stufen, das Kabel ist zwei Meter lang, und die Glühbirne lässt "
            "sich ohne Werkzeug wechseln. Die meisten Kunden stellen sie in die Leseecke oder "
            "neben das Bett."]),
    "fr": ("Lampe de bureau Lumenly Arc – une lumière chaude pour lire",
           "Lampe de bureau Lumenly Arc",
           ["L’Arc est une lampe de bureau avec un pied lesté en laiton et un abat-jour en lin. "
            "Elle donne une lumière chaude et régulière qui ne se reflète pas sur le papier "
            "glacé, et son bras se replie à plat quand on a besoin du bureau.",
            "Nous l’avons utilisée pendant trois mois dans un petit studio. Le variateur a cinq "
            "positions, le câble mesure deux mètres et l’ampoule se change sans outil. La "
            "plupart des clients la placent dans un coin lecture ou sur une table de chevet."]),
    "es": ("Lámpara de escritorio Lumenly Arc: luz cálida para leer",
           "Lámpara de escritorio Lumenly Arc",
           ["La Arc es una lámpara de escritorio con una base de latón pesada y una pantalla de "
            "lino. Da una luz cálida y uniforme que no deslumbra sobre el papel satinado, y el "
            "brazo se pliega cuando necesitas la mesa para otra cosa.",
            "La usamos durante tres meses en un pequeño estudio. El regulador tiene cinco "
            "niveles, el cable mide dos metros y la bombilla se cambia sin herramientas. La "
            "mayoría de los clientes la compran para un rincón de lectura o la mesita de noche."]),
    "pt": ("Luminária de mesa Lumenly Arc: luz quente para ler",
           "Luminária de mesa Lumenly Arc",
           ["A Arc é uma luminária de mesa com uma base pesada de latão e uma cúpula de linho. "
            "Ela oferece uma luz quente e uniforme que não ofusca no papel brilhante, e o braço "
            "dobra quando você precisa da mesa para outra coisa.",
            "Nós a usamos durante três meses em um pequeno apartamento. O dimmer tem cinco "
            "níveis, o cabo tem dois metros e a lâmpada pode ser trocada sem ferramentas. A "
            "maioria dos clientes a compra para um canto de leitura ou para a mesa de cabeceira."]),
    "it": ("Lampada da scrivania Lumenly Arc: luce calda per leggere",
           "Lampada da scrivania Lumenly Arc",
           ["La Arc è una lampada da scrivania con una base pesante in ottone e un paralume di "
            "lino. Offre una luce calda e uniforme che non abbaglia sulla carta lucida, e il "
            "braccio si ripiega quando la scrivania serve per altro.",
            "L’abbiamo usata per tre mesi in un piccolo monolocale. Il regolatore ha cinque "
            "livelli, il cavo è lungo due metri e la lampadina si cambia senza attrezzi. La "
            "maggior parte dei clienti la sceglie per un angolo lettura o per il comodino."]),
    "pl": ("Lampka biurkowa Lumenly Arc – ciepłe światło do czytania",
           "Lampka biurkowa Lumenly Arc",
           ["Arc to lampka biurkowa z ciężką mosiężną podstawą i lnianym abażurem. Daje ciepłe, "
            "równe światło, które nie odbija się od błyszczącego papieru, a ramię składa się na "
            "płasko, gdy biurko jest potrzebne do czegoś innego.",
            "Używaliśmy jej przez trzy miesiące w małej kawalerce. Ściemniacz ma pięć poziomów, "
            "kabel ma dwa metry długości, a żarówkę można wymienić bez narzędzi. Większość "
            "klientów kupuje ją do kącika do czytania albo na stolik nocny."]),
    "tr": ("Lumenly Arc masa lambası: okumak için sıcak ışık",
           "Lumenly Arc masa lambası",
           ["Arc, ağır pirinç tabanlı ve keten abajurlu bir masa lambasıdır. Parlak kâğıtta "
            "yansıma yapmayan sıcak ve dengeli bir ışık verir; masaya başka bir iş için "
            "ihtiyacınız olduğunda kolu düz bir şekilde katlanır.",
            "Lambayı küçük bir stüdyo dairede üç ay boyunca kullandık. Işık ayarının beş "
            "kademesi var, kablosu iki metre uzunluğunda ve ampulü alet kullanmadan "
            "değiştirilebiliyor. Müşterilerin çoğu onu okuma köşesi ya da komodin için alıyor."]),
    "ar": ("مصباح مكتب Lumenly Arc: ضوء دافئ للقراءة",
           "مصباح مكتب Lumenly Arc",
           ["آرك مصباح مكتب بقاعدة ثقيلة من النحاس الأصفر وغطاء من الكتان. يعطي ضوءًا دافئًا "
            "ومتساويًا لا يلمع على الورق اللامع، ويمكن طي ذراعه عندما تحتاج إلى المكتب لعمل آخر.",
            "استخدمناه ثلاثة أشهر في شقة صغيرة. للمخفت خمس درجات، وطول السلك متران، ويمكن تغيير "
            "المصباح الكهربائي دون أدوات. يشتريه معظم العملاء لركن القراءة أو للطاولة بجانب السرير."]),
    "hi": ("Lumenly Arc डेस्क लैंप: पढ़ने के लिए गर्म रोशनी",
           "Lumenly Arc डेस्क लैंप",
           ["Arc एक डेस्क लैंप है जिसका आधार भारी पीतल का है और शेड लिनन का बना है। यह गर्म "
            "और एक जैसी रोशनी देता है जो चमकदार कागज़ पर चौंध नहीं करती, और जब मेज़ किसी "
            "दूसरे काम के लिए चाहिए तो इसकी बाँह मुड़ जाती है।",
            "हमने इसे तीन महीने तक एक छोटे स्टूडियो फ़्लैट में इस्तेमाल किया। डिमर में पाँच "
            "स्तर हैं, तार दो मीटर लंबा है और बल्ब बिना औज़ार के बदला जा सकता है। ज़्यादातर "
            "ग्राहक इसे पढ़ने के कोने या बिस्तर के पास की मेज़ के लिए खरीदते हैं।"]),
    "zh": ("Lumenly Arc 台灯：适合夜读的暖光",
           "Lumenly Arc 台灯",
           ["Arc 是一款带有厚重黄铜底座和亚麻灯罩的台灯。它发出温暖均匀的光线，在光面纸上不会"
            "反光；当桌子需要做别的事情时，灯臂可以折平收起。",
            "我们在一间小公寓里用了三个月。调光器有五档，电线长两米，灯泡不用工具就能更换。"
            "大多数顾客把它买来放在阅读角或床头柜上。",
            "灯罩采用天然亚麻织物，长时间使用也不会发黄。底座下面贴有防滑垫，放在玻璃桌面上同样"
            "稳固。如果需要更亮的光线，可以换上更高功率的灯泡，但请不要超过说明书上写明的上限。",
            "包装盒里附有一张保修卡和一本中文说明书。保修期内如果灯头或开关出现问题，可以凭购买凭证"
            "免费更换。"]),
    "zh-Hant": ("Lumenly Arc 檯燈：適合夜讀的暖光",
                "Lumenly Arc 檯燈",
                ["Arc 是一款帶有厚重黃銅底座和亞麻燈罩的檯燈。它發出溫暖均勻的光線，在光面紙上"
                 "不會反光；當桌子需要做別的事情時，燈臂可以折平收起。",
                 "我們在一間小公寓裡用了三個月。調光器有五檔，電線長兩米，燈泡不用工具就能更換。"
                 "大多數顧客把它買來放在閱讀角或床頭櫃上。",
                 "燈罩採用天然亞麻織物，長時間使用也不會發黃。底座下面貼有防滑墊，放在玻璃桌面上"
                 "同樣穩固。如果需要更亮的光線，可以換上更高功率的燈泡，但請不要超過說明書上寫明的"
                 "上限。",
                 "包裝盒裡附有一張保修卡和一本中文說明書。保修期內如果燈頭或開關出現問題，可以憑購買"
                 "憑證免費更換。"]),
    "ja": ("Lumenly Arc デスクランプ：夜の読書に温かい光",
           "Lumenly Arc デスクランプ",
           ["Arc は、重い真鍮の台座と麻のシェードを備えたデスクランプです。光沢のある紙にも反射し"
            "にくい、温かくて均一な光を出します。机をほかの作業に使うときは、アームを平らに折り"
            "たためます。",
            "私たちは小さなワンルームで三か月間使ってみました。調光は五段階で、コードの長さは二"
            "メートル、電球は工具を使わずに交換できます。多くのお客様は読書コーナーやベッドサイド"
            "のテーブル用に購入しています。",
            "シェードには天然の麻を使っているので、長く使っても黄ばみにくいです。台座の裏には滑り"
            "止めが付いていて、ガラスの机の上でも安定します。"]),
    "ko": ("Lumenly Arc 데스크 램프: 밤 독서를 위한 따뜻한 빛",
           "Lumenly Arc 데스크 램프",
           ["Arc는 무거운 황동 받침과 리넨 갓을 갖춘 데스크 램프입니다. 광택 있는 종이에도 "
            "반사되지 않는 따뜻하고 고른 빛을 내며, 책상을 다른 일에 써야 할 때는 팔을 납작하게 "
            "접을 수 있습니다.",
            "저희는 작은 원룸에서 석 달 동안 사용해 보았습니다. 밝기 조절은 다섯 단계이고, 전선 "
            "길이는 두 미터이며, 전구는 공구 없이 교체할 수 있습니다. 대부분의 고객은 독서 "
            "공간이나 침대 옆 협탁에 두려고 구입합니다.",
            "갓은 천연 리넨으로 만들어 오래 써도 누렇게 변하지 않습니다. 받침 아래에는 미끄럼 "
            "방지 패드가 붙어 있어 유리 책상 위에서도 흔들리지 않습니다."]),
}

LANGS = sorted(CLEAN)


class Case:
    """
    Один размеченный случай. `lang` — язык текста (для счёта по языкам),
    `html_lang` — что объявлено в `<html lang>`; обычно они совпадают.
    `row` — строка датасета для сверки фактов; `group` — имя группы страниц
    для проверок между страницами (группа — свой сайт).
    """

    __slots__ = ("cid", "code", "expect", "lang", "html_lang", "title", "h1", "body",
                 "description", "row", "group", "why", "hreflang")

    def __init__(self, code, expect, lang, body, title=None, h1=None, html_lang=None,
                 description=None, row=None, group=None, why="", hreflang=None):
        base = CLEAN.get(lang) or CLEAN["en"]
        self.code, self.expect, self.lang = code, expect, lang
        self.html_lang = lang if html_lang is None else html_lang
        self.title = base[0] if title is None else title
        self.h1 = base[1] if h1 is None else h1
        self.body = body
        self.description = description
        self.row, self.group, self.why = row, group, why
        # Код hreflang страницы: все страницы группы с кодом ссылаются друг на друга.
        self.hreflang = hreflang
        self.cid = ""

    def label(self) -> str:
        return f"{self.cid} {self.code} {'+' if self.expect else '-'} {self.lang}: {self.why}"


def paras(*texts) -> str:
    return "".join(f"<p>{t}</p>" for t in texts)


def clean_body(lang: str) -> str:
    return paras(*CLEAN[lang][2])


def with_first(lang: str, sentence: str) -> str:
    """Чистый текст языка, к первому абзацу которого спереди приписана фраза."""
    texts = list(CLEAN[lang][2])
    texts[0] = sentence + " " + texts[0]
    return paras(*texts)


def with_last(lang: str, sentence: str) -> str:
    texts = list(CLEAN[lang][2])
    texts[-1] = texts[-1] + " " + sentence
    return paras(*texts)


def other_text(lang: str) -> str:
    """Чистый текст другого языка в теле страницы: для проверок языка."""
    return clean_body(lang)


# ── 1. Ответ модели вместо текста (llm-leftover) ────────────────────────────

LLM_POSITIVE = {
    "en": ["As an AI language model, I cannot test the lamp myself, but here is a summary.",
           "Certainly! Here is a product description for the Arc lamp:",
           "Sure! Here's a friendly description of the Arc desk lamp.",
           "Here is a revised version of the text with a warmer tone:",
           "As of my last knowledge update, the Arc was sold in two colours.",
           "I hope this helps! Let me know if you would like me to make it shorter.",
           "Write about [Insert product name] and mention [Your Company] twice."],
    "ru": ["Как языковая модель, я не могу проверить лампу лично.",
           "Конечно! Вот описание товара для лампы Arc:",
           "Вот переписанный вариант текста в более тёплом тоне:",
           "Надеюсь, это поможет! Если нужно, могу сократить текст.",
           "Как модель искусственного интеллекта, я не пользуюсь лампами."],
    "uk": ["Як мовна модель, я не можу перевірити лампу особисто.",
           "Звісно! Ось опис товару для лампи Arc:"],
    "de": ["Als KI-Sprachmodell kann ich die Lampe nicht selbst testen.",
           "Natürlich! Hier ist eine Produktbeschreibung für die Arc:",
           "Ich hoffe, das hilft! Sag Bescheid, wenn du eine kürzere Version möchtest."],
    "fr": ["En tant que modèle de langage, je ne peux pas tester la lampe moi-même.",
           "Bien sûr ! Voici une description de produit pour la lampe Arc :",
           "J’espère que cela vous aide ! Dites-moi si vous voulez une version plus courte."],
    "es": ["Como modelo de lenguaje, no puedo probar la lámpara personalmente.",
           "¡Claro! Aquí tienes una descripción de producto para la lámpara Arc:",
           "Espero que esto te ayude. Avísame si quieres una versión más corta."],
    "pt": ["Como um modelo de linguagem, não posso testar a luminária pessoalmente.",
           "Claro! Aqui está uma descrição do produto para a luminária Arc:"],
    "it": ["Come modello linguistico, non posso provare la lampada di persona.",
           "Certo! Ecco una descrizione del prodotto per la lampada Arc:"],
    "pl": ["Jako model językowy nie mogę samodzielnie przetestować lampki.",
           "Oczywiście! Oto opis produktu dla lampki Arc:"],
    "tr": ["Bir yapay zeka dil modeli olarak lambayı kendim deneyemem.",
           "Elbette! İşte Arc lambası için bir ürün açıklaması:"],
    "ar": ["بصفتي نموذجًا لغويًا، لا يمكنني تجربة المصباح بنفسي.",
           "بالتأكيد! إليك وصف المنتج لمصباح آرك:"],
    "hi": ["एक एआई भाषा मॉडल के रूप में, मैं इस लैंप को खुद नहीं परख सकता।",
           "ज़रूर! यह रहा Arc लैंप का उत्पाद विवरण:"],
    "zh": ["作为一个AI语言模型，我无法亲自试用这款台灯。",
           "当然！以下是 Arc 台灯的产品描述："],
    "zh-Hant": ["作為一個AI語言模型，我無法親自試用這款檯燈。"],
    "ja": ["AI言語モデルとして、私はこのランプを実際に試すことはできません。",
           "もちろんです！以下は Arc ランプの商品説明です。"],
    "ko": ["AI 언어 모델로서 저는 이 램프를 직접 사용해 볼 수 없습니다.",
           "물론입니다! 다음은 Arc 램프의 제품 설명입니다."],
}

# Человеческие фразы, похожие на маркеры: «конечно» без восклицания, языковая
# модель как предмет текста, вежливое «надеемся» от лица магазина.
LLM_NEGATIVE = {
    "en": ["Lumenly uses a small language model to sort customer reviews by topic.",
           "Certainly the brightest lamp we have tested this year.",
           "Sure enough, the shade survived the drop test.",
           "We hope this guide helps you pick the right lamp.",
           "Here is the revised version of our returns policy, in force from spring.",
           "Let me know if you would like me to review the floor lamp too — the editor."],
    "ru": ["Конечно, лампа не заменит верхний свет в большой комнате.",
           "Мы используем языковую модель только для сортировки отзывов."],
    "de": ["Natürlich ist der Fuß aus massivem Messing.",
           "Wir hoffen, dass Ihnen die Lampe lange Freude macht."],
    "fr": ["Bien sûr, l’abat-jour se lave à la main.",
           "Notre équipe teste chaque modèle de lampe pendant une semaine."],
    "es": ["Claro que la pantalla se puede lavar a mano.",
           "Este modelo de lámpara existe en dos colores."],
    "pt": ["Claro que a cúpula pode ser lavada à mão."],
    "it": ["Certo, il paralume si lava a mano."],
    "tr": ["Elbette abajur elde yıkanabilir."],
    "ar": ["بالتأكيد يمكن غسل الغطاء باليد."],
    "zh": ["当然，灯罩可以手洗。", "这款模型灯是我们最受欢迎的型号。"],
    "ja": ["もちろん、シェードは手洗いできます。"],
    "ko": ["물론 갓은 손으로 세탁할 수 있습니다."],
}


def llm_cases():
    out = []
    for lang, phrases in LLM_POSITIVE.items():
        for i, phrase in enumerate(phrases):
            place = with_first if i % 2 == 0 else with_last
            out.append(Case("llm-leftover", True, lang, place(lang, phrase), why=phrase[:40]))
    for lang, phrases in LLM_NEGATIVE.items():
        for i, phrase in enumerate(phrases):
            place = with_first if i % 2 == 0 else with_last
            out.append(Case("llm-leftover", False, lang, place(lang, phrase), why=phrase[:40]))
    for lang in LANGS:
        out.append(Case("llm-leftover", False, lang, clean_body(lang), why="clean"))
    # Фраза как пример в коде — предмет текста о промптах, а не остаток ответа.
    out.append(Case("llm-leftover", False, "en", clean_body("en")
                    + "<pre><code>reply = \"As an AI language model, I cannot...\"</code></pre>",
                    why="phrase inside code"))
    out.append(Case("llm-leftover", False, "ru", clean_body("ru")
                    + "<p>Пример фильтра: <code>Certainly! Here is</code> — такие ответы "
                      "мы отбрасываем.</p>", why="phrase inside inline code"))
    return out


# ── 2. Незаполненные места шаблона (unfilled-slot) ─────────────────────────

SLOT_POSITIVE = [
    ("en", "Lumenly delivers the Arc to {city} within a day."),
    ("en", "Order the Arc in {{ city }} today."),
    ("en", "Pickup point: %CITY%, open daily."),
    ("en", "The Arc costs ${price} including VAT."),
    ("en", "Colour: [object Object]"),
    ("en", "Discount: NaN% for members."),
    ("ru", "Доставим лампу Arc в {city} за один день."),
    ("ru", "Самовывоз в городе {{ city_name }} — бесплатно."),
    ("ru", "Доставим лампу Arc в {город} за один день."),
    ("ru", "Цена: $undefined за штуку."),
    ("uk", "Доставимо лампу Arc у {місто} за один день."),
    ("de", "Wir liefern die Arc nach {stadt} innerhalb eines Tages."),
    ("de", "Abholung in %STADT% möglich."),
    ("fr", "Nous livrons l’Arc à {ville} en un jour."),
    ("fr", "Retrait en magasin à {{ville}} gratuit."),
    ("es", "Enviamos la Arc a {ciudad} en un día."),
    ("pt", "Entregamos a Arc em {cidade} em um dia."),
    ("it", "Consegniamo la Arc a {città} in un giorno."),
    ("pl", "Dostarczamy lampkę Arc do {miasto} w jeden dzień."),
    ("tr", "Arc lambasını {şehir} adresine bir günde teslim ediyoruz."),
    ("tr", "Arc lambasını {{ sehir }} adresine bir günde teslim ediyoruz."),
    ("ar", "نوصل مصباح آرك إلى {city} خلال يوم واحد."),
    ("ar", "نوصل مصباح آرك إلى {المدينة} خلال يوم واحد."),
    ("hi", "हम Arc लैंप को {city} में एक दिन में पहुँचाते हैं।"),
    ("hi", "हम Arc लैंप को {शहर} में एक दिन में पहुँचाते हैं।"),
    ("zh", "我们一天内把 Arc 台灯送到{city}。"),
    ("zh", "我们一天内把 Arc 台灯送到{城市}。"),
    ("ja", "Arc ランプは{{ city }}まで一日でお届けします。"),
    ("ja", "Arc ランプは{都市}まで一日でお届けします。"),
    ("ko", "Arc 램프를 {도시}까지 하루 만에 배송합니다."),
    ("ko", "Arc 램프를 ${city}까지 하루 만에 배송합니다."),
]

SLOT_NEGATIVE = [
    ("en", "Our support team answers in English, French and German."),
    ("en", "Use the set {x} of all lamps with a linen shade."),
    ("en", "Sizes come in {1, 2, 3} packs for retailers."),
    ("en", "Windows keeps the driver in %APPDATA% after setup."),
    ("en", "Save 20% now and another 10% at checkout."),
    ("en", "The shade comes in grey (linen) and sand [natural fibre]."),
    ("ru", "Скидка 20% сейчас и ещё 10% при оформлении заказа."),
    ("ru", "Комплект {1, 2, 3} для магазинов."),
    ("de", "Jetzt 20 % sparen und an der Kasse weitere 10 %."),
    ("zh", "现在立减20%，结账时再减10%。"),
    ("ja", "今なら20%オフ、さらにレジで10%オフ。"),
    ("tr", "Şimdi %20 ve kasada %10 indirim."),
    ("ar", "خصم ٢٠٪ الآن و١٠٪ عند الدفع."),
]


def slot_cases():
    out = []
    for lang, sentence in SLOT_POSITIVE:
        out.append(Case("unfilled-slot", True, lang, with_last(lang, sentence), why=sentence[:40]))
    for lang, sentence in SLOT_NEGATIVE:
        out.append(Case("unfilled-slot", False, lang, with_last(lang, sentence), why=sentence[:40]))
    for lang in LANGS:
        out.append(Case("unfilled-slot", False, lang, clean_body(lang), why="clean"))
    # Поле шаблона в заголовках и <title>: человек его видит в выдаче.
    out.append(Case("unfilled-slot", True, "en", clean_body("en"),
                    title="Desk lamps in {city} | Lumenly", why="slot in title"))
    out.append(Case("unfilled-slot", True, "ru", clean_body("ru"),
                    h1="Настольные лампы в {{ city }}", why="slot in h1"))
    out.append(Case("unfilled-slot", True, "en", clean_body("en"),
                    title="Desk lamps in undefined | Lumenly", why="undefined in title"))
    out.append(Case("unfilled-slot", False, "en", clean_body("en")
                    + "<pre><code>&lt;h1&gt;Lamps in {{ city }}&lt;/h1&gt;</code></pre>",
                    why="template syntax inside code"))
    out.append(Case("unfilled-slot", False, "en", clean_body("en"),
                    title="None of our lamps flicker | Lumenly", why="None at title start"))
    out.append(Case("unfilled-slot", False, "en", clean_body("en")
                    + "<p>Formula: \\frac{a}{b} with x^{n} terms.</p>", why="TeX"))
    return out


# ── 3. Заглушка lorem ipsum ─────────────────────────────────────────────────

def lorem_cases():
    out = []
    for lang in ("en", "ru", "de", "zh", "ja", "ar", "tr", "es"):
        out.append(Case("unfilled-slot", True, lang, with_last(
            lang, "Lorem ipsum dolor sit amet, consectetur adipiscing elit."), why="lorem ipsum"))
    out.append(Case("unfilled-slot", False, "en", with_last(
        "en", "The name comes from the Latin word lumen, which means light."), why="latin word"))
    return out


# ── 4. Текст в чужой кодировке (mojibake) ───────────────────────────────────

def _mojibake(text: str, codec: str = "cp1252") -> str:
    """UTF-8, прочитанный как однобайтовая кодировка: так выглядит ошибка в жизни."""
    # Байт, которого в кодовой странице нет, браузер показывает управляющим
    # знаком C1 (WHATWG windows-1252), а не бросает ошибку.
    out = []
    for byte in text.encode("utf-8"):
        try:
            out.append(bytes([byte]).decode(codec))
        except UnicodeDecodeError:
            out.append(chr(byte))
    return "".join(out)


MOJIBAKE_SOURCES = {
    "de": "Für die Größe des Schirms gibt es eine Tabelle.",
    "fr": "La lampe est très légère et déjà montée.",
    "es": "Este año la pantalla viene en color café.",
    "pt": "A cúpula de linho não desbota com o tempo.",
    "it": "La lampada è già montata e pronta all’uso.",
    "tr": "Lambanın ağırlığı çok düşük ve taşıması kolay.",
    "pl": "Lampka świeci ciepłym światłem przez całą noc.",
    "ru": "Лампа светит тёплым светом всю ночь.",
    "uk": "Лампа світить теплим світлом усю ніч.",
    "ar": "المصباح خفيف وسهل الحمل.",
    "hi": "यह लैंप हल्का और ले जाने में आसान है।",
    "zh": "这款台灯很轻，携带方便。",
    "ja": "このランプは軽くて持ち運びが簡単です。",
    "ko": "이 램프는 가볍고 들고 다니기 쉽습니다.",
    "en": "The lamp’s shade is “linen” — not cotton.",
}

MOJIBAKE_NEGATIVE = [
    ("pt", "AMANHÃ entregamos a luminária em São Paulo."),
    ("fr", "À côté du lit, la lampe éclaire déjà très bien."),
    ("de", "Äußerst stabil: Ölfarbe, Übergröße und Fußschalter."),
    ("tr", "Ağaç masa, çiçekli abajur ve güçlü ışık."),
    ("pl", "Żółta lampka, źródło światła i łódzka fabryka."),
    ("es", "Año tras año, la señal de calidad es la misma."),
    ("en", "Lumenly® lamps ©2026 — the Arc™ series."),
    ("en", "Our Øresund and Åsa models ship from Malmö."),
    ("ru", "Пресс-служба ТАСС сообщила о выставке ламп."),
    ("it", "Perché la lampada è così leggera? Più luce, meno peso."),
]


def mojibake_cases():
    out = []
    for lang, text in sorted(MOJIBAKE_SOURCES.items()):
        codec = "cp1251" if lang in ("ru", "uk") else "cp1252"
        broken = _mojibake(text, codec)
        out.append(Case("mojibake", True, lang, with_last(lang, broken), why=f"utf-8 as {codec}"))
        if lang in ("ru", "uk"):
            # Кириллица, прочитанная как cp1252: «Ð›Ð°Ð¼Ð¿Ð°».
            out.append(Case("mojibake", True, lang, with_last(lang, _mojibake(text)),
                            why="utf-8 as cp1252"))
    for lang, text in MOJIBAKE_NEGATIVE:
        out.append(Case("mojibake", False, lang, with_last(lang, text), why=text[:40]))
    for lang in LANGS:
        out.append(Case("mojibake", False, lang, clean_body(lang), why="clean"))
    return out


# ── 5. Буквы чужого алфавита внутри слова (mixed-script-word) ──────────────
# Латинская «c» в «cтоимость» — ошибка раскладки, которую не видно глазами:
# поиск не находит слово, а экранный диктор читает его по буквам.

MIXED_POSITIVE = [
    ("ru", "Узнайте cтоимость доставки на странице заказа."),          # латинская c
    ("ru", "Достaвка лампы занимает один день."),                      # латинская a
    ("ru", "Абажур легко снимается для чистки, а лампочкa меняется руками."),
    ("ru", "Pемонт и гарантия — в нашем сервисе."),                    # латинская P
    ("uk", "Лампа добре виглядає у вітальні та в мiсті."),             # латинская i
    ("uk", "Дoставка лампи займає один день."),                        # латинская o
    ("en", "The Arc is a desk lаmp with a linen shade."),              # кириллическая а
    ("en", "Our support tеam answers within a day."),                  # кириллическая е
    ("en", "The shade is made of gοod linen."),                        # греческая ο
    ("de", "Die Lampe hat einen schwеren Fuß."),                       # кириллическая е
    ("fr", "La lampe est lеgère et stable."),                           # кириллическая е
    ("es", "La lаmpara es ligera y estable."),                          # кириллическая а
    ("pl", "Lampkа jest lekka i stabilna."),                           # кириллическая а
    ("tr", "Lamba сok hafif ve sağlam."),                              # кириллическая с
]

MIXED_NEGATIVE = [
    ("ru", "Подключите USB-кабель и Wi-Fi-модуль к лампе Arc."),
    ("ru", "Лампа совместима с iPhone, Android и умной колонкой Lumenly."),
    ("ru", "Модель Arc-2 вышла в XIX веке? Нет, в прошлом году."),
    ("ru", "Мощность 7 Вт, световой поток 800 лм, кВт·ч в год — меньше десяти."),
    ("ru", "Пишите на e-mail или в Telegram: support@lumenly.example."),
    ("ru", "Т-образный кронштейн и Г-образная ножка входят в комплект."),
    ("uk", "Підключіть USB-кабель до лампи Arc."),
    ("en", "The Arc works with the Lumenly app on iOS and Android."),
    ("en", "Our Kyiv office (Київ) answers in Ukrainian and English."),
    ("en", "Greek letters such as α and β appear only in the formula."),
    ("de", "Die Arc ist mit USB-C und WLAN kompatibel."),
    ("tr", "Lamba USB-C ile şarj edilir ve Wi-Fi destekler."),
]


def mixed_cases():
    out = []
    for lang, sentence in MIXED_POSITIVE:
        out.append(Case("mixed-script-word", True, lang, with_last(lang, sentence), why=sentence[:40]))
    for lang, sentence in MIXED_NEGATIVE:
        out.append(Case("mixed-script-word", False, lang, with_last(lang, sentence),
                        why=sentence[:40]))
    for lang in LANGS:
        out.append(Case("mixed-script-word", False, lang, clean_body(lang), why="clean"))
    out.append(Case("mixed-script-word", True, "ru", clean_body("ru"),
                    title="Настольная лампа Lumenly Arc — стоимость и доставкa",
                    why="homoglyph in title"))
    return out


# ── 6. Разметка Markdown, оставшаяся в HTML (markdown-leftover) ─────────────

MARKDOWN_POSITIVE = [
    ("en", "<p>**Lumenly Arc** is our best-selling desk lamp.</p>"),
    ("en", "<p>## Delivery and returns</p><p>We ship within a day.</p>"),
    ("en", "<p>Read the [care guide](https://lumenly.example/care/) before first use.</p>"),
    ("en", "<ul><li>**Weight:** light enough to carry</li></ul>"),
    ("ru", "<p>**Важно:** не оставляйте лампу включённой на ночь.</p>"),
    ("ru", "<p>### Доставка и возврат</p><p>Отправляем в течение дня.</p>"),
    ("ru", "<p>Прочитайте [инструкцию](/care/) перед первым включением.</p>"),
    ("de", "<p>**Hinweis:** Die Lampe nicht abdecken.</p>"),
    ("fr", "<p>**Important :** ne couvrez pas la lampe.</p>"),
    ("es", "<p>## Envío y devoluciones</p><p>Enviamos en un día.</p>"),
    ("tr", "<p>**Önemli:** Lambanın üstünü örtmeyin.</p>"),
    ("zh", "<p>**注意：**请勿遮盖灯罩。</p>"),
    ("ja", "<p>## 配送について</p><p>一日で発送します。</p>"),
    ("ko", "<p>**주의:** 램프를 덮지 마세요.</p>"),
    ("ar", "<p>**ملاحظة:** لا تغطِّ المصباح.</p>"),
]

MARKDOWN_NEGATIVE = [
    ("en", "<p>Five lamps * three shades = fifteen combinations.</p>"),
    ("en", "<p>Prices include VAT.* Delivery is extra.**</p>"
           "<p>* In the EU. ** Outside the city.</p>"),
    ("en", "<p>Use the # key to open the menu, or follow #lumenly for news.</p>"),
    ("en", "<p>Markdown uses <code>**bold**</code> and <code>## heading</code> syntax.</p>"),
    ("en", "<pre>## not a heading\n**not bold**</pre>"),
    ("en", "<p>Password must not be ******** or your name.</p>"),
    ("en", "<p>Rated ★★★★ by readers; see [1] and [2] below.</p>"),
    ("en", "<p>Our C# and F# developers built the app.</p>"),
    ("ru", "<p>Нажмите клавишу # на пульте, чтобы сменить режим.</p>"),
    ("zh", "<p>价格含税*，运费另计**。</p>"),
]


def markdown_cases():
    out = []
    for lang, html in MARKDOWN_POSITIVE:
        out.append(Case("markdown-leftover", True, lang, clean_body(lang) + html, why=html[3:40]))
    for lang, html in MARKDOWN_NEGATIVE:
        out.append(Case("markdown-leftover", False, lang, clean_body(lang) + html, why=html[3:40]))
    for lang in LANGS:
        out.append(Case("markdown-leftover", False, lang, clean_body(lang), why="clean"))
    return out


# ── 7. title и H1 о разном (title-h1-mismatch) ──────────────────────────────

TITLE_H1 = [
    # (язык, title, h1, ожидание, почему)
    ("en", "Lumenly Arc desk lamp — warm light for reading", "Garden hose reels and sprinklers",
     True, "h1 copied from another page"),
    ("en", "Lumenly Arc desk lamp — warm light for reading", "Desk lamps for reading",
     False, "same subject"),
    ("en", "Buy the Arc lamp | Lumenly", "Lamps that fold flat", False, "lamp/lamps"),
    ("ru", "Настольная лампа Lumenly Arc", "Садовые шланги и разбрызгиватели", True,
     "h1 from another page"),
    ("ru", "Купить лампу Lumenly недорого", "Лампа для чтения Arc", False, "лампу/лампа"),
    ("ru", "Лампы для детской | Lumenly", "Детская лампа с диммером", False, "детской/детская"),
    ("uk", "Купити лампу Lumenly недорого", "Лампа для читання Arc", False, "лампу/лампа"),
    ("uk", "Настільна лампа Lumenly Arc", "Садові шланги та розпилювачі", True, "h1 from another page"),
    ("pl", "Kup lampę Lumenly tanio", "Lampa do czytania Arc", False, "lampę/lampa"),
    ("pl", "Lampka biurkowa Lumenly Arc", "Węże ogrodowe i zraszacze", True, "h1 from another page"),
    ("de", "Schreibtischleuchte kaufen | Lumenly", "Leuchten für den Schreibtisch", False,
     "compound"),
    ("de", "Lumenly Arc Schreibtischlampe", "Gartenschläuche und Rasensprenger", True,
     "h1 from another page"),
    ("fr", "Acheter une lampe de bureau | Lumenly", "Lampes de bureau pliantes", False, "lampe/lampes"),
    ("fr", "Lampe de bureau Lumenly Arc", "Tuyaux d’arrosage et arroseurs", True, "h1 from another page"),
    ("es", "Comprar lámpara de escritorio | Lumenly", "Lámparas plegables de escritorio", False,
     "lámpara/lámparas"),
    ("es", "Lámpara de escritorio Lumenly Arc", "Mangueras de jardín y aspersores", True,
     "h1 from another page"),
    ("pt", "Luminária de mesa Lumenly Arc", "Mangueiras de jardim e aspersores", True,
     "h1 from another page"),
    ("it", "Lampada da scrivania Lumenly Arc", "Tubi da giardino e irrigatori", True,
     "h1 from another page"),
    ("tr", "Lumenly lambasını satın al", "Okuma lambası Arc", False, "lambasını/lambası"),
    ("tr", "Lumenly Arc masa lambası", "Bahçe hortumları ve fıskiyeler", True, "h1 from another page"),
    ("ar", "مصباح مكتب للقراءة", "المصباح القابل للطي", False, "article"),
    ("ar", "مصباح مكتب للقراءة", "خراطيم الحديقة والرشاشات", True, "h1 from another page"),
    ("hi", "पढ़ने के लिए डेस्क लैंप", "मुड़ने वाला डेस्क लैंप", False, "same words"),
    ("hi", "पढ़ने के लिए डेस्क लैंप", "बगीचे की नली और फव्वारे", True, "h1 from another page"),
    # Иероглифика: слов по пробелам нет, проверка сознательно молчит.
    ("zh", "Lumenly Arc 台灯：适合夜读的暖光", "可折叠的阅读灯", False, "cjk is not judged"),
    ("ja", "Lumenly Arc デスクランプ", "折りたためる読書灯", False, "cjk is not judged"),
    ("ko", "Lumenly Arc 데스크 램프", "접을 수 있는 독서등", False, "cjk is not judged"),
]


def title_cases():
    return [Case("title-h1-mismatch", expect, lang, clean_body(lang), title=title, h1=h1, why=why)
            for lang, title, h1, expect, why in TITLE_H1]


# ── 8. Язык текста не тот, что объявлен ─────────────────────────────────────
# (объявлено, язык текста, код или None, почему)

LANG_MISMATCH = [
    ("ru", "en", "lang-script-mismatch", "english body under lang=ru"),
    ("en", "ru", "lang-script-mismatch", "russian body under lang=en"),
    ("ar", "en", "lang-script-mismatch", "english body under lang=ar"),
    ("hi", "en", "lang-script-mismatch", "english body under lang=hi"),
    ("ko", "en", "lang-script-mismatch", "english body under lang=ko"),
    ("zh", "ja", "lang-script-mismatch", "japanese body under lang=zh"),
    ("ja", "zh", "lang-script-mismatch", "chinese body under lang=ja"),
    ("ko", "zh", "lang-script-mismatch", "chinese body under lang=ko"),
    ("ar", "hi", "lang-script-mismatch", "hindi body under lang=ar"),
    ("de", "en", "lang-text-mismatch", "english body under lang=de"),
    ("fr", "es", "lang-text-mismatch", "spanish body under lang=fr"),
    ("it", "es", "lang-text-mismatch", "spanish body under lang=it"),
    ("pl", "en", "lang-text-mismatch", "english body under lang=pl"),
    ("tr", "en", "lang-text-mismatch", "english body under lang=tr"),
    ("en", "de", "lang-text-mismatch", "german body under lang=en"),
    ("es", "pt", "lang-text-mismatch", "portuguese body under lang=es"),
    ("pt", "es", "lang-text-mismatch", "spanish body under lang=pt"),
    ("uk", "ru", "lang-text-mismatch", "russian body under lang=uk"),
    ("ru", "uk", "lang-text-mismatch", "ukrainian body under lang=ru"),
    ("zh-TW", "zh", "lang-text-mismatch", "simplified body under zh-TW"),
    ("zh-CN", "zh-Hant", "lang-text-mismatch", "traditional body under zh-CN"),
]

REGION_TAGS = {"en": "en-GB", "de": "de-AT", "fr": "fr-CA", "es": "es-MX", "pt": "pt-BR",
               "zh": "zh-Hans", "zh-Hant": "zh-Hant-TW", "ar": "ar-AE", "ru": "ru-RU",
               "ja": "ja-JP", "ko": "ko-KR", "hi": "hi-IN", "tr": "tr-TR", "it": "it-CH",
               "pl": "pl-PL", "uk": "uk-UA"}


def lang_cases():
    out = []
    for declared, text_lang, code, why in LANG_MISMATCH:
        out.append(Case(code, True, text_lang, other_text(text_lang), html_lang=declared,
                        title=CLEAN[text_lang][0], h1=CLEAN[text_lang][1], why=why))
    for lang in LANGS:
        for code in ("lang-script-mismatch", "lang-text-mismatch"):
            out.append(Case(code, False, lang, clean_body(lang), why="clean"))
            out.append(Case(code, False, lang, clean_body(lang), html_lang=REGION_TAGS[lang],
                            why="region subtag " + REGION_TAGS[lang]))
    # Английские названия, цитата и таблица в переведённом тексте — не повод.
    ru_mixed = clean_body("ru") + (
        "<blockquote>“Good light is quiet light,” — сказал дизайнер Arc.</blockquote>"
        "<table><tr><th>Модель</th><th>Цвет</th></tr><tr><td>Arc Mini</td><td>Sand</td></tr>"
        "<tr><td>Arc Floor</td><td>Graphite</td></tr></table>")
    de_mixed = clean_body("de") + (
        "<ul><li>Arc Mini – Sand</li><li>Arc Floor – Graphite</li><li>Arc Clip – Black</li></ul>"
        "<p>„Gutes Licht ist leises Licht“, sagt die Designerin der Arc.</p>")
    for code in ("lang-script-mismatch", "lang-text-mismatch"):
        out.append(Case(code, False, "ru", ru_mixed, why="english names, quote and table"))
        out.append(Case(code, False, "de", de_mixed, why="english product names in a list"))
    return out


# ── 9. Разгон вместо ответа (answer-preamble) ──────────────────────────────

PREAMBLE_POSITIVE = [
    ("en", "In this article, we will explore everything you need to know about desk lamps."),
    ("en", "In today's fast-paced world, good lighting matters more than ever."),
    ("en", "In the ever-evolving world of home lighting, choosing a lamp is hard."),
    ("ru", "В этой статье мы расскажем, как выбрать настольную лампу."),
    ("ru", "В современном мире хорошее освещение важно как никогда."),
    ("uk", "У цій статті ми розповімо, як обрати настільну лампу."),
    ("de", "In diesem Artikel erfahren Sie alles über Schreibtischlampen."),
    ("de", "In der heutigen schnelllebigen Welt ist gutes Licht wichtiger denn je."),
    ("fr", "Dans cet article, nous allons voir comment choisir une lampe de bureau."),
    ("fr", "Dans le monde d’aujourd’hui, un bon éclairage compte plus que jamais."),
    ("es", "En este artículo te contamos cómo elegir una lámpara de escritorio."),
    ("es", "En el mundo actual, una buena iluminación es más importante que nunca."),
    ("pt", "Neste artigo, vamos mostrar como escolher uma luminária de mesa."),
    ("it", "In questo articolo vedremo come scegliere una lampada da scrivania."),
    ("pl", "W tym artykule dowiesz się, jak wybrać lampkę biurkową."),
    ("tr", "Bu makalede masa lambası seçerken nelere dikkat etmeniz gerektiğini anlatıyoruz."),
    ("ar", "في هذه المقالة سنتعرف على كيفية اختيار مصباح المكتب المناسب لك ولغرفتك."),
    ("hi", "इस लेख में हम जानेंगे कि सही डेस्क लैंप कैसे चुनें और किन बातों का ध्यान रखें।"),
    ("zh", "在本文中我们将介绍如何挑选一款适合自己的台灯，以及选购时需要注意的几个要点和常见误区。"),
    ("zh", "在当今快节奏的世界里，良好的照明比以往任何时候都更加重要，尤其是对于经常熬夜读书的人。"),
    ("ja", "この記事では、自分に合ったデスクランプの選び方と、購入するときに気をつけたいポイントを紹介します。"),
    ("ko", "이 글에서는 나에게 맞는 데스크 램프를 고르는 방법과 구입할 때 주의할 점을 알아보겠습니다."),
]

PREAMBLE_NEGATIVE = [
    ("en", "In this price range, the Arc is the brightest lamp we have tested so far."),
    ("de", "In diesem Preisbereich ist die Arc die hellste Lampe, die wir getestet haben."),
    ("ru", "В этой ценовой категории Arc — самая яркая лампа из тех, что мы проверяли."),
    ("fr", "Dans cette gamme de prix, l’Arc est la lampe la plus lumineuse que nous ayons testée."),
    ("zh", "在本店购买的台灯均享受两年保修，灯泡和灯罩可以单独订购，配件一般在两天内发货。"),
]


def preamble_cases():
    out = []
    for lang, sentence in PREAMBLE_POSITIVE:
        out.append(Case("answer-preamble", True, lang, paras(sentence, *CLEAN[lang][2]),
                        why=sentence[:40]))
    for lang, sentence in PREAMBLE_NEGATIVE:
        out.append(Case("answer-preamble", False, lang, paras(sentence, *CLEAN[lang][2]),
                        why=sentence[:40]))
    for lang in LANGS:
        out.append(Case("answer-preamble", False, lang, clean_body(lang), why="direct answer"))
    return out


# ── 10. alt-заглушки (img-alt-filler) ───────────────────────────────────────

ALT_CASES = [
    ("en", "image", True), ("en", "IMG_2034.jpg", True), ("en", "photo 3", True),
    ("en", "{{ alt }}", True), ("ru", "фото", True), ("ru", "картинка", True),
    ("de", "Bild 2", True), ("es", "imagen", True), ("tr", "görsel", True),
    ("ar", "صورة", True), ("hi", "तस्वीर", True), ("zh", "图片", True), ("ja", "画像1", True),
    ("ko", "이미지", True),
    ("en", "Lumenly Arc lamp on an oak desk next to a stack of books", False),
    ("ru", "Лампа Arc на дубовом столе рядом со стопкой книг", False),
    ("de", "Arc-Lampe auf einem Eichentisch neben einem Bücherstapel", False),
    ("zh", "橡木书桌上的 Arc 台灯和一摞书", False),
    ("ja", "オーク材の机に置いた Arc ランプと本の山", False),
    ("ar", "مصباح آرك على مكتب من خشب البلوط بجانب كومة كتب", False),
    ("hi", "ओक की मेज़ पर किताबों के पास रखा Arc लैंप", False),
    ("ko", "참나무 책상 위 책 더미 옆의 Arc 램프", False),
]


def alt_cases():
    return [Case("img-alt-filler", expect, lang,
                 clean_body(lang) + f'<img src="/img/arc-{i}.jpg" alt="{alt}" width="400" height="300">',
                 why="alt=" + alt) for i, (lang, alt, expect) in enumerate(ALT_CASES)]


# ── 11. Битые ссылки (broken-link) ──────────────────────────────────────────

def link_cases():
    out = []
    for lang in ("en", "ru", "de", "zh", "ar"):
        out.append(Case("broken-link", True, lang, clean_body(lang)
                        + '<p><a href="/care-guide-old/">guide</a></p>', why="link to missing page"))
        out.append(Case("broken-link", False, lang, clean_body(lang)
                        + '<p><a href="/">home</a> <a href="https://shop.example/arc/">shop</a></p>',
                        why="home and external link"))
    return out


# ── 12. Сверка фактов с датасетом (unsupported-number / check-by-eye) ───────
# Код "fact" — любая из двух находок сверки на странице. Предложение с фактом
# дописывается к первому абзацу языка, в котором нет чисел.

FACTS = [
    # (язык, колонки строки, предложение, ожидание, почему)
    ("en", {"price": "1234.50 USD"}, "The Arc costs $1,234.50 today.", False, "same price"),
    ("en", {"price": "1234.50 USD"}, "The Arc costs USD 1,234.50 today.", False, "code before"),
    ("en", {"price": "1234.50 USD"}, "The Arc costs $1,324.50 today.", True, "transposed digits"),
    ("en", {"price": "1234.50 USD"}, "The Arc costs €1,234.50 today.", True, "wrong currency"),
    ("en", {"price": "1500000 USD"}, "The showroom lease is $1.5 million a year.", False,
     "scale word"),
    ("en", {"price": "1500000 USD"}, "The showroom lease is $1.8 million a year.", True,
     "wrong scaled value"),
    ("en", {"discount": "15%"}, "Members get 15% off every lamp.", False, "same percent"),
    ("en", {"discount": "15%"}, "Members get 25% off every lamp.", True, "wrong percent"),
    ("en", {"weight": "1.2 kg"}, "The Arc weighs 1.2 kg with the shade.", False, "same weight"),
    ("en", {"weight": "1.2 kg"}, "The Arc weighs 12 kg with the shade.", True, "lost decimal point"),
    ("en", {"delivery": "3 days"}, "Delivery takes 3 days.", False, "same duration"),
    ("en", {"delivery": "3 days"}, "Delivery takes 5 days.", True, "wrong duration"),
    ("en", {"delivery": "3 days"}, "Delivery takes 3 weeks.", True, "wrong unit"),
    ("en", {"brightness_lm": "800"}, "Brightness reaches 800 lm.", False, "unit from column"),
    ("en", {"brightness_lm": "800"}, "Brightness reaches 900 lm.", True, "wrong brightness"),
    ("ru", {"price": "1234,50 RUB"}, "Лампа Arc стоит 1 234,50 ₽.", False, "space thousands"),
    ("ru", {"price": "1234,50 RUB"}, "Лампа Arc стоит 1 234,50 руб.", False, "nbsp thousands"),
    ("ru", {"price": "1234,50 RUB"}, "Лампа Arc стоит 1 243,50 ₽.", True, "transposed digits"),
    ("ru", {"price": "1234,50 RUB"}, "Лампа Arc стоит 1 234,50 $.", True, "wrong currency"),
    ("ru", {"price": "1500000 RUB"}, "Аренда шоурума — 1,5 млн ₽ в год.", False, "млн"),
    ("ru", {"price": "1500000 RUB"}, "Аренда шоурума — 2,5 млн ₽ в год.", True, "wrong млн"),
    ("ru", {"delivery": "3 days"}, "Доставка занимает 3 дня.", False, "дня"),
    ("ru", {"delivery": "3 days"}, "Доставка занимает 5 дней.", True, "wrong days"),
    ("ru", {"weight": "1.2 kg"}, "Лампа весит 1,2 кг.", False, "decimal comma"),
    ("ru", {"weight": "1.2 kg"}, "Лампа весит 2,1 кг.", True, "swapped digits"),
    ("uk", {"price": "1234,50 UAH"}, "Лампа Arc коштує 1 234,50 грн.", False, "грн"),
    ("uk", {"price": "1234,50 UAH"}, "Лампа Arc коштує 1 243,50 грн.", True, "wrong грн"),
    ("de", {"price": "1234.50 EUR"}, "Die Arc kostet 1.234,50 € inklusive Steuer.", False,
     "dot thousands"),
    ("de", {"price": "1234.50 EUR"}, "Die Arc kostet 1.234,50 Euro inklusive Steuer.", False,
     "Euro word"),
    ("de", {"price": "1234.50 EUR"}, "Die Arc kostet 1.243,50 € inklusive Steuer.", True,
     "transposed"),
    ("de", {"price": "1500000 EUR"}, "Die Miete beträgt 1,5 Mio. € im Jahr.", False, "Mio."),
    ("de", {"weight": "1.2 kg"}, "Die Lampe wiegt 1,2 kg.", False, "decimal comma"),
    ("de", {"weight": "1.2 kg"}, "Die Lampe wiegt 12 kg.", True, "lost comma"),
    ("de", {"delivery": "3 days"}, "Die Lieferung dauert 3 Tage.", False, "Tage"),
    ("fr", {"price": "1234.50 EUR"}, "L’Arc coûte 1 234,50 € TTC.", False, "space thousands"),
    ("fr", {"price": "1234.50 EUR"}, "L’Arc coûte 1 234,50 € TTC.", False,
     "narrow nbsp thousands"),
    ("fr", {"price": "1234.50 EUR"}, "L’Arc coûte 1 324,50 € TTC.", True, "transposed"),
    ("fr", {"discount": "15%"}, "Les membres ont 15 % de remise.", False, "space before %"),
    ("fr", {"discount": "15%"}, "Les membres ont 20 % de remise.", True, "wrong percent"),
    ("es", {"price": "1234.50 EUR"}, "La Arc cuesta 1.234,50 € con IVA.", False, "dot thousands"),
    ("es", {"price": "1234.50 EUR"}, "La Arc cuesta 1.234,05 € con IVA.", True, "wrong cents"),
    ("pt", {"price": "1234.50 BRL"}, "A Arc custa R$ 1.234,50 à vista.", False, "R$"),
    ("pt", {"price": "1234.50 BRL"}, "A Arc custa R$ 1.234,15 à vista.", True, "wrong cents"),
    ("it", {"price": "1234.50 EUR"}, "La Arc costa € 1.234,50 IVA inclusa.", False, "€ before"),
    ("it", {"price": "1234.50 EUR"}, "La Arc costa € 1.234,60 IVA inclusa.", True, "wrong cents"),
    ("pl", {"price": "1234,50 PLN"}, "Lampka Arc kosztuje 1 234,50 zł.", False, "zł"),
    ("pl", {"price": "1234,50 PLN"}, "Lampka Arc kosztuje 1 243,50 zł.", True, "transposed"),
    ("tr", {"price": "1499 TRY"}, "Arc lambasının fiyatı 1.499 TL.", False, "TL"),
    ("tr", {"price": "1499 TRY"}, "Arc lambasının fiyatı ₺1.499.", False, "₺ before"),
    ("tr", {"price": "1499 TRY"}, "Arc lambasının fiyatı 1.949 TL.", True, "transposed"),
    ("tr", {"discount": "15%"}, "Üyelere %15 indirim var.", False, "prefix percent"),
    ("tr", {"discount": "15%"}, "Üyelere %25 indirim var.", True, "wrong prefix percent"),
    ("ar", {"price": "1234 AED"}, "سعر مصباح آرك ١٢٣٤ درهم.", False, "arabic-indic digits"),
    ("ar", {"price": "1234 AED"}, "سعر مصباح آرك ١٬٢٣٤ درهم.", False, "arabic thousands sign"),
    ("ar", {"price": "1234 AED"}, "سعر مصباح آرك 1,234 درهم.", False, "western digits"),
    ("ar", {"price": "1234 AED"}, "سعر مصباح آرك ١٢٤٣ درهم.", True, "transposed"),
    ("ar", {"discount": "15%"}, "خصم الأعضاء ١٥٪ على كل مصباح.", False, "arabic percent"),
    ("ar", {"discount": "15%"}, "خصم الأعضاء ٢٥٪ على كل مصباح.", True, "wrong arabic percent"),
    ("hi", {"price": "1234 INR"}, "Arc लैंप की कीमत ₹१,२३४ है।", False, "devanagari digits"),
    ("hi", {"price": "1234 INR"}, "Arc लैंप की कीमत ₹1,234 है।", False, "western digits"),
    ("hi", {"price": "1234 INR"}, "Arc लैंप की कीमत ₹१,२४३ है।", True, "transposed"),
    ("hi", {"price": "150000 INR"}, "शोरूम का किराया ₹1,50,000 है।", False, "lakh grouping"),
    ("hi", {"price": "150000 INR"}, "शोरूम का किराया ₹1,05,000 है।", True, "wrong lakh"),
    ("zh", {"price": "1234 CNY"}, "Arc 台灯售价1234元。", False, "plain digits"),
    ("zh", {"price": "1234 CNY"}, "Arc 台灯售价１２３４元。", False, "full-width digits"),
    ("zh", {"price": "1234 CNY"}, "Arc 台灯售价１２４３元。", True, "full-width transposed"),
    ("zh", {"price": "1500000 CNY"}, "展厅年租金为150万元。", False, "万"),
    ("zh", {"price": "1500000 CNY"}, "展厅年租金为180万元。", True, "wrong 万"),
    ("ja", {"price": "1234 JPY"}, "Arc ランプの価格は1,234円です。", False, "yen"),
    ("ja", {"price": "1234 JPY"}, "Arc ランプの価格は１，２３４円です。", False, "full-width comma"),
    ("ja", {"price": "1234 JPY"}, "Arc ランプの価格は1,324円です。", True, "transposed"),
    ("ja", {"price": "1500000 JPY"}, "ショールームの年間賃料は150万円です。", False, "万"),
    ("ko", {"price": "123400 KRW"}, "Arc 램프의 가격은 123,400원입니다.", False, "won"),
    ("ko", {"price": "123400 KRW"}, "Arc 램프의 가격은 12만 3400원입니다.", False, "만 compound"),
    ("ko", {"price": "123400 KRW"}, "Arc 램프의 가격은 132,400원입니다.", True, "transposed"),
]


def fact_cases():
    out = []
    for lang, row, sentence, expect, why in FACTS:
        text = list(CLEAN[lang][2][:1])
        text[0] = text[0] + " " + sentence
        out.append(Case("fact", expect, lang, paras(*text), row=dict(row), why=why))
    return out


# Даты: страницы, где слова перед датой не называют колонку, сверяются по
# шаблонному месту — так же написанным верным датам на двух других страницах.
DATES = [
    # (язык, колонка, как пишется дата, предложение с {d}, верная, ошибочная)
    ("en", "sales_start", lambda y, m, d: f"{y}-{m:02d}-{d:02d}", "Sales start on {d}."),
    ("en", "launch", lambda y, m, d: ["January", "February", "March", "April", "May", "June",
                                       "July", "August", "September", "October", "November",
                                       "December"][m - 1] + f" {d}, {y}",
     "Available from {d} in all stores."),
    ("ru", "launch", lambda y, m, d: f"{d:02d}.{m:02d}.{y}", "Старт продаж — {d}."),
    ("ru", "launch", lambda y, m, d: f"{d} " + ["января", "февраля", "марта", "апреля", "мая",
                                                 "июня", "июля", "августа", "сентября",
                                                 "октября", "ноября", "декабря"][m - 1] + f" {y} года",
     "Продажи начнутся {d}."),
    ("de", "launch", lambda y, m, d: f"{d}. " + ["Januar", "Februar", "März", "April", "Mai",
                                                  "Juni", "Juli", "August", "September",
                                                  "Oktober", "November", "Dezember"][m - 1] + f" {y}",
     "Verkaufsstart ist am {d}."),
    ("fr", "launch", lambda y, m, d: f"{d} " + ["janvier", "février", "mars", "avril", "mai",
                                                 "juin", "juillet", "août", "septembre",
                                                 "octobre", "novembre", "décembre"][m - 1] + f" {y}",
     "Mise en vente le {d}."),
    ("es", "launch", lambda y, m, d: f"{d} de " + ["enero", "febrero", "marzo", "abril", "mayo",
                                                    "junio", "julio", "agosto", "septiembre",
                                                    "octubre", "noviembre", "diciembre"][m - 1]
     + f" de {y}", "A la venta desde el {d}."),
    ("tr", "launch", lambda y, m, d: f"{d:02d}.{m:02d}.{y}", "Satış başlangıcı: {d}."),
    ("zh", "launch", lambda y, m, d: f"{y}年{m}月{d}日", "开售日期：{d}。"),
    ("ja", "launch", lambda y, m, d: f"{y}年{m}月{d}日", "発売日は{d}です。"),
    ("ko", "launch", lambda y, m, d: f"{y}년 {m}월 {d}일", "출시일은 {d}입니다."),
]


def date_cases():
    out = []
    right = [(2026, 3, 15), (2026, 4, 18), (2026, 5, 21)]
    for n, (lang, column, shape, sentence) in enumerate(DATES):
        group_tag = f"dates-{n}"
        for i, (y, m, d) in enumerate(right):
            text = CLEAN[lang][2][0] + " " + sentence.format(d=shape(y, m, d))
            out.append(Case("fact", False, lang, paras(text),
                            row={column: f"{y}-{m:02d}-{d:02d}"}, why=f"{group_tag} right date {i}"))
        text = CLEAN[lang][2][0] + " " + sentence.format(d=shape(2026, 6, 26))
        out.append(Case("fact", True, lang, paras(text), row={column: "2026-06-24"},
                        why=f"{group_tag} wrong day"))
    return out


# ── 13. Проверки между страницами: группы ───────────────────────────────────
# Каждая группа — свой сайт из нескольких страниц одного раздела.

OPENINGS = {
    "en": "Lumenly is a leading provider of innovative lighting solutions for modern homes and offices.",
    "ru": "Lumenly — ведущий поставщик инновационных решений в области освещения для современных домов и офисов.",
    "de": "Lumenly ist ein führender Anbieter innovativer Beleuchtungslösungen für moderne Wohnungen und Büros.",
    "es": "Lumenly es un proveedor líder de soluciones de iluminación innovadoras para hogares y oficinas modernos.",
    "tr": "Lumenly, modern evler ve ofisler için yenilikçi aydınlatma çözümleri sunan önde gelen bir sağlayıcıdır.",
    "ar": "لومنلي مزود رائد لحلول الإضاءة المبتكرة للمنازل والمكاتب الحديثة في جميع أنحاء المنطقة.",
    "zh": "Lumenly 是一家领先的创新照明解决方案提供商，致力于为现代家庭和办公室提供优质的照明产品。",
    "ja": "Lumenly は、現代の住まいとオフィスのための革新的な照明ソリューションを提供するリーディングカンパニーです。",
}

# Пять разных ламп одной линейки — у каждой своё начало.
MODELS = {
    "en": ["The Arc Mini fits on a narrow windowsill and runs on a battery.",
           "The Arc Floor stands at reading height next to an armchair.",
           "The Arc Clip holds on to a shelf edge or a headboard.",
           "The Arc Wall hangs above a desk and frees the whole surface.",
           "The Arc Duo has two heads, one for the page and one for the room."],
    "ru": ["Arc Mini помещается на узком подоконнике и работает от аккумулятора.",
           "Arc Floor стоит рядом с креслом на высоте чтения.",
           "Arc Clip крепится к краю полки или к изголовью кровати.",
           "Arc Wall висит над столом и освобождает всю столешницу.",
           "У Arc Duo две головы: одна светит на страницу, другая — в комнату."],
    "zh": ["Arc Mini 可以放在窄窄的窗台上，使用电池供电，适合租住的小房间。",
           "Arc Floor 是落地款，放在扶手椅旁边，高度正好适合阅读。",
           "Arc Clip 可以夹在书架边缘或床头板上，不占用桌面空间。",
           "Arc Wall 挂在书桌上方，整个桌面都可以空出来用于工作。",
           "Arc Duo 有两个灯头，一个照亮书页，另一个照亮整个房间。"],
}

NAMES = ["mini", "floor", "clip", "wall", "duo"]


def group_cases():
    out = []
    for lang, opening in OPENINGS.items():
        tail = CLEAN[lang][2]
        for i, name in enumerate(NAMES):
            body = paras(opening + " " + tail[0], f"{name.upper()} — " + tail[-1])
            out.append(Case("same-opening", True, lang, body, h1=f"Arc {name.title()}",
                            title=f"Arc {name.title()} | Lumenly", group=f"opening-{lang}",
                            why="boilerplate opening on every page"))
    for lang, models in MODELS.items():
        tail = CLEAN[lang][2]
        for i, (name, model) in enumerate(zip(NAMES, models)):
            # Законный повтор: одинаковый второй абзац (условия доставки) — не начало.
            body = paras(model, tail[0], tail[-1])
            out.append(Case("same-opening", False, lang, body, h1=f"Arc {name.title()}",
                            title=f"Arc {name.title()} | Lumenly", group=f"models-{lang}",
                            why="distinct openings, shared delivery paragraph"))
    return out


# Скелет заголовков: одинаковые H2 в том же порядке на каждой странице раздела.
SKELETONS = {
    "en": (["Overview", "Specifications", "Delivery", "Reviews"],
           [["Why the shade matters", "Brass or steel"], ["Reading at night", "Bulbs we tried"],
            ["Choosing a height", "Where to put it"], ["Cleaning linen", "Spare parts"],
            ["Two heads, one lamp", "Power use"], ["Clip strength", "Cable length"]]),
    "ru": (["Обзор", "Характеристики", "Доставка", "Отзывы"],
           [["Почему важен абажур", "Латунь или сталь"], ["Чтение ночью", "Какие лампочки"],
            ["Выбор высоты", "Куда поставить"], ["Как чистить лён", "Запчасти"],
            ["Две головы", "Потребление"], ["Сила зажима", "Длина шнура"]]),
    "zh": (["概述", "规格参数", "配送说明", "用户评价"],
           [["灯罩为什么重要", "黄铜还是钢"], ["夜间阅读", "试过的灯泡"], ["如何选择高度", "放在哪里"],
            ["清洁亚麻", "备用零件"], ["双灯头", "耗电量"], ["夹子力度", "电线长度"]]),
    "ar": (["نظرة عامة", "المواصفات", "التوصيل", "التقييمات"],
           [["لماذا يهم الغطاء", "نحاس أم فولاذ"], ["القراءة ليلًا", "المصابيح التي جربناها"],
            ["اختيار الارتفاع", "أين تضعه"], ["تنظيف الكتان", "قطع الغيار"],
            ["رأسان في مصباح", "استهلاك الطاقة"], ["قوة المشبك", "طول السلك"]]),
}


def skeleton_cases():
    out = []
    for lang, (same, different) in SKELETONS.items():
        texts = CLEAN[lang][2]
        for i, name in enumerate(NAMES + ["pro"]):
            stamped = "".join(f"<h2>{h}</h2><p>{texts[(i + j) % len(texts)]}</p>"
                              for j, h in enumerate(same))
            out.append(Case("template-skeleton", True, lang, stamped, h1=f"Arc {name.title()}",
                            title=f"Arc {name.title()} | Lumenly", group=f"skeleton-{lang}",
                            why="same four h2 on every page"))
            own = "".join(f"<h2>{h}</h2><p>{texts[(i + j) % len(texts)]}</p>"
                          for j, h in enumerate(different[i]))
            out.append(Case("template-skeleton", False, lang, own, h1=f"Arc {name.title()}",
                            title=f"Arc {name.title()} | Lumenly", group=f"articles-{lang}",
                            why="each page its own headings"))
    return out


# Перевод с ценой и скидкой в местной записи. Одна и та же цена — не расхождение;
# транспонированные цифры, старая цена и чужой процент в одном переводе — да.
DRIFT = {
    "en": "The Arc costs €{p}, and members get {d}% off.",
    "ru": "Arc стоит {p} €, а участники клуба получают скидку {d} %.",
    "de": "Die Arc kostet {p} €, Mitglieder erhalten {d} % Rabatt.",
    "fr": "L’Arc coûte {p} €, et les membres ont {d} % de remise.",
    "es": "La Arc cuesta {p} € y los socios tienen un {d} % de descuento.",
    "tr": "Arc lambası {p} € ve üyelere %{d} indirim var.",
    "ar": "سعر آرك {p} يورو، ويحصل الأعضاء على خصم {d}٪.",
    "hi": "Arc की कीमत €{p} है और सदस्यों को {d}% की छूट मिलती है।",
    "zh": "Arc 售价{p}欧元，会员可享{d}%折扣。",
    "ja": "Arc の価格は{p}ユーロで、会員は{d}%割引になります。",
}
DRIFT_PRICE = {"en": "1,234.50", "ru": "1 234,50", "de": "1.234,50", "fr": "1\u202f234,50",
               "es": "1.234,50", "tr": "1.234,50", "ar": "١٬٢٣٤٫٥٠", "hi": "१,२३४.५०",
               "zh": "1234.50", "ja": "1,234.50"}
DRIFT_PERCENT = {"ar": "١٥", "hi": "१५"}
DRIFT_ERRORS = [
    ("de", "price", "1.243,50", "transposed digits in the translation"),
    ("ja", "price", "1,324.50", "transposed digits in the translation"),
    ("ru", "price", "1 199,00", "old price left in the translation"),
    ("ar", "percent", "٢٥", "other discount in the translation"),
    ("fr", "percent", "20", "other discount in the translation"),
]


def drift_cases():
    out = []
    variants = [None] + DRIFT_ERRORS
    for n, error in enumerate(variants):
        for lang, sentence in DRIFT.items():
            price, percent = DRIFT_PRICE[lang], DRIFT_PERCENT.get(lang, "15")
            wrong = error is not None and error[0] == lang
            if wrong and error[1] == "price":
                price = error[2]
            elif wrong:
                percent = error[2]
            text = CLEAN[lang][2][0] + " " + sentence.format(p=price, d=percent)
            out.append(Case("fact-drift", wrong, lang, paras(text), group=f"drift-{n}",
                            hreflang=lang, why=error[3] if wrong else "same price, local format"))
    return out


# Self-ссылка hreflang против <html lang>.
HREFLANG = [
    # (lang текста, <html lang>, свой код hreflang, ожидание, почему)
    ("en", "en", "en", False, "same code"),
    ("de", "de", "de-DE", False, "region in hreflang"),
    ("fr", "fr", "es", True, "french page tagged es"),
    ("pt", "pt-BR", "pt-br", False, "case differs"),
    ("zh", "zh-Hans", "zh-CN", False, "script vs region"),
    ("ja", "ja", "ko", True, "japanese page tagged ko"),
    ("ar", "ar", "ar-AE", False, "region in hreflang"),
    ("ru", "ru", "uk", True, "russian page tagged uk"),
    ("tr", "tr", "tr", False, "same code"),
    ("hi", "hi", "hi-IN", False, "region in hreflang"),
]


def hreflang_cases():
    return [Case("hreflang-lang-mismatch", expect, lang, clean_body(lang), html_lang=declared,
                 group="hreflang", hreflang=code, why=why)
            for lang, declared, code, expect, why in HREFLANG]


def thin_cases():
    out = []
    for lang in LANGS:
        out.append(Case("thin", False, lang, paras(*(CLEAN[lang][2] * 5)), group="thin",
                        why="three screens of text"))
    for lang in ("en", "ru", "de", "zh", "ja", "ar", "hi", "ko"):
        out.append(Case("thin", True, lang, paras(CLEAN[lang][2][0][:60]), group="thin",
                        why="one short line"))
    return out


def all_cases():
    cases = (llm_cases() + slot_cases() + lorem_cases() + mojibake_cases() + mixed_cases()
             + markdown_cases() + title_cases() + lang_cases() + preamble_cases() + alt_cases()
             + link_cases() + fact_cases() + date_cases() + group_cases() + thin_cases()
             + skeleton_cases() + drift_cases() + hreflang_cases())
    for n, case in enumerate(cases):
        case.cid = f"c{n:04d}"
    return cases
