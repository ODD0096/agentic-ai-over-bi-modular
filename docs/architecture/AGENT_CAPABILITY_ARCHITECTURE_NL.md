# Frontier Finance — Agent & AI Capability Architecture

*Volledige functionele en technische outline · 20 november 2026 · Voorgestelde doelarchitectuur*

**Architectuurbesluit V3.1 (21 november 2026):** [Company Brain / modulair platform / moduletoegang](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) is leidend: de **ontology is de centrale gecertificeerde zakelijke waarheid voor agents**, naast de onderliggende modulebrondatabases; behoud de negen businessmodules (52 features), expliciete moduletoewijzing per gewone gebruiker, toegang tot alle geactiveerde modules voor CFO/organisatie-Admin en afzonderlijke opslag van productmetrics/telemetry. Hiermee vervalt een oudere interpretatie waarin de ontology slechts passieve metadata zou zijn.

### Technische implementatie: geplande Agent Harness V3.1-upgrade

**Leidend implementatiecontract:** [Harness V3.1 Technisch Upgradeplan](HARNESS_V3_UPGRADE_IMPLEMENTATION.md) (zie ook [architectuurindex](README.md)). Dit functionele ontwerp is **geen bewijs** dat alle nieuwe routering, Company Brain-businessfeiten, notificaties of agents al werken. We behouden de acht Harness-capabilities, Deep Agents/LangGraph, Gateway, Work Engine en bestaande financiële engines. De upgrade maakt `DIRECT`, geregistreerde en begrensde `AI_FUNCTION`, Workspace-eigen `WORKFLOW` en beveiligde onderzoeks-`AGENT` expliciet. Goedgekeurde skills/tools worden gericht gekozen en evals controleren echte uitvoering.

**Bouwvolgorde:** [ROADMAP.md](../../ROADMAP.md): **Variance P0/P1 → Predictive Forecasting P0/P1 → FP&A Three-Statement/Financial Forecasting P0/P1**. Zorg vanaf het begin voor versiegebonden, beveiligde financecontracten, Company Brain-moduleautorisatie en audit. Gewone gebruikers krijgen expliciet modules toegewezen; CFO/organisatie-Admin zien alle geactiveerde modules met behoud van datarechten en functiescheiding. Goedgekeurde forecast**waarden** zijn vindbaar via Company Brain. Hergebruik de bestaande Opus 5.5 PowerPoint-engine.


## 1. Executive summary

Frontier Finance wordt een **AI-native financeplatform** waarin dashboards, financiële engines, workflows en AI-agents dezelfde onderliggende capabilities gebruiken.

De kern van het ontwerp is:

**Niet iedere feature wordt een autonome agent. Niet iedere AI-actie loopt via chat. En niet iedere vraag start een nieuwe financiële berekening.**

We bouwen één gemeenschappelijk Agent & Capability Platform met vijf belangrijke uitgangspunten:

1. **Chief of Staff:** de centrale, persoonlijke AI-interface die vragen begrijpt, analyses coördineert en resultaten samenbrengt.
2. **Businessmodules:** de functionele domeinen van Frontier Finance, zoals Budgeting & FP&A en Cash & Treasury. Iedere module heeft een logisch intelligent aanspreekpunt.
3. **Capabilities:** gespecialiseerde backendfunctionaliteiten die data ophalen, berekeningen uitvoeren, AI-analyses genereren, simulaties starten of workflows uitvoeren.
4. **Financiële engines:** de gecontroleerde bron van berekeningen, voorspellingen, simulaties en optimalisatie. Een LLM vervangt deze engines niet.
5. **Governance:** centrale autorisatie, financiële controles, bronverificatie, versiebeheer, kostenbewaking en menselijke goedkeuring.

Een capability kan volledig deterministisch zijn, een enkele LLM-aanroep gebruiken, een vaste workflow uitvoeren of een autonome agentloop starten. De beste uitvoeringsvorm wordt bepaald door de taak.

Voor **Budgeting & FP&A** betekent dit dat Budgeting, Forecasting, Variance, Scenario Planning, Workforce en CapEx tot dezelfde module blijven behoren. De bestaande specialistische functionaliteit blijft behouden, maar hoeft niet langer over zes afzonderlijke LLM-agents verspreid te zijn.

## 2. Welke architectuur kiezen we?

```mermaid
flowchart TD
    COS["Chief of Staff<br/>Persoonlijke AI · vraagbegrip · orkestratie · eindantwoord"]
    GW["Agent Harness & Capability Gateway<br/>Context · capabilityselectie · rechten · execution plan · verificatie"]
    COS --> GW
    GW --> FP["Budgeting & FP&A<br/>Budget · Forecast · Variance · Scenarios · Workforce · CapEx"]
    GW --> CT["Cash & Treasury<br/>Cash · Liquidity · Funding · Treasury Risk"]
    GW --> R2R["Record-to-Report<br/>GL · Close · Reconciliation · Consolidation"]
    GW --> OTHER["Overige modules<br/>Commercial · Costs · O2C · P2P · Risk · Industry"]
    FP --> SH["Gedeelde technische infrastructuur"]
    CT --> SH
    R2R --> SH
    OTHER --> SH
    SH --> D["Data & Ontology"]
    SH --> FE["Finance Engines"]
    SH --> W["Workflows"]
    SH --> G["Governance"]
    SH --> B["Company Brain"]
    SH --> T["Tracing & Evals"]
```

*Doelarchitectuur. Dit is geen weergave van een reeds volledig geïmplementeerd systeem.*

### Het belangrijkste technische principe

Een module is een **logische verzameling van capabilities**, niet per definitie een afzonderlijke LLM die altijd moet worden aangeroepen.

Een FP&A-module kan dus tegelijk bevatten:

- Een gewone backendfunctie om een gepubliceerde forecast op te halen.
- Een deterministische engine om een financiële variance te berekenen.
- Een LLM-functie om variance commentary te schrijven.
- Een simulation engine om een scenario door te rekenen.
- Een meerstapsagent voor complex financieel onderzoek.
- Een workflow voor budgetgoedkeuring of de maandelijkse management review.

Ze hebben één functionele eigenaar, maar verschillende uitvoeringsvormen.

Dat past bij het bestaande *Agent Harness*-onderzoek van Frontier Finance: hergebruik de bestaande engines, frontend en control plane; bouw geen tweede agentplatform.

---

## 3. Wat bedoelen we precies met een agent?

Voor de implementatie maken we zes begrippen expliciet. Dit voorkomt dat verschillende ontwikkelaars het woord *agent* anders interpreteren.

| Onderdeel | Definitie | Voorbeeld |
|---|---|---|
| **Module Agent** | Logische AI-vertegenwoordiging van één businessmodule | Budgeting & FP&A Agent |
| **Capability** | Afgebakende backendfunctie met input, output en rechten | `variance.calculate` |
| **AI Function** | Capability die een LLM gebruikt zonder zelfstandig een onderzoek te plannen | `commentary.draft` |
| **Workflow** | Vast bedrijfsproces met stappen, status en controles | Forecast Cycle |
| **Autonomous Investigator** | LLM die binnen afgebakende grenzen zelf vervolgstappen en tools kiest | Complexe root-causeanalyse |
| **Chief of Staff** | Centrale conversatie- en orkestratielaag | Vraag over EBITDA, forecastimpact en acties |

Het onderscheid is functioneel én operationeel. Een deterministische capability kan technisch als een agentachtige functie worden aangeboden, maar krijgt geen onnodige LLM-loop.

Dit is consistent met de officiële richtlijnen van OpenAI en Anthropic: vooraf bepaalde workflows zijn geschikt voor voorspelbare taken; autonome agents zijn vooral nuttig wanneer de uit te voeren stappen vooraf niet vaststaan. [OpenAI — A Practical Guide to Building AI Agents](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/) · [Anthropic — Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents).

### 3.1 Vier uitvoeringsmodi

| Modus | Werking | LLM | Verandert data? |
|---|---|---|---|
| `DIRECT` | Leest bestaande data of roept een deterministische engine aan | Nee | Normaal niet |
| `AI_FUNCTION` | Voert een afgebakende taak uit met gestructureerde modeloutput | Ja | Alleen indien expliciet toegestaan |
| `WORKFLOW` | Doorloopt een gecontroleerd proces met menselijke en automatische stappen | Optioneel | Afhankelijk van de stap en autorisatie |
| `AGENT` | Plant dynamisch een onderzoek, kiest tools en verwerkt bevindingen | Ja | Standaard read/propose; writes via aparte gates |

Dit zijn de **vier voorgestelde runtimecategorieën**. Ze mogen niet worden verward met de bestaande `ai_agent_run`-registratie, die momenteel vooral op modelaanroepen is gericht.

### 3.2 Wanneer starten we een autonome agent?

Een aparte autonome agent is gerechtvaardigd wanneer de vraag meerdere onafhankelijke informatiebronnen of ingewikkelde onderzoeksstappen vereist, er werkelijk ruimte is om zelf de volgende stap te kiezen, en het voordeel groter is dan de extra kosten en complexiteit.

Hij is niet gerechtvaardigd voor het ophalen van een bestaande forecast, het uitvoeren van één SQL-query, het berekenen van één variance of het aanpassen van één scenario-slider.

Ook betekent een module-agent niet dat ieder afzonderlijk bedrijfsproces via de Chief of Staff moet lopen. Een workflow mag zelfstandig draaien vanuit een geplande taak of gebruikersactie.

## 4. Hoe gaat de gebruiker hiermee werken?

Frontier Finance heeft vier primaire gebruikersinterfaces. Ze gebruiken dezelfde onderliggende capabilities, maar bieden verschillende manieren van werken.

**A. Dashboards & Cockpit**

De gebruiker opent een financieel dashboard, bekijkt KPI's, verandert filters en zoomt in op afwijkingen. De data komt rechtstreeks uit de dashboard-API en financiële engines. AI-insights zijn opgeslagen of worden afzonderlijk opgevraagd. Er is geen verplichte chatinteractie.

