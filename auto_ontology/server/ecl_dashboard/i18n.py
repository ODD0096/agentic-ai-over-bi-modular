"""Arabic for ECL Narrator: a stored English -> Arabic dictionary for every text the app shows.

The browser's Arabic layer (frontend/components/i18n/ArabicLayer.tsx) sends each English text it
meets as a template: numbers replaced by {0}, {1} … so one entry serves every figure. Known texts
come from the store (curated seed entries first, then earlier translations); unknown ones are
translated by Claude with an IFRS 9 glossary, checked (every placeholder kept) and stored.

Questions typed in Arabic go the other way: translated to English for the SQL agent (its retrieval
index is English), with the pair stored so the conversation shows the person's own words.

Organisation boundary (security review of 11 Nov 2026, S1; roadmap spec 0.1)
---------------------------------------------------------------------------
Every route needs a signed-in person with an organisation (``tenancy.require``). Stored translations carry the
organisation they were made for (``tenant_id``) and are read and written for the caller's organisation only; rows
from before the boundary have no organisation and are never served. The curated SEED is served from code to every
organisation. The dictionary is for interface words: a text longer than ``MAX_TEXT`` characters or with a run of
four or more digits is refused (not translated, not stored), so content that slips past the browser's
``data-no-translate`` marks never reaches the table.
"""

from __future__ import annotations

import json
import re
import threading
from typing import Any

from fastapi import APIRouter, HTTPException, Request
from fastapi.concurrency import run_in_threadpool
from langchain_core.messages import HumanMessage, SystemMessage
from pydantic import BaseModel, Field

from auto_ontology.utils.llm_invoke import get_llm_client, invoke_with_structured_output

from auto_ontology.server import tenancy

from . import store

router = APIRouter()
_lock = threading.Lock()
_ready = False

GLOSSARY = """IFRS 9 and banking terms (use exactly):
ECL / expected credit loss = الخسائر الائتمانية المتوقعة ; ECL allowance = مخصص الخسائر الائتمانية المتوقعة
Exposure at default (EAD) = التعرض عند التعثر ; exposure = التعرض ; outstanding (balance) = الرصيد القائم
Probability of default (PD) = احتمال التعثر ; Loss given default (LGD) = الخسارة عند التعثر
Stage 1/2/3 = المرحلة ١/٢/٣ ; stage migration = انتقال بين المراحل ; cure rate = معدل التعافي
coverage (ratio) = نسبة التغطية ; credit-impaired = منخفضة القيمة الائتمانية ; significant increase in credit risk = زيادة جوهرية في مخاطر الائتمان
portfolio = المحفظة ; segment = القطاع ; product = المنتج ; sector = قطاع النشاط ; region = المنطقة ; country = الدولة
movement = الحركة ; baseline = خط الأساس ; risk level = مستوى المخاطر ; days past due = أيام التأخر
Wholesale = الشركات الكبرى ; SME = المنشآت الصغيرة والمتوسطة ; Retail = الأفراد
Corporate Term Loan = قرض لأجل للشركات ; Trade Finance = تمويل التجارة ; Project Finance = تمويل المشاريع ;
SME Working Capital = رأس المال العامل للمنشآت الصغيرة والمتوسطة ; Residential Mortgage = تمويل عقاري سكني ;
Personal Loan = قرض شخصي ; Credit Card = بطاقة ائتمان ; Auto Loan = تمويل سيارات
GCC = دول مجلس التعاون الخليجي ; Levant = بلاد الشام ; North Africa = شمال أفريقيا
MoM = شهري ; QTD = منذ بداية الربع ; YTD = منذ بداية السنة
Sahra Gulf Bank = بنك صحراء الخليج ; ECL Narrator = راوي الخسائر الائتمانية"""

