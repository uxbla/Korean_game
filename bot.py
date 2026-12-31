import os
import random
import sqlite3
import logging
import asyncio
import time
import json
import urllib.parse
import urllib.request
from pathlib import Path

from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, CallbackQueryHandler,
    MessageHandler, ContextTypes, filters
)

logging.basicConfig(level=logging.INFO)
log = logging.getLogger(__name__)

DB_PATH = os.getenv("DB_PATH", "korean_game.db")
ROUND_SECONDS = 60
GAME_REWARDS = {'word': 1, 'translate': 3, 'match': 2, 'quick': 2, 'timed': 5}

WORDS = [
    ("안녕하세요", "salom"), ("감사합니다", "rahmat"), ("사랑", "sevgi"),
    ("학교", "maktab"), ("친구", "do‘st"), ("물", "suv"),
    ("책", "kitob"), ("집", "uy"), ("음식", "ovqat"),
    ("오늘", "bugun"), ("내일", "ertaga"), ("가족", "oila"),
    ("시간", "vaqt"), ("사람", "odam"), ("공부", "o‘qish"),
    ("한국", "Koreya"), ("이름", "ism"), ("고양이", "mushuk"),
    ("강아지", "kuchuk"), ("학교", "maktab")
]

BOOK_PAGES = {
  1: [("의미", "ma’no"), ("국제", "xalqaro"), ("국내", "mahalliy"), ("이유", "sabab"), ("원인", "sabab"), ("어젯밤", "kecha kechqurun"), ("동아리", "to‘garak"), ("중심", "markaz"), ("대회", "musobaqa"), ("공휴일", "dam olish kuni"), ("종류", "tur, xil"), ("경기", "musobaqa"), ("게임", "o‘yin"), ("자리", "joy"), ("상품", "mahsulot"), ("빨래", "kir yuvish"), ("장점", "yaxshi tomon"), ("단점", "kamchilik"), ("예약", "band qilish"), ("골목", "kichik ko‘cha"), ("계단", "zina"), ("시골", "qishloq"), ("도시", "shahar"), ("발표", "taqdimot"), ("기침", "yo‘tal")],
  2: [("마음", "ko‘ngil, qalb"), ("생각", "fikr"), ("발음", "talaffuz"), ("다음", "keyingi"), ("나중", "keyinroq"), ("먼저", "birinchi"), ("자유", "erkinlik"), ("쓰레기", "axlat"), ("드라마", "drama"), ("기분", "kayfiyat"), ("잔치", "bazm"), ("파티", "bazm"), ("독서", "kitob o‘qish"), ("전화번호", "telefon raqami"), ("할인", "chegirma"), ("대화", "suhbat"), ("도움", "yordam"), ("영화", "kino"), ("집", "uy"), ("순서", "tartib"), ("시험", "imtihon"), ("제목", "sarlavha"), ("혼자", "yolg‘iz")],
  3: [("시외", "shahar tashqarisi"), ("시내", "shahar ichi"), ("이름", "ism"), ("세계", "dunyo"), ("값", "narx"), ("가격", "narx"), ("물가", "narxlar"), ("뉴스", "yangilik"), ("요금", "to‘lov"), ("비용", "xarajat"), ("이메일", "elektron pochta"), ("최고", "eng yuqori"), ("눈싸움", "qorbo‘ron o‘yini"), ("땀", "ter"), ("특징", "xususiyat"), ("길", "ko‘cha"), ("양", "miqdor"), ("기사", "maqola"), ("사이즈", "o‘lcham"), ("결혼식", "to‘y marosimi"), ("방학", "ta’til"), ("병", "kasallik"), ("개인", "shaxs"), ("단체", "guruh"), ("서류", "hujjat")],
  4: [("문제", "muammo"), ("여행", "sayohat"), ("냄새", "hid"), ("점수", "baho"), ("요즘", "shu kunlarda"), ("최근", "so‘nggi paytlarda"), ("느낌", "his"), ("출장", "ish safari"), ("외국", "chet el"), ("매일", "har kuni"), ("생일", "tug‘ilgan kun"), ("현금", "naqd pul"), ("제일", "eng"), ("문화", "madaniyat"), ("주변", "atrof"), ("단어", "so‘z"), ("어휘", "lug‘at"), ("행사", "tadbir"), ("신호등", "svetofor"), ("장소", "joy"), ("열", "isitma"), ("실수", "xato"), ("능력", "qobiliyat"), ("나이", "yosh"), ("설거지", "idish yuvish")],
  5: [("식사", "ovqatlanish"), ("박수", "qarsak"), ("패션", "moda"), ("간식", "tamaddi"), ("휴가", "ta’til"), ("소포", "jo‘natma"), ("유행이다", "urfda bo‘lmoq"), ("배탈이 나다", "qorni og‘rimoq"), ("휴일", "dam olish kuni"), ("기온", "harorat"), ("끝", "oxiri"), ("시작", "boshlanish"), ("오랜만", "ancha vaqtdan keyin"), ("메시지", "xabar"), ("일기예보", "ob-havo ma’lumoti"), ("추억", "xotira"), ("무역", "savdo-sotiq"), ("약속", "uchrashuv, va’da"), ("산책", "sayr"), ("건물", "bino"), ("친구", "do‘st"), ("습관", "odat"), ("맛", "ta’m"), ("전통", "an’ana"), ("요리", "taom tayyorlash")],
  6: [("답장", "javob"), ("입구", "kirish joyi"), ("출구", "chiqish joyi"), ("거짓말", "yolg‘on"), ("정말", "rost"), ("공기", "havo"), ("한번", "bir marta"), ("과거", "o‘tmish"), ("옛날", "qadim"), ("미래", "kelajak"), ("다리", "oyoq, ko‘prik"), ("연휴", "uzoq dam olish kunlari"), ("소식", "xabar"), ("디자인", "dizayn"), ("모양", "shakl"), ("규칙", "qoida"), ("일기", "kundalik"), ("학년", "o‘quv yili"), ("소리", "ovoz"), ("분위기", "muhit"), ("명절", "bayram"), ("재료", "masalliq"), ("학기", "semestr"), ("마지막", "oxirgi"), ("행복", "baxt")],
  7: [("이름", "ism"), ("성함", "ism (hurmat shakli)"), ("현재", "hozir"), ("신청서", "ariza"), ("손님", "mehmon, mijoz"), ("일상생활", "kundalik hayot"), ("말", "gap, til"), ("언어", "til"), ("불", "olov, chiroq"), ("장래", "kelajak"), ("줄", "navbat"), ("고향", "ona yurt"), ("기간", "muddat"), ("주소", "manzil"), ("선배", "katta kursdosh"), ("후배", "kichik kursdosh"), ("인기", "mashhurlik"), ("대부분", "ko‘pchilik"), ("고장", "buzilish"), ("광고", "reklama"), ("계획", "reja"), ("월급", "oylik"), ("감기", "shamollash"), ("국적", "millat"), ("취미", "qiziqish")],
  8: [("목표", "maqsad"), ("해외", "chet el"), ("포장", "qadoqlash"), ("결과", "natija"), ("반", "sinf, yarim"), ("서비스", "xizmat"), ("프로그램", "dastur"), ("관계", "aloqa"), ("홈페이지", "veb-sahifa"), ("졸업", "bitirish"), ("입학", "o‘qishga kirish"), ("인터넷", "internet"), ("숙제", "uy vazifasi"), ("치료", "davolanish"), ("힘", "kuch"), ("공강", "bo‘sh dars vaqti"), ("처음", "birinchi marta"), ("관심", "qiziqish"), ("번호", "raqam"), ("상처", "jarohat"), ("목소리", "ovoz"), ("회의", "majlis"), ("정보", "ma’lumot"), ("비밀", "sir"), ("이사", "ko‘chish")],
  9: [("월세", "oylik ijara"), ("시설", "sharoit, jihozlar"), ("감동", "hayajon, ta’sir"), ("노래", "qo‘shiq"), ("내용", "mazmun"), ("경험", "tajriba"), ("장마철", "yomg‘irli mavsum"), ("키", "bo‘y"), ("얼마", "qancha"), ("데이트", "uchrashuv"), ("수도", "poytaxt"), ("오랫동안", "uzoq vaqt"), ("질", "sifat"), ("증세", "alomat"), ("증상", "belgi"), ("종일", "kun bo‘yi"), ("내내", "davomida"), ("음악", "musiqa"), ("스트레스", "stress"), ("하숙집", "ijara turar joyi"), ("꿈", "orzu, tush"), ("연락처", "aloqa raqami"), ("방송", "efir"), ("문장", "gap"), ("생활", "hayot")]
}