**B. Interactive Workbenches**

Hier wijzigt de gebruiker conceptbudgetten, drivers, workforceplannen of scenarioaannames. De backend-engine rekent direct door. Een AI-capability kan helpen bij het formuleren of evalueren van aannames, maar neemt de interactieve controls niet over.

**C. Chief of Staff**

De gebruiker stelt open vragen, bijvoorbeeld over de oorzaak van een EBITDA-daling of over de combinatie van operationele prestaties en forecastimpact. De Chief of Staff gebruikt bestaande resultaten en capabilities. Alleen wanneer nodig start hij een apart onderzoek.

**D. Workspaces & Automated Reviews**

De gebruiker werkt aan een budgetcyclus, forecastreview of maandrapportage. Backendjobs en AI-functies kunnen werk voorbereiden, controles uitvoeren en voorstellen maken. De workflow-engine beheert voortgang, status en goedkeuringen.

### 4.1 Wat gebeurt er wanneer een dashboard laadt?

De standaardvolgorde is:

1. De frontend haalt de dashboardconfiguratie en beschikbare filters op.
2. De backend controleert tenant, gebruiker, featuretoegang en datascope.
3. De benodigde KPI's en tiles worden uit de relevante bronnen of engines opgebouwd.
4. Bestaande cache-resultaten worden hergebruikt wanneer hun geldigheid is vastgesteld.
5. De UI toont KPI's, grafieken, filters en drilldowns.
6. Opgeslagen AI-insights kunnen afzonderlijk worden opgehaald. Nieuwe LLM-analyses zijn geen voorwaarde om de KPI's te tonen.

In de huidige code bestaat dit patroon al via `PackDashboard.tsx`, `CockpitDashboard.tsx`, `packs/dashboards.py` en `packs/insights.py`.

Ik zou het niet vervangen, maar verder standaardiseren.

### 4.2 Wat gebeurt er bij ✦ Analyse?

Een widget zoals *EBITDA Variance* opent een contextuele pop-up met de bestaande interactieve visualisatie. De pop-up bevat berekende feiten, opgeslagen AI-uitleg, bewijs en mogelijke vervolgstappen.

De voorgestelde actievolgorde is:

- **View:** lees bestaande data en een eventueel geldige AI-analyse.
- **Refresh analysis:** genereer waar nodig een nieuwe toelichting op dezelfde of nieuwere gevalideerde feiten.
- **Investigate:** start een diepgaander onderzoek als er nog onverklaarde oorzaken zijn.
- **Ask follow-up:** open de Chief of Staff met de exacte widgetcontext.
- **Open workflow:** koppel de bevinding aan het formele bedrijfsproces.

De bestaande cockpit heeft reeds tabs voor AI Insights en Structure en ondersteunt *Ask in chat* en *Open in workflow*. Die bestaande ontwerpkeuzes behouden we.

### 4.3 Wat gebeurt er bij een chatvraag?

Een chatvraag krijgt een uitgebreider uitvoeringspad:

```mermaid
flowchart TD
    U["Gebruikersvraag + actieve dashboardcontext"]
    COS["Chief of Staff: intentie en financieel doel bepalen"]
    R["Capability Router: toegestaan uitvoeringspad kiezen"]
    U --> COS --> R
    R --> READ["READ: Bestaande uitkomst"]
    R --> CALC["CALCULATE: Engineberekening"]
    R --> SIM["SIMULATE: Tijdelijke impactanalyse"]
    R --> INV["INVESTIGATE: Dynamisch onderzoek"]
    READ --> V["Verificatie + antwoord + bronreferenties + vervolgactie"]
    CALC --> V
    SIM --> V
    INV --> V
```

De gebruiker hoeft in de regel niet te kiezen welk technisch type agent wordt uitgevoerd. Wel moet hij expliciet kunnen zien wanneer een nieuwe berekening wordt gestart, wanneer iets een simulatie is en of het resultaat officieel is.

## 5. Wanneer lezen, berekenen, voorspellen of opslaan?

Dit wordt een fundamentele ontwerpbeslissing.

### 5.1 De acties zijn verschillend

| Actie | Betekenis | Voorbeeld |
|---|---|---|
| `READ` | Een bestaand resultaat ophalen | Gepubliceerde forecast bekijken |
| `CALCULATE` | Bestaande brondata door een vaste engine berekenen | Actual vs Budget opnieuw berekenen |
| `RUN_FORECAST` | Een nieuwe voorspellingsrun of planningsberekening starten | Nieuwe ML-forecast met recente data |
| `SIMULATE` | Aannames wijzigen en tijdelijk doorrekenen | Brent daalt met 10% |
| `DRAFT` | Een concepttekst of voorstel maken | AI-variancecommentary |
| `SAVE` | Een concept of scenario persistent vastleggen | Downside-scenario opslaan |
| `SUBMIT` | Een resultaat in een formeel proces aanbieden | Forecast ter review indienen |
| `APPROVE` / `PUBLISH` | Een resultaat formeel autoriseren of vrijgeven | Officiële outlook publiceren |

Het uitvoeren van `READ` mag niet ongemerkt overgaan in `SAVE` of `PUBLISH`.

Een `CALCULATE` mag wel een tijdelijke technische cache vullen, maar maakt daardoor geen nieuwe businessversie.

### 5.2 Een expliciete beslisregel

Wanneer iemand vraagt naar de *laatste forecast*, selecteren we volgens een vastgelegde businessregel de toepasselijke officiële versie.

Wanneer iemand vraagt om *een nieuwe forecast*, bepalen we eerst welk soort forecast bedoeld is: een nieuwe predictive model-run, een nieuwe financiële planningversie of een herberekening van bestaande driveraannames.

Wanneer iemand vraagt *waarom een variance is ontstaan*, halen we eerst de berekende afwijking op. Vervolgens kan het systeem aanvullende driveranalyse en commentary uitvoeren.

Wanneer iemand een hypothetische aanname opgeeft, zoals een andere olieprijs, voeren we een nieuwe scenario-preview uit. Deze blijft gescheiden van de officiële forecast.

### 5.3 Geen stilzwijgende vervanging

Als een officiële forecast ontbreekt, tonen we dat expliciet. We presenteren niet stilzwijgend een draft of nieuw gegenereerde voorspelling alsof deze officieel is.

Als een scenario op een verouderde baseline is gebaseerd, tonen we de status *Stale*. Het systeem mag niet automatisch de baseline vervangen en doen alsof de vergelijking ongewijzigd is.

Als een variance niet volledig verklaard kan worden, tonen we een onverklaard residu in plaats van het als een bewezen oorzaak te labelen.

## 6. Hoe worden modules en capabilities georganiseerd?

De bestaande productcatalogus definieert negen businessmodules met in totaal 52 features. Niet al deze features zijn daarmee automatisch operationeel.

| Businessmodule | Intelligent domein | Voorbeeld van capaciteiten |
|---|---|---|
| Budgeting & FP&A | Planning & Performance | Budgeting, Forecasting, Performance Analysis, Scenarios, Workforce, CapEx |
| Revenue & Commercial | Commercial Finance | Revenue Planning, Pricing, Sales Planning |
| Cost & Profitability | Cost Intelligence | OpEx, Spend, Allocations, Product Costing |
| Record-to-Report | Financial Close & Accounting | GL, Reconciliation, Consolidation, Disclosure |
| Order-to-Cash | Receivables Intelligence | Billing, AR, Collections, Cash Application |
| Procure-to-Pay | Spend & Payables | Commitments, Procurement, Invoices, AP |
| Cash & Treasury | Treasury Intelligence | Liquidity, Funding, Cash Forecasting, FX |
| Risk, Tax & Compliance | Risk & Assurance | Controls, Fraud Investigation, Tax, Audit |
| Industry Extensions | Sector Intelligence | Industry-specifieke drivers en analyses |

Elke module moet een eigen **Capability Manifest** krijgen met de beschikbare functies, hun status, autorisaties en uitvoeringsmodi.

Dat is iets anders dan simpelweg voor iedere module een nieuwe LLM-instantie registreren.

---

# Deel II — Uitwerking voor Budgeting & FP&A

## 7. De Budgeting & FP&A-module als intelligent domein

**Budgeting & FP&A wordt één productmodule met een eigen verzameling financiële capabilities.**

De module vertegenwoordigt de volledige planning- en performancecyclus: van budgetvoorbereiding tot forecast, scenario's, afwijkingsanalyse en managementbesluitvorming.

De huidige technische module blijft `budgeting_fpa`. We behouden de bestaande dashboards, workbenches, FP&A-dataopslag, financiële engines en Work-processen.

Wat verandert, is de manier waarop de Chief of Staff en andere AI-functies toegang krijgen tot deze onderdelen.

### 7.1 Capabilitymodel per feature

Onderstaande tabel is het voorgestelde AI- en backendcontract voor de bestaande functionele indeling.

| Feature | Capabilities | Primaire uitvoering |
|---|---|---|
| **01.01 Budgeting** | Budget Read, Budget Calculation, Target Reconciliation, Spread, Submission, Budget Control, Commentary | DIRECT + WORKFLOW + AI_FUNCTION |
| **01.02 Forecasting** | Forecast Read, Model Quality, Predictive Forecast Run, Financial Forecast Calculation, Forecast Comparison, Forecast Cycle | DIRECT + WORKFLOW |
| **01.03 Performance Analysis** | Variance Calculation, Driver Decomposition, Digital Diagnostics, Anomaly Detection, Root Cause Investigation, Commentary | DIRECT + AI_FUNCTION + AGENT |
| **01.04 Scenarios & Strategy** | Scenario Read, Preview, Sensitivity, Monte Carlo, Scenario Comparison, Optimization | DIRECT + WORKFLOW; AI bij interpretatie |
| **01.05 Workforce Planning** | FTE Roll-forward, Workforce Cost, Hiring Impact, Workforce Scenario, Privacy Controls | DIRECT + WORKFLOW |
| **01.06 Project & CapEx Planning** | CapEx Read, Investment Evaluation, Cash Impact, Commitments, Approval Support | DIRECT + WORKFLOW |