# Curated entries for the app's own words (templates use {0} for figures).
SEED: dict[str, str] = {
    "ECL Narrator": "راوي الخسائر الائتمانية",
    "Dashboard": "لوحة المعلومات",
    "Chat": "المحادثة",
    "Data": "البيانات",
    "Discovery": "الاستكشاف",
    "Tests": "الاختبارات",
    "Terms": "المصطلحات",
    "Analysis": "التحليل",
    "Exploration": "الاستعراض",
    "Analytics": "الإحصاءات",
    "Settings": "الإعدادات",
    "Search ECL Narrator": "البحث في راوي الخسائر الائتمانية",
    "ECL overview": "نظرة عامة على الخسائر الائتمانية",
    "ECL risk": "مخاطر الخسائر الائتمانية",
    "Sahra Gulf Bank": "بنك صحراء الخليج",
    "All regions": "جميع المناطق",
    "All products": "جميع المنتجات",
    "MoM": "شهري",
    "QTD": "منذ بداية الربع",
    "YTD": "منذ بداية السنة",
    "ECL": "الخسائر الائتمانية المتوقعة",
    "ECL movement": "حركة الخسائر الائتمانية المتوقعة",
    "Stage 2 share": "حصة المرحلة ٢",
    "Stage 3 share": "حصة المرحلة ٣",
    "New stage 2/3": "حسابات جديدة في المرحلتين ٢ و٣",
    "Cure rate": "معدل التعافي",
    "of outstanding": "من الرصيد القائم",
    "stage 2 → 1": "من المرحلة ٢ إلى ١",
    "coverage {0}": "التغطية {0}",
    "{0} of {1} accounts": "{0} من {1} حساب",
    "{0} into stage 3": "{0} إلى المرحلة ٣",
    "Exposure by stage": "التعرض حسب المرحلة",
    "Outstanding per IFRS 9 stage · change in the period": "الرصيد القائم حسب مراحل المعيار الدولي ٩ · التغير خلال الفترة",
    "High risk products": "المنتجات عالية المخاطر",
    "Accounts in stage 2 and 3 · change in the period": "الحسابات في المرحلتين ٢ و٣ · التغير خلال الفترة",
    "ECL by country": "الخسائر الائتمانية المتوقعة حسب الدولة",
    "ECL allowance · change in the period": "مخصص الخسائر الائتمانية · التغير خلال الفترة",
    "Sector distribution": "التوزيع حسب قطاع النشاط",
    "Share of ECL · change in the period": "حصة الخسائر الائتمانية · التغير خلال الفترة",
    "Stage migrations": "الانتقال بين المراحل",
    "Largest stage 2/3 exposures": "أكبر التعرضات في المرحلتين ٢ و٣",
    "Exposure at default · ECL in bold · stage moves in the period": "التعرض عند التعثر · الخسائر الائتمانية بخط عريض · تغيرات المراحل خلال الفترة",
    "✦ Analyse": "✦ تحليل",
    "Stage 1": "المرحلة ١",
    "Stage 2": "المرحلة ٢",
    "Stage 3": "المرحلة ٣",
    "Into stage 2+": "إلى المرحلة ٢ وما بعدها",
    "Into stage 3": "إلى المرحلة ٣",
    "Needs Improvement": "بحاجة إلى تحسين",
    "Adequate": "كافية",
    "Weak": "ضعيفة",
    "Critical": "حرجة",
    "High": "مرتفعة",
    "Medium": "متوسطة",
    "Low": "منخفضة",
    "Risk {0}": "المخاطر {0}",
    "Risk Critical": "المخاطر حرجة",
    "Risk High": "المخاطر مرتفعة",
    "Risk level": "مستوى المخاطر",
    "Coverage band": "نطاق التغطية",
    "Why is this flagged?": "لماذا تم التنبيه؟",
    "AI Insights": "رؤى الذكاء الاصطناعي",
    "Modern Standard Arabic": "العربية الفصحى",
    "Emirati Arabic": "اللهجة الإماراتية",
    "Saudi Arabic": "اللهجة السعودية",
    "Qatari Arabic": "اللهجة القطرية",
    "Kuwaiti Arabic": "اللهجة الكويتية",
    "Egyptian Arabic": "اللهجة المصرية",
    "Levantine Arabic": "اللهجة الشامية",
    "Moroccan Arabic (Darija)": "الدارجة المغربية",
    "Dialect": "اللهجة",
    "Voice": "الصوت",
    "Plugins": "الإضافات",
    "Connected": "متصل",
    "Not connected": "غير متصل",
    "Needs setup": "يحتاج إلى إعداد",
    "Disconnect": "فصل",
    "Reconnect": "إعادة الربط",
    "App registration": "تسجيل التطبيق",
    "Databases": "قواعد البيانات",
    "Personalization": "التخصيص",
    "Your dots": "نقاطك",
    "About you": "عنك",
    "Chat answers": "إجابات المحادثة",
    "Memory": "الذاكرة",
    "Personality": "الشخصية",
    "Custom instructions": "تعليمات مخصصة",
    "Remembered:": "تم التذكر:",
    "Remember this?": "هل أتذكر هذا؟",
    "Bar chart chosen based on your preference.": "تم اختيار مخطط شريطي بناءً على تفضيلك.",
    "Line chart chosen based on your preference.": "تم اختيار مخطط خطي بناءً على تفضيلك.",
    "Donut chart chosen based on your preference.": "تم اختيار مخطط دائري بناءً على تفضيلك.",
    "Table chosen based on your preference.": "تم اختيار جدول بناءً على تفضيلك.",
    "PowerPoint report": "تقرير باوربوينت",
    "Recommended actions": "الإجراءات الموصى بها",
    "Refresh analysis": "تحديث التحليل",
    "View evidence": "عرض الأدلة",
    "Hide evidence": "إخفاء الأدلة",
    "Evidence": "الأدلة",
    "Source": "المصدر",
    "How it is calculated": "طريقة الحساب",
    "Movement": "الحركة",
    "Coverage": "التغطية",
    "Outstanding": "الرصيد القائم",
    "Accounts": "الحسابات",
    "Share": "الحصة",
    "Change in period": "التغير خلال الفترة",
    "Actual ECL": "الخسائر الائتمانية الفعلية",
    "Baseline ECL": "الخسائر الائتمانية وفق خط الأساس",
    "Ask your ECL data": "اسأل بيانات الخسائر الائتمانية",
    "Ask about your ECL portfolio…": "اسأل عن محفظة الخسائر الائتمانية…",
    "ECL analyst": "محلل الخسائر الائتمانية",
    "Show SQL": "عرض SQL",
    "Follow-up questions": "أسئلة متابعة",
    "Try asking": "جرّب أن تسأل",
    "New Chat": "محادثة جديدة",
    "Proactive insights · from the dashboard analyses": "رؤى استباقية · من تحليلات لوحة المعلومات",
    "Open analysis →": "فتح التحليل ←",
    "Change this dashboard with AI, e.g. “add the ECL trend and put the table in a tab”": "عدّل لوحة المعلومات بالذكاء الاصطناعي، مثلاً «أضف اتجاه الخسائر وضع الجدول في تبويب»",
    "Apply": "تطبيق",
    "↻ Recompose": "↻ إعادة التصميم",
    "Delete": "حذف",
    "Compose live": "تصميم مباشر",
    "What should it show?": "ماذا يجب أن تعرض؟",
    "Cancel": "إلغاء",
    "Click a bar to explore": "انقر على عمود للاستكشاف",
    "Click a slice to explore": "انقر على جزء للاستكشاف",
    "Click a row to explore": "انقر على صف للاستكشاف",
    "Run all": "تشغيل الكل",
    "▶ Run all": "▶ تشغيل الكل",
    "▶ Run": "▶ تشغيل",
    "+ New test": "+ اختبار جديد",
    "Edit": "تعديل",
    "pass": "ناجح",
    "fail": "فاشل",
    "error": "خطأ",
    "Chat question": "سؤال محادثة",
    "Tile analysis": "تحليل بطاقة",
    "Dashboard KPI": "مؤشر لوحة المعلومات",
}