TOPIK_LEVELS = {
    1: [
        ("가다", "bormoq"), ("오다", "kelmoq"), ("먹다", "yemoq"), ("마시다", "ichmoq"),
        ("보다", "ko‘rmoq"), ("듣다", "eshitmoq"), ("읽다", "o‘qimoq"), ("쓰다", "yozmoq"),
        ("자다", "uxlamoq"), ("일어나다", "uyg‘onmoq"), ("학교", "maktab"), ("학생", "o‘quvchi"),
        ("선생님", "o‘qituvchi"), ("친구", "do‘st"), ("가족", "oila"), ("어머니", "ona"),
        ("아버지", "ota"), ("집", "uy"), ("방", "xona"), ("문", "eshik"),
        ("물", "suv"), ("밥", "guruchli ovqat"), ("빵", "non"), ("과일", "meva"),
        ("오늘", "bugun"), ("내일", "ertaga"), ("어제", "kecha"), ("아침", "ertalab"),
        ("저녁", "kechqurun"), ("지금", "hozir"),
        ("사과", "olma"),
        ("바나나", "banan"),
        ("우유", "sut"),
        ("커피", "qahva"),
        ("차", "choy"),
        ("의자", "stul"),
        ("책상", "parta"),
        ("창문", "deraza"),
        ("가방", "sumka"),
        ("신발", "oyoq kiyim"),
        ("옷", "kiyim"),
        ("모자", "bosh kiyim"),
        ("전화", "telefon"),
        ("사진", "surat"),
        ("음악", "musiqa"),
        ("노래", "qo‘shiq"),
        ("이름", "ism"),
        ("나라", "mamlakat"),
        ("한국어", "koreys tili"),
        ("생일", "tug‘ilgan kun")
    ],
    2: [
        ("약속", "uchrashuv, va’da"), ("준비하다", "tayyorlanmoq"), ("도착하다", "yetib kelmoq"),
        ("출발하다", "jo‘nab ketmoq"), ("예약하다", "band qilmoq"), ("취소하다", "bekor qilmoq"),
        ("신청하다", "ariza bermoq"), ("설명하다", "tushuntirmoq"), ("연습하다", "mashq qilmoq"),
        ("질문", "savol"), ("대답", "javob"), ("경험", "tajriba"), ("계획", "reja"),
        ("장소", "joy"), ("거리", "masofa, ko‘cha"), ("교통", "transport"), ("버스", "avtobus"),
        ("지하철", "metro"), ("정류장", "bekat"), ("표", "chipta"), ("날씨", "ob-havo"),
        ("계절", "fasl"), ("비", "yomg‘ir"), ("눈", "qor"), ("바람", "shamol"),
        ("건강", "salomatlik"), ("운동", "jismoniy mashq"), ("약", "dori"), ("병원", "shifoxona"),
        ("은행", "bank"),
        ("요리하다", "ovqat pishirmoq"),
        ("청소하다", "tozalamoq"),
        ("운전하다", "mashina haydamoq"),
        ("산책하다", "sayr qilmoq"),
        ("도와주다", "yordam bermoq"),
        ("기다리다", "kutmoq"),
        ("만들다", "yasamoq"),
        ("빌리다", "qarzga olmoq"),
        ("돌려주다", "qaytarib bermoq"),
        ("잊어버리다", "unutib qo‘ymoq"),
        ("바쁘다", "band bo‘lmoq"),
        ("편하다", "qulay bo‘lmoq"),
        ("불편하다", "noqulay bo‘lmoq"),
        ("깨끗하다", "toza bo‘lmoq"),
        ("시끄럽다", "shovqinli bo‘lmoq"),
        ("조용하다", "tinch bo‘lmoq"),
        ("가깝다", "yaqin bo‘lmoq"),
        ("멀다", "uzoq bo‘lmoq"),
        ("늦다", "kech qolmoq"),
        ("빠르다", "tez bo‘lmoq")
    ],
    3: [
        ("환경", "atrof-muhit"), ("문화", "madaniyat"), ("전통", "an’ana"), ("사회", "jamiyat"),
        ("경제", "iqtisodiyot"), ("산업", "sanoat"), ("기술", "texnologiya"), ("발전", "rivojlanish"),
        ("변화", "o‘zgarish"), ("관계", "munosabat"), ("원인", "sabab"), ("결과", "natija"),
        ("방법", "usul"), ("목적", "maqsad"), ("이유", "sabab"), ("의견", "fikr"),
        ("주장", "da’vo, fikr"), ("문제점", "muammoli jihat"), ("해결", "yechim"),
        ("장점", "afzallik"), ("단점", "kamchilik"), ("비교하다", "taqqoslamoq"),
        ("증가하다", "ko‘paymoq"), ("감소하다", "kamaymoq"), ("참여하다", "qatnashmoq"),
        ("선택하다", "tanlamoq"), ("발표하다", "taqdim etmoq"), ("조사하다", "tadqiq qilmoq"),
        ("이용하다", "foydalanmoq"), ("필요하다", "kerak bo‘lmoq"),
        ("원하다", "xohlamoq"),
        ("선호하다", "afzal ko‘rmoq"),
        ("설득하다", "ishontirmoq"),
        ("반대하다", "qarshi chiqmoq"),
        ("동의하다", "rozi bo‘lmoq"),
        ("실천하다", "amalga oshirmoq"),
        ("절약하다", "tejamoq"),
        ("낭비하다", "isrof qilmoq"),
        ("소비하다", "iste’mol qilmoq"),
        ("생산하다", "ishlab chiqarmoq"),
        ("제공하다", "taqdim etmoq"),
        ("포함하다", "o‘z ichiga olmoq"),
        ("제외하다", "istisno qilmoq"),
        ("유지하다", "saqlamoq"),
        ("관리하다", "boshqarmoq"),
        ("발견하다", "kashf qilmoq"),
        ("확인하다", "tekshirmoq"),
        ("신청하다", "ariza bermoq"),
        ("해결책", "yechim"),
        ("자료", "material, ma’lumot")
    ],
    4: [
        ("현상", "hodisa"), ("관점", "nuqtayi nazar"), ("인식", "anglash"), ("가치관", "qadriyatlar"),
        ("책임", "mas’uliyat"), ("권리", "huquq"), ("의무", "majburiyat"), ("갈등", "ziddiyat"),
        ("소통", "muloqot"), ("협력", "hamkorlik"), ("경쟁", "raqobat"), ("성과", "natija"),
        ("효율", "samaradorlik"), ("영향", "ta’sir"), ("요인", "omil"), ("대책", "chora"),
        ("대안", "muqobil yechim"), ("한계", "chegara"), ("가능성", "imkoniyat"),
        ("전망", "istiqbol"), ("유지하다", "saqlab qolmoq"), ("개선하다", "yaxshilamoq"),
        ("강조하다", "ta’kidlamoq"), ("반영하다", "aks ettirmoq"), ("요구하다", "talab qilmoq"),
        ("마련하다", "tayyorlab qo‘ymoq"), ("확대하다", "kengaytirmoq"), ("축소하다", "qisqartirmoq"),
        ("발생하다", "sodir bo‘lmoq"), ("해당하다", "tegishli bo‘lmoq"),
        ("분석하다", "tahlil qilmoq"),
        ("평가하다", "baholamoq"),
        ("검토하다", "ko‘rib chiqmoq"),
        ("판단하다", "hukm chiqarmoq"),
        ("실현하다", "ro‘yobga chiqarmoq"),
        ("달성하다", "erishmoq"),
        ("기여하다", "hissa qo‘shmoq"),
        ("강화하다", "kuchaytirmoq"),
        ("완화하다", "yumshatmoq"),
        ("제한하다", "cheklamoq"),
        ("허용하다", "ruxsat bermoq"),
        ("확보하다", "ta’minlamoq"),
        ("보장하다", "kafolatlamoq"),
        ("적용하다", "qo‘llamoq"),
        ("대응하다", "munosabat bildirmoq"),
        ("발휘하다", "namoyon etmoq"),
        ("수행하다", "bajarmoq"),
        ("추진하다", "ilgari surmoq"),
        ("검증하다", "tekshirib tasdiqlamoq"),
        ("전환하다", "o‘zgartirmoq")
    ],
    5: [
        ("정체성", "o‘zlik"), ("다양성", "xilma-xillik"), ("공공성", "jamoat manfaatiga daxldorlik"),
        ("지속 가능성", "barqarorlik"), ("양극화", "qutblashuv"), ("저출산", "tug‘ilish kamayishi"),
        ("고령화", "aholining qarishi"), ("인구 구조", "aholi tarkibi"), ("복지", "ijtimoiy ta’minot"),
        ("불평등", "tengsizlik"), ("소외", "chetda qolish"), ("편견", "noto‘g‘ri qarash"),
        ("차별", "kamsitish"), ("자율성", "mustaqillik"), ("전문성", "mutaxassislik salohiyati"),
        ("창의성", "ijodkorlik"), ("객관적", "xolis"), ("주관적", "subyektiv"),
        ("구체적", "aniq"), ("추상적", "mavhum"), ("타당하다", "asosli bo‘lmoq"),
        ("불가피하다", "muqarrar bo‘lmoq"), ("바람직하다", "ma’qul bo‘lmoq"),
        ("두드러지다", "yaqqol ko‘zga tashlanmoq"), ("비롯되다", "kelib chiqmoq"),
        ("간주하다", "deb hisoblamoq"), ("수반하다", "birga yuz bermoq"),
        ("촉진하다", "rag‘batlantirmoq"), ("억제하다", "cheklamoq"), ("해소하다", "bartaraf etmoq"),
        ("사회적 책임", "ijtimoiy mas’uliyat"),
        ("경제 성장", "iqtisodiy o‘sish"),
        ("기후 변화", "iqlim o‘zgarishi"),
        ("환경 오염", "atrof-muhit ifloslanishi"),
        ("자원 고갈", "resurslar tugashi"),
        ("에너지 효율", "energiya samaradorligi"),
        ("정보 격차", "axborot tafovuti"),
        ("세대 갈등", "avlodlar ziddiyati"),
        ("지역 사회", "mahalliy jamiyat"),
        ("문화유산", "madaniy meros"),
        ("인권 보호", "inson huquqlarini himoya qilish"),
        ("정책 수립", "siyosat ishlab chiqish"),
        ("제도 개선", "tizimni takomillashtirish"),
        ("의사 결정", "qaror qabul qilish"),
        ("공동체 의식", "jamoaviylik hissi"),
        ("지속적인 발전", "uzluksiz rivojlanish"),
        ("국제 협력", "xalqaro hamkorlik"),
        ("개인 정보", "shaxsiy ma’lumot"),
        ("사회 통합", "ijtimoiy birlik"),
        ("자원 재활용", "resurslarni qayta ishlash")
    ],
    6: [
        ("패러다임", "fikrlash modeli"), ("담론", "ijtimoiy muhokama"), ("함의", "yashirin ma’no"),
        ("전제", "oldindan qabul qilingan shart"), ("귀결", "mantiqiy oqibat"),
        ("상호작용", "o‘zaro ta’sir"), ("인과관계", "sabab-oqibat munosabati"),
        ("역설", "paradoks"), ("모순", "ziddiyat"), ("맥락", "kontekst"),
        ("본질", "mohiyat"), ("실태", "haqiqiy holat"), ("양상", "ko‘rinish"),
        ("기제", "mexanizm"), ("규범", "me’yor"), ("제도적", "institutsional"),
        ("구조적", "tuzilmaviy"), ("근본적", "tub"), ("잠재적", "yashirin salohiyatli"),
        ("획기적", "keskin yangilik bo‘lgan"), ("상충하다", "bir-biriga zid kelmoq"),
        ("내포하다", "o‘z ichiga olmoq"), ("도출하다", "keltirib chiqarmoq"),
        ("규명하다", "aniqlab bermoq"), ("정립하다", "shakllantirmoq"),
        ("간과하다", "e’tibordan chetda qoldirmoq"), ("시사하다", "ishora qilmoq"),
        ("기인하다", "sabab bo‘lmoq"), ("수렴하다", "bir nuqtaga jamlanmoq"),
        ("양립하다", "birga mavjud bo‘lmoq"),
        ("학문적 접근", "ilmiy yondashuv"),
        ("다각적 분석", "ko‘p tomonlama tahlil"),
        ("인식론적", "bilish nazariyasiga oid"),
        ("상대적 관점", "nisbiy nuqtayi nazar"),
        ("절대적 기준", "mutlaq mezon"),
        ("논리적 근거", "mantiqiy asos"),
        ("합리적 판단", "oqilona xulosa"),
        ("구조적 문제", "tizimli muammo"),
        ("제도적 장치", "institutsional mexanizm"),
        ("사회적 합의", "ijtimoiy kelishuv"),
        ("정책적 시사점", "siyosiy-amaliy xulosa"),
        ("개념적 틀", "tushunchaviy doira"),
        ("이론적 배경", "nazariy asos"),
        ("실증적 연구", "empirik tadqiqot"),
        ("비판적 사고", "tanqidiy fikrlash"),
        ("상호 의존성", "o‘zaro bog‘liqlik"),
        ("복합적 요인", "murakkab omillar"),
        ("근본 원인", "tub sabab"),
        ("장기적 관점", "uzoq muddatli nuqtayi nazar"),
        ("종합적 대책", "kompleks chora-tadbir")
    ]
}