Hierboven zijn sommige capabilities al in code beschikbaar en andere een **voorgestelde expliciete API of agentintegratie**. Vooral geavanceerde diagnose- en analysefuncties mogen niet als volledig operationeel worden verondersteld.

### 7.2 Wat gebeurt er met de huidige specialist-agents?

In de code staan nu onder meer:

- Mariam — Data & Configuration
- Noura — Planning & Forecasting
- Youssef — Scenario Planning
- Aisha — Variance & Commentary
- Faisal — Budget Control
- Nour — Management Reporting

Mijn voorstel is om hun methodieken en relevante instructies te behouden, maar hun bestaande één-op-één relatie met een autonome Deep Agents-run los te laten.

In de nieuwe architectuur kunnen dit **skills, capabilityprofielen of gespecialiseerde onderzoeksmodi** zijn. Bijvoorbeeld Aisha's variance-methodiek blijft bestaan als `fpa.variance.investigate`, terwijl een gewone varianceberekening direct via de financiële engine loopt.

Hun afzonderlijke identiteit in de frontend wordt een productkeuze, geen verplichting voor de runtime.

## 8. Forecasting — volledige functionele en technische werking

Forecasting is het belangrijkste voorbeeld omdat Frontier Finance al meerdere vormen van forecasting kent.

### 8.1 Drie begrippen die we strikt scheiden

| Begrip | Wat het is | Systeem van record |
|---|---|---|
| **Predictive Forecast** | Statistische of ML-gebaseerde voorspelling van een specifieke KPI of tijdreeks | Predictive Intelligence |
| **Financial Forecast / Planning Version** | Financieel plan met drivers, workforce, CapEx, P&L, balans en kasstroom | FP&A Planning |
| **Official Outlook / Latest Estimate** | Zakelijk goedgekeurde of gepubliceerde prognose voor een afgebakende periode en scope | FP&A-versieregister en workflow |

Een goedgekeurd ML-model is niet hetzelfde als een gepubliceerde financiële outlook. Dat onderscheid bestaat terecht al in `auto_ontology/server/fpa/forecast.py`.

### 8.2 Forecast Read

**Gebruikersvraag:** “Wat is onze laatste goedgekeurde EBITDA-forecast?”

De backend selecteert een bestaande, toepasselijke forecastversie. Hij controleert de status, de entiteit, de periode, de snapshot en de gebruikersrechten.

Er wordt geen nieuw ML-model getraind.

De UI toont minimaal de forecastwaarde, het horizonbereik, de peildatum, de model- of planversie en de officiële status. Wanneer het een ML-predictie betreft, komen daar de relevante kwaliteitsmetingen en onzekerheidsbanden bij.

### 8.3 Financial Forecast Calculation

**Gebruikersvraag:** “Wat is onze year-end outlook op basis van de huidige werkversie?”

De backend haalt de betreffende planversie en driveraannames op, combineert deze met gesloten actuals en roept de bestaande drie-statement-engine aan.

Deze engine kan opnieuw rekenen, maar dat is nog geen nieuwe officiële planversie.

De huidige implementatie zit in `auto_ontology/server/fpa/model.py` en `modules/budgeting_fpa/engine/statements.py`. `model.run()` gebruikt al een tijdelijke enginecache.

### 8.4 Predictive Forecast Run

**Gebruikersvraag:** “Maak een nieuwe productieforecast met de nieuwste beschikbare data.”

Hier hoort een nieuwe predictive run bij. Het proces is wezenlijk anders:

1. Identificeer de forecasting specification en doel-KPI.
2. Selecteer de toepasselijke gegevenssnapshot.
3. Controleer datakwaliteit, frequentie, historische dekking en drivers.
4. Selecteer een toegestane modelversie en uitvoeringsmodus.
5. Voer de voorspelling uit via Predictive Intelligence.
6. Sla de run, modelversie, data-as-of, waarden, intervallen en kwaliteit op.
7. Maak het resultaat beschikbaar voor FP&A, met de juiste officiële of exploratieve status.

De bestaande `auto_ontology/server/predict/forecasts.py` regelt reeds onderscheid tussen officiële en exploratieve runs, inclusief governance en het opslaan van resultaten.

De **nieuwe capability-integratie** moet de Chief of Staff gecontroleerd toegang geven tot deze bestaande pipeline. Zijn huidige `read_forecast()` is daarvoor onvoldoende: die kan lezen, maar is geen expliciet geregisseerde forecast-runfunctie.

### 8.5 AI Forecast Explanation

De LLM is hier nuttig voor het interpreteren van modelresultaten en afwijkingen, niet voor het verzinnen van de voorspelling zelf.

Een AI-uitleg kan bijvoorbeeld beschrijven:

- Welke bekende drivers in het gekozen model zitten.
- Welke perioden of business units het grootste verschil vertonen.
- Hoe de forecast afwijkt van de gepubliceerde baseline.
- Welke modelbeperkingen, datagaten en validatieresultaten relevant zijn.
- Welke aannames de gebruiker nader moet onderzoeken.

Een SHAP-uitleg moet als modelattributie worden behandeld, niet automatisch als bewezen causale invloed.

### 8.6 Implicatie voor de frontend

Het bestaande Forecast-dashboard en de **Forecast / Drivers / Model**-widget blijven behouden.

De frontend krijgt expliciet gescheiden acties: *View Official Forecast*, *Explore Draft*, *Run Forecast*, *Explain Forecast* en *Open Forecast Cycle*.

Het is zichtbaar of het scherm een bestaande versie, een nieuwe ML-run of een exploratieve financiële berekening toont.

## 9. Variance & Digital Diagnostics

Hier zou ik functioneel de grootste verbetering doorvoeren.

### 9.1 Wat moet de Variance-capability kunnen?

De volledige keten is:

```mermaid
flowchart TD
    A["Actuals + geselecteerde vergelijking"]
    B["Deterministische varianceberekening"]
    C["Materiality + volledigheid + reconciliatie"]
    D["Driveranalyse + digitale diagnostiek"]
    E["AI-commentary + hypotheses + evidence"]
    F["Human review + case + eventuele vervolgactie"]
    A --> B --> C --> D --> E --> F
```

### 9.2 Capabilitygroepen

| Capability | Functie | Uitvoering |
|---|---|---|
| `variance.read` | Bestaande variancegegevens ophalen | DIRECT |
| `variance.calculate` | Actual tegenover Budget, Forecast of LY berekenen | DIRECT |
| `variance.decompose` | Afwijking uitsplitsen naar entiteit, BU, account en toegestane drivers | DIRECT |
| `variance.materiality` | Materiële afwijkingen vaststellen volgens beleid | DIRECT |
| `diagnostics.detect` | Gedefinieerde anomalieën en uitzonderingen signaleren | DIRECT of gespecialiseerde ML |
| `variance.commentary.draft` | Gevalideerde feiten naar conceptcommentaar omzetten | AI_FUNCTION |
| `variance.investigate` | Meerdere bronnen onderzoeken en hypotheses toetsen | AGENT |
| `variance.case.review` | Menselijke verklaring, bewijs en status beheren | WORKFLOW |

De namen zijn **voorgestelde capability-ID's**, geen claim dat deze endpoints al zo bestaan.

### 9.3 Wat doet de LLM wel en niet?

De LLM kan verbanden tussen gebeurtenissen, documenten en financiële bewegingen onderzoeken, bestaande commentaren samenvatten en mogelijke oorzaken formuleren.

Maar een LLM mag niet zelfstandig beslissen dat een residu volledig is verklaard, een ontbrekende forecastwaarde als nul behandelen, een andere vergelijkingsperiode kiezen of een verklaring goedkeuren.

De berekende variance en de onderbouwde oorzaken moeten als aparte gegevens worden opgeslagen.

### 9.4 Verplichte reparaties vóór verdere uitbreiding

De eerder opgeslagen [Variance Engine-review van 20 november 2026](../reviews/2026-11-20T1655Z-variance-engine-review.md) heeft nog een open status.

Voor de nieuwe agentintegratie behandel ik de volgende problemen als blokkerend voor betrouwbare uitkomsten:

- De `ledger`- en `cockpit`-datapaden moeten correct per contractdeel worden verwerkt.
- Regionale en organisatorische scopes moeten in GL-, driver- en commentarydata overeenkomen.
- `vs Budget`, `vs Forecast` en `vs Prior Year` moeten consequent dezelfde geselecteerde vergelijking gebruiken.
- Ontbrekende vergelijkingsdata mag nooit stilzwijgend in nul of een andere comparator veranderen.
- Olie-, gas-, raffinage- en retailvolumes mogen niet zonder eenheidsnormalisatie worden opgeteld.
- Driverreconciliatie, GL-tie-out, bronvolledigheid en bewijsstatus moeten onafhankelijk worden gecontroleerd.
- AI-commentary moet aan een concrete dataset- en comparatorversie gekoppeld zijn.

De Module Agent kan deze problemen niet oplossen door een betere prompt. Ze vereisen wijzigingen aan de financiële berekenings- en datafundering.

### 9.5 De frontendimplicatie

Het Performance & Variance-dashboard behoudt de bestaande variance tree, waterfall, trendcharts, KPI's en pop-ups.

Nieuwe AI-elementen worden geïntegreerd in dezelfde interface: *Explain with AI*, *Investigate Root Cause*, *View Evidence*, *Open Variance Case* en *Impact on Forecast*.

Zo blijft de visualisatie leidend en kan de gebruiker gericht meer onderzoek starten.

