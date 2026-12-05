# -*- coding: utf-8 -*-
"""
Шаг «генерация»: подготовка заданий, а не сам текст.

Текст пишет агент — Claude Code или Codex, у которого уже есть подписка.
Этот модуль делает вокруг него то, что агенту делать не нужно и в чём он ошибается
на сотнях строк: проверяет датасет, отсекает синонимичные ключи ДО генерации
и раскладывает заготовки с готовым брифом внутри.

Дедупликация на входе важнее фильтра на выходе: два ключа-синонима гарантированно
дадут две почти одинаковые страницы, и дешевле не создавать их вовсе,
чем потом склеивать canonical.

Что переделано после аудита:

  * **синонимы.** Жаккар по сырым токенам ловил 3 пары из 10 обязательных
    и ложно схлопывал 4 из 10 нужных: «отель в сочи» и «сочи отель»
    расходились из-за предлога, а два длинных ключа, отличающихся одним словом,
    схлопывались автоматически — при шести токенах отношение 6/7 само по себе
    выше порога 0,85. Теперь сравниваются нормализованные значимые основы,
    и синонимом считается только полное совпадение смыслового состава;
  * **отбраковка по заполненности** больше не выкидывает весь датасет из-за
    одной пустой необязательной колонки — она называет колонку и предупреждает;
  * **--pattern** не может вывести файлы за пределы --out-dir.
"""

from __future__ import annotations

import csv
import hashlib
import os
import re
import unicodedata
from collections import Counter, defaultdict

from . import tabular
from .core import SourceError
from .i18n import N_, tr

CONFIG = {
    "min_fields_filled": 0.0,     # 0 — не отбраковывать, только предупреждать
    "slug_max": 80,
}

_TRANSLIT = {
    "а": "a", "б": "b", "в": "v", "г": "g", "д": "d", "е": "e", "ё": "e", "ж": "zh",
    "з": "z", "и": "i", "й": "y", "к": "k", "л": "l", "м": "m", "н": "n", "о": "o",
    "п": "p", "р": "r", "с": "s", "т": "t", "у": "u", "ф": "f", "х": "h", "ц": "ts",
    "ч": "ch", "ш": "sh", "щ": "sch", "ъ": "", "ы": "y", "ь": "", "э": "e",
    "ю": "yu", "я": "ya",
    # Остальная кириллица. Без неё «київ» давал `ki-v`, «ђак» — `ak`, «қала» —
    # `ala`: буквы, которых нет в русском, просто выпадали из slug. Таблица
    # одна на все языки: «и» остаётся `i`, как в русском.
    "і": "i", "ї": "yi", "є": "ye", "ґ": "g", "ў": "u", "ђ": "dj", "ћ": "c", "ј": "j",
    "љ": "lj", "њ": "nj", "џ": "dz", "ѓ": "gj", "ќ": "kj", "ѕ": "dz", "ә": "a",
    "ғ": "gh", "қ": "q", "ң": "ng", "ө": "o", "ұ": "u", "ү": "u", "һ": "h", "ҳ": "h",
    "ҷ": "j", "ӣ": "i", "ӯ": "u", "ҙ": "z", "ҫ": "s", "ӑ": "a", "ӗ": "e", "ӳ": "u",
    # Латиница, которую NFKD не раскладывает: «łódź» давал `odz`, «tromsø» — `troms`.
    "ł": "l", "ø": "o", "æ": "ae", "œ": "oe", "ß": "ss", "đ": "d", "ð": "d", "þ": "th", "ı": "i",
}

# Служебные слова, которые не меняют интент запроса.
STOPWORDS = {
    "в", "во", "на", "по", "из", "с", "со", "до", "от", "за", "к", "ко", "о",
    "об", "обо", "при", "для", "и", "или", "а", "но", "же", "ли", "не", "ни",
    "то", "это", "как", "что", "the", "a", "an", "of", "in", "on", "at", "to",
    "for", "by", "with", "and", "or", "is", "are",
}

# Окончания, снятие которых сводит словоформы одного слова к общей основе.
# Это не морфология, а грубая нормализация — её достаточно, чтобы «квартир»,
# «квартиры» и «квартире» стали одним токеном, и мало, чтобы склеить разные слова.
_ENDINGS = ("ами", "ями", "ого", "его", "ому", "ему", "ыми", "ими", "ых", "их",
            "ах", "ях", "ов", "ев", "ий", "ый", "ой", "ая", "яя", "ое", "ее",
            "ые", "ие", "ем", "ом", "ым", "им", "ей", "ям", "ам", "ум", "ую",
            "юю", "ы", "и", "а", "я", "е", "у", "ю", "о", "ь", "й", "s")