SENTENCES = [
    ("저는 학생이에요.", "Men o‘quvchiman."),
    ("물이 있어요.", "Suv bor."),
    ("오늘은 날씨가 좋아요.", "Bugun havo yaxshi."),
    ("제 이름은 민수예요.", "Mening ismim Minsu."),
    ("한국어를 공부해요.", "Koreys tilini o‘rganyapman.")
]
ALPHABET = [
    "ㄱ", "ㄴ", "ㄷ", "ㄹ", "ㅁ", "ㅂ", "ㅅ", "ㅇ", "ㅈ", "ㅊ", "ㅋ", "ㅌ", "ㅍ", "ㅎ",
    "ㅏ", "ㅑ", "ㅓ", "ㅕ", "ㅗ", "ㅛ", "ㅜ", "ㅠ", "ㅡ", "ㅣ"
]


def init_db():
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            CREATE TABLE IF NOT EXISTS players (
                user_id INTEGER PRIMARY KEY,
                name TEXT NOT NULL,
                coins INTEGER NOT NULL DEFAULT 0,
                correct INTEGER NOT NULL DEFAULT 0
            )
        """)


def save_result(user, coins=0, correct=0):
    name = user.full_name or user.username or str(user.id)
    with sqlite3.connect(DB_PATH) as db:
        db.execute("""
            INSERT INTO players(user_id, name, coins, correct)
            VALUES (?, ?, ?, ?)
            ON CONFLICT(user_id) DO UPDATE SET
                name=excluded.name,
                coins=players.coins + excluded.coins,
                correct=players.correct + excluded.correct
        """, (user.id, name, coins, correct))


def leaderboard_text():
    with sqlite3.connect(DB_PATH) as db:
        rows = db.execute(
            "SELECT name, coins, correct FROM players ORDER BY coins DESC, correct DESC LIMIT 10"
        ).fetchall()
    if not rows:
        return "🏆 Reyting hozircha bo‘sh. Birinchi bo‘lib o‘ynang!"
    medals = ["🥇", "🥈", "🥉"]
    lines = ["🏆 **ENG KUCHLI O‘YINCHILAR**", ""]
    for i, (name, coins, correct) in enumerate(rows):
        mark = medals[i] if i < 3 else f"{i + 1}."
        lines.append(f"{mark} {name} — **{coins} coin** · {correct} ta to‘g‘ri")
    return "\n".join(lines)


def bottom_menu():
    return ReplyKeyboardMarkup(
        [
            [KeyboardButton("🎮 O‘yinlar"), KeyboardButton("🏆 Reyting")],
            [KeyboardButton("📚 Darajalar"), KeyboardButton("❌ Bekor qilish")],
            [KeyboardButton("🌐 Tarjimon"), KeyboardButton("⚔️ Online Battle")]
        ],
        resize_keyboard=True,
        is_persistent=True
    )


def games_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("🎯 So‘zni top", callback_data="game:word"),
         InlineKeyboardButton("🌐 Gap tarjimasi", callback_data="game:translate")],
        [InlineKeyboardButton("🧩 Juftini top", callback_data="game:match"),
         InlineKeyboardButton("⚡ Tezkor test", callback_data="game:quick")],
        [InlineKeyboardButton("⏱ 60 soniyalik", callback_data="game:timed")],
        [InlineKeyboardButton("❌ Bekor qilish", callback_data="cancel")]
    ])


def levels_menu():
    rows = [
        [InlineKeyboardButton("🟢 TOPIK-1 · Juda oson", callback_data="level:1"), InlineKeyboardButton("🟢 TOPIK-2 · Oson", callback_data="level:2")],
        [InlineKeyboardButton("🟡 TOPIK-3 · O‘rta", callback_data="level:3"), InlineKeyboardButton("🟡 TOPIK-4 · O‘rtadan yuqori", callback_data="level:4")],
        [InlineKeyboardButton("🔴 TOPIK-5 · Qiyin", callback_data="level:5"), InlineKeyboardButton("🔴 TOPIK-6 · Juda qiyin", callback_data="level:6")],
        [InlineKeyboardButton("속속 한국어 · 1–10-bet", callback_data="level:book")]
    ]
    return InlineKeyboardMarkup(rows)


def book_pages_menu():
    rows = []
    for start in range(1, 11, 2):
        rows.append([
            InlineKeyboardButton(f"{start}-bet", callback_data=f"page:{start}"),
            InlineKeyboardButton(f"{start + 1}-bet", callback_data=f"page:{start + 1}")
        ])
    rows.append([InlineKeyboardButton("⬅️ Darajalar", callback_data="levels")])
    return InlineKeyboardMarkup(rows)


def learn_menu():
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("한글 Hangul alifbosi", callback_data="learn:alphabet")],
        [InlineKeyboardButton("📖 10 ta so‘z", callback_data="learn:words")],
        [InlineKeyboardButton("⬅️ Menyu", callback_data="home")]
    ])


def make_question(context, mode):
    level = context.user_data.get("selected_level", 1)
    pool = context.user_data.get("selected_words") or TOPIK_LEVELS.get(level, WORDS)
    if mode == "translate":
        sentence_pool = {
            1: [("저는 학생이에요.", "Men o‘quvchiman."), ("물을 마셔요.", "Suv ichaman."), ("학교에 가요.", "Maktabga boraman."), ("친구를 만나요.", "Do‘stim bilan uchrashaman.")],
            2: [("주말에 친구와 영화를 봤어요.", "Dam olish kuni do‘stim bilan kino ko‘rdim."), ("버스를 타고 회사에 가요.", "Avtobusda ishxonaga boraman."), ("내일 병원에 예약했어요.", "Ertaga shifoxonaga yozildim."), ("한국어를 매일 연습하고 있어요.", "Koreys tilini har kuni mashq qilyapman.")],
            3: [("환경을 보호하기 위해 노력해야 합니다.", "Atrof-muhitni himoya qilish uchun harakat qilishimiz kerak."), ("이 문제의 원인을 조사했습니다.", "Bu muammoning sababini tadqiq qildik."), ("문화의 차이를 이해하는 것이 중요합니다.", "Madaniyatlar farqini tushunish muhim."), ("교통 문제를 해결할 방법을 찾고 있습니다.", "Transport muammosini hal qilish usulini izlayapmiz.")],
            4: [("사회적 변화가 개인의 생활에 큰 영향을 미칩니다.", "Ijtimoiy o‘zgarishlar shaxs hayotiga katta ta’sir ko‘rsatadi."), ("다양한 관점에서 문제를 분석할 필요가 있습니다.", "Muammoni turli nuqtayi nazardan tahlil qilish zarur."), ("효율적인 대책을 마련해야 합니다.", "Samarali choralarni ishlab chiqish kerak."), ("이러한 현상은 여러 요인에서 비롯됩니다.", "Bu hodisa bir nechta omildan kelib chiqadi.")],
            5: [("지속 가능한 발전을 위해 사회적 합의가 필요합니다.", "Barqaror rivojlanish uchun ijtimoiy kelishuv zarur."), ("인구 구조의 변화는 복지 정책에 영향을 미칩니다.", "Aholi tarkibidagi o‘zgarishlar ijtimoiy ta’minot siyosatiga ta’sir qiladi."), ("객관적인 자료를 바탕으로 타당성을 검토해야 합니다.", "Xolis ma’lumotlar asosida asoslanganlikni tekshirish kerak."), ("불평등을 해소하기 위한 제도적 개선이 요구됩니다.", "Tengsizlikni bartaraf etish uchun institutsional yaxshilash talab qilinadi.")],
            6: [("기존의 패러다임을 재검토할 필요성이 제기되고 있습니다.", "Mavjud fikrlash modelini qayta ko‘rib chiqish zarurati ilgari surilmoqda."), ("이러한 논의는 사회 구조적 모순을 내포하고 있습니다.", "Bu munozara jamiyat tuzilmasidagi ziddiyatlarni o‘z ichiga oladi."), ("현상의 본질을 규명하기 위해 인과관계를 분석했습니다.", "Hodisaning mohiyatini aniqlash uchun sabab-oqibat aloqasi tahlil qilindi."), ("상충하는 이해관계를 조정하는 방안이 마련되어야 합니다.", "Qarama-qarshi manfaatlarni muvofiqlashtirish yo‘li ishlab chiqilishi kerak.")]
        }
        ko, uz = random.choice(sentence_pool.get(level, SENTENCES))
        choices = [uz] + [item[1] for item in random.sample(
            [s for s in SENTENCES if s[1] != uz], 3
        )]
        answer = uz
        prompt = f"🇰🇷 **{ko}**\n\nTarjimasini tanlang:"
    else:
        ko, uz = random.choice(pool)
        distractors = list({item[1] for item in pool if item[1] != uz})
        choices = [uz] + random.sample(distractors, min(3, len(distractors)))
        answer = uz
        prompt = f"🇰🇷 **{ko}**\n\nMa’nosini tanlang:"
    random.shuffle(choices)
    context.user_data["answer"] = answer
    buttons = [[InlineKeyboardButton(choice, callback_data=f"ans:{choice}")]
               for choice in choices]
    buttons.append([InlineKeyboardButton("❌ Bekor qilish", callback_data="cancel")])
    return prompt, InlineKeyboardMarkup(buttons)


async def send_question(target, context, mode):
    prompt, keyboard = make_question(context, mode)
    await target.reply_text(prompt, reply_markup=keyboard, parse_mode="Markdown")


async def start_round(update, context, mode):
    context.user_data["playing"] = True
    context.user_data["mode"] = mode
    context.user_data["round_score"] = 0
    context.user_data["round_coins"] = 0
    context.user_data["round_id"] = context.user_data.get("round_id", 0) + 1
    round_id = context.user_data["round_id"]
    if mode == "timed":
        context.user_data["deadline"] = time.monotonic() + ROUND_SECONDS
        context.user_data["timer_task"] = asyncio.create_task(
            finish_timer(context, update.effective_chat.id, round_id)
        )
        await update.effective_message.reply_text(
            f"⏱ **60 soniya boshlandi!** Har bir to‘g‘ri javob +{GAME_REWARDS.get('timed', 5) * max(1, context.user_data.get('selected_level', 1))} coin.",
            parse_mode="Markdown"
        )
    await send_question(update.effective_message, context, mode)


async def finish_timer(context, chat_id, round_id):
    await asyncio.sleep(ROUND_SECONDS)
    if context.user_data.get("playing") and context.user_data.get("round_id") == round_id:
        await finish_round(context, chat_id, "⏰ Vaqt tugadi!")


async def finish_round(context, chat_id, heading="⏹ O‘yin yakunlandi"):
    context.user_data["playing"] = False
    task = context.user_data.get("timer_task")
    if task and task is not asyncio.current_task():
        task.cancel()
    coins = context.user_data.get("round_coins", 0)
    score = context.user_data.get("round_score", 0)
    await context.bot.send_message(
        chat_id,
        f"{heading}\n\n✅ To‘g‘ri javoblar: **{score}**\n🪙 Yig‘ilgan coin: **{coins}**",
        parse_mode="Markdown",
        reply_markup=bottom_menu()
    )


async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    init_db()
    context.user_data["playing"] = False
    await update.message.reply_text(
        "🇰🇷 **KOREYS TILI GAME**\n\nTOPIK I so‘zlarini o‘yin orqali o‘rganing. "
        "O‘yinlar cheksiz davom etadi, istalgan payt bekor qilishingiz mumkin.",
        reply_markup=bottom_menu(),
        parse_mode="Markdown"
    )


async def menu_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text("Asosiy menyu:", reply_markup=bottom_menu())


async def text_menu(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text
    if text == "🎮 O‘yinlar":
        await update.message.reply_text("O‘yin turini tanlang:", reply_markup=games_menu())
    elif text == "🏆 Reyting":
        await update.message.reply_text(leaderboard_text(), parse_mode="Markdown", reply_markup=bottom_menu())
    elif text == "📚 Darajalar":
        await update.message.reply_text("Darajani tanlang:", reply_markup=levels_menu())
    elif text == "❌ Bekor qilish":
        await cancel_game(update, context)
    elif text == "⚔️ Online Battle":
        await update.message.reply_text("⚔️ ONLINE BATTLE\\nHaqiqiy o‘yinchilar bilan bellashing.", reply_markup=battle_menu())
    elif text == "🌐 Tarjimon":
        await update.message.reply_text(
            "🇰🇷 Koreyscha so‘z yoki gapni yuboring:\n/tarjima 안녕하세요\n\n"
            "Tarjima MyMemory orqali olinadi. Google Tarjimon va Glosbe havolalari ham beriladi."
        )


async def cancel_game(update, context):
    if context.user_data.get("playing"):
        await finish_round(context, update.effective_chat.id, "❌ O‘yin bekor qilindi")
    else:
        await update.effective_message.reply_text("Hozir faol o‘yin yo‘q.", reply_markup=bottom_menu())


async def callbacks(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    data = query.data
    if data.startswith("battle:") or data.startswith("battleans:"):
        if await handle_battle_callback(query, context):
            return

    if data == "levels":
        await query.edit_message_text("Darajani tanlang:", reply_markup=levels_menu())
        return
    if data.startswith("level:"):
        selected = data.split(":", 1)[1]
        if selected == "book":
            await query.edit_message_text("속속 한국어 kitobidan betni tanlang:", reply_markup=book_pages_menu())
        else:
            level = int(selected)
            if context.user_data.get("playing"):
                await finish_round(context, query.message.chat_id, "⏹ Daraja o‘zgartirildi")
            context.user_data["selected_level"] = level
            context.user_data.pop("selected_words", None)
            context.user_data["selected_source"] = f"TOPIK-{level}"
            await query.edit_message_text(
                f"✅ Daraja yangilandi: TOPIK-{level}\n\n"
                f"🎚 Qiyinlik: {level}/6\n"
                f"📚 {len(TOPIK_LEVELS[level])} ta so‘z\n"
                f"🪙 Har bir o‘yinda TOPIK-{level} uchun coin mukofoti {level} baravar.\n\n"
                "Savollar yangi darajaga moslandi.",
                reply_markup=InlineKeyboardMarkup([
                    [InlineKeyboardButton("📖 Lug‘atni ko‘rish", callback_data="level:list")],
                    [InlineKeyboardButton("⬅️ Darajalar", callback_data="levels")]
                ])
            )
        return
    if data == "level:list":
        words = context.user_data.get("selected_words", WORDS)
        source = context.user_data.get("selected_source", "TOPIK")
        body = "\n".join(f"{i+1}. {ko} — {uz}" for i, (ko, uz) in enumerate(words))
        await query.edit_message_text(f"📚 {source}\n\n{body}", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🎯 O‘ynash", callback_data="game:word")],
            [InlineKeyboardButton("⬅️ Darajalar", callback_data="levels")]
        ]))
        return
    if data.startswith("page:"):
        page = int(data.split(":", 1)[1])
        context.user_data["selected_words"] = BOOK_PAGES[page]
        context.user_data["selected_level"] = 1
        context.user_data["selected_source"] = f"속속 한국어 · {page}-bet"
        await query.edit_message_text(
            f"📖 속속 한국어 · {page}-bet\n{len(BOOK_PAGES[page])} ta so‘z yuklandi.",
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🎯 Shu betdan o‘ynash", callback_data="game:word")],
                [InlineKeyboardButton("📚 So‘zlarni ko‘rish", callback_data="book:list")],
                [InlineKeyboardButton("⬅️ Betlar", callback_data="level:book")]
            ])
        )
        return
    if data == "book:list":
        words = context.user_data.get("selected_words", BOOK_PAGES[1])
        source = context.user_data.get("selected_source", "속속 한국어")
        body = "\n".join(f"{i+1}. {ko} — {uz}" for i, (ko, uz) in enumerate(words))
        await query.edit_message_text(f"📖 {source}\n\n{body}", reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton("🎯 O‘ynash", callback_data="game:word")],
            [InlineKeyboardButton("⬅️ Betlar", callback_data="level:book")]
        ]))
        return
    if data == "home":
        await query.edit_message_text("Asosiy menyu pastda joylashgan.")
        return
    if data == "cancel":
        if context.user_data.get("playing"):
            await finish_round(context, query.message.chat_id, "❌ O‘yin bekor qilindi")
            await query.edit_message_text("O‘yin to‘xtatildi.")
        else:
            await query.edit_message_text("Faol o‘yin yo‘q.", reply_markup=games_menu())
        return
    if data.startswith("learn:"):
        if data == "learn:alphabet":
            rows = [" ".join(ALPHABET[:14]), " ".join(ALPHABET[14:])]
            await query.edit_message_text(
                "🇰🇷 **HANGUL ALIFBOSI**\n\n" + "\n".join(rows) +
                "\n\nMisol: ㄱ + ㅏ = 가", reply_markup=learn_menu(),
                parse_mode="Markdown"
            )
        else:
            sample = random.sample(WORDS, min(10, len(WORDS)))
            body = "\n".join(f"{i + 1}. {ko} — {uz}" for i, (ko, uz) in enumerate(sample))
            await query.edit_message_text("📚 **10 TA SO‘Z**\n\n" + body,
                                          reply_markup=learn_menu(), parse_mode="Markdown")
        return
    if data.startswith("game:"):
        mode = data.split(":", 1)[1]
        if context.user_data.get("playing"):
            task = context.user_data.get("timer_task")
            if task:
                task.cancel()
        await start_round_from_query(query, context, mode)
        return
    if data.startswith("ans:"):
        if not context.user_data.get("playing"):
            await query.edit_message_text("O‘yin faol emas. Menyudan yangi o‘yin boshlang.")
            return
        chosen = data[4:]
        answer = context.user_data.get("answer")
        if chosen == answer:
            context.user_data["round_score"] = context.user_data.get("round_score", 0) + 1
            mode = context.user_data.get("mode", "word")
            earned = GAME_REWARDS.get(mode, 1) * max(1, context.user_data.get("selected_level", 1))
            context.user_data["round_coins"] = context.user_data.get("round_coins", 0) + earned
            save_result(query.from_user, earned, 1)
            await query.answer(f"To‘g‘ri! +{earned} coin", show_alert=False)
        else:
            await query.answer(f"To‘g‘ri javob: {answer}", show_alert=True)
        if context.user_data.get("mode") == "timed" and time.monotonic() >= context.user_data.get("deadline", 0):
            await finish_round(context, query.message.chat_id, "⏰ Vaqt tugadi!")
            return
        prompt, keyboard = make_question(context, context.user_data.get("mode", "word"))
        await query.edit_message_text(prompt, reply_markup=keyboard, parse_mode="Markdown")


async def start_round_from_query(query, context, mode):
    context.user_data["playing"] = True
    context.user_data["mode"] = "translate" if mode == "translate" else mode
    context.user_data["round_score"] = 0
    context.user_data["round_coins"] = 0
    context.user_data["round_id"] = context.user_data.get("round_id", 0) + 1
    if mode == "timed":
        context.user_data["deadline"] = time.monotonic() + ROUND_SECONDS
        context.user_data["timer_task"] = asyncio.create_task(
            finish_timer(context, query.message.chat_id, context.user_data["round_id"])
        )
        await query.edit_message_text(
            f"⏱ **60 soniya boshlandi!** Har bir to‘g‘ri javob +{GAME_REWARDS.get('timed', 5) * max(1, context.user_data.get('selected_level', 1))} coin.",
            parse_mode="Markdown"
        )
        await query.message.reply_text("Birinchi savol:")
        prompt, keyboard = make_question(context, "word")
    else:
        prompt, keyboard = make_question(context, context.user_data["mode"])
    await query.message.reply_text(prompt, reply_markup=keyboard, parse_mode="Markdown")


def _mymemory_request(text, source_lang, target_lang):
    params = urllib.parse.urlencode({
        "q": text,
        "langpair": f"{source_lang}|{target_lang}",
        "mt": "1"
    })
    url = "https://api.mymemory.translated.net/get?" + params
    request = urllib.request.Request(
        url, headers={"User-Agent": "KoreanGameBot/1.0"}
    )
    with urllib.request.urlopen(request, timeout=12) as response:
        data = json.loads(response.read().decode("utf-8"))
    translated = data.get("responseData", {}).get("translatedText", "").strip()
    if data.get("responseStatus") != 200 or not translated:
        return ""
    if translated.lower() == text.lower():
        return ""
    return translated


def _translate_korean_to_uzbek(text):
    direct = _mymemory_request(text, "ko", "uz")
    if direct:
        return direct, "Koreyscha → o‘zbekcha"
    english = _mymemory_request(text, "ko", "en")
    if english:
        uzbek = _mymemory_request(english, "en", "uz")
        if uzbek:
            return uzbek, "Koreyscha → inglizcha → o‘zbekcha"
    return "", ""


async def translate_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    source = " ".join(context.args).strip()
    if not source:
        await update.message.reply_text(
            "Tarjima qilinadigan koreyscha so‘zni yozing.\nMasalan: /tarjima 안녕하세요"
        )
        return
    if len(source) > 120:
        await update.message.reply_text("Matn 120 belgidan oshmasin.")
        return

    google_url = "https://translate.google.com/?sl=ko&tl=uz&text=" + urllib.parse.quote(source)
    glosbe_url = "https://glosbe.com/ko/uz/" + urllib.parse.quote(source)
    keyboard = InlineKeyboardMarkup([[
        InlineKeyboardButton("Google Tarjimon", url=google_url),
        InlineKeyboardButton("Glosbe lug‘ati", url=glosbe_url)
    ]])

    status = await update.message.reply_text("Tarjima qidirilmoqda…")
    try:
        translated, method = await asyncio.to_thread(
            _translate_korean_to_uzbek, source
        )
        if translated:
            await status.edit_text(
                f"🇰🇷 {source}\n🇺🇿 {translated}\n\n"
                f"Manba: MyMemory ({method})\n"
                "Avtomatik tarjima, ma’noni kontekst bilan tekshiring.",
                reply_markup=keyboard
            )
        else:
            await status.edit_text(
                f"🇰🇷 {source}\n\nMyMemory bu so‘z uchun ishonchli tarjima topmadi. "
                "Quyidagi lug‘atlardan tekshiring.",
                reply_markup=keyboard
            )
    except Exception:
        log.exception("Translation lookup failed")
        await status.edit_text(
            f"🇰🇷 {source}\n\nTarjima xizmati hozir javob bermayapti. "
            "Quyidagi manbalardan foydalaning.",
            reply_markup=keyboard
        )


async def help_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "/start — botni boshlash\n/menu — menyu\n\nO‘yin davomida pastdagi Bekor qilish tugmasini bosing."
    )


from battle import battle_menu, handle_battle_callback, cancel_battle, configure as configure_battle
configure_battle(TOPIK_LEVELS, save_result, DB_PATH)


async def battle_cancel_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await cancel_battle(update, context)


def main():
    token = os.getenv("TELEGRAM_BOT_TOKEN")
    if not token:
        raise RuntimeError("TELEGRAM_BOT_TOKEN environment variable is missing")
    init_db()
    app = Application.builder().token(token).build()
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("menu", menu_cmd))
    app.add_handler(CommandHandler("help", help_cmd))
    app.add_handler(CommandHandler("tarjima", translate_cmd))
    app.add_handler(CommandHandler("battle_cancel", battle_cancel_cmd))
    app.add_handler(CallbackQueryHandler(callbacks))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, text_menu))

    external_url = os.getenv("RENDER_EXTERNAL_URL")
    if external_url:
        port = int(os.getenv("PORT", "10000"))
        webhook_url = f"{external_url.rstrip('/')}/{token}"
        app.run_webhook(
            listen="0.0.0.0", port=port, url_path=token,
            webhook_url=webhook_url, drop_pending_updates=True
        )
    else:
        app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