## 10. Scenario Planning & Decision Intelligence

### 10.1 Scenario's zijn geen forecasts

Een scenario is een wijziging op een duidelijk geïdentificeerde baseline. De gebruiker kiest bijvoorbeeld een olieprijs, een productievolume of een kostenverandering.

De engine berekent de gevolgen voor de financiële statements en de bijbehorende beperkingen.

De uitkomst is een **simulatie**, geen automatisch goedgekeurde forecast.

### 10.2 Het capabilitymodel

| Capability | Wat gebeurt er? | Resultaat |
|---|---|---|
| `scenario.read` | Bestaand scenario ophalen | Opgeslagen scenario |
| `scenario.preview` | Nieuwe aannames op bestaande baseline doorrekenen | Tijdelijk resultaat |
| `scenario.save` | Simulatie expliciet opslaan | Scenario-id en versie |
| `scenario.sensitivity` | Eén of twee drivers systematisch variëren | Gevoeligheidsanalyse |
| `scenario.monte_carlo` | Verdelingen en aannames simuleren | Risicoverdeling |
| `scenario.optimize` | Optimale oplossingen zoeken onder opgegeven constraints | Oplossingsvoorstel |
| `scenario.compare` | Meerdere scenario's op dezelfde grondslag vergelijken | Vergelijking |
| `scenario.explain` | AI-interpretatie van de berekende impact | Onderbouwde toelichting |

De bestaande `fpa/scenarios.py` en engines voor simulation, sensitivity, Monte Carlo en optimalisatie bieden al een relevante basis. De formele capability-ID's en uniforme AI-routering zijn onderdeel van het nieuwe ontwerp.

### 10.3 De standaardscenarioflow

**Vraag:** “Wat als Brent naar USD 65 per vat daalt?”

De Chief of Staff moet eerst vaststellen welke Brent-driver, geldige periode en baseline bedoeld worden. Vervolgens wordt de scenario-engine aangeroepen met die aannames.

Het resultaat bevat de gewijzigde financiële KPI's, de vergelijking met de oorspronkelijke baseline, de haalbaarheidscontroles en expliciet de status *Preview*.

De gebruiker kan daarna kiezen voor *Save Scenario*, *Compare*, *Open Sensitivity* of *Submit for Decision*.

De bestaande code heeft reeds een belangrijk principe: scenario's zijn branches met eigen input- en resulthashes. Een verouderde baseline wordt gedetecteerd in plaats van stilzwijgend vervangen.

## 11. Budget Control, Workforce en CapEx

Deze functies zouden niet geforceerd tot autonome agents worden omgebouwd.

### Budget Control

De core bestaat uit gecontroleerde berekeningen rond goedgekeurd budget, actuals, commitments, pending requests, transfers, beschikbare headroom en relevante materialiteits- of overschrijdingsregels.

Een LLM kan signalen begrijpelijk maken of een budgethouder helpen bij het schrijven van een verklaring.

Het berekenen van budgetruimte blijft deterministisch. Een transfer of formele budgetwijziging blijft onderdeel van het juiste Work-proces.

### Workforce Planning

De module gebruikt FTE-roll-forwards, in- en uitstroom, kostenberekeningen, timing en personeelsaannames.

Een AI-functie kan verschillende personeelsopties vergelijken of een onderbouwing voor een budgetaanvraag opstellen.

Gedetailleerde HR-gegevens blijven extra beschermd; een module-agent krijgt geen toegang tot persoonsgegevens puur omdat hij tot FP&A behoort.

### Project & CapEx Planning

Hier worden CapEx-plannen, investeringsaannames, projectkosten, cashimpact en financieringsbeperkingen met bestaande financiële engines doorgerekend.

Een AI-capability kan een investment case samenvatten, ontbrekende onderbouwing aangeven of alternatieven vergelijken. Het vrijgeven van een investering blijft een formele beslissing.

## 12. Management Reporting en maandelijkse reviews

Reporting moet één gedeelde reportingfunctie kunnen gebruiken, onafhankelijk van de manier waarop de gebruiker haar start.

Dezelfde rapportcapability kan worden aangeroepen door een dashboardknop, de Chief of Staff, een workflow of een ingestelde automation.

De input bestaat uit **gevalideerde cijfers en goedgekeurde of duidelijk als concept gelabelde commentary**. De LLM krijgt geen vrije opdracht om ontbrekende financegegevens op te vullen.

Een managementrapport onderscheidt berekende feiten, door bewijs ondersteunde verklaringen, hypotheses, risico's en voorgestelde acties.

Voor Budgeting & FP&A is dit rechtstreeks relevant voor **W04 Maandrapportage**: de workflow kan vooraf materiaal voorbereiden, maar de formele review en publicatie blijven gekoppeld aan de bestaande Work-gates.

---

# Deel III — Technische architectuur van het Agent Platform

## 13. De acht gedeelde Harness Capabilities

De eerdere Frontier Finance Harness Engineering-outline benoemde acht horizontale capabilities. Die structuur zou ik behouden.

| # | Platformcapability | Verantwoordelijkheid |
|---|---|---|
| 1 | **Understand & Personalize** | Intentie begrijpen; identiteit, persoonlijke context, voorkeuren en actieve schermcontext verzamelen |
| 2 | **Plan & Orchestrate** | Taakplanning, module- en capabilityselectie, afhankelijkheden bepalen |
| 3 | **Delegate & Execute** | Tools, workflows en conditionele subagents uitvoeren |
| 4 | **Manage Context & State** | Gesprek, werkgeheugen, checkpoints en uitvoeringsstatus beheren |
| 5 | **Verify & Govern** | Financiële juistheid, evidence, toegangsrechten en approvals controleren |
| 6 | **Deliver & Collaborate** | Antwoorden, dashboards, rapporten, acties en workflows presenteren |
| 7 | **Observe & Evaluate** | Traces, fouten, latency, modelverbruik en antwoordkwaliteit meten |
| 8 | **Improve & Adapt** | Evaluaties, feedback, regressietests en gecontroleerde releases |

**Deze acht onderdelen zijn geen acht agents.** Het zijn gedeelde platformdiensten die door de Chief of Staff, dashboards, module-capabilities en Work-processen gebruikt worden.

### 13.1 De end-to-end pipeline

De volledige uitvoeringsketen bestaat uit zes fasen.

**Fase A — Understand & Prepare**

Het platform ontvangt een verzoek vanuit chat, een dashboardactie, een workflow, een API of een geplande trigger. Het bepaalt de identiteit en rechten, classificeert de bedoeling en verzamelt de minimaal noodzakelijke context.

**Fase B — Plan & Route**

De router ontdekt welke capabilities beschikbaar en toegestaan zijn. Een eenvoudige taak krijgt een direct uitvoeringspad; een bekend bedrijfsproces gaat naar de workflow-engine; een complex onderzoek kan een autonome investigator krijgen.

**Fase C — Delegate & Execute**

De geselecteerde engines en tools voeren de werkzaamheden uit. Onafhankelijke stappen kunnen parallel draaien. Afhankelijke stappen volgen de juiste volgorde. Timeouts, retries en idempotency worden technisch afgedwongen.

**Fase D — Verify & Govern**

Het platform controleert financiële waarden, definities, scopes, source coverage, reconciliation, evidence en eventuele goedkeuringseisen. Bij een mislukte harde controle kan de AI het resultaat niet goedkeuren.

**Fase E — Deliver & Persist**

Het resultaat wordt teruggegeven aan de oorspronkelijke gebruikersinterface. Een dashboard krijgt data of een popup; een chat krijgt een antwoord; een workflow krijgt een procesresultaat. Relevante artifacts, versies en referenties worden opgeslagen.

**Fase F — Observe & Improve**

Alle relevante stappen worden gelogd en getraceerd. Evaluaties bepalen of de juiste capability werd gekozen, of de uitkomst correct was en of de uitvoeringskosten gerechtvaardigd zijn.

## 14. Capability Registry en uitvoeringscontracten

De bestaande `modules/_platform`-registratie en de Agent Registry moeten worden uitgebreid, **niet vervangen**.

Ik zou de nieuwe registratie opdelen in drie soorten objecten.

### 14.1 Module Manifest

Dit beschrijft de functionele module: naam, productfeatures, beschikbare capabilities, data-contractdelen, dashboards, workflows en actieve tenantconfiguratie.

### 14.2 Capability Manifest

Dit beschrijft één uitvoerbare functie: wat zij doet, welke parameters zij accepteert, welke data nodig is, welke rechten gelden en welke verificatie vereist is.

### 14.3 Agent Runtime Profile

Dit beschrijft alleen wat nodig is wanneer er daadwerkelijk een LLM-agent draait: model, instructies, toegestane tools, skills, maximale stappen, timeout, token-/kostenbudget en eventuele menselijke interruptvoorwaarden.

### Voorbeeld: voorgesteld FP&A-capabilitycontract

```yaml
id: fpa.variance.calculate
owner_module: budgeting_fpa
feature_code: "01.03"
execution_mode: DIRECT
version: "1.0"

input:
  tenant_id: required
  user_context: required
  metric_id: required
  period: required
  entity_scope: required
  comparison_type: required
  comparison_version_id: required

permissions:
  - fpa.variance.read

effect: READ_ONLY
engine: budgeting_fpa.variance
verification:
  - valid_data_scope
  - version_consistency
  - unit_consistency
  - source_completeness
  - reconciliation

output:
  - actual
  - comparison
  - variance
  - variance_pct
  - materiality
  - drivers
  - source_snapshot
  - verification
  - evidence_refs
```

De YAML hierboven is een **nieuw voorstel**, geen bestaand manifest uit GitHub. De exacte toestemmingnamen moeten aansluiten op de huidige FP&A-permissieregistratie.

### 14.4 Registry-eisen

Iedere capability krijgt een stabiele identiteit, contractversie, implementatiestatus, toegestane uitvoeringsmodus, toegangsregels en resultaatstructuur.

