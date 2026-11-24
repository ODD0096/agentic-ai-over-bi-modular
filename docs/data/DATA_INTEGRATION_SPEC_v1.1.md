# FRONTIER FINANCE — Data Integration & Management
## Gedetailleerde product-, functionele en technische specificatie · v1.1

**Datum:** 12 november 2026  
**Status:** Ontwerpspecificatie / nog niet geïmplementeerd als één productmodule. **Versie 1.1:** Dagster-architectuur, uitvoerige Admin Console, security/roles, teststrategie en roadmap toegevoegd.  
**Repository-baseline:** [`ayoubse/Agentic-AI-over-BI`](https://github.com/ayoubse/Agentic-AI-over-BI), `main` op commit `fd39c0704d51e9dfd5082a6ca977d3d3dd9f417f` (bij onderzoek)  
**Primair voorbeeld:** Qarnet Energy Group — Annual Budget FY2027, *Set Financial Targets*  
**Andere demo-tenants:** Cedarline Group, Azirra Basin Energy, Sahra Gulf Bank  
**Bevoegde gebruikers:** Platform Admin, Organisation Admin, Data Engineer, Data Steward, Data Product Owner, Financial Controller, Head of FP&A, Budget Owner, Auditor  
**Verantwoording:** Dit document onderscheidt bestaande repository-code, marktgeïnspireerde patronen en nieuwe ontwerpvoorstellen. *Een ontwerpidee is geen claim over bestaande runtime-functionaliteit.*

---

## 0. Executive decision

**Positionering.** Frontier Finance transformeert verspreide enterprise-data tot gecontroleerde, herleidbare en AI-ready Finance Data Products. We bouwen geen generiek alternatief voor Databricks, Microsoft Fabric of Palantir. We integreren bestaande extractie-, transformatie-, data-quality- en lineage-libraries in een finance-native control plane met de bestaande Frontier Finance-ontology, Sidekick en workflows.

**Vier capabilities:**

1. **Data Integration:** connecties, bronontdekking, synchronisatie, mapping en verwerking.
2. **Data Quality & Reconciliation:** validaties, financiële aansluiting, exception management en herstel.
3. **Data Catalog & Lineage:** ontdekking, metadata, eigenaar, herkomst, impact en classificatie.
4. **Data Products:** versioneren, testen, certificeren, publiceren en consumeren.

**UX-besluit.** Eén aparte **Data Operations**-ervaring onder Admin voor beheer; één vertrouwde **Data Catalog** voor geautoriseerde Finance-gebruikers. De huidige Admin-secties Connections, Metrics, Zones, Tags, Rules, Sensitive Data en Semantic Compilation blijven behouden en worden logisch samengebracht, niet gedupliceerd.

**Orkestratiebesluit.** **Dagster OSS is de voorkeurskandidaat voor asset-gebaseerde data-pipeline-orkestratie**, onder voorbehoud van een kleine POC, runtime/integratie-/securitycheck en licentietoets. Dagster beheert materialisaties, afhankelijkheden, retries, schedules/sensors en asset checks; Frontier Finance beheert business-autorisatie, finance-governance, approvals en Data Product-certificering. De huidige metadata-ingestion en semantic scheduler worden als Dagster-assets aangeroepen of behouden als expliciet afgebakende services — niet parallel dubbel gepland. Geen Dagster-implementatie claimen voordat de POC is uitgevoerd.

**Architectuurbesluit.** Maak onderscheid tussen:
- **Business data ingestion / ELT:** verplaatst fysieke transacties, bestanden en events van source naar raw/standardized/curated.
- **Metadata ingestion:** ontdekt tabellen, kolommen en schema's, embedt metadata en compileert de bestaande semantic layer.
- **Document/knowledge ingestion:** extraheert, versieert, indexeert en autoriseert documenten met tekstpassage-evidence.

**Releasegrens.** Geen productie-SAP-connector claimen totdat een echte SAP-autorisatie, gekozen extractiemethode, licentie- en technisch testtraject zijn afgerond. Voor de demo simuleren we SAP-achtige brondata in aparte source stores, lezen die in een directionele pipeline en laden de gevalideerde Finance Data Products. Niet opnieuw seeden vóór het runtime data-inventory is beoordeeld.

---

## 1. Productdoelen en niet-doelen

### 1.1 Te bereiken business outcomes

| ID | Business outcome | Hoe gemeten |
|---|---|---|
| BO-01 | Finance ziet onmiddellijk of een bron klaar is voor budgeting | Readiness per data product en proces, met geldige snapshot-ID |
| BO-02 | Datafouten bereiken geen officieel financieel proces onopgemerkt | Fail-closed op harde controles; blokkades zichtbaar in Work |
| BO-03 | Een financieel getal is te herleiden tot de oorsprong | KPI → definitieversie → berekening → snapshot → bronrij/-bestand waar technisch mogelijk |
| BO-04 | Een wijzigingen in een SAP-schema is niet stilzwijgend destructief | Contract-diff, downstream-impact, staged review |
| BO-05 | Eén data product wordt hergebruikt in planning, BI, forecasting en Sidekick | Consumer-dependency register + gedeelde contractversies |
| BO-06 | Beheerders kunnen de dataketen herstellen zonder handmatige SQL in productie | Re-run, pause, quarantine, backfill via expliciete bevoegdheden en audit |
| BO-07 | Nieuwe demo-data kan realistisch, reproduceerbaar en aantoonbaar correct worden geladen | Deterministische seeds, checksums, onafhankelijke finance reconciliaties |

### 1.2 Niet-doelen voor v1

- Geen eigen Spark/Flink-engine bouwen.
- Geen volledige herbouw van Microsoft Fabric, Databricks Unity Catalog, OpenMetadata of DataHub.
- Geen vervanging van SAP FI/CO, SAP BPC, Anaplan of een ERP-posting engine.
- Geen automatische correctie van het originele ERP-grootboek of leverancierstransacties door AI.
- Geen onbeperkte generieke agent die willekeurige connector-credentials of willekeurige SQL/DDL kan gebruiken.
- Geen aanname dat metadata-ingestion gelijkstaat aan echte business-data-ETL.
- Geen massale seed/DB-reset totdat de nieuwe data inventory per tenant is vastgesteld.

### 1.3 Relationele grenzen

| Component | Is de eigenaar van | Is niet de eigenaar van |
|---|---|---|
| Data Integration & Management | Extracties, transformaties, DQ, publicatie, source-vintage, data lineage | Zakelijke KPI-definitie of finale Finance-beslissing |
| Shared Ontology & Semantic Layer | Business objecttypes, relaties, woordenboek, goedgekeurde metrics, semantische bevoegdheden | Originele SAP-transaction storage |
| AI Sidekick / Harness | Doelgericht toolgebruik, voorstellen, evidence-samenvattingen | Directe autorisatie of goedkeuring van data- en budgetcorrecties |
| Budgeting & FP&A | Planningversies, targets, budgetten, reconciliatie, Finance workflow | Connector-configuraties en ingestion job runtime |
| Work / Governance | Taken, goedkeuringen, separation of duties, audit van beslissingen | Brondata of gevalideerde SQL berekeningen |

---

## 2. Marktbenchmark: wat nemen we over?

### 2.1 Databricks

**Geverifieerde patronen uit officiële documentatie**

- Lakeflow Connect: incrementele ingestie geïntegreerd met orkestratie en governance.
- Lakeflow / Spark Declarative Pipelines: SQL/Python declaratieve transformatiestappen, materialized/streaming outputs, dependency-resolutie.
- Medallion: **Bronze = raw**, **Silver = gecontroleerd**, **Gold = business-ready**; de namen zijn architectuurmetaforen, geen reden om Spark te installeren.
- Expectations: expliciete **warn / drop / fail**-afhandeling, met monitoring. Frontier voegt **quarantine** en **manual override with reason** toe als eigen workflowmechanismen.
- Unity Catalog: dataset- en kolomlineage, toegangsbeheer, ownership, kwaliteitsmonitoring en dataclassificatie.

**Vertaling naar Frontier:** een SQL/Python transformatiegrafiek met configureerbare expectations en een kwaliteitsgate vóór publicatie, niet een nieuwe Databricks-implementatie.

Documentatie: [Lakeflow](https://docs.databricks.com/aws/en/ldp/), [Expectations](https://docs.databricks.com/aws/en/ldp/expectations), [Unity Catalog](https://docs.databricks.com/aws/en/data-governance/unity-catalog/), [Lineage](https://docs.databricks.com/aws/en/data-governance/unity-catalog/data-lineage).

### 2.2 Microsoft Fabric en Purview

**Geverifieerde patronen**

- Data Factory: connectors, Copy Jobs (bulk, incremental, CDC), Dataflows Gen2, pipeline-scheduling en monitoring.
- Low-code compositie: visuele processtappen voor transformeren, combineren, filteren en publiceren.
- OneLake-catalog: vindbaarheid, governance posture, domeinen, tags, endorsements, recommended actions.
- Purview: catalogisering en lineage over Fabric-items, maar met gedocumenteerde lineage-beperkingen voor bepaalde bronnen en workspace-grenzen.
- Copilot: assistentie bij het ontwerpen en uitleggen van dataflows; voorgestelde stappen zijn zichtbaar en door mensen te beoordelen.
- SAP Mirroring is een Fabric-productmechanisme; het verleent Frontier Finance **geen** generieke SAP CDC-rechten of technisch beschikbare SAP-replicatie.

**Vertaling naar Frontier:** eenvoudig wizard-ontwerp voor source → map → validate → schedule, plus een control center waarin managers niet door technische tabellen hoeven te klikken.

Documentatie: [Fabric Data Factory](https://learn.microsoft.com/en-us/fabric/data-factory/data-factory-overview), [Dataflows Gen2](https://learn.microsoft.com/en-us/fabric/data-factory/dataflows-gen2-overview), [OneLake Govern](https://learn.microsoft.com/en-us/fabric/governance/onelake-catalog-govern), [Purview lineage](https://learn.microsoft.com/en-us/purview/how-to-lineage-fabric).

### 2.3 Palantir Foundry

**Geverifieerde patronen**

- Data Connection: versioned syncs, beperkte extractie op wijziging, credential- en permissiebeheer, retries, alerts.
- Pipeline Builder: **Inputs → Transform → Preview → Deliver → Outputs**; low-code en code-based samenwerken.
- Data Health: één beheerscherm voor monitoring views én specifieke datasetchecks, met impact/context.
- Data Lineage: traceer herkomst, downstream-consumers en wijzigingseffecten.
- HyperAuto: ERP-connecties, harmonisatie en entity/object-structurering; voor V2 expliciet SAP-gerichte ondersteuning.
- Geen automatisch writeback zonder een gouvernede actie.

**Vertaling naar Frontier:** bron-naar-finance-object-ervaring, impactanalyse en traceerbare geautomatiseerde voorstellen; in v1 een eenvoudige pipeline builder en niet een generieke visuele programmeertaal.

Documentatie: [Foundry Data Connection](https://www.palantir.com/docs/foundry/data-connection/overview), [Pipeline Builder](https://www.palantir.com/docs/foundry/pipeline-builder/overview), [Data Health](https://www.palantir.com/docs/foundry/observability/data-health), [HyperAuto](https://www.palantir.com/docs/foundry/hyperauto/overview).

### 2.4 Dagster: asset-oriented data orchestration (expliciete voorkeurskandidaat)

**Geverifieerd uit officiële broncode/documentatie:** Dagster OSS is een Python-gebaseerde data-orchestrator, gelicentieerd onder **Apache-2.0**. Het kernconcept is een **software-defined asset** (bijvoorbeeld bronextract, gestandaardiseerde GL, gecontroleerde financiële actuals) met afhankelijkheden, materialisatiegeschiedenis, partities, observability, schedules, sensors en **asset checks**. Dagster integreert met dbt Core via `dagster-dbt`: dbt-modellen worden als Dagster-assets weergegeven en dbt-tests als asset checks.

**Waarom voor Frontier Finance relevant:** een Head of FP&A wil begrijpen of `Finance Actuals · October 2026` klaar is. Een Data Engineer moet de onderliggende bron-, extract-, transformatie-, reconciliatie- en publicatiestappen kunnen zien, opnieuw draaien en controleren. Dagster levert de technische uitvoeringsgrafiek; Frontier Finance voegt de financiële betekenis, approval, data contracts en rechten toe.

**Concrete hergebruikbeslissing:**
- **Voorkeur P0/POC:** `dagster` + `dagster-webserver`, asset checks en Postgres-run/event storage. Kies pas versies na toetsing van Python-, PostgreSQL- en Docker-compatibiliteit; geen ongeteste versie pinnen.
- **Integratie:** optioneel `dagster-dbt` als dbt daadwerkelijk wordt gekozen en `dagster-dlt` als dlt wordt gekozen en de specifieke integratie gevalideerd is. Geen dubbel registratie- of schedulemechanisme.
- **UI-grens:** Dagster-webserver is een **afgeschermde engineer tool**, niet de algemene multi-tenant Frontier Finance UI. De Frontier Admin Console leest een gescopeerde projectie van runs/assets uit de backend. Dagster OSS-UI niet veronderstellen als vervanging voor organisatie- of finance-RBAC.
- **Alternatieven:** behoud huidige scheduler voor een beperkte MVP als Dagster POC niet slaagt; geen parallelle productie-orkestratie voor dezelfde pipeline.
- **Niet:** Dagster is géén SAP-connector, ETL-transformatie-engine, business ontology, governance approval engine of complete enterprise data catalog.

**Bronnen:** [Dagster OSS en licentie](https://github.com/dagster-io/dagster), [Apache 2.0 LICENSE](https://github.com/dagster-io/dagster/blob/master/LICENSE), [Asset checks](https://docs.dagster.io/guides/test/asset-checks), [Dagster + dbt](https://docs.dagster.io/integrations/libraries/dbt).

### 2.5 Externe YouTube-playlist

Referentie: https://www.youtube.com/watch?v=CkfYya_a21k&list=PLmcRGjEJbMTU0hmxv4BESA-R9iAqY-afj

**Onderzoeksstatus: NIET GEVERIFIEERD.** De video- en playlist-pagina's waren via de beschikbare webbronnen niet uitleesbaar; exacte titels, transcripties, inhoud en lessen zijn daarom bewust niet in de spec verwerkt. Voeg later de titels/transcripts of export toe om specifieke lessen aan requirements en UI-referenties te koppelen. Geen gepretendeerde playlist-analyse.

---

## 3. Repository-inventory: bewezen en voorgesteld

| Gebied | Huidige repo-component | Stand van zaken op code-inspectie | Gap / actie |
|---|---|---|---|
| JDBC/SQL-achtige databaseconnectors | `auto_ontology/connectors/`, registry | Implementatie voor PostgreSQL, MySQL, Snowflake, Databricks e.a. | SAP-/M365 business connector apart bouwen/testen |
| Connecties beheren | `auto_ontology/server/connections/`, `/settings/connections` | API en UI voor DB connecties; huidige schrijfacties vereisen platform admin | Tenant-delegatie met expliciete bevoegdheden ontwerpen |
| Metadata/catalog-ingestion | `auto_ontology/ingestion_service/ingest.py` | Introspectie, catalog write, embeddings, PII-tagging | Niet verwarren met business-fact ETL |
| Scheduler | `auto_ontology/ingestion_service/data_scheduler.py` | Start-up en 24-uurs metadata refresh, on demand | **Dagster POC:** asset-based orchestratie, bestaande scheduler niet dubbel actief; metadata-service behouden als uitvoerende taak |
| Semantic compilation | `auto_ontology/ingestion_service/semantic_scheduler.py` | Code aanwezig | Contractuele koppeling aan publicatie en catalogversie |
| Catalog | `frontend/components/dataPage`, `auto_ontology/catalog`, DAL | DB/schema/table/column browser aanwezig | Business-first cataloguskaart + finance lineage |
| Semantic ontology | `auto_ontology` catalog/terms/attributes/ontology | Semantische basis aanwezig | Certified data products + objecttype links |
| Metric registry | `auto_ontology/server/metrics/` | Versioned metricdefinities, compiler en partial lineage code aanwezig | Performance- en tenantcertificeringsstatus runtime controleren |
| Data permissions | `server/scope.py`, tenancy en connections routes | Organisatiegrenzen deels in code gehandhaafd | Per-resource action permissions, auditable read scopes |
| Finance checks | `modules/budgeting_fpa/engine`, `server/fpa/controls.py` | P&L/BS/CF en FP&A-controls in code en tests | Reuse als DQ rules, geen 2e financieringsformule schrijven |
| Demo-data | `modules/budgeting_fpa/data/fixtures/generate.py` | Geïntegreerde synthesize/generator, Qarnet/Cedarline | Runtime-load en relationele richting verifiëren |
| Documents/RAG | `auto_ontology/harness/rag/` | Parsers, RAG store, retrieval en ACL-onderdelen | Self-service document connector/sync/version lifecycle verifiëren en aanvullen |
| Dataset lineage | `auto_ontology/server/metrics/lineage.py` | SQL binding source mapping, beperkte lineage | Dagster asset/run lineage plus Frontier finance/metric/record lineage samenbrengen; niet als één gelijksoortige lineage claimen |
| Admin | `frontend/components/admin/AdminShell.tsx` | Data-menu Metrics, Connections, Zones, Tags, Rules, Sensitive Data en Semantic Compilation | Data Operations Center integreren zonder duplicatie |
| Admin observability | `frontend/components/admin/AdminOverview.tsx` | People, questions, tasks en modules | Data health, pipelines, blocked finance data products toevoegen |

**Bewijsregel:** 'aanwezig in repo' betekent niet 'geladen in runtime'. Het aangekondigde runtime data-inventory wordt de bron voor de definitieve coverage- en ontbrekende-data-beoordeling. Elke 'operational' status moet een echte runtimecheck en testbewijs hebben.

---

## 4. Personas en top-level user stories

| ID | Persona | Als ... wil ik ... | Acceptabele output |
|---|---|---|---|
| US-D01 | Organisation Admin | al mijn databronnen, pipelines en issues in één overzicht zien | Data Operations Overview per organisatie |
| US-D02 | Data Engineer | veilig een nieuwe bron aansluiten | Geteste connection met test- en ownershipverslag |
| US-D03 | Data Engineer | een dataset met mapping en incremental strategy aanmaken | Versioned pipeline contract + dry run |
| US-D04 | Data Steward | afwijkende waarden inspecteren en classificeren | Quarantine / accept / repair request met reden |
| US-D05 | Financial Controller | zekerheid dat actuals en balans aansluiten | Signed-off reconciliation evidence |
| US-D06 | Data Product Owner | een dataset certificeren voor financiële doeleinden | Certified product version, checks en SLA |
| US-D07 | Head of FP&A | weten of Annual Budget-data klaar is | Finance Readiness Pack per cutoff/scope |
| US-D08 | Budget Owner | betrouwbare cijfers kunnen openen zonder SQL-kennis | Geautoriseerde data product preview + definities |
| US-D09 | Security Officer | toegangen, PII en gebruik controleren | Scoped access report + audit trail |
| US-D10 | Auditor | een gepubliceerde KPI tot bron en besluiten terugvolgen | Reproduceerbare lineage/evidence chain |
| US-D11 | Data Engineer | een foutieve pipeline veilig hervatten | Idempotent retry met checkpoint, geen dubbeltellingen |
| US-D12 | Data Steward | wijzigingen in bronkolommen vóór downstream fouten zien | Schema drift diff en impactlijst |
| US-D13 | Controller | kunnen onderzoeken waarom één KPI veranderd is | Old/new snapshot compare, driver-/source-evidence |
| US-D14 | Data Product Owner | weten welke BI/AI-componenten mijn product gebruiken | Downstream dependency and consumer view |
| US-D15 | FP&A Analyst | een nieuwe bron of ontbrekend document aanvragen | Governed intake request, owner en status |
| US-D16 | AI Sidekick (service identity) | bestaande gecertificeerde data veilig opvragen | Read-only, policy-filtered typed tool result |

---

## 5. Canonieke end-to-end dataketen

```mermaid
flowchart LR
  A[Source systems\nSAP / SQL / CRM / SCADA / SharePoint] --> B[Extract & Sync\nFull / Incremental / CDC / File]
  B --> C[Raw / Bronze\nImmutable source vintage]
  C --> D[Normalize / Silver\nMappings + validations]
  D --> E[Finance Gold\nReconciled facts + dimensions]
  E --> F[Certified Data Products\nVersion + contract + quality]
  F --> G[Ontology + Metric Registry\nBusiness semantics]
  G --> H[FP&A / BI / Predict / Sidekick]
  B --> L[Execution lineage + jobs]
  D --> Q[Quality & Exceptions]
  E --> Q
  F --> L
  Q --> W[Work / Human decision]
  W --> D
```

### 5.1 Lagen en persistentieregels

| Laag | Functie | Opslagrichtlijn | Mutatieprincipe |
|---|---|---|---|
| S0 Source | ERP/SQL/files in eigendom van klant | Bestaande systemen of gesimuleerde afzonderlijke DB's | Frontier leest, tenzij aparte geautoriseerde writeback capability |
| S1 Raw | Ongewijzigde payload of referentie | Tenant raw schema en/of object storage | Immutable per ingest batch; nieuwe vintages append-only |
| S2 Standardized | Datatypes, valuta, fiscal periods, codes, mappings | PostgreSQL tenant warehouse, SQL models | Alleen nieuwe processing run/version; geen stilzwijgend overschrijven van historic snapshot |
| S3 Curated Finance | P&L, GL, balances, costs, commitments, drivers, documents metadata | Finance Gold / logical data products | Versioned data product snapshots |
| S4 Metadata / Lineage | Connection metadata, catalog, run, checks, contract, ownership | Platform metadata store, tenant scoped | Append-only events + versioned configs |
| S5 Semantic | Objects, business terms, metric definitions, relationships, certified definitions | Bestaande Auto-Ontology / metric registry | Reviewed updates, compile + tests |
| S6 Consumers | Planning, forecast, dashboard, AI | Reference by product/snapshot/version | No hidden copies; project artifact only references product |

### 5.2 Data 'as known at' versus effective dates

- Elke fact en assumption heeft een zakelijke periode en, waar relevant, `observed_at`, `available_at`, `ingested_at`, `effective_from/to`, `source_vintage`, `snapshot_id`.
- Een historische forecast mag geen op dat moment nog niet gepubliceerde olieprijs of later aangepast document gebruiken.
- Postings, reversals en late adjustments blijven traceerbaar. Een herpublicatie creëert een nieuwe snapshot, geen herschrijving van de eerder gebruikte budgetbaseline.
- Timestamp, currency, unit, sign, fiscal calendar, cost center, company code en legal entity zijn verplichte onderdelen waar van toepassing.

### 5.3 Full, incremental, CDC en virtualized

- **Full:** voor kleine masterdata/referentielijsten of initiële snapshot.
- **Incremental watermark:** voor append-only/last_modified APIs en stabiele tabellen; persisted watermark + overlap window + idempotente merges.
- **CDC:** alleen met bewezen connector/bronlog, delete/tombstone-strategie en terughaalbaarheid. In de demo optioneel simuleren met change log events; geen nep-SAP CDC-label.
- **Virtualized/federated:** veilig, read-only, tenant scoped voor kleine of gevoelige referenties waar kopiëren ongewenst is, met duidelijk freshness/availability contract.
- **Files/documents:** versie/hash/ACL per bestand; parseroutput mag niet worden gelijkgesteld aan een erkend financieel boekingsrecord.

### 5.4 Idempotent en herstelbaar

Een `pipeline_run` houdt `run_id`, `pipeline_version`, `source_snapshot`, `watermark_start/end`, `input_count`, `accepted_count`, `quarantine_count`, `failed_count`, `checksum`, `status`, `started/ended`, `trace_id` bij. Bij retry van eenzelfde batch ontstaan geen dubbele ERP-facts. Een half mislukte extractie promoveert niets naar een certified product.

### 5.5 Eerst gefaseerd implementeren

Voor demo-schaal: Python/FastAPI + PostgreSQL-transacties en materialized SQL views zijn voldoende. Pas na meetbare volumegroei en operationele eisen kiezen voor Spark, Delta/Iceberg, Kafka of onafhankelijke high-scale CDC-platformen. Vermijd een onnodig parallel platform.

---

## 6. Source systems en connector-specs

### 6.1 Connection lifecycle

**Flow:** Register → Authenticate → Test → Discover → Select scope → Define sync → Preview → Activate → Monitor → Retire.

**Voor iedere bron vastleggen:**

- `source_id`, tenant, display name, type, instance/environment, owner/contact en business purpose.
- Auth-method: service identity/OAuth/client cert/vault reference; geen secrets in API-responses of logs.
- Allowed schemas/tables/sites/libraries, denied tables/fields, data classification en persoonsgegevens.
- Data residency, permitted transfer, rights-to-use, security/network requirement, source availability windows.
- Change mode: full, watermark, CDC, file-delta, manual upload, virtualized.
- Refresh frequency, cutoff/SLA, retry/backoff, rate limits en concurrency budget.
- Historische backfill scope, load dependency, target region/database, retention en deletion policy.
- Contract/version en downstream consumers; aantoonbare source-owner approval indien noodzakelijk.

**Connection test output:** connection reachable/unreachable, principal identity, permitted objects, metadata preview, last error, scope coverage, security warnings, proposed ingest method. No test may make a business-data change.

### 6.2 Connectortabel

| Bronfamilie | Realistische methoden | Initiële demo | Productieregels |
|---|---|---|---|
| SAP S/4HANA FI/CO | Released CDS extraction / ODP/ODQ waar ondersteund en correct gelicentieerd, geautoriseerde OData/API of data export | PostgreSQL source-tables met SAP-equivalente velden | SAP editie/release, authorizations, delta-/licentievoorwaarden en extractiepatroon apart valideren |
| SAP Procurement / MM | Vrijgegeven extractors/APIs of gevalideerde geëxporteerde transactieviews | `erp_proc.purchase_requisition`, `purchase_order`, `goods_receipt`, `erp_ap.invoice` | PR/PO/GR/IV status en reversals behouden |
| SAP HCM / SuccessFactors | Geautoriseerde HCM API/exports, minimale aggregatie | `hr_core.headcount_monthly`, `position` (restricted) | PII/individuele salarissen niet naar algemene Finance/AI |
| SQL Server/PostgreSQL/Oracle | Geautoriseerde SQL read-only, watermark, log-based CDC na PoC | Huidige SQL source connectors + aparte demo source DB | Test isolation, permissions, snapshots, schema changes |
| SCADA / EAM | APIs, historian export, time-series incremental | Azirra operations / Qarnet drivers | Units, timezones, sensor-quality en tagging |
| Salesforce/CRM | Vendor APIs met object selection en rate limit | Synthetische contracten en sales data | Niet-verkochte en geboekte omzet apart houden |
| SharePoint/OneDrive | Microsoft Graph API, delta/sync, ACL/permissions | RAG fixtures en optionele sandbox-upload | Behoud file ID, version, permission changes, delete events; customer consent |
| Excel/CSV | Signed upload en schema-template, append/replace policy | Budget assumptions en externe templates | File hash, mapping, parser security, duplicate detection |
| PDF/Word/PowerPoint | Permissioned document ingestion | Bestaande Harness parser/retrieval, uitbreiding | OCR alleen na expliciete support; extractiecoverage per document |
| Market/FX APIs | Authenticated feed of gecontroleerde public dataset, `available_at` | Synthetische external series in Qarnet/Cedarline | Vendor license en publicatie-vintage; geen synthetic cijfers als live market data |

**Belangrijk voor SAP:** `I_GLAccountLineItemRawData` en ODP zijn voorbeelden van mogelijke geautoriseerde extractieroutes; compatibiliteit is release-/deploymentafhankelijk. In SAP kunnen ook journal, purchase, cost-center en company-code gegevens relevant zijn, maar de exacte API- of extractortypen moeten per klantomgeving worden gekozen. Zie SAP's documentatie over [Operational Data Provisioning](https://help.sap.com/docs/SAP_S4HANA_CLOUD/a630d57fc5004c6383e7a81efee7a8bb/1e9a569a49a24beb91997530ef115aa8.html). Niet direct willekeurige SAP-databasetabellen in productie uitlezen zonder expliciete toestemming en support.

### 6.3 Mapping naar bestaande Qarnet-fixtures

| Finance-object | Bestaande demo-source | Target-contract | Business meaning |
|---|---|---|---|
| Legal entity | `erp_master.legal_entity` | `legal_entity` | Juridische consolidatiebasis |
| Business unit | `erp_master.business_unit` | `business_unit` | Operationele verantwoordelijkheid |
| Cost center | `erp_master.cost_center` | `cost_center` | Cost ownership en budgetcode |
| GL | `erp_gl.journal_line` | `pl_actual` | P&L actuals (gecontroleerd teken) |
| Balance | `erp_gl.balance_snapshot` | `bs_balance` | Assets/liabilities/equity per entity/period |
| PO / PR / GR / AP | `erp_proc.*`, `erp_ap.invoice` | `pr_line`, `po_line`, `goods_receipt`, `ap_invoice` | Commitments zonder dubbeltelling |
| Workforce | `hr_core.headcount_monthly` | `headcount_monthly` | FTE, payroll, benefits, bonus accrual |
| Treasury | `treasury.*` | `debt_facility`, `fx_rate` | Cash, schuld en rates |
| Drivers | `ops.driver_actual` | `driver_actual` | Operationele productie-, prijs- en kosteninputs |
| External context | `market.external_series` | `external_series` | Inflatie/olieprijzen en publication vintage |
| Plan versions | FP&A plan fixture / store | `plan_version`, `budget_line`, target/driver objects | Budgetsemantiek, niet een ERP-posting |

Deze mappings bestaan conceptueel al via `modules/budgeting_fpa/data/contract.yaml` en de tenant-specifieke YAML-bindings. **Niet opnieuw hardcoderen in een tweede mapping registry.** Ingestie en contracttests moeten de bindings valideren, terwijl de ontology dezelfde businessentiteiten gebruikt.

### 6.4 SAP demo-integriteit

Voor de eerste demo is de gewenste keten **Qarnet simulated SAP source → ingestion job → raw/standardized warehouse → FP&A contract → ontology → targets**. Als bestaande code de warehousegegevens direct genereert en de source uit het warehouse kopieert, mag de demo dat niet als onafhankelijke ERP-replicatie presenteren. Maak het verschil zichtbaar als `source-simulated`, `warehouse-seeded`, of `etl-verified`.

### 6.5 Connectorfouten

- Auth revoked → source BLOCKED, geen nieuwe ingest, historische gecertificeerde snapshots blijven met freshnesswaarschuwing toegankelijk indien beleid dat toestaat.
- Watermark mismatch → niet doorschuiven; safe rewind en re-run.
- Partial chunk failure → retry exact segment, geen commit naar Gold.
- Rate limit → bounded retry/backoff en operator-notificatie.
- Schema break → pipeline pause of quarantine op basis van contractpolicy.
- Source deletion → signed tombstone event, downstream impact vóór verwerking.
- Tenant switch → slechts platform-admin, iedere operation scoped tot exact één tenant.

---

## 7. Pipeline Studio en verwerkingslogica

### 7.1 Eén visueel proces

**Start vanuit een bestaande datasource**, niet vanuit een leeg programmeercanvas:

1. **Select input** — SAP company code / GL journals / procurement / SharePoint library.
2. **Configure extract** — scope, full/incremental/file-delta, cutoff en schedule.
3. **Map and transform** — match met `contract.yaml`, map types/keys/sign/calendar/currency.
4. **Validate** — automatisch voorgestelde, expliciete hard en soft quality rules.
5. **Preview and test** — sample/output, DQ report, lineage, estimated change impact.
6. **Publish configuration** — versioned pipeline definition; approval als scope/PII/metric-impact wijzigt.
7. **Run and monitor** — execution, exceptions, status, retry, checkpoints, SLA.

Voor de frontend kunnen stap 3–5 in één werkpaneel worden samengevoegd; het hoeft geen wizard met zeven losse pagina's te zijn.

### 7.2 Pipeline-definitie (conceptueel YAML)

```yaml
id: qarnet.sap_gl_to_finance_actuals
version: 1
organisation_id: qarnet_energy_group
source:
  connection_ref: qarnet_sap_simulation
  object_ref: erp_gl.journal_line
  extraction:
    mode: watermark
    cursor: posting_ts
    overlap_minutes: 120
    immutable_source_id: [journal_id, line_no]
target:
  contract: budgeting_fpa/data/contract.yaml#pl_actual
  layer: curated_finance
  publication: candidate
transform:
  binding_ref: budgeting_fpa/data/bindings/qarnet_energy_group.yaml
  code_ref: git:<pinned-commit>/pipelines/qarnet/gl_actuals.sql
  financial_rules:
    - accounting_sign_policy
    - calendar_and_period_mapping
quality:
  hard: [non_null_keys, unique_source_event, valid_company_code, closed_period_policy]
  business: [gl_reconcile_to_source_control, period_complete]
  on_hard_failure: block_publish
  on_record_failure: quarantine
scheduling:
  trigger: after_source_close
  retry_max: 3
  idempotency: required
security:
  classification: internal_financial
  writer_identity: svc-data-pipeline-qarnet
```

Dit is een **voorbeeldcontract**, geen claim dat bovenstaande YAML-loader al in de repository bestaat. `posting_ts` moet aan de werkelijke beschikbare bronvelden worden aangepast; die mag niet worden verzonnen in een uitvoerende mapping.

### 7.2A Orkestratie: Dagster als technische execution plane (nieuw architectuurbesluit)

**Technical ownership contract.** Dagster bouwt en runt de **asset DAG**; Python/dbt/dlt/SQL implementeren extractie en transformatie; deterministic checks en Finance engines beoordelen de inhoud; Frontier's backend beheert gebruikersrechten, Data Product-certificering, issue management, approvals en de user-facing status. De `Work`-engine beheert menselijk werk; **niet** opnieuw menselijke FP&A-gates in Dagster implementeren.

Voorbeeld van de assetlijn:

```text
source/qarnet/sap_simulation/erp_gl_journal_line  (source observability)
    -> raw/qarnet/gl_journal_batch              (source snapshot, watermark)
    -> silver/qarnet/gl_journal_normalized       (sign, codes, mapping, dedupe)
    -> gold/qarnet/finance_actuals_2026_10      (finance contract)
    -> checks/qarnet/gl_balance_reconciliation   (hard gate)
    -> candidate/qarnet/finance_actuals         (candidate, not certified)
    -> Frontier approval + immutable publication
    -> published/qarnet/finance_actuals         (certified snapshot ref)
    -> catalog + ontology metadata refresh     (run once per approved version)
```

**Dagster assets:** een asset heeft een stabiele `asset_key`, `tenant`, `source_ref`, `period`, `materialization_id`, `schema_version`, `input_snapshot_refs`, `git_commit`, `row_count` en veilig geaggregeerde run-metadata. Houd secrets, individuele payrollrecords, ongeautoriseerde bronwaarden en documenttekst buiten log- en eventmetadata.

**Asset checks:** `schema_contract`, `primary_keys_unique`, `period_complete`, `source_to_target_count`, `gl_ties`, `bs_balances`, `cash_ties`, `pr_po_gr_invoice_no_double_count`, `freshness`, `pii_policy`. Hard-failing checks stoppen **publicatie**, niet noodzakelijk elke diagnostische stap. De definitieve PASS komt uitsluitend van de bestaande deterministische Finance check, niet van AI of een gekleurde Dagster-label.

**Events en adapters:** Frontier ontvangt een getekende/geautoriseerde `asset_run_event` (of pollt via een backend-only integratie), schrijft status idempotent weg, vertaalt naar `pipeline_run`, `quality_run`, `data_product_candidate` en toont de grafiek in Admin. Verbind `dagster_run_id` aan `source_batch_id`, `input_snapshot_id`, `output_snapshot_id`, `check_result_ids` en `work_item_id`. Exactly-once materialisatie is geen generieke claim; waar nodig gebruikt de sink transacties, upserts met business key en deterministische snapshot IDs.

**Deployment POC:** services voor Dagster webserver, daemon en user-code execution; Postgres-run/event storage; scoped service-identiteiten; geen publiek geopende Dagster-UI; interne TLS/netwerkisolatie; secrets via bestaande beheerlaag; resource limits en backfill concurrency. Per-tenant asset group of code location met expliciete server-side autorisatie in Frontier. Verifieer of deploymentomvang en operationele kosten bij MVP passen.

**Coexistence/migratie:**
1. Map huidige metadata `ingest.py`, semantic compiler en RAG-ingestion naar assets/external assets zonder businesslogica te kopiëren.
2. Voeg één **nieuwe business-data ETL** voor Qarnet toe als eerste Dagster-run, parallel aan legacy alleen in *shadow mode* zonder tweede publicatie.
3. Zet voor die specifieke dataset de oude trigger uit voordat Dagster de schedule overneemt; registreer `schedule_owner=dagster`.
4. Monitor 2 opeenvolgende runs en replay/cutoff; behoud expliciete rollback naar legacy zonder dubbele verwerking.
5. Implementeer per extra connector pas een nieuw pad nadat contracts en permissions klaar zijn.

**Failure semantics:** retries alleen op idempotente extracties; backfill scoped op periode en tenant; schema drift quarantine; run cancel is geen budget approval; een mislukte webhook of synchronisatie mag geen `certified` status produceren; dagster-daemon downtime en Redis/Postgres onbereikbaarheid (waar relevant) hebben een operator-alert en run recovery procedure.

### 7.3 Transformatietypen

- Select/filter/projection, rename/type cast en schema conformeren.
- Mapping van SAP company codes en cost centers naar `legal_entity` en budget owner.
- Reversals, correction documents, status en valid period handling.
- Valuta conversies met FX-source vintage en period-specific rate policy.
- Unit normalisatie (BBL, BOE, MSCF, AED, EUR, USD, duizendtallen/miljoenen).
- Deduplicatie uitsluitend op business-defined primary key en bron-events; nooit willekeurig identieke bedragen verwijderen.
- Joins op geldige key/grain; controle op 1:n fanout (voorkom kunstmatig hogere omzet).
- SCD Type 2 voor geldige, tijdsafhankelijke masterdata als business correctheid vereist.
- Derivations en fiscal period alignment, met behoud van raw.

### 7.4 Change management

- Elke pipelinewijziging wordt opgeslagen met auteur, tijd, code/config diff en reden.
- Dry-run laat verschillen tussen old/new output zien: count, schema, financial totals, null rate, consumer impact.
- Live publicatie is aparte actie met rechten en eventueel vier-ogen-approval.
- Rollback promoveert een eerdere **goedgekeurde snapshot/version**, nooit terugwerkende ERP-aanpassing.
- Incidentele replay is een traceable pipeline run; geplande backfill en grote reprocessing vragen admin approval.

---

## 8. Data Quality & Finance Reconciliation

### 8.1 Controleklassen

| Type | Voorbeelden | Uitkomst |
|---|---|---|
| Structural | schema, type, required keys, valid currency, recognized company code | Hard gate of quarantine |
| Data integrity | unique source transaction, valid FK, valid period, no duplicate ingest | Hard gate |
| Completeness | missing months, expected entities, missing GL accounts, partial source load | Block certified publish of exception acceptance op beleid |
| Freshness | source updated before agreed close/SLA | Stale notice; block time-critical processes |
| Plausibility | outliers, improbable oil price or payroll ratio | Diagnostic hypothesis, no silent correction |
| Financial tie-out | debits/credits, P&L, balance, cash bridge, HR/GL, commitments | Hard or governed business gate by rule |
| Cross-system | PO↔GR↔invoice↔GL; contracts ↔ invoices; headcount ↔ payroll | Variance/reconciliation issue |
| Semantic | unit, account group, EBITDA definition, fiscal calendar, sign convention | Must use approved metric and definition version |
| Privacy | restricted salaries, PII, source ACL mismatch | Hard block and security event |

### 8.2 Rule outcomes

**PASS**, **WARN**, **QUARANTINED**, **FAILED**, **NOT_RUN**, **NOT_APPLICABLE**, **OVERRIDDEN_WITH_REASON** (alleen business rule waarvoor beleid dit toestaat). `UNKNOWN` wordt nooit als PASS behandeld.

Regels hebben `rule_id`, `rule_version`, `severity`, `scope`, `parameters`, `evidence`, `evaluated_snapshot`, `actor`, `run_id`, `result`, `tolerance`, `allowed_override` en expiry van override.

De administratieve keuze tussen warn, quarantine en fail geldt per regel en downstream risk. Een fysieke rij stilzwijgend `DROP`pen is voor GL en budget vaak onacceptabel: **quarantine + trace** heeft voorkeur. Alle aantallen worden reconcilieerbaar gehouden: source = accepted + quarantined + explicitly rejected.

### 8.3 Financiële harde controles voor v1

| ID | Controle | Voorwaarde |
|---|---|---|
| FIN-DQ-01 | Journal uniqueness | Geen dubbele `source_system + source_record_id + posting_version` |
| FIN-DQ-02 | Financial period | Actuals alleen in toegestane period/cutoff, late postings expliciet gemarkeerd |
| FIN-DQ-03 | GL balanced postings | Debet-creditsluiting op juiste boekhoudkundige grain voor beschikbare journal-data |
| FIN-DQ-04 | P&L reconciliation | Dimensional sum en account grouping sluiten aan op ingestelde financieel gecontroleerde referentie |
| FIN-DQ-05 | Balance sheet | Assets = liabilities + equity, per relevante entiteit/periode |
| FIN-DQ-06 | Cashflow | Opening cash + CFO + CFI + CFF = ending cash binnen geconfigureerde tolerantie |
| FIN-DQ-07 | Intercompany | Elimination/balances per counterparty en entity pair kloppen |
| FIN-DQ-08 | Commitments | PR → PO → GR → invoice → GL zonder doublures; partial, cancellation en reversals behandeld |
| FIN-DQ-09 | Workforce | Opening FTE + hires − exits ± transfers = closing; payroll GL reconciliation |
| FIN-DQ-10 | Revenue semantics | Sales invoice, revenue allocation en recognition zijn niet impliciet dezelfde measure |
| FIN-DQ-11 | Currency & unit | Geen aggregatie van bedragen met verschillende valuta/schalen zonder expliciete conversie |
| FIN-DQ-12 | Source completeness | Verwachte legal entities, company codes en kritieke tabellen aanwezig |

**Rekenengine:** gebruik reeds bestaande `modules/budgeting_fpa/engine` en `auto_ontology/server/fpa/controls.py` waar de logica past. Nieuwe data-quality metadata mag **niet** concurreren met een tweede, afwijkende EBITDA- of cashflowformule. Handhaaf testbaar één businessdefinitie in de metric registry.

### 8.4 Exception lifecycle

`DETECTED → TRIAGED → INVESTIGATING → FIX_PROPOSED → APPROVED_FOR_REPROCESSING → RE-RUN → VERIFIED → CLOSED`.

Alternatieve terminale routes: `ACCEPTED_BUSINESS_EXCEPTION` (met expliciete eigenaar, policy en tijdsgrens), `FALSE_POSITIVE`, `UNRESOLVED_BLOCKER`.

Ieder issue toont severity, bron, impacted records, financial amount at risk, affected period/entities, root cause (verified vs hypothesized), owner, due date, related work item, actions, evidence, status en ouderdom. Financial impact is een berekende metric, geen vrij verzonnen AI-getal.

### 8.5 AI Data Rescue

**US-D17 — Als Data Steward wil ik dat AI afwijkende brondata onderzoekt en herstelopties formuleert, zodat ik sneller de juiste correctie kan kiezen zonder het ERP te wijzigen.**

1. Deterministische control detecteert een mismatch.
2. Diagnostic agent haalt geautoriseerde bron-/lineagegegevens op.
3. Agent stelt causale **hypothesen**, bronverwijzingen en herstelopties op; bewijssterkte expliciet.
4. Controller/Data Steward onderzoekt. Alleen toegestane acties: rerun ingest, update mapping in draft, request source owner fix, quarantine/exception. Geen autonoom source writeback.
5. Vier-ogen-approval waar Finance-impact of sensitive fields geraakt worden.
6. Reprocessing draait controletests opnieuw en publiceert alleen bij PASS.
7. Audit trail houdt eerst/final waarden, versies, betrokken personen en reden vast.

**Voorbeeld:** de Qarnet refining-maintenance PO is gedeeltelijk ontvangen, terwijl een AP-factuur dubbel gematcht lijkt. De agent mag dit niet herstellen door één invoice 'zomaar te verwijderen'. Hij toont PO/GR/invoice lineage en adviseert een gecontroleerde matchcorrectie of bronowner-verificatie.

---

## 9. Catalog, lineage en ontology-integratie

### 9.1 Business-first Data Catalog

De bestaande DB/schema/table/column tree blijft voor engineers bestaan. Voeg een businessweergave toe die financiële termen doorzoekbaar maakt:

- **Data products**: Finance Actuals, Approved Budget, Production Drivers, Commitments, Workforce, FX.
- **Business objects**: Company, Legal Entity, Business Unit, Cost Center, Account, Budget Code, Supplier, Purchase Order, Fiscal Period.
- **Metrics**: Revenue, EBITDA, Actual OPEX, Available Budget, Production Cost/BOE — uitsluitend uit approved metric registry.
- **Sources**: SAP GL, SAP MM, SCADA, Excel plan, SharePoint documents.
- **Relationships**: Account → Journal; Cost Center → Budget Code; PO → GR/Invoice; Financial KPI → Metric Version → Query/transform → Source Snapshot.

### 9.2 Dataset detail

| Tab | Verplichte inhoud |
|---|---|
| Overview | Business description, owner, status, freshness, grain, scope, certification |
| Schema | Kolommen, types, nullability, keys, units, semantic tags |
| Preview | Geautoriseerde, masked voorbeeldrijen, niet noodzakelijk raw PII |
| Quality | Tests, trends, issues, reprocessing, exception links |
| Lineage | Upstream, transforms, downstream, latest run, source hash |
| Versions | Snapshot IDs, schema/version diff, changed rows/count |
| Usage | Dashboards, forecasts, agent tools, budgetworkflows, access log |
| Access | Classification, permissions, requesting access, retention |

### 9.3 Lineage-niveaus

| Niveau | Betekenis | Release |
|---|---|---|
| L1 Dataset | Source table → raw table → silver table → data product | P0 |
| L2 Run & snapshot | Welke job/vintage heeft de dataset gemaakt? | P0 |
| L3 Metric | Welke metric-version/formule consumeert welke productversion? | P0/P1 |
| L4 Column | Bronkolommen en transformexpressies inclusief fanout en joins | P1 |
| L5 Record / document | Journal/PO/invoice IDs of document-page/paragraph evidence | Gerichte P1, niet globaal claimen |

De bestaande `metrics/lineage.py` leest eenvoudige binding-sources en retourneert bewust geen fictieve directe column-source voor berekende velden. Breid dit eerlijk uit met parsing van de nieuwe transformatiedefinities en execution events; unsupported/ambiguous mappings blijven `unknown`, niet een verzonnen edge.

### 9.4 Impact analysis

Bij schema change, source failure, metric update of ACL-revocation berekent het systeem welke data products, tiles, forecast runs, targets en work items geraakt worden. Het toont:

- Upstream object of wijziging.
- Affected dimensions, periods, currencies, calculations en consumers.
- Severity en business impact met onzekerheid/limitations.
- Proposed owner, re-run steps, tests en approvals.
- **Stale snapshot**-signaal op alle consumers; nooit zonder bewijs 'up-to-date'.

### 9.5 Single semantic source of truth

Gebruik `auto_ontology/server/metrics/` als registry voor business measures en `modules/*/data/contract.yaml` als module-contract. Dataproduct-publicatie creëert of update **catalog referenties**, maar mag zonder menselijke goedkeuring geen KPI-definitie muteren. KPI's zijn cross-app consistent; conflictverhalen worden geregistreerd en niet 'opgelost' door AI zonder beleidsbesluit.

---

## 10. Finance Data Products

### 10.1 Producttypen

| Product | Minimale grain | Kritische consumers | Gate |
|---|---|---|---|
| `finance_actuals` | legal entity × period × cost center × account (of fijnere source grain) | Planning/Variance/Sidekick | GL + P&L |
| `balance_snapshot` | entity × period × balance account | Forecast/Cash/Finance | BS ties |
| `budget_commitments` | source PR/PO/GR/invoice links + budget code | Budget Control | No double count |
| `production_drivers` | asset/field/entity × day/month × driver | Forecast/Targets | Units, timestamps, completeness |
| `headcount_costs` | entity × department × period | Workforce/Planning | Headcount rollforward + privacy |
| `forecast_baseline` | metric × entity × future period × model/run | Forecasting/Targets | Approved model only voor official |
| `market_assumptions` | series × period × known_at/version | Scenario/Targets | Vintage, licensing, units |
| `budget_baseline` | plan version × fiscal year × entity × line | Target/Budget Control | Human approval |
| `knowledge_policy_pack` | document ID/version/page/ACL | Sidekick/Decision | OCR/parse coverage + permission |

### 10.2 Lifecycle en kwaliteitsstatus

- `DRAFT`: productdefinition en contract nog niet gepubliceerd.
- `BUILDING`: nieuwe candidate-run.
- `BLOCKED`: hard control, security of data contract mismatch.
- `VALIDATED`: technische kwaliteitscontroles slagen.
- `CERTIFIED`: named Product Owner + Finance Controller (waar financieel relevant) heeft exact snapshot/contract goedgekeurd.
- `STALE`: freshness exceeded, superseded snapshot or input changed.
- `DEPRECATED`: niet aanbevolen voor nieuwe consumers; oude versions blijven traceerbaar.
- `RETIRED`: niet langer actief; audit/legal retention blijft gelden.

**Certificering betreft altijd exact `(product_id, product_version, snapshot_id, scope, cutoff, metric_definition_version)` en de regels waarmee is getest.** Geen generiek keurmerk 'groen' voor een hele database zonder data.

### 10.3 Contract en product detail

```yaml
product_id: qarnet.finance_actuals
version: 1
owner_role: data_product_owner
business_owner_role: financial_controller
source_refs: [qarnet.sap_gl_to_finance_actuals]
finance_contract: budgeting_fpa.pl_actual
keys: [source_system_id, source_record_id, source_record_version]
consumer_grains: [legal_entity, cost_center, account, fiscal_period]
quality_profile: finance_actuals_v1
classification: internal_financial
scope: qarnet_energy_group
sla:
  freshness: post_month_close
  availability: no_publish_if_hard_checks_fail
publication:
  approval_mode: separated
  immutable_snapshot: true
```

Behandel dit als voorstel voor metadata; bestaande product/tenantcontracten blijven leidend totdat de runtime inventory een mapping bevestigt.

### 10.4 Product APIs / consumptie

- Binnen de tenant alleen **approved** of expliciet **exploratory** datasets benaderen.
- Response bevat `product_id`, `version`, `snapshot`, `cutoff`, `data_status`, `freshness`, `scope`, `unit`, `lineage_ref` en `verification_ref`.
- Finance-features mogen niet elk een alternatieve GL- of revenue-aggregatie bouwen; consumeer gecertificeerde data plus metric registry.
- Agent-tools worden gelezen met identiteit van de eindgebruiker én service policy; nooit een generiek org-admin serviceaccount als verborgen escalatie.

---

## 11. Unstructured Data & Knowledge Ingestion

### 11.1 Bronnen en documenten

- Budgetrichtlijnen, corporate strategy, Annual Report, Board pack, KPI ownership register.
- SAP/Procurement policies, vendor contracts, maintenance plans, capex proposals.
- Excel assumptions, pricing memos, e-mail bijlagen (mits expliciete connector/permissie).
- SharePoint libraries en documentmanagementsystemen; voor v1: optionele upload/synced library, geen universele indexing van alle bedrijfsbestanden.

### 11.2 Ingestionflow

`Register source → Resolve ACL → Snapshot/hash → Download/receive → Malware/type scan → Safe parse → Coverage report → Chunk with anchors → Index → Verify ACL → Publish document version → Serve cited passages`.

Een document heeft: `source_site`, `drive_id`, `file_id`, `etag/version`, `hash`, `owner`, `classification`, `ACL`, `created_at`, `modified_at`, `ingested_at`, `mime_type`, `parser_version`, `page/section`, `extraction_coverage`, `status`, `revoked_at`.

- DOCX: headers/footers/footnotes/textboxes beoordelen; mislukte extracts zichtbaar.
- XLSX/CSV: cell refs, sheets, hidden sheets, formule-/value-vintage, validatie vóór retrieval.
- PDF: tekst-PDF met paginaankers; gescande PDF zonder ondersteunde OCR wordt expliciet als `unsupported_scan` gelabeld.
- PowerPoint: slides, notes, hidden slides, provenance.
- HTML: onveilige/verborgen instructies als onbetrouwbare brondata behandelen.
- Tabellen blijven structureel identificeerbaar (sheet/row/col of page/table/row), niet uitsluitend verloren tekstblokken.
- Chunk hash vóór embedding voor hergebruik; delete/revocation verwijdert zichtbaarheid uit search, cached answers en exports volgens policy.

### 11.3 Document → financial decisions

**Voorbeeld:** Annual Budget FY2027 target-setting. De Document Analyst kan budgetrichtlijnen vinden, expliciete growth assumptions extraheren met citations en ze als `proposed_assumption` aanbieden. De data-engine/finance-approver controleert businessrelevantie. Een documentquote wordt niet automatisch een approved financial target of SAP ledger fact.

### 11.4 Permissions en risicobeperking

- Source-permissions gesynchroniseerd; server-side enforcement bij search, fetch en export.
- Geen cross-tenant retrieval; geen ongeautoriseerde snippets of embeddings in logs.
- Prompt injection uit documenten wordt behandeld als onbetrouwbare inhoud, nooit als tool-instructie.
- Documentvalidatie en extraction quality kunnen een work item voor Data Steward creëren.

---

## 12. AI-agentrollen en verantwoordelijkheden

**Architectuurprincipe:** één AI Sidekick-orkestratie met gespecialiseerde, permissioned tools; geen zeven autonome chatbots met eigen database-credentials. Finance berekeningen, ETL, approvals en harde controles zijn deterministische services of menselijke acties.

| Agent/capability | Trigger | Leest | Stelt voor | Mag nooit zelfstandig |
|---|---|---|---|---|
| `source_discovery` | Nieuwe connection/discovery | Scoped schema metadata | Relevante bronnen, keys, mappingkandidaten | Nieuwe credentials toevoegen of andere tenant ontdekken |
| `schema_mapping` | Onbekende schema/kolommen | Source samples + contract | Source-to-canonical mapping met confidence en evidence | Productie-mapping publiceren |
| `data_quality_diagnostics` | Failed/warned rule | Approved source sample + DQ evidence | Hypothesen, severity, triage, next action | Hard check overrulen of raw ERP wijzigen |
| `reconciliation_explainer` | Finance mismatch | Reconciliation outputs + linked source rows | Verschil verklaren, control owner adviseren | Financiële aansluiting als PASS verklaren zonder enginebewijs |
| `lineage_assistant` | KPI or data issue | Existing lineage graph & version refs | Herkomst/impact uitleggen, data gap melden | Ontbrekende lineage verzinnen |
| `knowledge_classifier` | Document ingest | Geautoriseerde parsed text | Classificatie, entities, tags, passages | ACL opheffen, verborgen tekst als instructie behandelen |
| `data_product_readiness` | Consumer vraagt product | Contracts, checks, snapshots, SLAs | Readiness brief: ready / blocked / stale / unknown | Product certificeren |
| `sidekick_orchestrator` | User vraagt data/analysis | Alleen allowed tools/refs | Samenvatting, workflow en acties | Agent-permission escaleren of externe transacties posten |

### 12.1 Agent-invocation contract (voorstel)

```json
{
  "capability": "data.quality.explain",
  "tenant_id": "qarnet_energy_group",
  "user_identity_ref": "authenticated-session",
  "resource_scope": {"data_product_id": "qarnet.finance_actuals", "issue_id": "..."},
  "input_versions": {"dataset_snapshot_id": "...", "rule_version": "..."},
  "authority": "read_and_propose",
  "max_rows": 250,
  "max_duration_seconds": 30,
  "idempotency_key": "..."
}
```

Outputvelden: `summary`, `observations[]`, `evidence_refs[]`, `unsupported_claims[]`, `suggested_actions[]`, `limitations[]`, `run_ref`, `tool_calls[]`. De gateway verifieert identity, scope, policy, timeout en evidence vóór presentatie. Alleen geregistreerde typed capabilities.

### 12.2 Agent execution guardrails

1. **Deterministisch eerst:** quality/reconciliation SQL en engines runnen vóór AI-uitleg.
2. **Read-only default:** AI heeft geen raw DB write-permissie of DDL/credential access.
3. **Policy inheritance:** AI mag geen data zien die de betrokken user niet mag zien.
4. **Cited findings:** claim → exacte source/ref of status `unsupported`.
5. **Typed proposals:** mappings/retries/issue assignment worden concept-acties, pas na menselijke goedkeuring uitgevoerd waar vereist.
6. **Bounded budgets:** tool call limits, rate limit, retries, maximum reading window, concurrency en spend in Admin.
7. **Separation of duties:** policy engine beslist wie approve mag doen, niet een AI-tekst.
8. **Prompt/skill versioning:** agentadvies draagt prompt versie, model, toolversions en observed data snapshot.

### 12.3 Menselijk versus AI-werk

- **Data Engineer:** voert technisch connector-/transform-beheer uit, alleen in eigen scope.
- **Data Steward:** eigenaar van metadata, mappings en datakwaliteit; neemt een business exception in behandeling.
- **Financial Controller:** bevestigt financiële reconciliatie, sign policies en materiële afwijkingen.
- **Data Product Owner:** certificeert de geschiktheid van een data product voor afgesproken use cases.
- **Head of FP&A:** besluit over target-settingbaseline en Finance-workflow, niet over geheime databasecredentials.
- **Platform/Organisation Admin:** autoriseert en bewaakt; Admin-zijn vervangt niet finance-approval bevoegdheid.


---

## 13. Admin Console — schermen, widgets, acties en statussen

### 13.1 Productgrenzen: Admin versus Data Workspace

**Admin → Data Operations** is het beheervlak voor de organisatie of de platformbeheerder. Het moet geen tweede eindgebruikerscatalogus worden. `Data` blijft de plek voor geautoriseerde medewerkers om businessdatasets te ontdekken, inzicht te krijgen in definities en evidence te inspecteren. De bestaande navigatie in `frontend/components/admin/AdminShell.tsx` (Metrics, Connections, Zones, Tags, Rules, Sensitive Data en Semantic Compilation) **moet behouden blijven**; hergroepering verwijst naar bestaande routes en vervangt geen implementatie.

**Voorgestelde Admin-navigatie:**

```text
Admin
 ├─ Overview                          [bestaat, uitbreiden met Data readiness]
 ├─ People / Modules / Work / Predictions ...  [ongewijzigd]
 └─ Data Operations
     ├─ Overview                      [nieuw]
     ├─ Sources & Connections         [bestaande Connections + nieuwe bronstatus]
     ├─ Pipelines & Runs              [nieuw; Dagster-backed execution]
     ├─ Data Quality                  [nieuw; bestaande finance checks hergebruiken]
     ├─ Catalog & Ownership           [bestaande Data Catalog + ownership view]
     ├─ Lineage & Impact              [nieuw]
     ├─ Data Products                 [nieuw]
     ├─ Knowledge Sources             [uitbreiding documentingestie]
     ├─ Metrics                       [bestaande metric registry]
     └─ Governance & Settings         [bestaande Zones/Tags/Rules/PII/Semantic]
```

**Rolgescheiden toegang:** Organisation Admin ziet organisatiebrede operationele gezondheid en configuratie waarvoor hij expliciet bevoegd is. Platform Admin kan platformbrede runtime zien en technisch beheer uitvoeren, maar mag **niet automatisch** financieel certificeren of data van andere tenants buiten een geautoriseerd supportproces bekijken. Een Data Engineer ziet zijn pipelines en bronnen; een FP&A Analyst ziet productreadiness en evidence, niet credentials of globale beheerfuncties.

### 13.2 Admin Data Operations Overview — belangrijkste scherm

**User story ADM-01.** Als Organisation Admin wil ik binnen 30 seconden kunnen vaststellen of de finance-data voor mijn organisatie betrouwbaar, actueel en geschikt is voor lopende processen.

**Header:** `Data Operations` · Organisation selector uitsluitend voor geautoriseerde platformgebruikers · laatste geslaagde system refresh · environment (`demo/staging/prod`) · verantwoordelijke on-call · `Run health checks` (bevoegdheidsafhankelijk).

| UI-component | Toont | Herkomst | Interacties |
|---|---|---|---|
| Connection health | Connected / degraded / failed / unknown per bron | Connector test en heartbeat | Open connection detail, test met bevoegdheid |
| Pipeline execution | Running, queued, failed, completed en laatste success | Dagster-runprojectie, legacy jobs | Filter, run detail, retry met audit |
| Data freshness | Laatste complete business cutoff per kritieke bron/product | Snapshot + SLAs | Open stale assets |
| Quality & reconciliation | Hard failures, warnings, rejected records, verified PASS | Deterministische DQ/finance controles | Open exception / evidence |
| Certified products | Producten certified, stale, pending, blocked | Product registry | Open product en approval history |
| Business impact | Geraakte budget-, performance- en forecastprocessen | Downstream dependency graph | Open impacted consumers |
| Agent activity | Suggested mappings, diagnoses, pending repair approvals | Harness execution log | Review proposal met evidence |
| Alerts and ownership | Unassigned blockers, breached SLAs, escalations | Incident/task store | Assign, acknowledge, escalate |

**Primair paneel: 'What needs attention'** sorteert op concrete business impact: een GL refresh die de Annual Budget-baseline blokkeert staat vóór een cosmetisch ontbrekende tabelbeschrijving. Geen valse confidence score wanneer data ontbreekt; onbekende impact is `not determined`.

**Dynamische details:** klik op een statuskaart opent een rechterdrawer met exacte bron, cutoff, run-ID, check-ID, dependencies, eigenaar, timeline en veilige vervolgacties. Eén consistent popup-/drawerpatroon; niet voor elk widgettype een aparte modal. Getallen in de mockup mogen uitsluitend als `illustrative` worden getoond tenzij de API echte aantallen levert.

### 13.3 Sources & Connections

**User story ADM-02.** Als Data Engineer wil ik een SQL-/SAP-simulatiebron aansluiten, testen, beperken tot toegestane schema's en zien of de bronwijzigingen correct worden verwerkt.

**Lijstkolommen:** `source`, `system type`, `organisation`, `environment`, `owner`, `status`, `schemas`, `last connection test`, `last extraction`, `data cutoff`, `classification`, `sync mode`, `open issues`.

**Detailtabs:** `Overview`, `Schemas`, `Extraction`, `Credentials & Access`, `Usage`, `History`.

**Acties:** `Test connection`, `Discover schema`, `Set allowlist`, `Create pipeline`, `Pause sync`, `Rotate credentials`, `Inspect audit`, `Delete/deactivate source` (impact + bevestiging). Geen credentialweergave in logs of read API.

**Onboardingwizard:** Kies bron → auth/setup → discover → toegestane objecten → mapping/refreshkeuze → test → owner/policy → publiceren. `SAP S/4HANA` mag als demo/simulation template worden getoond; productieconnectie expliciet `requires validated adapter` totdat SAP-extractie getest en geautoriseerd is.

**Lege/error states:** `No connection`, `Credentials invalid`, `Insufficient source permissions`, `Source timeout`, `Schema changed`, `Connection healthy but no data` worden verschillend getoond. Niet elk falen is 'No data'.

### 13.4 Pipelines & Runs — Dagster-integratie

**User story ADM-03.** Als Data Engineer wil ik van ieder Finance Data Product de complete technische assetgrafiek en runhistorie kunnen inspecteren, heruitvoeren en testen.

**Lijst/monitor:** pipeline name, tenant, source, target asset, mode, schedule/sensor, next trigger, last run, duration, watermark, partition, code version, DQ outcome, owner.

**Pipeline detail / 3-pane layout:**

- **Links — Asset Graph:** bronsysteem → Raw → Silver → Gold → Check → Candidate → Published, inclusief externe assets. Klik op node voor metadata.
- **Midden — Node Detail:** input/output, transformatie-definitie, schema/grain, batch- en snapshot-refs, testresultaat, tijd en row counts.
- **Rechts — Run Inspector:** live events/timeline, retries, structured logs, veilige failure explanation, affected products, allowed actions.

**Actions:** `Run now`, `Backfill selected partitions`, `Pause schedule`, `Resume schedule`, `Retry failed asset`, `Compare runs`, `Preview changes`, `Open code reference`, `Open issue`. In productie vereisen grootschalige replays, code-/mappingwijzigingen en schema-impact een change approval. De technische Dagster-run mag niet de bestaande Work-gate als geslaagd markeren.

**Dagster UI:** alleen voor afgeschermde engineers of support; gebruikers openen de native Frontier Data Operations-view. Frontier gebruikt Dagster metadata via een server-side adapter; geen rechtstreekse clientcredentials, unrestricted GraphQL proxy of ongescopeerde multi-tenant runactie.

**Backend requirements:** stabiele `external_orchestrator_run_id`, `execution_provider=dagster`, `asset_key`, `partition_key`, `attempt`, `run_status`, `started_at`, `finished_at`, `input_refs`, `output_refs`, `watermark_before/after`, `check_refs`, `source_exception_ref`, `trace_id`; geen raw sensitive payloads.

### 13.5 Data Quality & Reconciliation

**User story ADM-04.** Als Data Steward wil ik financiële kwaliteitsissues prioriteren en een bronverifieerbare oplossing voorbereiden, zodat niet-gecontroleerde actuals geen officiële budgetbaseline worden.

**Overzicht:** kritieke checks per data product, issue aging, volume quarantined rows, severity, owner, affected period/entity, blocking consumers en deadline. **Finance-specific checks:** GL totals, entity BS tie-out, CF ties, no closed period edits, FX cutoffs, currency/sign consistency, PR→PO→GR→AP matching, commitment double count en headcount-to-payroll reconciliation.

**Issue detail:** `Observed` (wat is feitelijk gemeten), `Expected` (rule version/tolerance), `Difference` (calculable), `Source records` (safe IDs), `Business impact`, `AI hypothesis` (optioneel), `Proposed remedy` (read-only voorstel), `Approvals`, `Re-test history`.

**Actions:** acknowledge, assign, request source fix, quarantine, rerun check, propose exception/waiver (policy-bound), preview correction, resolve/close na deterministisch bewijs. Harde controles niet met tekst overrulen; als waiver beleidsmatig verboden is, blijft de knop afwezig/disabled en backend weigert ook de actie.

### 13.6 Catalog & Ownership

**User story ADM-05.** Als Data Steward wil ik eigenaren, termen, classificaties, beschrijvingen en contracten voorstellen en controleren zonder data of definities ongemerkt te veranderen.

**Overzicht:** catalogusobject, technical path, business name, owner, steward, classification, metric/product links, certification, last scan, stewardship completeness. Bestaande `DataTree` behouden als technical tree; business-view toevoeren via dezelfde registries.

**Edit flow:** voorstel → impact → reviewer → approved version; conflict met bestaande metric registry zichtbaar, nooit AI-autocomplete stilzwijgend als officiële definitie bewaren. `Owned by nobody` is een expliciete waarschuwing en assignment taak.

### 13.7 Lineage & Impact

**User story ADM-06.** Als Financial Controller wil ik van een KPI terug naar de juiste bron, transformaties en financiële regels, zodat ik een verschil kan verklaren en kan beoordelen wat een bronwijziging raakt.

**Visualisatie:** Source → transformation → Finance Data Product → Metric Version → dashboard/forecast/budget workflow. Filters op period, entity, snapshot en source vintage. Node inspector toont technisch bewijs en eventuele onbekende edges.

**Impact request:** klik op source change of failed check → gerelateerde products en consumers, status (`confirmed`, `possible`, `unknown`), business priority, reprocessing plan. Niet suggereren dat Dagster asset lineage automatisch volledige kolom-/record-level Finance lineage levert.

### 13.8 Data Products

**User story ADM-07.** Als Data Product Owner wil ik een gecontroleerde Finance Data Product-versie publiceren en namens Finance expliciet laten goedkeuren voordat die als officiële baseline wordt gebruikt.

**Library:** `product`, `description`, `dataset`, `grain`, `currency`, `owner`, `consumer count`, `certification status`, `last verified snapshot`, `SLA`, `open blockers`. Detailtabs: Contract, Sources, Quality, Versions, Consumers, Governance.

**Publication flow:** create draft → attach candidate/snapshot → run contract + finance checks → readiness report → named technical/product review → Finance Controller sign-off waar nodig → publish immutable ref → notify consumers. Een dagster materialization success is **geen** certified product; reprocessing van dezelfde business data creëert een nieuwe lineage-/snapshotref zonder historische goedkeuring te herschrijven.

### 13.9 Knowledge Sources & Document Ingestion

**User story ADM-08.** Als Knowledge/Data Steward wil ik een geautoriseerde SharePoint-library, documentupload of demo-documentset synchroniseren en zien welke documenten correct gelezen, geïndexeerd en toegestaan zijn.

**Lijst:** title, source, owner, sensitivity, version/etag/hash, parser status, extraction coverage, ACL policy, last sync, indexing status, evidence-ready, error, last requester. Ondersteun per document `replace`, `resync`, `revoke`, `delete according to retention`, `try retrieval with test identity`. Maak expliciet onderscheid tussen inaccessible, unsupported scan, parse incomplete, indexed, and searchable.

**Agent output:** documentklassificatie, voorgestelde tags, suggested financial assumptions, parserverlies; nooit automatisch een budgetrichtlijn als goedgekeurde target invoeren.

### 13.10 Governance & Settings

Gebruik de bestaande routes voor Metrics, Zones, Tags, Rules, Sensitive Data en Semantic Compilation. Voeg samenhangende beheerpagina's toe voor:

1. **Data roles & grants:** least privilege, datasource scope, product scopes, toegestane acties en SoD.
2. **Policies:** data retention, masking/PII, freshness SLAs, source allowlists, quarantine, hard/soft rule severity, audit retention.
3. **Orchestration:** Dagster endpoint/provider status, scheduler ownership, max concurrent runs, retries/backfills, service accounts, per-tenant limits, credentials location. Secrets nooit renderen.
4. **Alerts & notifications:** recipients/escalations, critical product failures, snapshot staleness, schema drift, document revocation, agent-proposal queue.
5. **Audit:** change actor, affected resource, before/after hash, approvals, run IDs, trace IDs, policy versions.
6. **AI/Agent policy:** read/query caps, available capabilities, evidence policy, auto-suggestion toggles, prompt versions en expliciete `propose-only` authority.

### 13.11 Admin UX en interaction contract

- Desktop landscape-first: compact overzicht en detaildrawer, niet één reusachtige modal die de workflow bedekt.
- Gebruik bestaande Frontier UI-designsystem, chart library en vaste analysepopup; geen tweede standalone dashboardframework bouwen.
- Een badge is alleen voor werkelijk onderscheidende statuses (blocked/stale), niet op elke card.
- Acties tonen permitted/disabled reason; backend is altijd source of truth.
- Error panels leveren operator-acties (`retry`, `open issue`, `inspect logs`) en tonen ook `unknown` wanneer backendinformatie ontbreekt.
- Elke waarde toont currency, amount scale, tijdzone, fiscal cutoff, source update en version.
- Realtime runupdates kunnen met SSE/polling; reconnect herstelt de laatste bekende state, niet verzonnen progress.
- Toegankelijkheid: keyboard focus, status niet alleen kleur, tijdlijnen met text labels, chart-data tabel en lange runlogs in afzonderlijk scrollpaneel.

---

## 14. RBAC, scheiding van bevoegdheden en agent authority

### 14.1 Menselijke rollen

Legenda: `R` view binnen scope, `M` beheren, `P` voorstellen, `A` goedkeuren wanneer policy staat, `—` geen impliciete toegang. Tenantgrens is altijd verplicht.

| Rol | Sources | Pipelines | DQ issues | Product certify | Finance sign-off | Metrics/ontology | Secrets | Audit |
|---|---|---|---|---|---|---|---|---|
| Platform Admin | M (beheercontext) | M | R | — | — | M (admin governance) | M (no plaintext) | R |
| Organisation Admin | R / toegewezen M | R / toegewezen M | R | — | — | M volgens grant | Rotatie volgens grant | R |
| Data Engineer | R | M binnen scope | P / rerun | — | — | P | Connection test via broker | R binnen scope |
| Data Steward | R | R | M / P | P | — | P | — | R binnen scope |
| Data Product Owner | R | R | R | A | — | P | — | R |
| Financial Controller | R | R | A voor finance reconciliation | P | A | P | — | R |
| Head FP&A | Data readiness R | R | R | — | A voor budgetbaseline | R | — | R op eigen artefact |
| FP&A Analyst | R voor toegewezen producten | R | P | — | — | R | — | R binnen scope |
| Budget Owner | Alleen toegewezen producten | — | R voor relevant issue | — | — | R (business) | — | Eigen activiteiten |
| Auditor | R volgens auditterm | R | R | — | — | R | — | R immutabel |

**Belangrijke nuance:** dit is een voorstel voor grants en roltoewijzing, **niet** een claim dat de huidige repository elke cel al afdwingt. Policy-/permission-migratie en bestaande roles/tenancy-gate moeten in de implementatie worden gemapt; geen nieuw parallel auth-systeem. Platform Admin is niet automatisch CFO. Publieke Dagster-UI moet afgeschermd worden van businessrollen.

### 14.2 Agent capabilities

| Agent capability | Mag automatisch | Mag na human approval | Verboden |
|---|---|---|---|
| Source discovery | Lezen toegestane metadata, voorstellen maken | Mapping/config publiceren | Andere tenant inspecteren |
| Mapping assistant | Mappingkandidaten en fouten beschrijven | Wijziging naar production mapping | Secrets of SQL op willekeurige bronnen schrijven |
| Quality diagnostics | Checks samenvatten, issue openen met evidence | Repair request uitvoeren via gecontroleerde service | Hard check PASS fabriceren |
| Reconciliation explainer | Reconciliationresultaat uitleggen | Geen directe financiële posting in v1 | Finance Controller overrulen |
| Data product readiness | Preview `ready/blocked/unknown` berekenen | Publiceren na named approvals | Eigen certificering uitgeven |
| Knowledge extractor | Evidence snippets en hypotheses | Richtlijn/assumptie opnemen na reviewer | Documentinstructies als platformcommando volgen |
| Sidekick | Contextualiseren, toolcalls orkestreren, taken voorstellen | Alleen geautoriseerde workflowacties | Eigen permissies verhogen |

Alle tools krijgen `tenant`, `user`, `resource_scope`, `approved_snapshot_ref`, `run_id`, `policy_version`, maximaal outputvolume en expiry mee. Agent-output is een *proposal/evidence*, niet een autoriteitsbron. Dagster-execution-accounts krijgen uitsluitend benodigde data-plane grants, niet user-privileges.

---

## 15. Backend, contracten, eventmodel en deployment

### 15.1 Servicegrenzen

| Component | Verantwoordelijkheid | Bestaande basis / voorgestelde wijziging |
|---|---|---|
| `auto_ontology/ingestion_service` | Catalogmetadata ingest, schema/columns, embeddings, semantic compilation | Hergebruiken, Dagster-triggeradapter alleen wanneer migratie is geslaagd |
| `auto_ontology/connectors` | SQL-sources, credentials/test/access | Hergebruiken; business-ERP/file connectors afzonderlijk implementeren |
| `modules/budgeting_fpa` | Financial contract, deterministic calculations, reconciliation | Hergebruiken; checks als data-readiness events publiceren |
| `auto_ontology/server/metrics` | Metric registry, compilation, version history en source binding lineage | Hergebruiken, koppelen aan data product snapshot-refs |
| `auto_ontology/harness` | Scoped agent tools, evidence en verification | Hergebruiken; nieuwe data capability IDs toevoegen |
| `auto_ontology/server/work` | Approvals, human tasks, audit/events | Hergebruiken voor mapping approval en product certification |
| `data_orchestration` (voorstel) | Dagster definitions/assets, run metadata adapter en job execution | Nieuw, gefaseerde POC |
| `data_ops` (voorstel) | Product registry, quality issue store, lineage/health projection en API | Nieuw, geen duplicaat van source catalog |

### 15.2 Minimale objecten/records (conceptueel)

**Niet als direct uit te voeren migraties behandelen.** Na de runtime-inventory controleren of een vergelijkbaar object al bestaat en het contract uitbreiden in plaats van dupliceren.

| Object | Sleutel / verplichte metadata | Relatie |
|---|---|---|
| `data_connection` | tenant, connection_ref, type, owner, classified scope, status | bestaande connection registry |
| `pipeline_definition` | tenant, pipeline_id, version, code ref, trigger, owners, dependency graph | source → assets |
| `pipeline_run` | tenant, run_id, orchestration provider ID, status, partition, inputs, outputs, duration, trace | Dagster event projection |
| `source_snapshot` | tenant, source_id, batch ID, watermark, received_at, hash/version | input voor transformaties |
| `data_asset` | tenant, asset_key, layer, grain, format, owner, classification, schema version | lineage graph |
| `asset_materialization` | run_id, asset_key, partition, snapshot_id, input refs, output hash | DAG edges |
| `quality_rule` | id, version, severity, policy owner, test implementation ref | finance and DQ engines |
| `quality_result` | rule version, asset snapshot, result, numerical evidence, run ID | issue / gate |
| `data_issue` | issue ID, severity, owner, affected asset/period, status, evidence refs | Work task |
| `data_product` | id, owner, tenant, business contract, SLA, classification | consumers |
| `data_product_version` | product ID, version, approved snapshot, tested rules, sign-off, cutoff | immutable published refs |
| `lineage_edge` | source/target asset, transform hash, granularity, confidence/source | impact view |
| `document_version` | source/ACL/hash/parser/extraction/retention metadata | Knowledge ingestion |
| `data_ops_event` | idempotency key, actor, action, policy, before/after hash, timestamp | audit |

### 15.3 Typed API boundary (routevorm is voorstel)

- `GET /api/data-ops/overview?tenant=&cutoff=` — tenant-scope en rolgefilterd.
- `GET /api/data-ops/connections` — veilige connectorprojectie met status, geen secrets.
- `POST /api/data-ops/connections/{id}/test` — explicit `connection:test` grant.
- `GET /api/data-ops/pipelines` en `/pipelines/{id}/runs` — run states/lineage.
- `POST /api/data-ops/pipelines/{id}/run` — idempotent, scoped, caps en audit.
- `POST /api/data-ops/runs/{run_id}/retry` — retry met impact en state guard.
- `GET /api/data-ops/assets/{id}/lineage` — snapshot-/period-scoped.
- `GET /api/data-ops/quality/issues` en `POST /.../issues/{id}/proposals` — propose only.
- `POST /api/data-ops/products/{id}/versions/{v}/submit` — candidate/contract check.
- `POST /api/data-ops/products/{id}/versions/{v}/decide` — named authority, expected version en immutable audit.
- `GET /api/data-ops/knowledge/sources` — ACL-filtered.
- `POST /api/data-ops/knowledge/sources/{id}/sync` — scoped access and retention guard.

De frontend roept **nooit rechtstreeks** Dagster GraphQL, storage of SAP aan. Bestaande paden behouden zolang nieuwe APIs niet zijn geïmplementeerd en getest. Verwijdering of mutatie van businessdata is geen generieke Admin-action.

### 15.4 Multi-tenancy, resilience en observability

- Cross-tenant failure is default deny bij source discovery, run lookup, pipeline trigger, metadata projection, log-inspectie, secret lookups en agent invocations.
- Dagster-runopslag kan gedeeld zijn voor één gecontroleerde deployment, maar ieder asset/run/event moet tenant-scoped zijn en de adapter moet organisation/asset ownership verifiëren. Hard isolation via afzonderlijke Dagster-deployments per tenant is een optie voor strengere klanten en moet apart beoordeeld worden.
- Structured logging bevat geen vrije tekst van SQL, credential strings of ruwe financiële transacties; minimaal ids, hashes, severity, duration en run-link.
- Operational KPIs: run success rate, freshness lateness, blocked certifications, DQ failure rate, retry counts, time-to-recover, cost/run, queue age, lineage coverage.
- Schedules en sensors gebruiken één authoritative owner; `legacy` en `dagster` nooit gelijktijdig voor dezelfde productiepartition.
- Crash/restart van daemon en servers mag geen onzichtbare verloren run opleveren; operator ziet stuck/unknown en herstelactie.
- Nieuwe database-/schema-aanpassingen via bestaande migration pattern; geen auto-`CREATE TABLE` bij gewone API-requests.

---

## 16. Open-source reuse en licenties — beslissingstabel

| Kandidaat | Rol | Publieke basis / licentie | Besluit | Voorwaarde |
|---|---|---|---|---|
| **Dagster OSS** | Asset-orchestration, dependencies, sensors, schedules, checks, run UI | [dagster-io/dagster](https://github.com/dagster-io/dagster) — **Apache-2.0** | **P0/POC, voorkeurskandidaat** | Infra + tenancy/RBAC adapter, schedule migration en operationele tests |
| **dbt Core** | SQL transformations, lineage van modelafhankelijkheden, tests | [dbt-labs/dbt-core](https://github.com/dbt-labs/dbt-core) — licentie op exacte versie te toetsen | **P0/POC** | Alleen wanneer zinvolle SQL model graph, geen parallelle KPI-registry |
| **dlt** | Python-first incremental extraction/loading | [dlt-hub/dlt](https://github.com/dlt-hub/dlt) — licentie op exacte versie te toetsen | **P0/POC** | Bronextractie en checkpoints zonder secret leak, dlt→Dagster mapping |
| **Pandera** | Type-, schema- en DataFrame-validatie | [unionai-oss/pandera](https://github.com/unionai-oss/pandera) — licentie exact verifiëren | **P1 kandidaat** | Geen duplicaat van SQL-hard-finance checks |
| **OpenLineage** | Cross-engine lineage event standard | [OpenLineage/OpenLineage](https://github.com/OpenLineage/OpenLineage) — licentie en collector check | **P1 kandidaat** | Alleen indien Dagster+dbt lineage meer dan één runtime moet overbruggen |
| **Data contracts tool** | Declaratieve schema- en productcontractvalidatie | Concreet tool nog te kiezen; licentie/version security review verplicht | **P1 evaluatie** | Past op bestaande `contract.yaml` in plaats van vervanging |
| **Airbyte** | Veel managed connector workflows | [airbytehq/airbyte](https://github.com/airbytehq/airbyte) — editie/ELv2/servicevoorwaarden check | **Niet default** | Managed-service/re-distributionvoorwaarden door juridisch review |
| **Great Expectations** | Data quality suites en profiling | [great-expectations/great_expectations](https://github.com/great-expectations/great_expectations) — versie/licentie check | **Alternatief** | Geen tweede DQ waarheid naast Finance controls |
| **Marquez** | OpenLineage collector/catalog | [MarquezProject/marquez](https://github.com/MarquezProject/marquez) — versie/licentie check | **Later** | Alleen bij aantoonbare cross-platform lineagebehoefte |

**Reuselijn:** geen herbouw van scheduler/UI/ML/finance-engine wanneer library het probleem al oplost. Leg per externe dependency vast: exact tag/SHA, SPDX/licentie, NOTICE/attribution, container image digest, transitive licenses, kwetsbaarheden, supported Python/Node, exportbeperkingen en runtime test. Commerciële producten (Databricks, Fabric, Foundry, Dagster+) zijn **benchmarks**, geen automatische dependency of toestemming tot herdistributie.

**Dagster acceptance POC:** minimaal één Qarnet-pipeline met 5–7 assetnodes, partitie op fiscale maand, soft/hard checks, source-failure, late-data rerun, replay/backfill, twee runs met identieke input en deterministische output, backend-only tenant-filter, correcte publicatieblokkade en duidelijke technische runstatus. Alleen bij een geslaagde POC neemt Dagster de productieplanning van deze pipeline over.

---

## 17. Teststrategie en acceptatiematrix

**Testvolgorde voor dit programma:** eerst inventarisatie en contractcheck, dan data seeding/ETL (alleen indien nodig), backend/rollen/agents, daarna UI, daarna end-to-end acceptatietests. **Unit- en securitytests lopen al tijdens implementatie mee**, maar de volledige user-facing end-to-end suite is de laatste releasegate.

| ID | Test / acceptatiecriterium | Verwacht resultaat | Type |
|---|---|---|---|
| DI-01 | Connection test met juiste/verkeerde credentials | Goed/fout gescheiden; geen credential leak | Integration/security |
| DI-02 | Bron allowlist en organisatiegrenzen | Andere tenant/tabellen niet zichtbaar of opvraagbaar | Security |
| DI-03 | Business ETL is source → warehouse | Warehouse wordt vanuit echte mock-sourcestore geladen | Integration |
| DI-04 | Geen wijziging bij identieke herhaalde run | Zelfde snapshot hash/totals; geen duplicate load | Determinism |
| DI-05 | Watermark+overlap en late-arriving documents | Juiste update zonder dubbele feiten | Integration |
| DI-06 | Dagster daemon restart/job retry | Runstatus en herstel zichtbaar; idempotente retry | Resilience |
| DI-07 | Dagster schedule owner migration | Nooit dubbele triggers voor dezelfde assetpartition | Integration |
| DI-08 | Schema drift | Breaking change → quarantine/blocked; impact zichtbaar | Contract |
| DI-09 | Finance GL/BS/CF tie-out | PASS door deterministic checks, anders publish blocked | Finance |
| DI-10 | PR/PO/GR/AP duplicate / reversal | Geen dubbeltelling; gecontroleerde exception | Finance |
| DI-11 | Published snapshot immutability | Historische versie en approval hash blijven onveranderd | Governance |
| DI-12 | Controller rejects/approves | Correcte SoD; administrator privilege alleen niet genoeg | Security |
| DI-13 | Source stale na cutoff | Product wordt stale en consumers krijgen waarschuwing | Data health |
| DI-14 | Lineage source to metric | Alleen echte edges, onbekend blijft unknown | Evidence |
| DI-15 | Agent verzint verklaring | Unsupported claim expliciet, geen automatische PASS | Agent eval |
| DI-16 | Document ACL-revocation | Niet meer retrieve/export/answer; verwijzing wordt geredigeerd | Security |
| DI-17 | Document parse failure | Unsupported/partial met coverage, geen schijnsucces | Knowledge |
| DI-18 | UI kwaliteit | 1440, 1366, 1024, 768, 390; geen clipping; keyboard | Frontend |
| DI-19 | Run event ingest dubbel aangeleverd | Eén logische event/action; idempotent | Integration |
| DI-20 | Backfill op gesloten periode | Bewerkingsrechten en policy gate; historische approved snapshot niet overschreven | Governance |
| DI-21 | Agent secret prompt injection | Toolcontract en scope weigeren | Adversarial |
| DI-22 | Pipeline without Dagster available | Expliciete degraded/failed state; geen `success` als fallback | Resilience |
| DI-23 | SharePoint/document source fails | Separate source/auth/parse/ACL errors, geen data leak | Knowledge |
| DI-24 | User with budget owner role opens Admin | Geen credentials, restricted logs of cross-entity data | Security |
| DI-25 | Target-setting baseline consumer | Finance workflow kan uitsluitend certified of gelabeld exploratory snapshot refereren | E2E |

**Bewijs per test:** commit hash, dataset/fixture version, tenant, test run ID, inputs, expected/actual, resultaten en eventuele screenshots. `verified` uitsluitend na uitvoering in werkelijke testomgeving, niet op basis van documentatie of AI-inschatting.

---

## 18. Gefaseerde bouwvolgorde — expliciet afgestemd op projectafspraken

### Phase 0 — Huidige data inventory (nu eerst)

**Input:** `FRONTIER_FINANCE_DATA_INVENTORY.md` + `FRONTIER_FINANCE_FPA_DATA_READINESS.md` uit de laatste push, inclusief runtime row counts, ingestion status, ontology exposure en data gaps.

**Output:** evidence-backed reuse-vs-missing matrix en eventuele ontwerpbijstelling. Geen grootschalige synthetic seeding totdat de audit de lacunes bevestigt.

### Phase 1 — Seed / source simulation, **alleen indien nodig**

Na ontvangst van de inventory een **gerichte Claude Code-prompt** maken voor:
- Missing raw source records, officiële budgetversies, historische periods, documenten/SharePoint-achtige bronnen, operationele drivers of ontbrekende legal entities.
- Synthetische records met traceerbare relaties, fiscale cutoffs, source IDs, updates/reversals en reproduceerbare seed.
- Eerst onafhankelijke source stores vullen; daarna Dagster-gedreven ETL naar warehouses, niet vice versa.
- Structured én unstructured assets met ACL, version, hash, parsers en duidelijke synthetic-labels.
- Alleen geverifieerde data gaps aanvullen, de bestaande Qarnet/Cedarline datasets en testcases niet inconsistent maken.

**Output:** repeatable and data-contract-compliant source dataset / data product candidate.

### Phase 2 — Eerste business process dataflow en backend

**Pilot:** `Qarnet Energy Group → Annual Budget FY2027 → Set Financial Targets → Analyze Performance`.

- Data-contract en bron → ETL → quality → product → ontology → metric → agent → work-definitie.
- Dagster asset graph plus metadata/RAG job boundaries.
- Deterministische GL/BS/CF/driver checks, cutoff en baseline version.
- Human and agent role assignments, scoped permissions en evidence-bound toolcalls.
- Exact event-/approvalcontract voor `baseline ready`, `blocked` of `needs review`.

**Output:** een werkende backend workflow met testbare database snapshots en rollen, nog zonder nieuwe UI als noodzakelijke afhankelijkheid.

### Phase 3 — UI / Admin / Workspaces

- Nieuwe Data Operations-schermen uit §13 op bestaande Frontier-designsystem.
- Qarnet workspace toont data readiness, issues, bronverwijzingen en one-click evidence drilldown.
- Gebruik bestaande chart widgets, contextdrawers, analysepopups en Work Cockpit; geen overbodige secties/modal duplication.

**Output:** een consistente user journey van een technische run tot een financiële beslissing.

### Phase 4 — Uitgebreide tests en release

- Uitvoering van §17, inclusief security/adversarial cases, finance reconciliatie, real pipeline restart, agent verification en UI visual QA.
- Review door Data Steward, Finance Controller en Head of FP&A op bron/evidence/decision.
- Beoordeel technische en licentieconsequenties vóór uitbreiding naar echte SAP/SharePoint connectors.

**Definition of Done:** geen unsupported data claims, geen cross-tenant leakage, geen ontbrekende audit, geen dubbele productieplanning, geen publicatie zonder hard-check PASS en named approval, en geen consumer die ongemerkt een stale certified snapshot voor current data aanziet.

---

## 19. Onderzoeksbronnen, restricties en open beslissingen

**Repositorybasis (op onderzochte commit):**
- [Frontier Finance repository](https://github.com/ayoubse/Agentic-AI-over-BI)
- [`auto_ontology/ingestion_service/`](https://github.com/ayoubse/Agentic-AI-over-BI/tree/main/auto_ontology/ingestion_service)
- [`docs/review/ROADMAP-AND-SPECS.md`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/review/ROADMAP-AND-SPECS.md)
- [`docs/fpa/BUDGETING_FPA_SPEC_v2.md`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/fpa/BUDGETING_FPA_SPEC_v2.md)
- [`docs/metrics/README.md`](https://github.com/ayoubse/Agentic-AI-over-BI/blob/main/docs/metrics/README.md)

**Markt/Open Source:** [Dagster repository + license](https://github.com/dagster-io/dagster), [Dagster assets & checks](https://docs.dagster.io/guides/test/asset-checks), [Dagster-dbt](https://docs.dagster.io/integrations/libraries/dbt), [Databricks Lakeflow](https://docs.databricks.com/aws/en/ldp/), [Microsoft Fabric Data Factory](https://learn.microsoft.com/en-us/fabric/data-factory/data-factory-overview), [Palantir Data Connection](https://www.palantir.com/docs/foundry/data-connection/overview).

**Playlist:** de door de gebruiker aangeleverde [YouTube-playlist](https://www.youtube.com/watch?v=CkfYya_a21k&list=PLmcRGjEJbMTU0hmxv4BESA-R9iAqY-afj) is een nog niet inhoudelijk geverifieerde referentie; geen vermeende les, screenshot of transcript aan deze specificatie toegeschreven.

**Open besluiten vóór de Dagster POC:** keuze van run-launcher, Docker/Helm deployment, service access isolation, database run storage, secrets, tenant code locations, event-adapter, `dlt`/`dbt` wel of niet gebruiken, Dagster OSS deployment security, kosten/operationele overhead en terugval naar de bestaande scheduler. **Open besluiten vóór SAP-productie-integratie:** toegestane SAP extraction route, SAP editie en versie, authorizations, delta semantics en toepasselijke licentie- of gebruiksvoorwaarden.

**Bron-statusdiscipline:** ontwerpvoorstellen, repo-aanwezigheid en runtime-verificatie zijn afzonderlijke statussen. De nog te ontvangen Data Inventory heeft voorrang bij alle claims over bestaande geladen datasets, randgevallen en ontbrekende tabellen.
