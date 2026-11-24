"""Is the user's chat message a question about the organisation's data? Deterministic (ADR-14, spec 1.1).

The product owner's rule: text-to-SQL is used only when the user sends a chat prompt about the database. This module
decides the "about the database" half from the user's own words, on the server, before any model runs; the gateway
enforces the "user sent a chat prompt" half (``Invocation.origin``).

It is deliberately conservative and explainable. A message counts as a data question when it

* names the data itself (database, table, query, SQL, dataset, rows …), or asks for data, figures or a list
  without being about a document, policy or clause, or
* asks for an aggregate or a list (how many, total, average, top 10, per month, trend, compare, show me … ), or
* names something of **the organisation's own vocabulary** (``harness.vocabulary``: its registered metrics and their
  synonyms, terms, attributes, table and column names, and dimension values such as field names, products and
  regions) together with a question form, a period, a comparison, an aggregation word or a split by one of its
  dimensions ("What was oil production last month?", "Why did ECL increase?", "production by field in Q3",
  "LTIF this year"), or
* asks for the value of a generic finance measure (revenue, cost, EBITDA, exposure …) with a value cue (what was/is,
  a period, a year, a quarter) or a comparison.

English, Dutch, French and Arabic cue words; the text is Unicode-normalised first (case, accents, Arabic letter
forms, tatweel, Arabic-Indic digits).

It never counts: greetings and small talk, questions about the app itself, formatting requests ("put it in a
table"), requests to explain or define something without a period or a figure, and messages about a document,
policy, clause, process or its pages unless they name the database itself (database, query, SQL, dataset,
warehouse). Document cues win over figure words. When in doubt the answer is no — the user can mark the turn as a
data question explicitly in the UI (``basis = explicit``), which the gateway accepts as well.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from auto_ontology.harness.vocabulary import Vocabulary


def _norm(text: str) -> str:
    text = unicodedata.normalize("NFKD", text or "").translate(_ARABIC_DIGITS)
    text = "".join(c for c in text if not unicodedata.combining(c))
    text = text.replace("\u0640", "").replace("ى", "ي").replace("ة", "ه").replace("؟", "?").replace("،", ",")
    return " " + re.sub(r"\s+", " ", text.casefold()) + " "


_ARABIC_DIGITS = str.maketrans("٠١٢٣٤٥٦٧٨٩۰۱۲۳۴۵۶۷۸۹", "01234567890123456789")


def _rx(words: list[str]) -> re.Pattern[str]:
    return re.compile(r"(?<![a-z0-9])(?:" + "|".join(words) + r")(?![a-z0-9])")


# The data itself.
_DATA = _rx(
    [
        r"database",
        r"databank",
        r"db",
        r"datawarehouse",
        r"data ?warehouse",
        r"warehouse",
        r"queries",
        r"query",
        r"sql",
        r"dataset",
    ]
)
# Weaker cues: they count only when the message is not about a document, policy or clause.
_WEAK = _rx(
    [
        r"tabel(?:len)?",
        r"tables?",
        r"kolom(?:men)?",
        r"columns?",
        r"rij(?:en)?",
        r"rows?",
        r"records?",
        r"data",
        r"gegevens",
        r"cijfers",
        r"figures",
        r"numbers",
        r"lijst",
        r"list",
        r"overzicht",
        r"show me",
        r"laat (?:me |mij )?(?:zien|\w+ zien)",
        r"toon",
        r"geef (?:me |mij )?(?:de|het|een|alle)",
        r"give me (?:the|a|all)",
    ]
)
_DOC = _rx(
    [
        r"polic(?:y|ies)",
        r"beleid",
        r"richtlijn(?:en)?",
        r"procedures?",
        r"contract(?:en|s)?",
        r"overeenkomst",
        r"clauses?",
        r"clausule",
        r"artikel",
        r"documents?",
        r"documenten",
        r"memo",
        r"handboek",
        r"manual",
        r"retention",
        r"privacy",
        r"gdpr",
        r"avg-?wet",
        r"process(?:es)?",
        r"proces(?:sen)?",
        r"pagina'?s?",
        r"pages?",
        r"slides?",
        # named documents and what they say (browser test of 6fb2f3be, P1): these win over figure words
        r"standards?",
        r"standaard",
        r"norm",
        r"registers?",
        r"register",
        r"according to",
        r"volgens (?:ons|onze|het|de|deze|dit)",
        r"as per (?:our|the)",
        r"drafts?",
        r"concept(?:begroting)?",
        r"proposals?",
        r"propose[sd]?",
        r"voorstel(?:len)?",
        r"handbook",
        r"sops?",
        r"flash",
        r"bulletins?",
        r"newsletter",
        r"notulen",
        r"guidelines?",
        r"terms and conditions",
        r"reports? says?",
        r"(?:says|stated|states) (?:in|about)",
    ]
)
# Business records an ERP calls documents ("procurement documents", "inkoopdocumenten") are rows, not texts (D26 of the
# Chief of Staff test, 19 Nov 2026: "How many procurement documents are flagged as duplicates?").
_RECORD_DOCS = re.compile(
    r"(?<![a-z0-9])(?:(?:procurement|purchase|purchasing|commitment|accounting|source|billing|sales|shipping|delivery|"
    r"inkoop|boekhoud|verkoop)[- ]?documents?|inkoopdocumenten|verkoopdocumenten|boekingsdocumenten)(?![a-z0-9])"
)
# What a document does, not a row: "What does SOP-12 say about the budget?" stays a question about a document.
_DOC_VERB = re.compile(
    r"(?<![a-z0-9])(?:says?|state[sd]?|describes?|requires?|allows?|permits?|defines?|zegt|staat|beschrijft|vereist)"
    r"(?![a-z0-9])"
)
# A code read as a source ("the limit in FIN-12", "according to HR-POL-07", "volgens AP-07"): a document reference.
_IN_DOC = re.compile(
    r"(?<![a-z0-9])(?:in|under|per|from|according to|volgens|onder|uit) [a-z]{2,5}(?:-[a-z0-9]{1,6}){1,3}(?![a-z0-9])"
)
# A document id ("ENG-STD-MNT-01", "AP-07", "FIN-12", "SA-2025-114"): letters, a dash, then letters or digits.
_DOC_ID = re.compile(r"(?<![a-z0-9])[a-z]{2,5}(?:-[a-z0-9]{1,6}){1,3}(?![a-z0-9])")
_DOC_ID_DIGIT = re.compile(r"\d")
# Formatting requests are not data questions ("put it in a table").
_FORMAT = re.compile(
    r"(?<![a-z0-9])(?:in|as|into) (?:a |the )?(?:table|bullet|list)|(?:in|als) (?:een )?(?:tabel|lijst|opsomming)"
)
# Aggregates, lists and comparisons.
_AGG = _rx(
    [
        r"hoeveel",
        r"how (?:many|much)",
        r"totaal",
        r"totale",
        r"totals?",
        r"som",
        r"sum",
        r"count",
        r"aantal",
        r"gemiddelde?",
        r"average",
        r"avg",
        r"mediaan",
        r"median",
        r"maximum",
        r"minimum",
        r"hoogste",
        r"laagste",
        r"highest",
        r"lowest",
        r"top ?\d+",
        r"grootste",
        r"kleinste",
        r"largest",
        r"smallest",
        r"per (?:maand|month|kwartaal|quarter|jaar|year|week|dag|day|regio|region|klant|customer|"
        r"product|segment|afdeling|department|cost ?cent(?:er|re)|kostenplaats|entiteit|entity)",
        r"trend",
        r"ontwikkeling",
        r"vergelijk(?:en)?",
        r"compare",
        r"versus",
        r"vs",
        r"breakdown",
        r"uitsplitsing",
        r"verdeling",
        r"which (?:customers|suppliers|products|accounts|loans|cost centres|cost centers|entities|months)",
        r"welke (?:klanten|leveranciers|producten|rekeningen|leningen|kostenplaatsen|entiteiten|maanden)",
    ]
)
# Rankings and superlatives count with a measure or a plural business entity ("which counterparties drive the most
# invoiced revenue", "the wells with the least uptime"); alone ("make the most of the app") they do not.
_SUPERLATIVE = _rx(
    [
        r"most",
        r"least",
        r"meeste",
        r"minste",
        r"biggest",
        r"rank(?:ed|ing)?",
        r"rangschik\w*",
        r"drives?",
        r"driving",
        r"drivers?",
        r"best",
        r"worst",
        r"beste",
        r"slechtste",
        r"slowest",
        r"fastest",
    ]
)
_ENTITY = _rx(
    [
        r"counterpart(?:y|ies)",
        r"customers?",
        r"clients?",
        r"klanten",
        r"suppliers?",
        r"vendors?",
        r"leveranciers",
        r"products?",
        r"producten",
        r"wells?",
        r"putten",
        r"assets?",
        r"facilit(?:y|ies)",
        r"sites?",
        r"regions?",
        r"regio'?s",
        r"categor(?:y|ies)",
        r"categorie(?:en)?",
        r"accounts?",
        r"loans?",
        r"leningen",
        r"borrowers?",
        r"segments?",
        r"invoices?",
        r"facturen",
        r"orders?",
        r"shipments?",
        r"cargoes",
        r"months?",
        r"maanden",
        r"quarters?",
        r"kwartalen",
    ]
)
# Asking what something means ("explain opex versus capex", "what is well uptime"): not a data question unless it
# names a period or a figure ("explain the revenue drop in Q3").
_DEFINE = re.compile(
    r"(?<![a-z0-9])(?:explain|define|definition|meaning|what does (?!(?:that|this|it|these|those) )\w+(?: \w+)? mean|"
    r"difference between|"
    r"leg uit|uitleg|definitie|betekenis|wat betekent|wat is het verschil|verschil tussen)(?![a-z0-9])"
)
_PERIOD = re.compile(
    r"(?<![a-z0-9])(?:q[1-4]|h[12]|ytd|mtd|qtd|fy|last (?:month|week|year|quarter)|this (?:month|week|year|quarter)|"
    r"vorige (?:maand|week|jaar|kwartaal)|deze (?:maand|week|jaar|kwartaal))(?![a-z0-9])"
)
# Breakdowns: "by counterparty", "per leverancier".
_BY = re.compile(
    r"(?<![a-z0-9])(?:by|per|naar) (?:counterpart(?:y|ies)|customer|client|klant|supplier|vendor|leverancier|product|"
    r"well|put|asset|facility|site|region|regio|category|categorie|account|segment|month|maand|quarter|kwartaal|"
    r"year|jaar|week|day|dag|stage|fase)(?![a-z0-9])"
)
# Measures a finance user asks the value of.
_MEASURE = _rx(
    [
        r"omzet",
        r"revenue",
        r"sales",
        r"verkopen",
        r"kosten",
        r"costs?",
        r"spend",
        r"uitgaven",
        r"ebitda",
        r"ebit",
        r"marge",
        r"margin",
        r"winst",
        r"profit",
        r"cash",
        r"kasstroom",
        r"cash ?flow",
        r"saldo",
        r"balance",
        r"exposure",
        r"ecl",
        r"pd",
        r"lgd",
        r"ead",
        r"volume",
        r"budget",
        r"forecast",
        r"prognose",
        r"actuals?",
        r"realisatie",
        r"variance",
        r"afwijking",
        r"headcount",
        r"fte",
        r"capex",
        r"opex",
        r"debiteuren",
        r"receivables",
        r"crediteuren",
        r"payables",
        r"voorraad",
        r"inventory",
        # rates, prices and volumes a finance user asks the value of (D15 of the Chief of Staff test, 19 Nov 2026)
        r"(?:exchange |fx |interest |usd ?(?:to|/) ?eur )?rates?",
        r"wisselkoers(?:en)?",
        r"koers(?:en)?",
        r"prices?",
        r"prijs",
        r"prijzen",
        r"production",
        r"productie",
        r"throughput",
    ]
)
_VALUE_CUE = re.compile(
    r"(?<![a-z0-9])(?:what (?:was|is|were|are)|wat (?:was|is|waren|zijn)|hoe hoog|how high|"
    r"q[1-4]|h[12]|ytd|mtd|qtd|fy ?\d{2,4}|20\d\d|19\d\d|"
    r"vorige (?:maand|week|jaar|kwartaal)|last (?:month|week|year|quarter)|"
    r"deze (?:maand|week|jaar|kwartaal)|this (?:month|week|year|quarter))(?![a-z0-9])"
)
# Month names count only next to a year ("April 2026", "mei 2025"): "costs may rise" is not a period.
_MONTH_YEAR = re.compile(
    r"(?<![a-z0-9])(?:januari|februari|maart|april|mei|juni|juli|augustus|september|oktober|november|december|"
    r"january|february|march|may|june|july|august|october|jan|feb|mar|apr|jun|jul|aug|sep|sept|oct|okt|nov|dec)"
    r" (?:20|19)\d\d(?![0-9])"
)


# --------------------------------------------------------------------------- French and Arabic, and the new cue groups
# Matched on the normalised text: accents and Arabic hamza forms are folded (أ إ آ → ا, ة → ه, ى → ي), so the patterns
# are written folded. Arabic words take their article and attached prepositions (والإيرادات): Arabic patterns are
# matched inside words.

_DATA_FR_AR = re.compile(r"base de donnees|requete sql|قاعده البيانات|قواعد البيانات|استعلام")
_DOC_FR_AR = re.compile(
    r"(?<![a-z0-9])(?:politique|contrat|procedure|note de service|manuel|reglement|clause)s?(?![a-z0-9])|"
    r"سياس|عقد|العقود|وثيق|مستند|اجراء|مذكر|دليل|لائح|بند|نشره|مسود|اقتراح|تعميم"
)
_DEFINE_FR_AR = re.compile(
    r"(?<![a-z0-9])(?:expliqu\w*|definition|que signifie|que veut dire|difference entre|comment (?:est|sont) calcule\w*)(?![a-z0-9])|"
    r"اشرح|ما معني|ماذا يعني|تعريف|الفرق بين|كيف يتم حساب|كيف تحسب"
)
# "how is X calculated / defined" (EN, NL): a definition, unless a period or a figure is named
_DEFINE_HOW = re.compile(
    r"(?<![a-z0-9])(?:how (?:is|are|do (?:we|you)) (?:\w+ ){1,5}(?:calculated|computed|defined|measured|worked out)|"
    r"hoe (?:wordt|worden) (?:\w+ ){1,5}(?:berekend|gedefinieerd|gemeten))(?![a-z0-9])"
)
# questions about the app itself and small talk: never data, whatever else they name
_APP = re.compile(
    r"(?<![a-z0-9])(?:(?:this|the|deze|die|de) app|l'application|cette application|"
    r"how (?:do|can) i (?:create|make|add|change|use|set|save|export|share|log|sign|delete|rename|pin)|"
    r"hoe (?:maak|kan|gebruik|zet|deel) ik|comment (?:utiliser|creer|ajouter|faire)|"
    r"who are you|wie ben je|qui (?:etes-vous|es-tu|etes vous)|what can you do|wat kun je)(?![a-z0-9])|"
    r"التطبيق|من انت|ماذا يمكنك|كيف استخدم"
)
# a question form
_QUESTION = re.compile(
    r"\?|^ (?:what|which|how|when|where|why|who|is|are|was|were|did|does|do|has|have|show|give|list|tell me|"
    r"wat|welke|hoe|wanneer|waar|waarom|wie|toon|geef|"
    r"quel|quelle|quels|quelles|combien|comment|quand|pourquoi|qui|est-ce|montre\w*|donne\w*|affiche\w*)(?![a-z0-9])|"
    r"(?<![a-z0-9])(?:what|which|how much|how many|wat|welke|hoeveel|quel\w*|combien)(?![a-z0-9])|"
    r"(?:^| )(?:ما|ماذا|ماهو|ماهي|كم|كيف|متي|اين|لماذا|هل|اي|اعرض|اظهر|اعطني|وضح)(?: |$)"
)
# a period: relative periods, quarters and halves, years, month names (with a year, or after in/for/since/during)
_PERIOD_ANY = re.compile(
    r"(?<![a-z0-9])(?:q[1-4]|h[12]|t[1-4]|ytd|mtd|qtd|fy ?\d{0,4}|(?:19|20)\d\d|"
    # a full year or a month named alone ("October opex variance", "the full-year forecast"); "may" and "march" are
    # ordinary words and count only with a year (_MONTH_YEAR) (team questions, 20 Nov 2026)
    r"full[- ]year|january|february|april|june|july|august|september|october|november|december|"
    r"januari|februari|juni|juli|augustus|oktober|"
    r"(?:last|this|previous|current) (?:month|week|year|quarter|period)|year to date|so far this year|today|yesterday|"
    r"year[- ]end|end of (?:the |this )?year|jaareinde|einde van (?:het|dit) jaar|"
    r"(?:vorige|deze|dit|afgelopen) (?:maand|week|jaar|kwartaal)|"
    r"(?:le |la |l')?(?:mois|annee|an|trimestre|semaine) (?:dernier|derniere|precedent|precedente|en cours)|"
    r"(?:ce|cette) (?:mois|annee|trimestre|semaine)|"
    r"(?:in|for|since|during|over|en|depuis|sinds|tijdens) (?:january|february|march|april|may|june|july|august|september|"
    r"october|november|december|januari|februari|maart|mei|juni|juli|augustus|oktober|janvier|fevrier|mars|avril|mai|"
    r"juin|juillet|aout|septembre|octobre|novembre|decembre))(?![a-z0-9])|"
    r"الشهر|العام|السنه|الربع|الاسبوع|منذ بدايه|هذا اليوم|امس"
)
# a comparison or a change
_COMPARE = re.compile(
    r"(?<![a-z0-9])(?:why|compare\w*|comparison|versus|vs|against|increase[ds]?|increasing|decrease[ds]?|decreasing|"
    r"rose|rise[ns]?|fell|fall(?:en|s)?|drop(?:ped|s)?|grew|grow(?:n|th|s)?|declin\w*|change[ds]?|higher|lower|"
    r"up or down|trend|waarom|vergelijk\w*|stijging|daling|gestegen|gedaald|pourquoi|compar\w*|hausse|baisse|"
    r"augment\w*|diminu\w*|evolution)(?![a-z0-9])|"
    r"لماذا|ارتفع|ارتفاع|انخفض|انخفاض|زاد|زياد|نقص|تراجع|تغير|مقارن|قارن|اتجاه|نمو|مقابل"
)
# an aggregation or a split
_AGG_ANY = re.compile(
    r"(?<![a-z0-9])(?:somme|moyenne|totale?|repartition|par (?:mois|trimestre|an|annee|semaine|jour|region|produit|"
    r"client|champ|division))(?![a-z0-9])|"
    r"اجمالي|مجموع|متوسط|حسب|لكل|عدد|اعلي|اكبر|ادني|اقل|توزيع|قائمه"
)


@dataclass(frozen=True)
class DataIntent:
    data_question: bool
    reason: str  # which rule fired (safe to log: names a rule, never the text)


def classify(message: str, vocabulary: "Vocabulary | None" = None) -> DataIntent:
    """Classify the user's own chat message. A pure function of the text and the organisation's vocabulary (when
    given); no model, no network."""
    t = _norm(message)
    if len(t.strip()) < 3:
        return DataIntent(False, "empty")
    if _DATA.search(t) or _DATA_FR_AR.search(t):
        return DataIntent(True, "names the data")
    t = _RECORD_DOCS.sub(" records ", t)
    doc_id = any(_DOC_ID_DIGIT.search(m.group(0)) for m in _DOC_ID.finditer(t))
    if doc_id and not (_DOC.search(t) or _DOC_FR_AR.search(t) or _DOC_VERB.search(t) or _IN_DOC.search(t)) \
            and _MEASURE.search(t) and _QUESTION.search(t):
        # a code that is a record of the organisation's data, asked for a measure ("What is the approved budget for
        # AFE-UP-2240?", "How much has CT-2291 drawn?"): a row, not a document (budgeting scan, 20 Nov 2026)
        return DataIntent(True, "asks a measure of a named record")
    if _DOC.search(t) or _DOC_FR_AR.search(t) or doc_id:
        # about a document, policy, clause, standard, register or a named document id: only an explicit database
        # word (above) makes it data — document cues win over figure words ("how many days … according to …")
        return DataIntent(False, "about a document")
    t = _FORMAT.sub(" ", t)
    named_period = bool(_PERIOD.search(t) or _MONTH_YEAR.search(t) or _PERIOD_ANY.search(t))
    if (_DEFINE.search(t) or _DEFINE_FR_AR.search(t) or _DEFINE_HOW.search(t)) and not (
        named_period or re.search(r"\d", t)
    ):
        return DataIntent(False, "asks for an explanation")
    if _APP.search(t):
        return DataIntent(False, "about the app or the assistant")
    if _WEAK.search(t):
        return DataIntent(True, "asks for data or a list")
    if _AGG.search(t) or _BY.search(t):
        return DataIntent(True, "asks for an aggregate or a list")
    hits = vocabulary.matches(message) if vocabulary is not None else []
    if _SUPERLATIVE.search(t) and (_MEASURE.search(t) or _ENTITY.search(t) or hits):
        return DataIntent(True, "asks for a ranking")
    if _MEASURE.search(t) and (
        _VALUE_CUE.search(t)
        or _MONTH_YEAR.search(t)
        or ((_COMPARE.search(t) or named_period) and _QUESTION.search(t))
    ):  # a change or a period counts in a question ("why did ECL increase?", "which budgets run out before year
        # end?"), not in a remark ("costs may rise next year")
        return DataIntent(True, "asks the value of a measure")
    if hits and (
        _QUESTION.search(t)
        or named_period
        or _COMPARE.search(t)
        or _AGG_ANY.search(t)
        or vocabulary.names_dimension(message)
    ):
        return DataIntent(True, "names the organisation's data")
    return DataIntent(False, "no data cue")


def classify_for(message: str, tenant: object | None) -> DataIntent:
    """:func:`classify` with the organisation's vocabulary (``harness.vocabulary``; generic words only without one)."""
    from auto_ontology.harness import vocabulary  # noqa: PLC0415

    return classify(message, vocabulary.for_tenant(tenant))