Ook moet onderscheid bestaan tussen *Catalogued*, *Implemented*, *Verified Running*, *Disabled* en *Deprecated*. Een functie mag niet alleen omdat ze in de productcatalogus staat als operationeel aan de Chief of Staff worden aangeboden.

Dat voorkomt dat de AI een nog niet gebouwde capability probeert te gebruiken.

## 15. Execution Engine — hoe worden werkzaamheden gecoördineerd?

Ik zou de bestaande **Deep Agents + LangGraph**-basis behouden, maar de uitvoeringslaag verbreden.

De huidige runtime in `auto_ontology/harness/sidekick/crew.py` is vooral ontworpen om een aantal LLM-specialisten in te zetten. De nieuwe runtime moet ook volledige deterministische workflows en rechtstreekse capabilities kunnen organiseren.

### 15.1 Vier uitvoeringspaden

| Pad | Techniek | Wanneer |
|---|---|---|
| Direct | FastAPI / Python-capability / Gateway | KPI, metric read, variance, budget headroom |
| AI Function | Gecontroleerde LLM-aanroep met gestructureerde output | Commentary, documentextractie, rapporttekst |
| Workflow | Bestaande Work-engine, waar passend LangGraph voor agentische stappen | Budgetcyclus, forecastreview, post-gatecontrole |
| Investigation | Deep Agents / LangGraph met beperkte tools | Complexe multibron-diagnostiek |

### 15.2 Planning en dependencies

Het nieuwe execution plan moet een gerichte afhankelijkheidsgraaf ondersteunen.

Voorbeeld:

```mermaid
flowchart TD
    A["Resolve scope and versions"] --> B["Read validated variance"]
    B --> C["Investigate operational drivers"]
    B --> D["Read published forecast"]
    C --> E["Build scenario assumptions"]
    D --> E
    E --> F["Run scenario preview"]
    F --> G["Financial verification"]
    G --> H["Chief of Staff summary"]
```

De router moet afhankelijkheden expliciet kennen. Wanneer stap C faalt, mogen stappen die verplicht op C steunen niet stilzwijgend doorgaan alsof er geldige onderzoeksresultaten bestaan.

De huidige `crew.py` ondersteunt maar twee uitvoeringsgolven voor afhankelijkheden. Dat is niet voldoende als algemene dependency-engine. De nieuwe orkestratie moet dependency-aware zijn, met aparte grenzen voor het totale aantal taken, het aantal gelijktijdige taken en het toegestane kostenbudget.

### 15.3 State, checkpoints en herstel

De bestaande LangGraph-checkpointing wordt behouden voor langlopende agentische stappen.

Daarnaast gebruiken we de bestaande Work-state voor zakelijke processen en de bestaande databaseobjecten voor officiële financiële artifacts.

Belangrijk is dat deze drie soorten opslag niet door elkaar raken:

- Een **checkpoint** bewaart waar een technische uitvoering gebleven is.
- Een **trace** bewaart wat de uitvoering heeft gedaan.
- Een **business artifact** bewaart de formele financiële uitkomst, versie of beslissing.

Bij herstel moet een opnieuw uitgevoerde stap niet dubbel een scenario, taak of reviewobject aanmaken. Daarvoor zijn idempotency keys en expliciete statusovergangen nodig.

## 16. Data, Ontology, Context en Memory

### 16.1 Eén gedeelde financiële waarheid

De Chief of Staff, FP&A-module, dashboards en rapportagecapabilities moeten dezelfde KPI-definities en bronversies gebruiken.

De **Company Brain / Ontology is de gezaghebbende, gecertificeerde zakelijke kennis- en leeslaag** voor gebruikers en agents. Hier worden KPI-definities, bedrijfsobjecten, goedgekeurde bedrijfsfeiten, onderlinge relaties en bron-/versieherkomst eenduidig toegankelijk. De oorspronkelijke boekingen, forecastwaarden en Work-besluiten blijven duurzaam bewaard in de databases van de verantwoordelijke businessmodules; de Company Brain ontsluit deze feiten met verificatie, niet als een ongecontroleerde tweede financiële administratie. De semantic layer bepaalt de metricbetekenis, berekening, eenheden, geldige dimensies en publicatieregels.

Bijvoorbeeld:

- EBITDA van de groep is niet hetzelfde als EBITDA van Upstream.
- Actual vs Budget is niet hetzelfde als Actual vs Latest Estimate.
- Een gepubliceerde outlook is niet hetzelfde als een werkversie.
- kboe/d is geen maandvolume in kboe.
- Een ontbrekend budget is niet automatisch een budget van nul.

Die semantische regels moeten in data- en enginecontracten worden afgedwongen, niet alleen in agentprompts.

### 16.2 Waar staat welke informatie?

| Opslag | Inhoud | Wie mag wijzigen? |
|---|---|---|
| **Warehouse / bronintegraties** | GL, operationele data, HR-aggregaten, ERP, financiële actuals | Bronsystemen en geautoriseerde datapipelines |
| **Platform Store** | FP&A-plannen, scenario's, cases, instellingen, approvals | Geautoriseerde applicatieprocessen |
| **Predictive Store / MLflow** | Forecast-runs, modellen, validaties, tracking | Predictive Intelligence en governance |
| **Company Brain / Ontology — gecertificeerde zakelijke waarheid** | Canonieke entiteiten/KPI-definities, geverifieerde objecten en feiten, module-overstijgende relaties, bronnen en bewijs, SOP's en documenten | Geautoriseerde datastewards en gecontroleerde module-publicatieprocessen; agents lezen via toegestane capabilities |
| **Harness State** | Uitvoeringsstappen, checkpointreferenties, tijdelijke context | Agent-runtime |
| **Audit & Traces** | Wie, wat, wanneer, welke engine en welke uitkomst | Centrale platformlogging en auditprocessen |

### 16.3 De Context Builder

Iedere AI-uitvoering krijgt alleen de context die nodig en toegestaan is, via **Company Brain-discovery** én de effectieve moduletoewijzingen en datarechten van de gebruiker:

`User → Tenant → Module → Feature → Entity/BU → Period → Version → Metric → Evidence`.

Een gebruiker die een specifieke KPI in een dashboard opent, moet die context aan de Chief of Staff kunnen doorgeven zonder opnieuw alle filters uit te leggen.

De actieve dashboardcontext is echter slechts een *verwijzing*. De backend controleert zelfstandig of de gebruiker die data mag zien.

### 16.4 Memory is geen financiële bron

Memory mag voorkeuren, gebruikelijke formuleringen, werkwijzen en bevestigde conventies ondersteunen.

Memory mag nooit een gepubliceerde forecast, goedgekeurd budget of officieel KPI-resultaat vervangen.

Als een gebruiker eerder over een forecast van oktober sprak, mag dat de interpretatie van een vervolgvraag helpen. De financiële cijfers moeten opnieuw uit het toepasselijke bronresultaat worden opgehaald.


### 16.5 Moduletoegang en aparte opslag voor productmetingen en telemetry

De bestaande productcatalogus bevat **negen businessmodules en 52 features** (`modules/_platform/catalogue.yaml`). Elke module houdt zijn eigen Workspaces, dashboards, businesslogica, gegevenscontracten, Work-stappen, resultaten en gecontroleerde publicatie-events. Gedeelde diensten als Data Integration, Company Brain, BI & Digital Diagnostics, Predictive & Decision Intelligence, Chief of Staff en Work gelden niet automatisch als onbeperkte gebruikersrechten.

Gewone gebruikers krijgen één of meerdere modules expliciet toegewezen. **CFO en organisatie-Admin krijgen automatisch toegang tot alle modules die voor hun tenant zijn geactiveerd**, zonder handmatige moduletoewijzing. Voor alle rollen blijven entiteit/BU-datascope, geclassificeerde gegevens, actiebevoegdheden en functiescheiding gelden. Admin mag niet automatisch formele budgetbesluiten nemen, CFO wordt niet automatisch IT-beheerder. Dezelfde toegangscontrole geldt voor menu's, APIs, Workspaces, Gateway, ontology search, documentretrieval, agents en artifactdownloads. De bestaande code is op dit punt nog niet volledig in overeenstemming met het doelontwerp: `person_has_module` kent standaard open toegang en geen CFO-uitzondering.

**Productmetrics en ruwe telemetry horen niet bij financiële KPI's.** Gebruik afzonderlijke productanalytics- en OTel/MLflow-telemetrydatabases of streng geïsoleerde schemas, met eigen bewaartermijnen, toegangsrechten en privacybeleid. De Company Brain blijft de gezaghebbende laag voor gecertificeerde bedrijfsinformatie, niet voor alle UI-events en agenttraces. Zie het [normatieve V3.1-besluit](COMPANY_BRAIN_MODULAR_PLATFORM_AND_ACCESS.md) en het [eval-testplan](CHIEF_OF_STAFF_HARNESS_V3_EVAL_TEST_PLAN.md).

## 17. Verification, Governance en menselijke goedkeuring

Dit is binnen Frontier Finance geen optionele AI-functie. Het is een essentieel onderdeel van de architectuur.

### 17.1 Vier soorten verificatie

| Controle | Wat wordt gecontroleerd? |
|---|---|
| **Data Verification** | Bronvolledigheid, actuals-cutoff, datakwaliteit, scope en data-as-of |
| **Financial Verification** | Reconciliatie, units, boekhoudkundige definities, eliminaties, sign conventions |
| **AI Verification** | Onderbouwing van uitspraken, omgang met ontbrekend bewijs en scheiding tussen feiten en hypotheses |
| **Business Governance** | Permissies, SoD, materialiteit, menselijke approvals, versie- en publicatiestatus |

Niet iedere verificatie moet door een tweede LLM worden uitgevoerd.

Integendeel: harde controles worden deterministisch uitgevoerd. Een onafhankelijke AI-review is aanvullend voor kwalitatieve aspecten.