# Обрезать основу по длине нельзя: «город0» и «город1» превратились бы в одно
# слово, и датасет из пяти тысяч ключей схлопнулся бы в одну строку.
# Поэтому вместо обрезки — повторное снятие окончаний.
#
# Третьего прохода по «ог/ег/ок» здесь намеренно нет, хотя он и сводил бы
# «недорого» с «недорогие». Ценой было бы схлопывание настоящих слов:
# «молоток» → «молот», «каталог» → «катал», «звонок» → «звон». Пропустить
# пару синонимов дешевле, чем молча удалить строку каталога.


def _stem(token: str) -> str:
    token = token.lower()
    if len(token) <= 4:
        return token
    for _ in range(2):
        changed = False
        for ending in _ENDINGS:
            # «Пушкино» — не «Пушкин», «Иваново» — не «Иванов»: -ино/-ово
            # у названий мест — часть имени, а не окончание.
            if ending == "о" and token[-3:-1] in ("ин", "ов", "ев", "ын"):
                continue
            if token.endswith(ending) and len(token) - len(ending) >= 4:
                token = token[:-len(ending)]
                changed = True
                break
        if not changed:
            break
    return token


def intent_key(value: str) -> frozenset:
    """
    Смысловой состав запроса: значимые слова, приведённые к основе.

    «отель в сочи», «сочи отель» и «отели в сочи» дают один и тот же
    набор — это один интент и одна страница. «отель в сочи с бассейном»
    даёт другой: там есть слово, которого нет в первом.
    """
    # «c++» и «c#» — не «c»: плюс и решётка на конце слова входят в него.
    # Арабский ключ сравнивается без огласовок, с одним алифом, ة→ه и ى→ي:
    # «رحلة دبي» и «رحله دبي» — один интент.
    from .core import fold_arabic
    tokens = re.findall(r"\w+[+#]*", fold_arabic(value or "").lower(), flags=re.UNICODE)
    # Цифра — значимое слово. Фильтр «длиннее одного символа» отбрасывал её,
    # и «1 комнатная квартира» становилась тем же интентом, что и
    # «5 комнатная квартира»: на каталоге недвижимости удалялось 80% строк.
    # Буква — тоже: «витамин c» и «витамин d», «класс b» и «класс c» — разные
    # товары, а без неё оба ключа становились одним интентом.
    return frozenset(_stem(t) for t in tokens if t not in STOPWORDS)


# Предлоги направления. «london to paris» и «paris to london» — один набор
# слов, но два маршрута с разными ценами: каталог маршрутов терял половину.
_TOWARD = {"to", "into", "в", "во", "до"}
_AWAY = {"from", "из", "от", "с", "со"}


def direction_key(value: str) -> tuple:
    """
    Куда и откуда: основы слов сразу после предлогов направления.

    Пустой результат — направления в запросе нет: «сочи отель» не спорит
    ни с «отель в сочи», ни с «отели в сочи».
    """
    tokens = re.findall(r"\w+", (value or "").lower(), flags=re.UNICODE)
    toward, away = set(), set()
    for n, token in enumerate(tokens):
        side = toward if token in _TOWARD else away if token in _AWAY else None
        if side is None:
            continue
        for nxt in tokens[n + 1:]:
            if nxt in STOPWORDS:
                continue
            side.add(_stem(nxt))
            break
    if not toward and not away:
        return ()
    return (frozenset(toward), frozenset(away))