# ---------------------------------------------------------------- store


MAX_TEXT = 120
_DIGIT_RUN = re.compile(r"\d{4,}")


def acceptable(text: str) -> bool:
    """An interface word or phrase, not content: at most MAX_TEXT characters and no run of four or more digits."""
    return len(text) <= MAX_TEXT and not _DIGIT_RUN.search(text)


def _ensure() -> None:
    global _ready
    if _ready:
        return
    with _lock:
        if _ready:
            return
        store._ensure()
        store._q("""
            CREATE TABLE IF NOT EXISTS translation (
                src text NOT NULL,
                ar text NOT NULL,
                origin text NOT NULL DEFAULT 'ai',
                created_at timestamptz NOT NULL DEFAULT now()
            )""")
        # additive: the organisation a translation was made for. Rows from before have none and are never read.
        # The old key (src alone) would let one organisation's text block another's, so it becomes
        # (tenant_id, src); no row is changed.
        store._q("ALTER TABLE translation ADD COLUMN IF NOT EXISTS tenant_id text")
        store._q("ALTER TABLE translation DROP CONSTRAINT IF EXISTS translation_pkey")
        store._q("CREATE UNIQUE INDEX IF NOT EXISTS translation_tenant_src ON translation (tenant_id, src) "
                 "WHERE tenant_id IS NOT NULL")
        store._q("""CREATE TABLE IF NOT EXISTS dialect_text (
                        dialect text NOT NULL, gender text NOT NULL, src text NOT NULL, out text NOT NULL,
                        created_at timestamptz NOT NULL DEFAULT now())""")
        store._q("ALTER TABLE dialect_text ADD COLUMN IF NOT EXISTS tenant_id text")
        store._q("ALTER TABLE dialect_text DROP CONSTRAINT IF EXISTS dialect_text_pkey")
        store._q("CREATE UNIQUE INDEX IF NOT EXISTS dialect_text_tenant_key ON dialect_text "
                 "(tenant_id, dialect, gender, src) WHERE tenant_id IS NOT NULL")
        _ready = True