### 17.2 Implicatie voor de bestaande post-gate review

Jullie FP&A-specificatie vereist een onafhankelijke **post-gate final review** na iedere formele businessbeslissing. Die eis blijft volledig behouden.

De huidige implementatie in `auto_ontology/server/work/gate_review.py` combineert al deterministische controles met een reviewfunctie en een beleidsbeslissing.

In de nieuwe architectuur wordt dit een gedeelde reviewcapability, bijvoorbeeld `work.gate.final_review`.

De Chief of Staff mag de review tonen, toelichten of een vervolgactie voorstellen. Hij is **niet** degene die de geldige businessbeslissing zelfstandig kan omzeilen.

Bij een harde financiële fout moet de workflow geblokkeerd blijven. Wanneer de AI-review niet beschikbaar is, mag dat niet als een geslaagde review worden geregistreerd.

Bij gewijzigde brondata of een gewijzigde artifacthash wordt de vorige review stale en moet de toepasselijke herbeoordeling plaatsvinden.

---

# Deel IV — Agent UX, beheer en implementatie

## 18. De frontend: wat ziet de gebruiker?

Ik zou de bestaande Frontier Finance-interface behouden: compacte dashboards, interactieve charts, centrale pop-ups, workbenches en een afzonderlijke Work-omgeving.

De agentarchitectuur verandert vooral wat er **achter de knoppen** gebeurt.

### 18.1 Dashboard

Bij het openen van een dashboard worden de financiële resultaten geladen. De gebruiker hoeft niets aan de Chief of Staff te vragen.

Elke widget kan het volgende tonen:

| Element | Inhoud |
|---|---|
| KPI of visualisatie | Gevalideerde waarde of reeks |
| Context | Entiteit, periode, vergelijking en valuta |
| Freshness | Bronpeildatum en gebruikte versie |
| Calculation status | Berekend, onvolledig, stale of reconciled |
| AI Insights | Opgeslagen AI-interpretatie, indien beschikbaar |
| Actions | Drilldown, Analyse, Investigate, Open Workflow |

De belangrijkste regel: **een AI-fout mag een technisch geldig dashboard niet volledig onbruikbaar maken**. De KPI's en grafieken blijven beschikbaar; het AI-gedeelte kan afzonderlijk aangeven dat een analyse ontbreekt.

### 18.2 Contextuele Analyse-pop-up

Bij ✦ Analyse blijft de bestaande visualisatie zichtbaar, naast de relevante bevindingen.

Ik zou de pop-up standaard deze inhoud geven:

| Tab | Functie |
|---|---|
| **AI Insights** | Belangrijkste inzichten, verklaringen, onzekerheden en aanbevelingen |
| **Structure** | Hiërarchische uitsplitsing en berekende drivers |
| **Evidence** | Onderliggende data, documenten, bronversies en controles |
| **Investigation** | Alleen bij een complex onderzoek: hypotheses, uitgevoerde stappen en nog openstaande vragen |

De Investigation-tab is een mogelijke uitbreiding. Het is niet nodig om voor iedere widget vier tabs af te dwingen.

### 18.3 Chief of Staff-panel

Wanneer de gebruiker vanuit het dashboard een open vraag stelt, verschijnt een contextbewust chatpaneel zonder dat het dashboard zijn filters en status verliest.

De Agent Workspace toont niet langer uitsluitend avatars van aangeroepen specialist-agents. Hij toont ook de feitelijke uitvoering.

Bijvoorbeeld:

> **Chief of Staff**
>
> Onderzoek naar Upstream-performance
>
> 1. **Financial baseline** — Varianceberekening · Directe engine
> 2. **Driver analysis** — Performancegegevens en berekende bijdragen
> 3. **Forecast impact** — Gekozen forecastversie + simulatie
> 4. **Finance verification** — Bronnen, versies en reconciliatie
>
> *Conceptuele uitvoeringstijdlijn. De stappen zijn geen daadwerkelijk uitgevoerde run.*

Alleen wanneer echt een afzonderlijke agent wordt gestart, verschijnt die agent met zijn eigen status, taak, gebruikte tools en bevindingen.

Dat is transparanter dan bij iedere backendberekening een denkbeeldige agent te laten zien.

### 18.4 Workspaces

In Work behoudt de gebruiker de huidige proceservaring: een workspace, taken, eigenaren, deadlines, gates, documentatie en beslissingen.

AI kan:

- Een conceptcommentaar voorbereiden.
- Een ontbrekend bewijsstuk signaleren.
- Een bestaand forecastresultaat controleren.
- Een investeringsvoorstel samenvatten.
- Een onafhankelijke post-gatereview uitvoeren.

De **Work-engine** blijft echter verantwoordelijk voor de formele processtatus. De agent mag geen eigen parallelle approvalstatus onderhouden.

## 19. Agent Store en Admin Control Center

Ik zou de Agent Store uit twee samenhangende weergaven laten bestaan.

### 19.1 Businessweergave: Module Agent Passport

Een beheerder ziet bijvoorbeeld:

> **Budgeting & FP&A**
>
> Module Agent · Planning & Performance
>
> | Onderdeel | Inhoud |
> |---|---|
> | Capabilities | Budget · Forecast · Variance · Scenarios · Workforce · CapEx |
> | Execution modes | Direct · AI Function · Workflow · Investigation |
> | Data rights | Tenant · Entity · Business Unit · Cost Centre |
> | Governance | Finance controls · Human gates · Audit |
>
> Detailtabs: Capabilities · Models & Skills · Permissions · Runs · Quality · Settings
>
> *Voorgestelde Admin-weergave; niet de huidige Agent Store.*

### 19.2 Technische weergave: uitvoeringsprofiel

Hier kan een beheerder per capability of autonome agent instellingen zien en aanpassen, binnen harde platformgrenzen.

Belangrijke instellingen:

| Instelling | Functie |
|---|---|
| Enabled / Disabled | Functie beschikbaar maken of uitschakelen |
| Allowed execution modes | Bijvoorbeeld alleen lezen of ook scenario-preview |
| Model & provider | Het toegestane model voor AI-functies |
| Skills | Welke goedgekeurde methodieken beschikbaar zijn |
| Tool permissions | Welke concrete capabilities mogen worden aangeroepen |
| Data scope | Organisatie-, entiteit-, BU- en andere beperkingen |
| Concurrency | Hoeveel uitvoeringen tegelijkertijd mogen lopen |
| Timeouts / retries | Uitvoering stoppen of veilig herhalen |
| Model budget | Tokens en geschatte kosten begrenzen |
| Approval policy | Welke acties menselijke goedkeuring vereisen |
| Verification policy | Welke financiële controles verplicht zijn |
| Audit / retention | Welke gegevens waar en hoe lang worden bewaard |

De huidige `sidekick/settings.py` en `sidekick/runtime.py` hebben hier al een deel van de configuratie voor. De nieuwe architectuur moet deze instellingen echter consequent toepassen op **alle vier de uitvoeringsmodi**, niet alleen op Deep Agents-runs.

### 19.3 Agent Store versus Capability Library

Dit onderscheid zou ik ook in de UI maken:

**Agent Store** toont wie of wat verantwoordelijk is voor intelligent werk, welke businessmodules beschikbaar zijn en welke AI-capaciteiten daadwerkelijk draaien.

**Capability Library** toont de uitvoerbare functies en hun contracten, inclusief functies zonder LLM.

De twee zijn gekoppeld, maar niet identiek. Zo kun je een module-agent uitschakelen zonder automatisch alle gewone financiële berekeningen voor de dashboards uit te schakelen.

## 20. Automations en proactieve AI

De architectuur moet niet afhankelijk zijn van een gebruiker die actief een vraag stelt.

Voor Budgeting & FP&A zie ik drie belangrijke soorten triggers:

| Trigger | Voorbeeld | Actie |
|---|---|---|
| **Data event** | Nieuwe maandafsluiting beschikbaar | Variances berekenen, materialiteit controleren |
| **Schedule** | Periodieke forecastreview | Forecastkwaliteit en relevante veranderingen beoordelen |
| **Workflow event** | Menselijke approval geregistreerd | Verplichte post-gatereview starten |

Deze triggers voeren bestaande capabilities uit.

De resultaten verschijnen daarna in de relevante dashboardwidgets, Home Insights, cases of Workspaces.

Bijvoorbeeld: een maandelijkse variance-detectie hoeft geen chat te openen. De backend controleert de financiële gegevens, maakt waar nodig cases aan en kan conceptcommentary voorbereiden. De gebruiker ziet die resultaten wanneer hij het Performance-dashboard opent.

Belangrijk: AI-insights die een financiële beslissing ondersteunen moeten opnieuw worden gevalideerd als de brondata of gekozen baseline verandert. Een oude analyse mag niet ongemerkt als actueel worden gebruikt.

## 21. Technische stack en integratiekeuzes

We bouwen geen tweede architectuur naast Frontier Finance. We gebruiken de bestaande voorzieningen als fundament.

| Architectuurlaag | Keuze |
|---|---|
| Frontend | Bestaande Next.js/React-applicatie |
| Dashboards | Bestaande PackDashboard, cockpit- en widgetcomponenten |
| AI Experience | Bestaande Chief of Staff-chat, Agent Workspace en OpenUI |
| Backend | Bestaande FastAPI-services |
| Agent Runtime | Bestaande Deep Agents + LangGraph-integratie |
| Workflow | Bestaande Work-engine en post-gate review |
| Capability Gateway | Bestaande governed gateway, uit te breiden |
| Data & Semantics | Bestaande warehousebindings en NVIDIA Auto Ontology |
| Predictive Intelligence | Bestaande forecasting-, model- en evaluatieservices |
| Simulation & Optimization | Bestaande FP&A-engines en gespecialiseerde solvers |
| Model governance | Bestaande modelversies, approvals en MLflow |
| State & Audit | PostgreSQL, bestaande run- en auditregistraties |
| Observability | Bestaande traces en AI-budgets; MLflow/OpenTelemetry-integratie gericht uitbreiden |
| Validation | Pydantic en bestaande platform-/modulechecks |
| Security | Bestaande identity, tenant, tool policy, FP&A-scopes en Work-rollen |