# Транслитерация по выбору (`"slug": {"transliterate": true}` в indexgap.json
# или `slugify(..., transliterate=True)`): греческий, грузинский и армянский.
# Без неё такие ключи дают `p-<хеш>` — так было всегда и так остаётся по
# умолчанию, чтобы адреса уже опубликованных страниц не поменялись.
_TRANSLIT_MORE = {
    # Греческий (ELOT 743, упрощённо: без ударений, их снимает NFKD).
    "α": "a", "β": "v", "γ": "g", "δ": "d", "ε": "e", "ζ": "z", "η": "i", "θ": "th",
    "ι": "i", "κ": "k", "λ": "l", "μ": "m", "ν": "n", "ξ": "x", "ο": "o", "π": "p",
    "ρ": "r", "σ": "s", "ς": "s", "τ": "t", "υ": "y", "φ": "f", "χ": "ch", "ψ": "ps",
    "ω": "o", "ά": "a", "έ": "e", "ή": "i", "ί": "i", "ό": "o", "ύ": "y", "ώ": "o",
    "ϊ": "i", "ϋ": "y", "ΐ": "i", "ΰ": "y",
    # Грузинский (национальная система 2002 года, без апострофов).
    "ა": "a", "ბ": "b", "გ": "g", "დ": "d", "ე": "e", "ვ": "v", "ზ": "z", "თ": "t",
    "ი": "i", "კ": "k", "ლ": "l", "მ": "m", "ნ": "n", "ო": "o", "პ": "p", "ჟ": "zh",
    "რ": "r", "ს": "s", "ტ": "t", "უ": "u", "ფ": "p", "ქ": "k", "ღ": "gh", "ყ": "q",
    "შ": "sh", "ჩ": "ch", "ც": "ts", "ძ": "dz", "წ": "ts", "ჭ": "ch", "ხ": "kh",
    "ჯ": "j", "ჰ": "h",
    # Армянский (упрощённая латинизация, без апострофов).
    "ա": "a", "բ": "b", "գ": "g", "դ": "d", "ե": "e", "զ": "z", "է": "e", "ը": "y",
    "թ": "t", "ժ": "zh", "ի": "i", "լ": "l", "խ": "kh", "ծ": "ts", "կ": "k", "հ": "h",
    "ձ": "dz", "ղ": "gh", "ճ": "ch", "մ": "m", "յ": "y", "ն": "n", "շ": "sh", "ո": "o",
    "չ": "ch", "պ": "p", "ջ": "j", "ռ": "r", "ս": "s", "վ": "v", "տ": "t", "ր": "r",
    "ց": "ts", "ւ": "v", "փ": "p", "ք": "k", "օ": "o", "ֆ": "f", "և": "ev",
}


def _native_letter(ch: str) -> bool:
    """Буква письменности, которая с `native` остаётся в slug как есть: арабская, CJK, тайская."""
    code = ord(ch)
    if not (0x0600 <= code <= 0x06FF or 0x0750 <= code <= 0x077F or 0x08A0 <= code <= 0x08FF
            or 0x0E00 <= code <= 0x0E7F or 0x3040 <= code <= 0x30FF or 0x3400 <= code <= 0x4DBF
            or 0x4E00 <= code <= 0x9FFF or 0xF900 <= code <= 0xFAFF or 0xAC00 <= code <= 0xD7AF):
        return False
    # Огласовки и татвиль арабского — не часть адреса; тайские гласные-знаки — часть.
    if 0x064B <= code <= 0x065F or code in (0x0670, 0x0640) or 0x06D6 <= code <= 0x06ED:
        return False
    return unicodedata.category(ch)[0] in "LM"


def _native_slug(text: str) -> str:
    """Нижний регистр уже снят: родные буквы — как есть (NFC), остальное — как в латинском slug."""
    out = []
    for ch in unicodedata.normalize("NFC", text):
        if _native_letter(ch):
            out.append(ch)
            continue
        if unicodedata.combining(ch) or ch == "ـ":
            # Огласовки и татвиль: «فُنْدُق» — тот же slug, что «فندق».
            continue
        if unicodedata.category(ch) == "Nd":
            out.append(str(unicodedata.digit(ch)))
            continue
        latin = "".join(c for c in unicodedata.normalize("NFKD", ch) if not unicodedata.combining(c))
        out.append(latin if re.fullmatch(r"[a-z0-9]+", latin) else "-")
    return re.sub(r"-{2,}", "-", "".join(out)).strip("-")


def slug_options(cfg: dict = None) -> dict:
    """
    Опции slug из `cfg["slug"]` или, если ключа нет, из indexgap.json текущего
    каталога: `{"transliterate": bool, "native": bool}`. Только явное `true`
    включает опцию: всё остальное — прежний slug.
    """
    if cfg is not None and "slug" in cfg:
        value = cfg.get("slug")
    else:
        from .settings import load_config
        try:
            value = load_config(".").get("slug")
        except (SourceError, OSError):
            value = None
    if not isinstance(value, dict):
        return {}
    return {k: True for k in ("transliterate", "native") if value.get(k) is True}