def dictionary(tenant_id: str) -> dict[str, str]:
    """The curated words, then what was translated for this organisation (a person's own words win)."""
    _ensure()
    out = dict(SEED)
    rows = store._q("SELECT src, ar, origin FROM translation WHERE tenant_id = %s", (tenant_id,))
    for r in sorted(rows, key=lambda r: r["origin"] == "user"):
        if r["src"] not in SEED or r["origin"] == "user":
            out[r["src"]] = r["ar"]
    return out


def _save(tenant_id: str, pairs: dict[str, str], origin: str = "ai") -> None:
    for k, v in pairs.items():
        store._q("INSERT INTO translation (tenant_id, src, ar, origin) VALUES (%s, %s, %s, %s) "
                 "ON CONFLICT (tenant_id, src) WHERE tenant_id IS NOT NULL DO NOTHING", (tenant_id, k, v, origin))


# ---------------------------------------------------------------- translating


class Batch(BaseModel):
    translations: list[str] = Field(description="The Arabic translations, one per input text, in the same order")


SYSTEM = f"""You translate the user interface and content of a bank's IFRS 9 credit-risk application from
English into Modern Standard Arabic, as a Gulf bank's finance team would write it.
Rules:
- Keep every placeholder such as {{0}} or {{1}} exactly, once each.
- Keep identifiers unchanged: account ids (SGB-00143), SQL, table and column names (ecl_snapshot, snapshot_date), file names, codes in capitals (AE, SA).
- Translate company names meaningfully where they are descriptive (e.g. "Noor Industries" -> "نور للصناعات", "Sahel Logistics LLC" -> "الساحل للخدمات اللوجستية ذ.م.م"), and person names by transliteration.
- Short labels stay short; keep punctuation and symbols (→, ·, ✦, $, %).
- Return only the translations, in the same order.
{GLOSSARY}"""