Dit is een **hergebruikstrategie**, geen bewijs dat elk genoemd onderdeel al volledig gekoppeld en productiegeverifieerd is. Vooral capabilitycontracten, cross-module orchestration en gezamenlijke runtracing moeten nog worden uitgewerkt.

Ook zou ik nu niet standaard extra frameworks voor agents, chat-UI of workflows introduceren. Eerst moeten de bestaande componenten aantoonbaar tekortschieten.

---

# Deel V — Concrete werking van begin tot eind

## 22. Voorbeeld 1 — “Wat is de laatste EBITDA-forecast?”

Dit is een gewone financiële vraag, geen autonoom onderzoek.

| Stap | Verantwoordelijke | Actie |
|---|---|---|
| 1 | Chief of Staff | Herkent `FORECAST_READ` |
| 2 | Capability Router | Selecteert de FP&A-forecast-readcapability |
| 3 | Forecast Service | Bepaalt de officiële forecastversie volgens status en scope |
| 4 | Data/Engine | Haalt de gepubliceerde waarde of bijbehorende gevalideerde berekening op |
| 5 | Verification | Controleert periode, versie, entiteit en bron |
| 6 | Chief of Staff | Antwoordt met waarde, status en bron |

**Nieuwe ML-forecast:** nee.  
**Nieuwe officiële planningversie:** nee.  
**Autonome subagent:** niet nodig.

De gebruiker kan vervolgens vanuit het antwoord de Forecast Widget openen.

## 23. Voorbeeld 2 — “Waarom is Upstream onder budget?”

Dit is een analytische vraag. Zij kan meer werk vereisen, maar hoeft niet automatisch een grote agentloop te starten.

| Stap | Verantwoordelijke | Actie |
|---|---|---|
| 1 | Chief of Staff | Herkent `VARIANCE_INVESTIGATION` en scope |
| 2 | Variance Engine | Haalt/berekent Actual vs Budget |
| 3 | Finance Controls | Controleert de vergelijking en reconciliatie |
| 4 | Diagnostics Capability | Onderzoekt relevante financiële en operationele drivers |
| 5 | AI Function | Schrijft een conceptverklaring op basis van ondersteunde bevindingen |
| 6 | Investigator, indien nodig | Onderzoekt ontbrekende oorzaken met aanvullende bronnen |
| 7 | Chief of Staff | Geeft feiten, hypothesen, risico's en vervolgstappen terug |

**Nieuwe forecast:** nee.  
**Nieuwe varianceberekening:** mogelijk.  
**Nieuwe commentary:** mogelijk.  
**Nieuwe variancecase:** alleen via de daarvoor bedoelde detectie-/caseflow.  
**Autonome subagent:** alleen wanneer het onderzoek dat rechtvaardigt.

In het nieuwe ontwerp mag de gewone `variance.read`-aanroep geen onbedoelde casecreatie veroorzaken. De huidige `variance.view()` roept nog `refresh_cases()` aan; dat moet worden losgekoppeld.

## 24. Voorbeeld 3 — “Wat als Brent 10% daalt en productie 5% afneemt?”

Hier wil de gebruiker geen bestaande financiële waarheid lezen, maar een hypothetische situatie onderzoeken.

| Stap | Verantwoordelijke | Actie |
|---|---|---|
| 1 | Chief of Staff | Herkent `SCENARIO_PREVIEW` |
| 2 | Capability Router | Selecteert de juiste toegestane scenariocapability |
| 3 | Scenario Engine | Leest de gekozen baseline en bijbehorende drivers |
| 4 | Scenario Engine | Past de hypothetische wijzigingen toe |
| 5 | Financial Engine | Berekent impact op P&L, balans en cashflow |
| 6 | Finance Controls | Controleert constraints, units, gesloten perioden en reconciliatie |
| 7 | AI Function, indien gewenst | Licht gevolgen en onzekerheden toe |
| 8 | Frontend | Toont een interactieve scenario-preview met expliciete aannames |

**Nieuwe simulatie:** ja.  
**Bestaande forecast gewijzigd:** nee.  
**Scenario opgeslagen:** nee, tenzij expliciet gekozen.  
**Officiële outlook gepubliceerd:** nee.

De gebruiker kan daarna het scenario opslaan, vergelijken met andere scenario's of aanbieden in de relevante Work-cyclus.

## 25. Voorbeeld 4 — “Bereid onze maandelijkse management review voor”

Dit is een workflowopdracht, geen losse KPI-vraag.

De workflow start vanuit W04 Maandrapportage en gebruikt de juiste periode, entiteiten en financiële versies.

De uitvoering kan vervolgens de relevante KPI's ophalen, materiële variances controleren, bestaande verklaringen en uitzonderingen verzamelen, forecastbewegingen analyseren en conceptcommentary voorbereiden.

De AI kan een managementsamenvatting en voorgestelde acties maken. De Work-engine registreert wie de resultaten moet beoordelen, welke informatie ontbreekt, welke gates gelden en wanneer een officiële publicatie is toegestaan.

De Chief of Staff kan de workflow openen en toelichten, maar hoeft niet de eigenaar van iedere onderliggende stap te zijn.

---

# Deel VI — Impact op de bestaande FP&A-module

## 26. Wat blijft precies behouden?

Dit is belangrijk omdat de nieuwe agentarchitectuur geen aanleiding mag zijn om werkende FP&A-functionaliteit opnieuw te bouwen.

| Bestaand onderdeel | Besluit |
|---|---|
| Dashboard engine en bestaande widgets | Behouden |
| Forecast / Drivers / Model-widget | Behouden |
| Planningtabs Budget, Forecast, Scenarios, Workforce en Drivers | Behouden |
| Variance Tree, waterfalls, KPI's en pop-ups | Behouden |
| `modules/budgeting_fpa/engine/` | Behouden en waar nodig corrigeren |
| Predictive Intelligence | Behouden als eigenaar van ML-forecasting |
| Scenario Simulation en Optimization | Behouden |
| `fpa_plan`, `fpa_scenario`, `fpa_variance_case` en andere FP&A-objecten | Behouden |
| Workspaces, approvals en post-gate final review | Behouden |
| AI Insights en hun bewijsreferenties | Behouden, betrouwbaarheid verbeteren |
| Tenant- en datascopebeveiliging | Behouden en end-to-end afdwingen |
| Agent Store en Chief of Staff | Behouden, structurering veranderen |

### De zeven bestaande workflowfamilies

De FP&A-specificatie benoemt:

| Code | Workflow |
|---|---|
| W01 | Jaarbudget |
| W02 | Forecastcyclus |
| W03 | Budgetbeheer |
| W04 | Maandrapportage |
| W05 | Investeringsproject |
| W06 | Personeelsplan |
| W07 | Peer Benchmarking Review |

De huidige `workspaces.py` ondersteunt daarnaast `W01S` voor budgetsubmissions en heeft voorkeuren voor vernieuwde Planning & Performance-procestemplates. Die huidige inrichting moet bij de implementatie leidend zijn. We mogen niet blind de oorspronkelijke W01-stappen herstellen als ze later bewust zijn herzien.

**De nieuwe agentarchitectuur koppelt capabilities aan deze processen; zij vervangt hun businesslogica niet.**

## 27. Wat moet er in de bestaande code veranderen?

*Onderstaande prioriteiten vormen mijn voorgestelde migratiebacklog. Ze zijn geen claim dat de wijzigingen al zijn uitgevoerd.*

| Prioriteit | Onderdeel | Vereiste verandering |
|---|---|---|
| P0 | `modules/budgeting_fpa/module.yaml` | Features loskoppelen van de verplichting één autonome agent per feature te hebben |
| P0 | Capability Registry | Module-, capability-, AI-function- en autonome runtime-identiteiten scheiden |
| P0 | `sidekick/tools.py` | Getypeerde FP&A-capabilities aanbieden in plaats van vooral generieke SQL, forecast-read en what-if |
| P0 | `sidekick/team.py` | Overlappende feature-specialisten niet langer standaard als afzonderlijke Deep Agents-runs aanbieden |
| P0 | Variance Engine | Openstaande juistheids-, scope-, versie- en reconciliatieproblemen oplossen |
| P0 | Forecastcontract | Predictive Forecast, Financial Forecast en Official Outlook expliciet onderscheiden |
| P0 | Security & Action Policy | READ, CALCULATE, SIMULATE, SAVE en PUBLISH afzonderlijk autoriseren |
| P1 | `sidekick/crew.py` | Dependency-aware uitvoering, gescheiden concurrency-/taaklimieten en gestructureerde resultaten |
| P1 | Dashboard/chatintegratie | Exacte dashboardcontext en resultaatreferenties doorgeven |
| P1 | Agent Store | Capabilityoverzicht en technische runtimes gescheiden maar gekoppeld tonen |
| P1 | Observability | Uniforme IDs, actuele kosten, uitvoeringstraces en kwaliteitsstatus |
| P2 | Cross-module orchestration | FP&A verbinden met Treasury, Commercial en overige operationele modules |
| P2 | Proactive Intelligence | Geplande detectie, reviews en gecontroleerde aanbevelingen uitbreiden |

### Belangrijke technische correctie

De huidige `sidekick/tools.py` biedt `read_forecast()` en `what_if()` aan, maar geen volledig getypeerde reeks FP&A-acties voor de onderscheiden financial planning-, variance- en scenariocapabilities.

De nieuwe integratie moet daarom **directe servicecontracten** aanbieden in plaats van de Chief of Staff alles via vrije SQL te laten reconstrueren.

