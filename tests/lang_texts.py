# -*- coding: utf-8 -*-
"""
Короткие тексты на разных языках для проверки `langid` — написаны для этих
тестов, ни откуда не взяты. Тема у всех одна и выдуманная: сервис Lumenly
помогает подать заявку и проверить документы.
"""

# Языки, которые узнаются по служебным словам.
WORDS = {
    "en": "The team checks every application and you will receive the answer within three "
          "days. Please keep your documents ready for the next step, and write to us if "
          "something is not clear.",
    "de": "Das Team prüft jeden Antrag und Sie erhalten die Antwort innerhalb von drei Tagen. "
          "Bitte halten Sie Ihre Unterlagen für den nächsten Schritt bereit und schreiben Sie "
          "uns, wenn etwas nicht klar ist.",
    "fr": "L'équipe vérifie chaque demande et vous recevez la réponse dans les trois jours. "
          "Gardez vos documents pour la prochaine étape et écrivez-nous si quelque chose "
          "n'est pas clair pour vous.",
    "es": "El equipo revisa cada solicitud y usted recibe la respuesta en tres días. Tenga "
          "sus documentos listos para el siguiente paso y escríbanos si algo no está claro "
          "para usted.",
    "it": "Il team controlla ogni domanda e riceverete la risposta entro tre giorni. Tenete "
          "pronti i documenti per il passo successivo e scriveteci se qualcosa non è chiaro "
          "per voi.",
    "pt": "A equipe verifica cada pedido e você recebe a resposta em três dias. Mantenha os "
          "seus documentos prontos para o próximo passo e escreva para nós se algo não "
          "estiver claro.",
    "nl": "Het team controleert elke aanvraag en u krijgt het antwoord binnen drie dagen. "
          "Houd uw documenten klaar voor de volgende stap en schrijf ons als er iets niet "
          "duidelijk is.",
    "sv": "Teamet granskar varje ansökan och du får svaret inom tre dagar. Ha dina "
          "dokument redo för nästa steg och skriv till oss om det är något som inte är "
          "tydligt för dig.",
    "da": "Holdet tjekker hver ansøgning, og du får svaret inden for tre dage. Hav dine "
          "dokumenter klar til næste trin, og skriv til os, hvis der er noget, som ikke er "
          "klart for dig.",
    "nb": "Teamet sjekker hver søknad, og du får svaret innen tre dager. Ha dokumentene "
          "dine klare til neste steg, og skriv til oss hvis det er noe som ikke er klart. "
          "Hva du trenger, står etter skjemaet.",
    "fi": "Tiimi tarkistaa jokaisen hakemuksen, ja saat vastauksen kolmen päivän kuluessa. "
          "Pidä asiakirjat valmiina seuraavaa vaihetta varten ja kirjoita meille, jos "
          "jokin ei ole selvää, mutta se on myös helppoa.",
    "et": "Meeskond kontrollib iga taotlust ja sa saad vastuse kolme päeva jooksul. Hoia "
          "dokumendid järgmise sammu jaoks valmis ning kirjuta meile, kui midagi on "
          "segane, aga see on ka lihtne.",
    "hu": "A csapat minden kérelmet ellenőriz, és a választ három napon belül megkapja. "
          "Tartsa készen a dokumentumokat a következő lépéshez, és írjon nekünk, ha valami "
          "nem világos, mert az is fontos.",
    "pl": "Zespół sprawdza każdy wniosek i otrzymasz odpowiedź w ciągu trzech dni. Miej "
          "dokumenty gotowe na następny krok i napisz do nas, jeśli coś nie jest jasne dla "
          "ciebie.",
    "cs": "Tým kontroluje každou žádost a odpověď dostanete do tří dnů. Mějte dokumenty "
          "připravené na další krok a napište nám, pokud je něco nejasné, a to i v případě, "
          "že jde jen o otázku.",
    "sk": "Tím kontroluje každú žiadosť a odpoveď dostanete do troch dní. Majte dokumenty "
          "pripravené na ďalší krok a napíšte nám, ak je niečo nejasné, a to aj vtedy, keď "
          "ide len o otázku, ktorú som dostal.",
    "sl": "Ekipa pregleda vsako vlogo in odgovor boste prejeli v treh dneh. Dokumente imejte "
          "pripravljene za naslednji korak in nam pišite, če kaj ni jasno, ker je to tudi "
          "pomembno in lahko pomagamo.",
    "ro": "Echipa verifică fiecare cerere și primiți răspunsul în trei zile. Păstrați "
          "documentele pregătite pentru pasul următor și scrieți-ne dacă ceva nu este clar "
          "pentru dumneavoastră.",
    "sq": "Ekipi kontrollon çdo kërkesë dhe ju do të merrni përgjigjen brenda tre ditëve. "
          "Mbani dokumentet gati për hapin tjetër dhe na shkruani nëse diçka nuk është e "
          "qartë për ju.",
    "lv": "Komanda pārbauda katru pieteikumu, un jūs saņemsiet atbildi trīs dienu laikā. "
          "Turiet dokumentus gatavus nākamajam solim un rakstiet mums, ja kas nav skaidrs, "
          "bet tas ir arī vienkārši.",
    "lt": "Komanda tikrina kiekvieną prašymą ir atsakymą gausite per tris dienas. Turėkite "
          "dokumentus paruoštus kitam žingsniui ir parašykite mums, jei kas nors nėra aišku, "
          "bet tai yra paprasta.",
    "tr": "Ekip her başvuruyu kontrol eder ve cevabı üç gün içinde alırsınız. Bir sonraki "
          "adım için belgelerinizi hazır tutun ve bir şey açık değilse bize yazın, bu çok "
          "kolay ve daha hızlı olur.",
    "az": "Komanda hər müraciəti yoxlayır və cavabı üç gün ərzində alırsınız. Növbəti addım "
          "üçün sənədlərinizi hazır saxlayın və bir şey aydın deyilsə bizə yazın, bu çox "
          "asandır və daha sürətli olur.",
    "uz": "Jamoa har bir arizani tekshiradi va siz javobni uch kun ichida olasiz. Keyingi "
          "qadam uchun hujjatlaringizni tayyor saqlang va biror narsa aniq emas bo'lsa bizga "
          "yozing, bu ham oson va ham tez.",
    "vi": "Đội ngũ kiểm tra từng hồ sơ và bạn sẽ nhận được câu trả lời trong ba ngày. Hãy "
          "chuẩn bị giấy tờ cho bước tiếp theo và viết cho chúng tôi khi có điều gì không "
          "rõ ràng.",
    "id": "Tim kami memeriksa setiap permohonan dan Anda bisa menerima jawaban dalam tiga "
          "hari. Silakan siapkan dokumen untuk langkah berikutnya karena formulir harus "
          "lengkap, dan tulis kepada kami jika ada yang tidak jelas.",
    "ms": "Pasukan kami menyemak setiap permohonan dan anda boleh menerima jawapan dalam "
          "tiga hari. Sila sediakan dokumen untuk langkah seterusnya kerana borang perlu "
          "lengkap, dan tulis kepada kami jika ada yang tidak jelas.",
    "tl": "Sinusuri ng team ang bawat aplikasyon at matatanggap mo ang sagot sa loob ng "
          "tatlong araw. Ihanda ang mga dokumento para sa susunod na hakbang at sumulat sa "
          "amin kung may hindi malinaw dahil mahalaga ito.",
    "sw": "Timu inakagua kila ombi na utapokea jibu ndani ya siku tatu. Weka nyaraka zako "
          "tayari kwa hatua inayofuata na utuandikie kama kuna jambo ambalo si wazi kwa "
          "sababu hii ni muhimu sana kwa wewe.",
    "zu": "Ithimba lihlola isicelo ngasinye futhi uzothola impendulo ezinsukwini ezintathu. "
          "Lungisa amadokhumenti akho esinyathelweni esilandelayo, kodwa uma kukhona "
          "okungacacile sibhalele ngoba lokhu kubalulekile kakhulu.",
    "af": "Die span gaan elke aansoek na en jy sal die antwoord binne drie dae ontvang. Hou "
          "jou dokumente gereed vir die volgende stap en skryf vir ons as iets nie duidelik "
          "is nie, want dit is ook maklik.",
    "is": "Teymið fer yfir hverja umsókn og þú færð svarið innan þriggja daga. Hafðu "
          "skjölin tilbúin fyrir næsta skref og skrifaðu okkur ef eitthvað er ekki ljóst, "
          "það er líka einfalt fyrir þig.",
    "ga": "Seiceálann an fhoireann gach iarratas agus gheobhaidh tú an freagra laistigh de "
          "thrí lá. Coinnigh na doiciméid réidh don chéad chéim eile agus scríobh chugainn "
          "má tá rud ar bith doiléir, ach tá sé simplí freisin.",
    "cy": "Mae'r tîm yn gwirio pob cais a byddwch yn cael yr ateb o fewn tri diwrnod. "
          "Cadwch eich dogfennau yn barod ar gyfer y cam nesaf ac ysgrifennwch atom os oes "
          "rhywbeth yn aneglur, ond mae hefyd yn hawdd.",
    "eu": "Taldeak eskaera bakoitza egiaztatzen du eta erantzuna hiru egunetan jasoko duzu. "
          "Izan dokumentuak prest hurrengo urratserako eta idatzi guri zerbait argi ez "
          "badago, baina hori ere erraza da.",
    "ca": "L'equip revisa cada sol·licitud i rebràs la resposta en tres dies. Tingues els "
          "documents preparats per al pas següent i escriu-nos si alguna cosa no és clara, "
          "però també és fàcil amb aquest servei.",
    "gl": "O equipo revisa cada solicitude e recibirás a resposta en tres días. Ten os "
          "documentos listos para o seguinte paso e escríbenos se algo non está claro, pero "
          "tamén é moi doado con este servizo.",
    "mt": "It-tim jiċċekkja kull applikazzjoni u inti tirċievi t-tweġiba fi żmien tlett "
          "ijiem. Żomm id-dokumenti lesti għall-pass li jmiss u ikteb lilna jekk xi ħaġa "
          "mhix ċara, iżda dan huwa faċli.",
    "ru": "Команда проверяет каждую заявку, и вы получите ответ в течение трёх дней. "
          "Держите документы готовыми для следующего шага и напишите нам, если что-то "
          "непонятно, это не займёт много времени.",
    "uk": "Команда перевіряє кожну заявку, і ви отримаєте відповідь протягом трьох днів. "
          "Тримайте документи готовими до наступного кроку та напишіть нам, якщо щось "
          "незрозуміло, це не забере багато часу.",
    "be": "Каманда правярае кожную заяўку, і вы атрымаеце адказ на працягу трох дзён. "
          "Трымайце дакументы гатовымі да наступнага кроку і напішыце нам, калі штосьці "
          "незразумела, гэта не зойме шмат часу.",
    "bg": "Екипът проверява всяка заявка и ще получите отговор до три дни. Дръжте "
          "документите готови за следващата стъпка и ни пишете, ако нещо не е ясно, това "
          "не отнема много време и е лесно.",
    "mk": "Тимот ја проверува секоја пријава и ќе добиете одговор за три дена. Чувајте ги "
          "документите подготвени за следниот чекор и пишете ни ако нешто не е јасно, тоа "
          "не одзема многу време и е лесно.",
    "sr": "Тим проверава сваку пријаву и добићете одговор у року од три дана. Држите "
          "документа спремна за следећи корак и пишите нам ако нешто није јасно, то је "
          "такође лако и брзо за све.",
    "kk": "Команда әр өтінішті тексереді және сіз жауапты үш күн ішінде аласыз. Келесі "
          "қадам үшін құжаттарыңызды дайын ұстаңыз және бір нәрсе түсініксіз болса бізге "
          "жазыңыз, бұл оңай және тез.",
    "tg": "Гурӯҳ ҳар як дархостро тафтиш мекунад ва шумо ҷавобро дар се рӯз мегиред. "
          "Ҳуҷҷатҳоро барои қадами навбатӣ омода нигоҳ доред ва агар чизе равшан набошад ба "
          "мо нависед, ин осон аст.",
    "mn": "Баг өргөдөл бүрийг шалгадаг бөгөөд та хариуг гурван өдрийн дотор авна. Дараагийн "
          "алхамд бичиг баримтаа бэлэн байлгаж, ямар нэг зүйл ойлгомжгүй байвал бидэнд "
          "бичээрэй, энэ бол амархан юм.",
    "ar": "يقوم الفريق بمراجعة كل طلب وستحصل على الرد خلال ثلاثة أيام. يرجى أن تكون "
          "مستنداتك جاهزة للخطوة التالية وأن تكتب إلينا إذا كان هناك شيء غير واضح في هذا "
          "الطلب أو في الشروط التي تم ذكرها.",
    "fa": "تیم هر درخواست را بررسی می کند و شما پاسخ را در سه روز دریافت می کنید. لطفا "
          "مدارک خود را برای مرحله بعد آماده کنید و اگر چیزی روشن نیست به ما بنویسید تا "
          "با شما تماس بگیریم.",
    "ur": "ٹیم ہر درخواست کی جانچ کرتی ہے اور آپ کو تین دن میں جواب مل جائے گا۔ اگلے "
          "مرحلے کے لیے اپنے کاغذات تیار رکھیں اور اگر کوئی بات واضح نہ ہو تو ہمیں لکھیں "
          "کیونکہ یہ بھی آسان ہے۔",
    "ps": "ټیم هره غوښتنه ګوري او تاسو به په دریو ورځو کې ځواب ترلاسه کړئ. د راتلونکي "
          "ګام لپاره خپل اسناد چمتو وساتئ او که څه روښانه نه وي موږ ته ولیکئ ځکه دا هم "
          "اسانه ده.",
    "hi": "टीम हर आवेदन की जांच करती है और आपको तीन दिन में जवाब मिल जाएगा। अगले कदम के "
          "लिए अपने दस्तावेज़ तैयार रखें और अगर कोई बात साफ़ नहीं है तो हमें लिखें, यह भी "
          "आसान है।",
    "mr": "टीम प्रत्येक अर्जाची तपासणी करते आणि तुम्हाला तीन दिवसांत उत्तर मिळेल. पुढील "
          "टप्प्यासाठी तुमची कागदपत्रे तयार ठेवा आणि काही स्पष्ट नसेल तर आम्हाला लिहा, हे "
          "सोपे आहे आणि त्या कामासाठी वेळ लागत नाही.",
    "ne": "टोलीले हरेक आवेदन जाँच गर्छ र तपाईंले तीन दिनमा जवाफ पाउनुहुन्छ। अर्को चरणको "
          "लागि आफ्ना कागजात तयार राख्नुहोस् र केही स्पष्ट छैन भने हामीलाई लेख्नुहोस्, यो "
          "पनि सजिलो छ र छिटो हुन्छ।",
    "bn": "দল প্রতিটি আবেদন যাচাই করে এবং আপনি তিন দিনের মধ্যে উত্তর পাবেন। পরের ধাপের "
          "জন্য আপনার কাগজপত্র তৈরি রাখুন এবং কিছু পরিষ্কার না হলে আমাদের লিখুন, এটি সহজ "
          "এবং দ্রুত হয়।",
    "he": "הצוות בודק כל בקשה ואתם תקבלו תשובה תוך שלושה ימים. אנא שמרו את המסמכים מוכנים "
          "לשלב הבא וכתבו לנו אם משהו לא ברור, כי זה גם פשוט וגם מהיר וכל אחד יכול לעשות את זה.",
    "am": "ቡድኑ እያንዳንዱን ማመልከቻ ይፈትሻል እና መልሱን በሶስት ቀናት ውስጥ ያገኛሉ። ለቀጣዩ ደረጃ ሰነዶችዎን "
          "ዝግጁ ያድርጉ እና አንድ ነገር ግልጽ ካልሆነ ይጻፉልን ግን ይህ ቀላል ነው እና ደግሞ ፈጣን ነው።",
}