def _valid(src: str, ar: str) -> bool:
    ph = sorted(re.findall(r"\{\d+\}", src))
    return bool(ar.strip()) and sorted(re.findall(r"\{\d+\}", ar)) == ph


def translate(tenant_id: str, texts: list[str], *, strict: bool = True) -> dict[str, str]:
    """Arabic for each text: curated, or stored for this organisation, otherwise translated by Claude, checked and
    stored for this organisation. ``strict`` (what the browser sends) refuses texts that are not interface words
    (``acceptable``); the server's own deck text passes ``strict=False``."""
    _ensure()
    texts = list(dict.fromkeys(t for t in texts if t and t.strip() and (acceptable(t) or not strict)))[:400]
    known = {t: SEED[t] for t in texts if t in SEED}
    rest = [t for t in texts if t not in known]
    if rest:
        known.update({r["src"]: r["ar"] for r in store._q(
            "SELECT src, ar FROM translation WHERE tenant_id = %s AND src = ANY(%s)", (tenant_id, rest))})
    todo = [t for t in texts if t not in known]
    if not todo:
        return {t: known[t] for t in texts if t in known}
    llm = get_llm_client(model=str(getattr(get_llm_client(), "model_name", "")) + "-fast", max_tokens=8192)
    for i in range(0, len(todo), 30):
        chunk = todo[i:i + 30]
        out = invoke_with_structured_output(llm, [
            SystemMessage(content=SYSTEM),
            HumanMessage(content="Translate these texts (a JSON array):\n" + json.dumps(chunk, ensure_ascii=False)),
        ], Batch)
        if not out or len(out.translations) != len(chunk):
            continue
        got = {s: a for s, a in zip(chunk, out.translations) if _valid(s, a)}
        _save(tenant_id, got)
        known.update(got)
    return {t: known[t] for t in texts if t in known}


class ToEnglish(BaseModel):
    english: str = Field(description="The question in English, with the same meaning and the same figures and dates")


def to_english(tenant_id: str, text: str) -> str:
    llm = get_llm_client(model=str(getattr(get_llm_client(), "model_name", "")) + "-fast", max_tokens=1024)
    out = invoke_with_structured_output(llm, [
        SystemMessage(content="Translate a bank user's question about their IFRS 9 ECL data from Arabic into clear English. "
                      "Keep figures, dates, names and ids. Use these terms:\n" + GLOSSARY),
        HumanMessage(content=text),
    ], ToEnglish)
    english = (out.english if out else "").strip() or text
    # the conversation shows the person's own words for the English question sent to the agent
    _ensure()
    store._q("INSERT INTO translation (tenant_id, src, ar, origin) VALUES (%s, %s, %s, 'user') "
             "ON CONFLICT (tenant_id, src) WHERE tenant_id IS NOT NULL DO UPDATE SET ar = EXCLUDED.ar, origin = 'user'",
             (tenant_id, english, text))
    return english


# ---------------------------------------------------------------- routes


class TranslateRequest(BaseModel):
    texts: list[str]


class QuestionRequest(BaseModel):
    text: str


async def _tenant_id(request: Request) -> str:
    """The caller's organisation, or 401 without a signed-in person and 403 without an organisation."""
    if not (request.headers.get(tenancy.USER_HEADER) or "").strip():
        raise HTTPException(401, "Sign in first.")
    return (await run_in_threadpool(tenancy.require, request)).tenant_id


@router.get("/i18n/dict")
async def get_dict(request: Request) -> dict[str, Any]:
    tenant_id = await _tenant_id(request)
    return {"entries": await run_in_threadpool(dictionary, tenant_id)}