Hierbij blijft de bestaande governed gateway de verplichte toegangspoort. We moeten geen tweede parallelle tool-securitylaag maken.

## 28. Voorgestelde implementatieroadmap

Ik zou dit in zes uitvoerbare fasen organiseren.

**R1 — Baseline & Correctness**

Leg de bestaande UX, API's, data, testresultaten en Agent Registry vast. Repareer de financiële P0-problemen van de Variance Engine en stel vast welke forecast- en scenarioversies officieel mogen zijn.

**R2 — Capability Contracts**

Introduceer één modulegerichte Capability Registry, getypeerde FP&A-inputs en -outputs, toegangsregels en onderscheid tussen de verschillende uitvoeringsmodi. Maak de eerste capabilities read-only of simulatief.

**R3 — Chief of Staff-integratie**

Laat de Chief of Staff Forecast Read, Variance Calculation, Budget Control en Scenario Preview rechtstreeks aanroepen. Behoud de bestaande agentruntime als fallback tijdens migratie en verwijder overlappende routes pas na vergelijkingstests.

**R4 — Contextuele AI & Work**

Koppel dashboardcontext, AI-pop-ups, rapportage en bestaande Work-gates aan de nieuwe capabilitycontracten. Introduceer conditionele diepe onderzoeken met volledige evidence en uitvoeringsstatus.

**R5 — Admin, Observability & Evals**

Bouw de vernieuwde Module Agent Passport, technische capabilityinstellingen, kosten- en tracingoverzichten en vergelijkende benchmarks. Bewijs dat de nieuwe router beter of goedkoper presteert waar het ertoe doet.

**R6 — Enterprise Hardening & Uitrol**

Test concurrency, recovery, cross-tenantisolatie, stale versies, idempotency en alle formele gates. Breid het bewezen patroon daarna uit naar Treasury, Record-to-Report en andere modules.

## 29. Test- en acceptatiecriteria

De migratie is pas geslaagd als zowel de financiële juistheid als de gebruikerservaring intact blijft.

| Categorie | Minimale acceptatiecriteria |
|---|---|
| **Functioneel** | Bestaande dashboards, widgets, Planning-tabs en workspaces blijven beschikbaar |
| **Routing** | Eenvoudige read-vragen starten geen onnodige autonome agents |
| **Forecast** | Een read-vraag creëert geen nieuwe forecast-run of officiële planversie |
| **Scenario** | Preview verandert geen officiële baseline of gesloten actuals |
| **Variance** | Exacte comparator, scope, eenheden en onafhankelijke financiële reconciliatie |
| **Stale data** | Oude AI-uitleg wordt niet als actueel of geschikt voor sign-off gepresenteerd |
| **Autorisatie** | Geen toegang buiten gebruikersscope of tenant, ook niet via gedelegeerde agents |
| **Governance** | Geen AI-goedkeuring die een hard control, SoD of officiële gate omzeilt |
| **Betrouwbaarheid** | Retries creëren geen dubbele scenarios, cases, taken of approvals |
| **Observability** | Elke capabilityaanroep, modelrun en formele beslissing is traceerbaar |
| **Prestatie** | Vergelijkende evaluatie van correcte antwoorden, p50/p95-latency en kosten per taak |
| **Regressie** | Bestaande FP&A- en harness-tests blijven slagen en nieuwe scenario's zijn toegevoegd |

Ik zou de huidige Chief of Staff met feature-specialisten vergelijken met de nieuwe capabilitygerichte versie op dezelfde representatieve financiële vragen.

De eerdere repositorymeting bevatte al een duidelijke aanleiding: 30 van 67 specialist-runs deden uitsluitend leeswerk dat de Chief of Staff zelf kon afhandelen. Maar een definitieve prestatieverbetering moet nog met nieuwe metingen worden aangetoond.

## 30. Wat is er al, wat is nieuw en wat blijft open?

| Onderdeel | Huidige status op basis van de bekeken bronnen |
|---|---|
| Chief of Staff met Deep Agents | Aanwezig in de code |
| Functionele specialist-agents | Aanwezig in de code |
| Agent Registry en modelrunregistratie | Aanwezig in de code |
| FP&A-dashboard- en widgetintegratie | Aanwezig in de code |
| FP&A-financiële engines | Aanwezig; specifieke varianceproblemen staan open |
| Predictive Forecasting | Aanwezig; officiële runs vragen aparte governance |
| Scenario Preview en Save | Aanwezig |
| Post-gate final review | Aanwezig, met beschreven tests en controles |
| Uniforme viermodi-capabilityrouter | **Voorgesteld** |
| Modulegerichte agentidentiteit als primair orkestratiemodel | **Voorgesteld** |
| Gedeelde, getypeerde FP&A-agenttools | **Gedeeltelijk; uitbreiding nodig** |
| Contextuele chat met volledig gestructureerde dashboardreferenties | **Uitbreiding nodig** |
| Eén geharmoniseerde Variance Engine voor alle FP&A-oppervlakken | **Nog niet bevestigd; review OPEN** |
| Cross-module multi-enginebenchmark | **Nog te bouwen** |
| Alle negen module-agents operationeel | **Niet aangetoond** |

De implementatiematrix van de FP&A-module vermeldt veel onderdelen als `VERIFIED_RUNNING` op basis van eerdere tests. Dat is historische verificatiedocumentatie; ik heb voor deze outline geen nieuwe runtime- of browsertests uitgevoerd.

---

## 31. Definitieve architectuurbeslissingen

Dit zijn de beslissingen die ik als uitgangspunt voor het technische ontwerp zou vastleggen.

| ID | Architectuurbeslissing |
|---|---|
| AG-001 | Eén Chief of Staff als centrale persoonlijke AI-interface |
| AG-002 | Iedere businessmodule heeft één logisch intelligent domein, niet noodzakelijk één altijd actieve LLM |
| AG-003 | Features bestaan uit herbruikbare, getypeerde backend- en AI-capabilities |
| AG-004 | Vier uitvoeringsmodi: DIRECT, AI_FUNCTION, WORKFLOW en AGENT |
| AG-005 | READ, CALCULATE, RUN_FORECAST, SIMULATE, DRAFT, SAVE, SUBMIT en PUBLISH zijn afzonderlijke acties |
| AG-006 | Financial engines en de gedeelde semantic layer zijn eigenaar van financiële berekeningen en definities |
| AG-007 | Bestaande gepubliceerde resultaten worden hergebruikt wanneer de vraag om een bestaande uitkomst gaat |
| AG-008 | Nieuwe forecast-runs, simulaties en formele businessversies krijgen expliciete governance |
| AG-009 | Dashboard, Workbench, Chat en Work zijn gelijkwaardige ingangen naar dezelfde capabilities |
| AG-010 | Autonome subagents worden alleen bij aantoonbare taakcomplexiteit ingezet |
| AG-011 | Iedere uitvoering krijgt een gestructureerd resultaat met scope, versies, verificatie en bewijsreferenties |
| AG-012 | Alle rechten en harde financiële controles worden server-side afgedwongen |
| AG-013 | De bestaande Work-engine blijft eigenaar van formele processtatus en goedkeuringen |
| AG-014 | De bestaande Agent Registry, traces, modelgovernance en evaluaties worden uitgebreid in plaats van vervangen |
| AG-015 | Budgeting & FP&A wordt de eerste referentie-implementatie voordat het patroon over alle modules wordt uitgerold |

## Conclusie

**De beoogde architectuur is niet “een chatbot met negen agents”. Het is een financieel capability-platform waarin AI op verschillende niveaus is ingebouwd.**

De Chief of Staff begrijpt wat de gebruiker wil. De Capability Router bepaalt welke toegestane functie nodig is. De financiële engine voert de berekening uit. Een LLM helpt waar interpretatie, onderzoek of tekstgeneratie waarde toevoegt. Het governanceplatform controleert en registreert de uitkomst.

Voor Budgeting & FP&A betekent dat concreet:

- Bestaande forecasts worden gelezen; nieuwe runs ontstaan uitsluitend via een expliciet toegestaan uitvoeringspad.
- Variances worden door gecontroleerde financiële logica berekend; AI onderzoekt en verklaart.
- Scenario's worden gesimuleerd op een vastgelegde baseline; opslaan en publiceren zijn afzonderlijke acties.
- Budgeting, Workforce en CapEx behouden hun deterministische berekeningen, bestaande widgets en bedrijfsprocessen.
- De Chief of Staff kan al deze onderdelen combineren zonder dat voor iedere feature een aparte LLM-agent hoeft te draaien.

**Mijn eerste bouwprioriteit is het uniforme FP&A Capability Contract, direct gevolgd door de noodzakelijke correcties aan de Variance Engine.** Daarmee ontstaat de technische basis waarop dashboardacties, AI-pop-ups, Workflows en de Chief of Staff betrouwbaar dezelfde financiële resultaten kunnen gebruiken.

### Geraadpleegde ontwerpbronnen

De outline bouwt voort op de bestaande Frontier Finance Harness Engineering-outline, de FP&A-specificatie v2 en de huidige repository. De belangrijkste rechtstreeks gecontroleerde bestanden zijn [FP&A Design](../fpa/DESIGN.md), [Implementation Matrix](../fpa/FEATURE_IMPLEMENTATION_MATRIX.md), [Chief of Staff Runtime](../../auto_ontology/harness/sidekick/agent.py) en de [Variance Engine-review](../reviews/2026-11-20T1655Z-variance-engine-review.md).

De keuze voor zo eenvoudig mogelijke agentorkestratie en expliciete scheiding tussen tools, workflows en agents is daarnaast getoetst aan [OpenAI — A Practical Guide to Building AI Agents](https://openai.com/business/guides-and-resources/a-practical-guide-to-building-ai-agents/) en [Anthropic — Building Effective Agents](https://www.anthropic.com/engineering/building-effective-agents).