# Языки, которые узнаются по письму.
SCRIPT = {
    "ko": "팀이 모든 신청서를 확인하며 3일 이내에 답변을 받으실 수 있습니다. 다음 단계를 위해 "
          "서류를 준비해 두시고 궁금한 점이 있으면 저희에게 연락해 주세요.",
    "ja": "チームがすべての申請を確認し、三日以内に回答をお送りします。次の手順のために書類を"
          "準備しておき、分からないことがあればご連絡ください。",
    "zh": "团队会审核每一份申请，您将在三天内收到答复。请为下一步准备好您的文件，如果有不清楚"
          "的地方，请随时联系我们，我们会尽快回复。",
    "th": "ทีมงานตรวจสอบใบสมัครทุกฉบับ และคุณจะได้รับคำตอบภายในสามวัน โปรดเตรียมเอกสารให้พร้อม"
          "สำหรับขั้นตอนถัดไป และเขียนถึงเราหากมีสิ่งใดไม่ชัดเจน",
    "lo": "ທີມງານກວດສອບທຸກຄຳຮ້ອງ ແລະ ທ່ານຈະໄດ້ຮັບຄຳຕອບພາຍໃນສາມມື້ ກະລຸນາກຽມເອກະສານໃຫ້ພ້ອມ"
          "ສຳລັບຂັ້ນຕອນຕໍ່ໄປ",
    "km": "ក្រុមការងារពិនិត្យរាល់ពាក្យស្នើសុំ ហើយអ្នកនឹងទទួលបានចម្លើយក្នុងរយៈពេលបីថ្ងៃ។ "
          "សូមរៀបចំឯកសាររបស់អ្នកសម្រាប់ជំហានបន្ទាប់។",
    "my": "အဖွဲ့သည် လျှောက်လွှာတိုင်းကို စစ်ဆေးပြီး သုံးရက်အတွင်း အဖြေကို ရရှိပါမည်။ "
          "နောက်အဆင့်အတွက် စာရွက်စာတမ်းများကို ပြင်ဆင်ထားပါ။",
    "ka": "გუნდი ამოწმებს ყველა განაცხადს და პასუხს სამი დღის განმავლობაში მიიღებთ. "
          "შემდეგი ნაბიჯისთვის დოკუმენტები მზად გქონდეთ.",
    "hy": "Թիմը ստուգում է յուրաքանչյուր դիմում, և դուք պատասխանը կստանաք երեք օրվա "
          "ընթացքում։ Պատրաստ պահեք փաստաթղթերը հաջորդ քայլի համար։",
    "el": "Η ομάδα ελέγχει κάθε αίτηση και θα λάβετε την απάντηση μέσα σε τρεις ημέρες. "
          "Κρατήστε τα έγγραφά σας έτοιμα για το επόμενο βήμα.",
    "si": "කණ්ඩායම සෑම අයදුම්පතක්ම පරීක්ෂා කරන අතර ඔබට දින තුනක් ඇතුළත පිළිතුර ලැබෙනු ඇත. "
          "ඊළඟ පියවර සඳහා ලේඛන සූදානම් කර තබා ගන්න.",
    "ta": "குழு ஒவ்வொரு விண்ணப்பத்தையும் சரிபார்க்கிறது, மூன்று நாட்களுக்குள் பதில் "
          "கிடைக்கும். அடுத்த படிக்கு ஆவணங்களைத் தயாராக வைத்திருங்கள்.",
    "te": "బృందం ప్రతి దరఖాస్తును తనిఖీ చేస్తుంది, మూడు రోజుల్లో మీకు సమాధానం వస్తుంది. "
          "తదుపరి దశ కోసం పత్రాలను సిద్ధంగా ఉంచండి.",
    "kn": "ತಂಡವು ಪ್ರತಿ ಅರ್ಜಿಯನ್ನು ಪರಿಶೀಲಿಸುತ್ತದೆ ಮತ್ತು ಮೂರು ದಿನಗಳಲ್ಲಿ ಉತ್ತರ ಸಿಗುತ್ತದೆ. "
          "ಮುಂದಿನ ಹಂತಕ್ಕೆ ದಾಖಲೆಗಳನ್ನು ಸಿದ್ಧವಾಗಿಡಿ.",
    "ml": "ടീം ഓരോ അപേക്ഷയും പരിശോധിക്കുന്നു, മൂന്ന് ദിവസത്തിനുള്ളിൽ മറുപടി ലഭിക്കും. "
          "അടുത്ത ഘട്ടത്തിനായി രേഖകൾ തയ്യാറാക്കി വയ്ക്കുക.",
    "gu": "ટીમ દરેક અરજીની તપાસ કરે છે અને તમને ત્રણ દિવસમાં જવાબ મળશે. આગળના પગલા માટે "
          "તમારા દસ્તાવેજો તૈયાર રાખો.",
    "pa": "ਟੀਮ ਹਰ ਅਰਜ਼ੀ ਦੀ ਜਾਂਚ ਕਰਦੀ ਹੈ ਅਤੇ ਤੁਹਾਨੂੰ ਤਿੰਨ ਦਿਨਾਂ ਵਿੱਚ ਜਵਾਬ ਮਿਲੇਗਾ। ਅਗਲੇ "
          "ਕਦਮ ਲਈ ਆਪਣੇ ਦਸਤਾਵੇਜ਼ ਤਿਆਰ ਰੱਖੋ।",
    "or": "ଦଳ ପ୍ରତ୍ୟେକ ଆବେଦନ ଯାଞ୍ଚ କରେ ଏବଂ ଆପଣ ତିନି ଦିନ ମଧ୍ୟରେ ଉତ୍ତର ପାଇବେ। ପରବର୍ତ୍ତୀ "
          "ପଦକ୍ଷେପ ପାଇଁ ଦଲିଲ ପ୍ରସ୍ତୁତ ରଖନ୍ତୁ।",
    "dv": "ޓީމުން ކޮންމެ ހުށަހެޅުމެއް ބަލާނެ، އަދި ތިން ދުވަހުގެ ތެރޭގައި ޖަވާބު ލިބޭނެ. "
          "ދެން އޮތް ފިޔަވަޅަށް ލިޔެކިޔުންތައް ތައްޔާރުކޮށް ބަހައްޓާ.",
}

# Тот же текст традиционными иероглифами и по-кантонски.
ZH_HANT = ("團隊會審核每一份申請，您將在三天內收到答覆。請為下一步準備好您的文件，如果有不清楚"
           "的地方，請隨時聯繫我們，我們會儘快回覆。")
YUE = ("我哋嘅團隊會睇晒每一份申請，你三日之內就會收到答覆。如果有唔清楚嘅地方，"
       "可以隨時搵我哋，佢哋會好快覆你。")
# Тибетское письмо — тибетский или дзонг-кэ: пакет их не делит.
BO = "སྡེ་ཚན་གྱིས་རེ་ཞུ་ཚང་མར་བརྟག་དཔྱད་བྱེད་ཀྱི་ཡོད། ཉིན་གསུམ་གྱི་ནང་ལན་འབྱོར་གྱི་རེད།"