def slugify(value: str, max_len: int = None, transliterate: bool = False,
            native: bool = False) -> str:
    """
    Латинский slug. Кириллица транслитерируется, диакритика снимается.

    `transliterate=True` добавляет греческий, грузинский и армянский
    (кириллица транслитерируется всегда). `native=True` оставляет арабские,
    китайские, японские, корейские и тайские буквы как есть: в адресе они
    уходят процент-кодированными (`urllib.parse.quote`), а в пути файла — в
    Unicode. Обе опции выключены по умолчанию, и тогда результат байт в байт
    прежний.

    Длинный ключ обрезается по границе слова, и к обрезанному добавляется
    короткий хеш исходной строки: иначе весь длинный хвост — основной материал
    programmatic SEO — схлопывался бы в один и тот же slug.

    Для письменностей, которые в латиницу не переводятся (китайская, японская,
    арабская, тайская), результат оказался бы пустым — там возвращается
    устойчивый короткий хеш.
    """
    max_len = max_len or CONFIG["slug_max"]
    original = (value or "").strip()
    text = original.lower()
    if transliterate:
        # Ударения греческого снимаются до таблицы: «ά» и «ά» — одна буква.
        text = unicodedata.normalize("NFC", text)
        text = "".join(_TRANSLIT_MORE.get(ch, ch) for ch in text)
    text = "".join(_TRANSLIT.get(ch, ch) for ch in text)
    if native:
        text = _native_slug(text)
    else:
        text = unicodedata.normalize("NFKD", text)
        text = "".join(c for c in text if not unicodedata.combining(c))
        text = re.sub(r"[^a-z0-9]+", "-", text)
        text = re.sub(r"-{2,}", "-", text).strip("-")
    if not text:
        if not original:
            return ""
        digest = hashlib.blake2b(original.encode("utf-8"), digest_size=5).hexdigest()
        return f"p-{digest}"
    if len(text) > max_len:
        digest = hashlib.blake2b(original.encode("utf-8"), digest_size=3).hexdigest()
        cut = text[:max_len - len(digest) - 1]
        cut = cut.rsplit("-", 1)[0] if "-" in cut else cut
        text = f"{cut.strip('-')}-{digest}"
    return text


# ── чтение датасета ───────────────────────────────────────────────────────────

# csv не умеет «без разделителя», а файлу с одной колонкой любой разделитель
# только вредит. На эту роль берётся управляющий символ, которого в тексте нет.
# NUL подошёл бы лучше всех, но CPython до 3.11 принимает его за «разделитель
# не задан» и роняет чтение целиком.
_SINGLE_COLUMN_SEPARATORS = "\x1f\x1e\x01\x02\x03\x04\x05\x06\x07"


def _single_column_delimiter(text: str) -> str:
    """Управляющий символ, которого нет в тексте, — на роль разделителя."""
    for char in _SINGLE_COLUMN_SEPARATORS:
        if char not in text:
            return char
    return _SINGLE_COLUMN_SEPARATORS[0]


_JSON_EXT = (".json", ".jsonl", ".ndjson")


def _json_rows(text: str, path: str):
    """
    Строки из JSON: массив объектов, `{"rows": [...]}` или JSON Lines.

    Раньше JSON читался как CSV: массив превращался в шапку без строк, сверка
    фактов молча не делалась, и `--strict` проходил с выдуманной ценой.
    Возвращает (строки, колонки) или None, если это не JSON.
    """
    import json

    body = (text or "").lstrip("\ufeff \t\r\n")
    by_name = path.lower().endswith(_JSON_EXT)
    if not by_name and not re.match(r"\[\s*\{", body):
        return None
    try:
        data = json.loads(body)
    except ValueError:
        try:
            data = [json.loads(line) for line in body.splitlines() if line.strip()]
        except ValueError:
            data = None
    if isinstance(data, dict):
        lists = [v for v in data.values() if isinstance(v, list)]
        data = lists[0] if len(lists) == 1 else None
    if not isinstance(data, list) or not all(isinstance(item, dict) for item in data):
        if by_name:
            raise SourceError(tr("{a0}: JSON читается только как массив объектов — одна строка датасета на объект. Или сохрани датасет в CSV или XLSX.", a0=path))
        return None

    def cell(value):
        if value is None:
            return ""
        if isinstance(value, bool):
            return "true" if value else "false"
        if isinstance(value, (list, tuple)):
            return ", ".join(cell(v) for v in value)
        if isinstance(value, dict):
            return json.dumps(value, ensure_ascii=False)
        return str(value).strip()

    fields, rows = [], []
    for item in data:
        row = {}
        for key, value in item.items():
            name = str(key).strip()
            if name not in fields:
                fields.append(name)
            row[name] = cell(value)
        if any(v for v in row.values()):
            rows.append(row)
    if not fields:
        raise SourceError(tr("{a0}: не удалось прочитать шапку — файл пустой?", a0=path))
    return rows, fields