@router.post("/i18n/translate")
async def post_translate(req: TranslateRequest, request: Request) -> dict[str, Any]:
    tenant_id = await _tenant_id(request)
    refused = sum(1 for t in req.texts if t and t.strip() and not acceptable(t))
    return {"entries": await run_in_threadpool(translate, tenant_id, req.texts), "refused": refused}


@router.post("/i18n/to-english")
async def post_to_english(req: QuestionRequest, request: Request) -> dict[str, Any]:
    tenant_id = await _tenant_id(request)
    return {"english": await run_in_threadpool(to_english, tenant_id, req.text)}


# ---------------------------------------------------------------- spoken dialect (voice mode)

DIALECTS = {
    "ae": "Emirati Arabic (Gulf)", "sa": "Saudi Arabic (Najdi, as spoken in Riyadh)", "qa": "Qatari Arabic (Gulf)",
    "kw": "Kuwaiti Arabic (Gulf)", "eg": "Egyptian Arabic (Cairene)", "levant": "Levantine Arabic (Jordanian)",
    "ma": "Moroccan Arabic (Darija)",
}
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


class Spoken(BaseModel):
    lines: list[str] = Field(description="Each text as spoken in the dialect, one per input text, in the same order")


def _same_figures(src: str, out: str) -> bool:
    """A rewrite keeps every figure: the same numbers, in any order."""
    return bool(out.strip()) and sorted(_NUM.findall(src)) == sorted(_NUM.findall(out))


def to_dialect(tenant_id: str, texts: list[str], dialect: str, gender: str = "male") -> dict[str, str]:
    """Arabic text as the agent says it in its dialect (voice only; the written answer stays standard
    Arabic). Figures stay exactly; a rewrite that changes one is not used. Stored per dialect and voice."""
    if dialect not in DIALECTS:
        return {}
    _ensure()
    gender = "female" if gender == "female" else "male"
    texts = list(dict.fromkeys(t for t in texts if t and t.strip()))[:40]
    known = {r["src"]: r["out"] for r in store._q(
        "SELECT src, out FROM dialect_text WHERE tenant_id=%s AND dialect=%s AND gender=%s AND src = ANY(%s)",
        (tenant_id, dialect, gender, texts))}
    todo = [t for t in texts if t not in known]
    if todo:
        llm = get_llm_client(model=str(getattr(get_llm_client(), "model_name", "")) + "-fast", max_tokens=4096)
        system = (f"You turn written Arabic into how a {gender} credit-risk analyst at a bank says it out loud to a colleague "
                  f"in {DIALECTS[dialect]}. Natural, warm and professional; short spoken sentences. Keep every figure "
                  "(digits, decimals, %), name, and term such as ECL, IFRS 9 or Stage 2 exactly as written. Do not add or "
                  "drop information. Write in Arabic script. Return only the spoken lines, in the same order.")
        out = invoke_with_structured_output(llm, [SystemMessage(content=system),
                                                  HumanMessage(content=json.dumps(todo, ensure_ascii=False))], Spoken)
        if out and len(out.lines) == len(todo):
            for s, o in zip(todo, out.lines):
                if _same_figures(s, o):
                    known[s] = o.strip()
                    store._q("INSERT INTO dialect_text (tenant_id, dialect, gender, src, out) VALUES (%s,%s,%s,%s,%s) "
                             "ON CONFLICT (tenant_id, dialect, gender, src) WHERE tenant_id IS NOT NULL DO NOTHING",
                             (tenant_id, dialect, gender, s, o.strip()))
    return {t: known[t] for t in texts if t in known}


class DialectRequest(BaseModel):
    texts: list[str]
    dialect: str
    gender: str = "male"


@router.post("/i18n/dialect")
async def post_dialect(req: DialectRequest, request: Request) -> dict[str, Any]:
    tenant_id = await _tenant_id(request)
    return {"entries": await run_in_threadpool(to_dialect, tenant_id, req.texts, req.dialect, req.gender)}