def read_dataset(path: str) -> dict:
    """
    Читает семантику: CSV, XLSX или JSON (массив объектов).

    Кодировка определяется, а не предполагается: русский Excel сохраняет CSV
    в cp1251 с точкой с запятой, и раньше такой файл — самый частый вход —
    ронял команду двенадцатью строками стека.
    """
    from . import sources

    if not os.path.exists(path):
        raise SourceError(tr("Файл {a0} не найден. Проверь путь и имя.", a0=path))
    if os.path.isdir(path):
        raise SourceError(tr("{a0} — это каталог, а нужен файл с ключами.", a0=path))

    with open(path, "rb") as fh:
        signature = fh.read(2)
    if signature == b"PK":
        # Ahrefs, Semrush и Keys.so по умолчанию отдают xlsx. Раньше пакет
        # отправлял человека пересохранять файл вручную — и на этом
        # заканчивался путь того, кто не программирует.
        rows_raw = sources.read_table(path)[0]
        if not rows_raw:
            raise SourceError(tr("{a0}: в книге нет данных.", a0=path))
        fields = [str(c).strip() for c in rows_raw[0]]
        rows, lines = [], []
        for number, raw in enumerate(rows_raw[1:], start=2):
            row = {fields[i]: str(raw[i]).strip()
                   for i in range(min(len(fields), len(raw)))}
            if any(v for v in row.values()):
                rows.append(row)
                lines.append(number)
        return {"rows": rows, "fields": fields, "encoding": "xlsx",
                "delimiter": "", "problems": [], "lines": lines}

    text, encoding = tabular.read_text(path)
    as_json = _json_rows(text, path)
    if as_json is not None:
        rows, fields = as_json
        return {"rows": rows, "fields": fields, "encoding": encoding,
                "delimiter": "", "problems": []}
    # NUL внутри ячейки: Python до 3.11 бросал `_csv.Error: line contains NUL`.
    text = text.replace("\x00", "")
    first_line = text.splitlines()[0] if text.strip() else ""
    single_column = not any(ch in first_line for ch in ",;\t|")
    if single_column:
        # Один столбец: запятая внутри значения — часть ключа, а не разделитель.
        # Раньше «аренда, дома москва» превращалось в «аренда».
        class _Single(csv.excel):
            delimiter = _single_column_delimiter(text)
        dialect = _Single
    else:
        dialect = tabular.sniff(text)
    # Предел ячейки модуля csv поднят в tabular: длинное описание в датасете
    # роняло check, plan, diff и cite трейсбеком.
    reader = tabular.dict_reader(text, dialect, restkey="__extra__", restval="")
    rows, problems = [], []
    fields = [f.strip() for f in (reader.fieldnames or [])]

    duplicates = [name for name, count in Counter(fields).items() if count > 1 and name]
    if duplicates:
        problems.append(
            tr("в шапке повторяются колонки: ") + ", ".join(sorted(duplicates))
            + tr(" — останется только последняя из одноимённых"))
    if not fields or fields == [""]:
        raise SourceError(tr("{a0}: не удалось прочитать шапку — файл пустой?", a0=path))

    ragged, lines = [], []
    for number, raw in enumerate(reader, start=2):
        # Строка файла, с которой начинается запись: пустые строки и ячейки
        # с переводом строки сдвигают её относительно номера записи.
        breaks = sum(str(x).count("\n") for v in raw.values()
                     for x in (v if isinstance(v, list) else [v]) if x is not None)
        line = reader.line_num - breaks
        row = {}
        for key, value in raw.items():
            if key == "__extra__":
                ragged.append(number)
                continue
            if key is None:
                continue
            row[str(key).strip()] = (value or "").strip() if isinstance(value, str) else value
        if any((v or "").strip() for v in row.values()):
            rows.append(row)
            lines.append(line)
    if ragged:
        shown = ", ".join(str(n) for n in ragged[:5])
        problems.append(
            tr("в {a0} строк(ах) колонок больше, чем в шапке — лишнее отброшено (строки {a1}{a2})", a0=len(ragged), a1=shown, a2=tr(' и далее') if len(ragged) > 5 else ''))
    return {"rows": rows, "fields": fields, "encoding": encoding,
            "delimiter": "" if single_column else getattr(dialect, "delimiter", ","),
            "problems": problems, "lines": lines}


# ── аудит семантики ───────────────────────────────────────────────────────────

def query_intent(keyword: str) -> str:
    """
    Намерение запроса: transactional (купить, заказать, цена), commercial
    (выбрать: лучшие, vs, отзывы), informational (узнать: как, что) или пусто.

    Тонкая обёртка над `intent.query_intent` в схеме воронки `funnel`: правила
    живут в одном месте, метки plan — прежние. Подсказка для порядка
    генерации, а не приговор ключу.
    """
    from .intent import query_intent as _query_intent
    return _query_intent(keyword, "funnel")


def audit_dataset(rows: list, fields: list, keyword_field: str,
                  cfg: dict = None, lines: list = None) -> dict:
    """
    Проверяет семантику до генерации. Возвращает строки, годные к генерации,
    и объяснённые отбраковки.

    `lines` — номера строк файла (из read_dataset): по ним отбраковка
    называет строку, которую человек откроет. Без них — номер записи + 2.
    `cfg["own_slug_is_path"]` — собственный slug и есть адрес (шаблон пути
    без других колонок): тогда повтор собственного slug — тоже совпадение.
    """
    cfg = {**CONFIG, **(cfg or {})}
    slug_opts = slug_options(cfg)

    def line_of(i):
        return lines[i] if lines and i < len(lines) else i + 2
    variables = [f for f in fields if f != keyword_field]

    exact = defaultdict(list)
    for i, row in enumerate(rows):
        key = (row.get(keyword_field) or "").strip().lower()
        exact[key].append(i)

    # `reason` — для человека и переводится; `code` — для CI, один на всех языках.
    rejected, warnings = [], []
    seen_slugs = {}
    kept = []

    for key, idxs in sorted(exact.items()):
        if not key:
            for i in idxs:
                rejected.append({"row": line_of(i), "code": "empty-keyword",
                                 "reason": tr("пустой ключ"), "keyword": ""})
            continue
        if len(idxs) > 1:
            for i in idxs[1:]:
                rejected.append({"row": line_of(i), "code": "exact-duplicate",
                                 "reason": tr("точный дубль ключа"), "keyword": key})
        kept.append(idxs[0])

    empty_columns = Counter()
    survivors = []
    for i in sorted(kept):
        row = rows[i]
        key = (row.get(keyword_field) or "").strip()

        for f in variables:
            if not (row.get(f) or "").strip():
                empty_columns[f] += 1

        filled = sum(1 for f in variables if (row.get(f) or "").strip())
        share = filled / len(variables) if variables else 1.0
        if variables and cfg["min_fields_filled"] and share < cfg["min_fields_filled"]:
            rejected.append({"row": line_of(i), "keyword": key, "code": "too-few-fields",
                             "reason": tr("заполнено {a0} из {a1} полей", a0=filled, a1=len(variables))})
            continue

        if not re.search(r"\w", key, flags=re.UNICODE):
            rejected.append({"row": line_of(i), "keyword": key, "code": "no-letters-or-digits",
                             "reason": tr("ключ не содержит ни одной буквы или цифры")})
            continue

        # Собственная колонка `slug` задаёт адрес сама (см. write_tasks), и
        # в разбор уходит именно он: раньше --json называл slug, которого
        # в записанных путях не было. Совпадение ищется тоже по нему: строки
        # «c++ course» и «c course» со своими slug не спорят, а два
        # одинаковых собственных slug — спорят. Без регистра: на macOS и
        # Windows `Munich` и `munich` — один каталог.
        own = (row.get("slug") or "").strip()
        slug = _path_segment(own) if own else slugify(key, **slug_opts)
        if not own or cfg.get("own_slug_is_path", True):
            mark = slug.lower()
            if mark in seen_slugs:
                rejected.append({"row": line_of(i), "keyword": key, "code": "slug-collision",
                                 "reason": tr("slug совпадает с «{a0}»", a0=seen_slugs[mark])})
                continue
            seen_slugs[mark] = key
        survivors.append((i, key, slug, row))

    for column, count in sorted(empty_columns.items()):
        if count == len(kept) and kept:
            warnings.append(tr("колонка «{a0}» пуста во всех строках — её можно удалить из файла", a0=column))
        elif count > len(kept) * 0.5 and kept:
            warnings.append(tr("колонка «{a0}» пуста в {a1} строках из {a2}", a0=column, a1=count, a2=len(kept)))

    # Синонимичные интенты: одинаковый смысловой состав ключа.
    groups = defaultdict(list)
    for pos, (i, key, slug, row) in enumerate(survivors):
        groups[intent_key(key)].append(pos)

    near, drop = [], set()
    for intent, positions in sorted(groups.items(), key=lambda kv: survivors[kv[1][0]][1]):
        if len(positions) < 2 or not intent:
            continue
        # Внутри одного набора слов разное направление — разные маршруты.
        # Строка без направления примыкает к первой: «сочи отель» — это
        # всё ещё «отель в сочи».
        routes = defaultdict(list)
        for pos in positions:
            routes[direction_key(survivors[pos][1])].append(pos)
        loose = routes.pop((), [])
        buckets = list(routes.values()) or [[]]
        buckets[0] = sorted(buckets[0] + loose)
        for bucket in buckets:
            keeper = bucket[0]
            for pos in bucket[1:]:
                near.append((survivors[keeper][1], survivors[pos][1], 1.0))
                drop.add(pos)

    final = [s for pos, s in enumerate(survivors) if pos not in drop]
    for pos, (i, key, slug, row) in enumerate(survivors):
        if pos in drop:
            rejected.append({"row": line_of(i), "keyword": key, "code": "same-intent",
                             "reason": tr("тот же интент, что и у другой строки")})

    return {
        "keep": final,
        "rejected": sorted(rejected, key=lambda r: r["row"]),
        "near_synonyms": near,
        "warnings": warnings,
        "variables": variables,
        "total": len(rows),
    }


# ── заготовки ─────────────────────────────────────────────────────────────────

# Бриф намеренно не описывает структуру страницы: она у каждого бизнеса своя.
# Каталог квартир, справочник по визам, сравнение тарифов и карточка станка
# требуют разных разделов, и навязывать им общий скелет — верный способ
# получить те самые шаблонные швы, которые пакет потом ловит.
# Свой шаблон подставляется через --brief.
DEFAULT_BRIEF = N_("---\ntitle: \"\"\ndescription: \"\"\nkeyword: {keyword_yaml}\nstatus: draft\n---\n\n<!-- БРИФ ДЛЯ АГЕНТА. Удали этот блок, когда страница написана.\n\nКлюч: {keyword}\nДанные строки:\n{variables}\n\nТребования:\n  * title {title_min}–{title_max} символов, содержит ключ,\n    не совпадает с другими страницами;\n  * description {desc_min}–{desc_max} символов, без повтора title;\n  * не меньше {min_words} слов осмысленного текста;\n  * первый абзац — прямой ответ на запрос, 40–320 символов, без разгона\n    вроде «в этой статье мы рассмотрим»: именно его цитируют ИИ-поиск\n    и блок быстрых ответов;\n  * структура — под данные строки и под то, что человеку нужно решить\n    на этой странице. НЕ переноси одни и те же разделы со страницы на страницу:\n    одинаковый скелет заголовков читается как штамповка;\n  * минимум {min_links} ссылки на соседние страницы этого раздела,\n    анкоры описательные — иначе страница останется сиротой;\n  * ничего не выдумывать. Каждое число должно быть в данных строки.\n    Если данных нет, раздел не пишем.\n-->\n")

_BAD_SEGMENT = re.compile(r"[\\/:*?\"<>|\x00-\x1f]")


def _path_segment(value: str) -> str:
    """
    Значение колонки, пригодное как часть пути. Готовый slug из датасета
    остаётся как есть — раньше он повторно прогонялся через slugify,
    и `avto/kran` превращался в `avto-kran`, а иероглифический — в хеш.
    """
    value = _BAD_SEGMENT.sub("-", str(value or "")).strip().strip(".")
    value = re.sub(r"\.\.+", ".", value)
    return value


def _yaml_value(value: str) -> str:
    """Значение фронтматтера, которое не сломает YAML любого генератора."""
    text = re.sub(r"\s+", " ", str(value or "")).strip()
    return '"' + text.replace("\\", "\\\\").replace('"', '\\"') + '"'


def _brief_value(value: str) -> str:
    """
    Значение внутри HTML-комментария: `-->` и `--!>` в данных закрывают
    комментарий — оба по спецификации HTML.
    """
    return re.sub(r"--(!?)>", r"-- \1>", re.sub(r"\s+", " ", str(value or ""))).strip()


def check_pattern(pattern: str, fields: list) -> None:
    """Проверяет шаблон пути до записи, а не на первой же строке."""
    names = set()
    try:
        for literal, name, spec, conv in __import__("string").Formatter().parse(pattern):
            if name:
                names.add(name.split(".")[0].split("[")[0])
    except ValueError as exc:
        raise SourceError(
            tr("--pattern «{a0}»: {a1}. Фигурные скобки должны быть парными, а внутри них — имя колонки.", a0=pattern, a1=exc))
    known = set(fields) | {"slug", "keyword"}
    unknown = sorted(names - known)
    if unknown:
        raise SourceError(
            tr("--pattern «{a0}»: колонок ", a0=pattern) + ", ".join(unknown) + tr(" в датасете нет.\n    Доступны: ") + ", ".join(sorted(known)))


def write_tasks(audit: dict, out_dir: str, keyword_field: str,
                path_pattern: str = "{slug}/index.md",
                brief: str = "",
                min_words: int = 350, min_links: int = 3,
                title_min: int = 20, title_max: int = 65,
                desc_min: int = 70, desc_max: int = 165) -> dict:
    """Раскладывает заготовки с брифом. Существующие файлы не трогает."""
    # Бриф переводится здесь, а не при импорте: язык известен только к моменту
    # запуска команды. Раньше константа с `tr()` на уровне модуля замерзала
    # на языке, определённом до разбора `--lang`.
    brief = brief or tr(DEFAULT_BRIEF)
    written, skipped, failed = [], [], []
    planned = {}
    slug_opts = slug_options()
    root = os.path.abspath(out_dir)
    for i, key, slug, row in audit["keep"]:
        fields = {k: _path_segment(v) for k, v in row.items()}
        # Собственная колонка `slug` в датасете важнее нашей: человек завёл её
        # ровно затем, чтобы задать адреса самому. Раньше она молча
        # перезаписывалась, и продуманная структура URL исчезала без следа.
        # Разбор уже кладёт её значение в `slug`.
        fields["slug"] = slug
        if not (row.get("keyword") or "").strip() or keyword_field != "keyword":
            fields["keyword"] = slugify(key, **slug_opts)
        try:
            rel = path_pattern.format(**fields)
        except (KeyError, IndexError, ValueError) as exc:
            failed.append({"keyword": key, "reason": tr("шаблон пути: {a0}", a0=exc)})
            continue
        # Пустая колонка в шаблоне даёт `/файл.md` или `a//b.md`. Раньше ведущий
        # слеш делал путь абсолютным, каталог назначения отбрасывался, и файлы
        # уезжали в корень файловой системы — при бодром «создано N в out».
        if not rel.strip() or rel.startswith(("/", "\\")) or "//" in rel.replace("\\", "/") \
                or rel.endswith(("/", "\\")):
            failed.append({"keyword": key,
                           "reason": tr("в шаблоне пути пустое значение колонки — заполни её или убери из --pattern")})
            continue
        path = os.path.abspath(os.path.join(root, rel))
        # Пустое значение колонки или `..` в шаблоне раньше уводили запись
        # за пределы каталога — вплоть до корня файловой системы.
        if os.path.commonpath([root, path]) != root:
            failed.append({"keyword": key,
                           "reason": tr("шаблон уводит файл за пределы --out-dir")})
            continue
        # Две строки датасета с одним адресом (одинаковый собственный slug,
        # шаблон без различающей колонки). Раньше вторая молча считалась
        # «файл уже есть», хотя файл только что записала первая.
        if path in planned:
            failed.append({"keyword": key,
                           "reason": tr("тот же путь, что у «{a0}»: поправь slug в датасете "
                                        "или --pattern", a0=planned[path])})
            continue
        planned[path] = key
        if os.path.exists(path):
            skipped.append(path)
            continue
        os.makedirs(os.path.dirname(path) or root, exist_ok=True)
        variables = "\n".join(f"  {_brief_value(k)}: {_brief_value(v)}" for k, v in row.items()
                              if k != keyword_field and (v or "").strip())
        try:
            body = brief.format(
                keyword=_brief_value(key).replace('"', "'"),
                keyword_yaml=_yaml_value(key),
                variables=variables or tr("  (нет)"),
                min_words=min_words, min_links=min_links,
                title_min=title_min, title_max=title_max,
                desc_min=desc_min, desc_max=desc_max)
        except (KeyError, IndexError, ValueError) as exc:
            raise SourceError(
                tr("--brief: в шаблоне есть подстановка {a0}, которой пакет не знает.\n    Доступны: keyword, keyword_yaml, variables, min_words, min_links, title_min, title_max, desc_min, desc_max.\n    Если нужны фигурные скобки как текст — удвой их: {{{{ и }}}}.", a0=exc))
        with open(path, "w", encoding="utf-8") as fh:
            fh.write(body)
        written.append(path)
    return {"written": written, "skipped": skipped, "failed": failed}
