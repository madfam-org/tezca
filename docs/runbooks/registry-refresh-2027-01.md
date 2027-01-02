# Runbook — the registry brought up to the Chamber's index, January 2027

Operator runbook for the registry refresh of 2027-01-01. The registry changes with the
merge; **production does not**. The steps marked **write** change Postgres,
Elasticsearch or storage. Run them only on the owner's explicit word. None of them is a
side effect of a merge.

**Steps 1 to 6, 9 and 10 were run on 2027-01-01**, see [«Run of 2027-01-01»](#run-of-2027-01-01-on-the-owners-word).
Steps 7 (`lielec`) and 8 (the two retired ids) were run later the same day, each on the owner's word.

## What is wrong

`data/law_registry.json` was compared on 2027-01-01 with the
[index of federal laws](https://www.diputados.gob.mx/LeyesBiblio/index.htm) (322 PDFs)
and the [list of abrogated laws](https://www.diputados.gob.mx/LeyesBiblio/abroga.htm),
and the public API was read for each id below.

| | Ids | What a reader gets today |
| --- | ---: | --- |
| In force and not registered | 6 | 404. One is the **Ley de Ingresos 2027**, in force since today |
| In force, registered at a dead address | `152`, `lfrcf_200521` | A text without the reforms of 2026 |
| Abrogated, shown with no status | `103_220321`, `88_200521`, `215`, `pef_2026` | The text, with nothing that says it is no longer in force |
| Never held | `lielec` | 404 for the Ley de la Industria Eléctrica of 2014 |
| A date of another law or a wrong one | `lgtaip`, `lgpdppso`, `ccf`, `ccom` | The transparency law of 2025 dated **2015**, the data protection law of 2025 dated **2017** |
| No text because of its date | `218` | 0 articles: the saver skips the placeholder 1900-01-01 |

## The laws

### New entries

The id is the code of the Chamber's file. Each title is stored in
`tests/fixtures/law_registry_pdf_titles.json`, read from page 1 of the PDF.

| Id | Law | Published | In force since |
| --- | --- | --- | --- |
| `lif_2027` | Ley de Ingresos de la Federación para el Ejercicio Fiscal de 2027 | 2026-11-13 | 2027-01-01 |
| `pef_2027` | Presupuesto de Egresos de la Federación para el Ejercicio Fiscal 2027 | 2026-11-27 | 2027-01-01 |
| `ledpde` | Ley de Economía Digital para Pagos Digitales y Electrónicos | 2026-11-04 | 2026-11-05 |
| `lgfacr` | Ley General para el Fortalecimiento y Armonización Catastral y Registral | 2026-10-23 | 2026-10-24 |
| `lfca` | Ley Federal de Cine y el Audiovisual | 2026-05-22 | 2026-05-23 |
| `lfiiedb` | Ley para el Fomento de la Inversión en Infraestructura Estratégica para el Desarrollo con Bienestar | 2026-04-09 | 2026-04-10 |
| `lfrcf` | Ley de Fiscalización y Rendición de Cuentas de la Federación | 2016-07-18 | last reform 2026-05-14 |
| `lmeum` | Ley Monetaria de los Estados Unidos Mexicanos | 1931-07-27 | last reform 2026-01-19 |
| `lielec` | Ley de la Industria Eléctrica | 2014-08-11 | abrogated, see below |

### Abrogated

`abrogation_date` is the first day the law was not in force, read in the decree. The
Chamber's list shows the day the decree was published.

| Id | Law | Decree | `abrogation_date` | Now at |
| --- | --- | --- | --- | --- |
| `103_220321` | Ley Federal de Cinematografía | DOF 2026-05-22, next day | 2026-05-23 | `pdf/LFC.pdf` |
| `88_200521` | Ley del Instituto Nacional de las Mujeres | DOF 2026-01-15, next working day | 2026-01-16 | `abro/linm/LINM_abro.pdf` |
| `215` | Ley sobre Elaboración y Venta de Café Tostado | DOF 2025-12-19, on a set date | 2026-06-17 | `abro/levct/LEVCT_abro.pdf` |
| `pef_2026` | Presupuesto de Egresos 2026 | For 2026 only | 2027-01-01 | `pdf/PEF_2026.pdf` |
| `lielec` | Ley de la Industria Eléctrica | DOF 2025-03-18, next day | 2025-03-19 | `abro/lielec/LIElec_abro.pdf` |

The first three keep their ids, which production already serves. `lfc`, the new file
code of the cinematography law, cannot be used: it was a second id of `lfce`.

### Retired (step 8)

| Retired | Kept | Why |
| --- | --- | --- |
| `152` | `lmeum` | The Chamber replaced `152.pdf` by `LMEUM.pdf` |
| `lfrcf_200521` | `lfrcf` | The Chamber replaced `LFRCF_200521.pdf` by `LFRCF.pdf` |

### Dates

| Id | Was | Is | In the PDF |
| --- | --- | --- | --- |
| `lgtaip` | 2015-05-04 | 2025-03-20 | New law; the old date is of the law it replaced |
| `lgpdppso` | 2017-01-26 | 2025-03-20 | Same |
| `ccf` | 1928-08-26 | 1928-05-26 | In four parts: 26 May, 14 July, 3 and 31 August |
| `ccom` | 1889-10-15 | 1889-10-07 | From 7 October to 13 December |
| `218` | 1900-01-01 | 1912-01-01 | In series, from 1 to 8 January |

A text published in parts takes the date of the first one, as the Chamber does.

### Reforms that start after their publication

`reforms_in_force` had only `lisr`. Each of these dates was read in the first transitorio
of the decree, in the Chamber's PDF:

| Id | Reform | In force since | Production |
| --- | --- | --- | --- |
| `ladua` | DOF 2026-10-23 | 2027-01-01 | Right text, dated from its publication: step 5c |
| `lfd` | DOF 2026-11-13 | 2027-01-01 | Same |
| `lfda` | DOF 2026-12-18 | 2027-06-16, «a los ciento ochenta días naturales siguientes» | Still the text before the reform, which is right («Open items») |

## Before starting

1. This pull request is merged, after
   [the one it is built on](./registry-law-identity.md), and **the API was deployed since
   then**. This merge does not deploy it: `deploy-api.yml` does not watch `data/`, and the
   registry travels inside the image. Any later API deploy carries it, or the owner starts
   one (step 1 checks it):

   ```bash
   gh workflow run deploy-api.yml --repo madfam-org/tezca -f deploy_ack=production -f reason="Registry refresh 2027-01: new law_registry.json"
   ```

2. The owner has said yes to the writes, and has answered two questions:
   - **Publish the Ley de la Industria Eléctrica** (`lielec`)? It would be served,
     marked «abrogada». If not, skip step 7.
   - **Accept that `/leyes/152` and `/leyes/lfrcf_200521` answer 404?** Nothing
     redirects them.
3. The steps of [`registry-law-identity.md`](./registry-law-identity.md) can run before or
   after these, with two things to know:
   - Until its step 6 runs, `lif_2026` shows no status next to `lif_2027`.
   - If `lielec` is ingested first, its steps 4a and 4b can take `--move-to lielec`:
     what other laws cite as the Ley de la Industria Eléctrica then points to it.
     That moves user notes and bookmarks too, so read their counts first.
4. Steps 5 and 6 of [`suffixed-articles-reindex.md`](./suffixed-articles-reindex.md) are
   not running. Both runs write the same laws, and its step 6e deletes what is staged
   under `ops-staging/`, which would include these PDFs. Do not merge this pull request
   while its step 5 runs either: the next API deploy, for any reason, would change the
   dates that step reads. If it runs after that deploy, run step 4 below first.

Define these once in the shell. `tezca_job` is the one of that runbook; `tezca_ingest`
takes the staged PDFs of the ids it is given, ingests them and indexes them:

```bash
SERVICE_ID=$(enclii releases tezca-api --project tezca --limit 1 | awk '/^Resolved /{gsub(/[()]/, "", $NF); print $NF}')
tezca_job() { JOB_ID=$(enclii jobs run-once --name "$1" --command "sleep 20 && $2" --service-id "$SERVICE_ID" --project tezca --network-identity service --timeout 7200 | awk '/^  ID:/{print $2}'); echo "$JOB_ID"; }
tezca_ingest() { tezca_job "$1" "python manage.py shell -c \"from pathlib import Path; from apps.api.storage import get_storage_backend; from apps.scraper.scheduling.tasks import ingest_law; s = get_storage_backend(); d = Path('/app/data/raw/pdfs'); d.mkdir(parents=True, exist_ok=True); ids = '$2'.split(); [(d / (i + '.pdf')).write_bytes(s.get('ops-staging/registry-2027/' + i + '.pdf')) for i in ids]; [print(ingest_law(law_id=i)) for i in ids]\""; }
```

After each job, read its state and its output before going on:

```bash
enclii jobs get "$JOB_ID" && enclii jobs logs "$JOB_ID"
```

A dry run and the write it previews are two separate jobs. Read the first before
starting the second; never paste them together.

## Steps

### 1. Image and state (read-only)

The first line must be `lif_2027 active`. `None` means the old image is still running:
stop. Keep the rest: it is what production holds today for these ids.

```bash
tezca_job tezca-refresh-before 'python manage.py shell -c "from apps.api.models import Law; from apps.scraper.utils.law_registry import LawRegistry; R = LawRegistry(); e = R.get_by_id(\"lif_2027\"); print(e and e[\"id\"], e and e[\"status\"]); [print(l.official_id, l.status, l.category, [(str(v.publication_date), str(v.valid_from), str(v.valid_to), v.xml_file_path) for v in l.versions.all()], sep=\" | \") for l in Law.objects.filter(official_id__in=\"lif_2026 lif_2027 pef_2026 pef_2027 ledpde lgfacr lfca lfiiedb lfrcf lfrcf_200521 lmeum 152 103_220321 88_200521 215 218 ccf ccom lgtaip lgpdppso lielec ladua lfd\".split())]"'
```

### 2. Stage the official PDFs

The Chamber's site refuses the cluster, so the PDFs go in through storage. From the root
of this repository, outside the cluster, download the 18 of them, one at a time (the
server refuses more than about two at once), and note their SHA-256:

```bash
mkdir -p /tmp/tezca-refresh && python3 -c "import json; E = {e['id']: e for e in json.load(open('data/law_registry.json'))['federal_laws']}; [print(E[i]['url'], i) for i in 'lif_2027 pef_2027 ledpde lgfacr lfca lfiiedb lfrcf lmeum 218 103_220321 88_200521 215 pef_2026 ccf ccom lgtaip lgpdppso lielec'.split()]" | while read -r url id; do curl -sSf --retry 5 --retry-delay 5 -A 'Mozilla/5.0' -o "/tmp/tezca-refresh/$id.pdf" "$url" || echo "FAILED $id"; sleep 1; done; shasum -a 256 /tmp/tezca-refresh/*.pdf
```

Put each one in the documents bucket as `ops-staging/registry-2027/<law_id>.pdf`, the way
the run of 2026-12-11 did
([`federal-fiscal-laws-source-parity.md`](./federal-fiscal-laws-source-parity.md)).

### 3. Keep what will be overwritten (write, storage only)

The ingest writes a new XML over the stored one. This must print 8 keys and the key of
the registry.

```bash
tezca_job tezca-refresh-keep 'python manage.py shell -c "from apps.api.models import Law; from apps.api.storage import get_storage_backend; from apps.api.utils.paths import read_data_content; s = get_storage_backend(); ids = \"103_220321 88_200521 215 pef_2026 ccf ccom lgtaip lgpdppso\".split(); [print(s.put(\"ops-staging/registry-2027-before/\" + w.official_id + \".xml\", read_data_content(w.version_in_force().xml_file_path).encode())) for w in Law.objects.filter(official_id__in=ids) if w.versions.exists()]; print(s.exists(\"law_registry.json\") and s.put(\"ops-staging/registry-2027-before/law_registry.json\", s.get(\"law_registry.json\")))"'
```

### 4. The dates already stored (write, database only)

**This goes before the ingest of the same laws.** A version is found by its date. With
the old date in place the ingest adds a second version and leaves the first, and the
history then says that the transparency law of 2025 was in force from 2015.

Step 1 must show each of the four laws with a version on the «Was» date of the table
above, and none on the «Is» date. `ccom` has a second one, of 2025-11-14, which stays. If
it shows anything else, stop and read why.

```bash
tezca_job tezca-refresh-dates 'python manage.py shell -c "from apps.api.models import LawVersion as V; D = {\"ccf\": (\"1928-08-26\", \"1928-05-26\"), \"ccom\": (\"1889-10-15\", \"1889-10-07\"), \"lgtaip\": (\"2015-05-04\", \"2025-03-20\"), \"lgpdppso\": (\"2017-01-26\", \"2025-03-20\")}; [print(i, V.objects.filter(law__official_id=i, publication_date=old).update(publication_date=new)) for i, (old, new) in D.items()]"'
```

Expect `1` after each id.

### 5. The laws of 2027

5a. **Write**: ingest and index, the income law first. The budget goes in a job of its
own: its PDF has 192 pages of tables.

```bash
tezca_ingest tezca-refresh-lif 'lif_2027'
```

```bash
tezca_ingest tezca-refresh-pef 'pef_2027'
```

Expect `'status': 'completed'`, `'quarantined': False` and `'indexed': True` in each.
Articles, transitorios aside: `lif_2027` 34, `pef_2027` 41.

Parsed on a laptop, `pef_2027` took eight minutes and about 1.7 GB of memory. A job that ends with exit code 137 ran out of
memory: it wrote nothing that is served, and needs a larger pod, not another try.

5b. **Write**: the day they start. The ingest dates a new law by its publication, which
would put both in force since November 2026. Expect `[1, 1]`.

```bash
tezca_job tezca-refresh-2027-start 'python manage.py shell -c "from apps.api.models import LawVersion as V; print([V.objects.filter(law__official_id=i).update(valid_from=\"2027-01-01\") for i in (\"lif_2027\", \"pef_2027\")])"'
```

5c. **Write** (database only): the two reforms of the table above that already started.
Their text is right; only the days are not. Expect `ladua 1 1` and `lfd 1 1`: the start of
the new version and the end of the one before.

```bash
tezca_job tezca-refresh-reform-start 'python manage.py shell -c "from apps.api.models import LawVersion as V; [print(i, V.objects.filter(law__official_id=i, publication_date=d).update(valid_from=\"2027-01-01\"), V.objects.filter(law__official_id=i, valid_to=d).update(valid_to=\"2027-01-01\")) for i, d in ((\"ladua\", \"2026-10-23\"), (\"lfd\", \"2026-11-13\"))]"'
```

### 6. The other laws (write)

Three jobs, the long PDFs apart:

```bash
tezca_ingest tezca-refresh-laws 'ledpde lgfacr lfca lfiiedb lfrcf lmeum 103_220321 88_200521 215 lgtaip lgpdppso'
```

```bash
tezca_ingest tezca-refresh-pef-2026 'pef_2026'
```

```bash
tezca_ingest tezca-refresh-codes 'ccf ccom 218'
```

Fifteen lines in all, each `'completed'`, `'quarantined': False` and `'indexed': True`.
Each PDF has this many articles, transitorios aside:

`ledpde` 22, `lgfacr` 45, `lfca` 68, `lfiiedb` 141, `lfrcf` 115, `lmeum` 24,
`103_220321` 58, `88_200521` 35, `215` 9, `lgtaip` 216, `lgpdppso` 137, `pef_2026`
39, `ccf` 3,103, `ccom` 1,641, `218` 1,868.

Do not go on to step 8 if `lfrcf` or `lmeum` failed here.

### 7. The Ley de la Industria Eléctrica (write, only if the owner said yes)

Expect 169 articles and «abrogada».

```bash
tezca_ingest tezca-refresh-lielec 'lielec'
```

### 8. The two retired ids

`remove_law_id` moves notes, alerts, bookmarks, webhook filters and incoming references
to the kept id, then deletes the row, its versions and its documents.

8a. Dry run (read-only). No line may say `REFUSED`:

```bash
tezca_job tezca-refresh-retired-dry 'for id in 152 lfrcf_200521; do python manage.py remove_law_id --law-id $id || echo REFUSED $id; done'
```

8b. **Write**, after reading 8a. Keep the output: it holds the removed rows.

```bash
tezca_job tezca-refresh-retired 'for id in 152 lfrcf_200521; do LOCAL_LEGAL_DATA_OPS=yes python manage.py remove_law_id --law-id $id --apply || exit 1; done'
```

### 9. The registry copy in storage (write, storage only)

`scripts/ingestion/ingest_federal_from_r2.py` reads `law_registry.json` from storage, not
from the image. One copy, after the last of the two runbooks, is enough.

```bash
tezca_job tezca-refresh-registry 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; print(get_storage_backend().put(\"law_registry.json\", Path(\"/app/data/law_registry.json\").read_bytes()))"'
```

### 10. Check

10a. Run step 1 again. The versions must be these, each `valid_to` being the start of the
next one:

| Ids | Versions |
| --- | --- |
| `lif_2027`, `pef_2027` | One, `valid_from` 2027-01-01 |
| `lgtaip` | One, 2025-03-20 |
| `lgpdppso` | 2025-03-20 and 2025-11-14 |
| `ccf` | 1928-05-26 and 2025-11-14 |
| `ccom` | 1889-10-07 and 2025-11-14 |
| `218` | One, 2000-10-19 |
| `ladua` | 1995-12-15 and 2026-10-23, the second `valid_from` 2027-01-01 |
| `lfd` | 1981-12-31 and 2026-11-13, the second `valid_from` 2027-01-01 |
| `152`, `lfrcf_200521` | No row |

`103_220321`, `88_200521`, `215` and `pef_2026` (and `lielec`) must say `abrogada`; the
rest, `vigente`.

10b. The text against the official PDFs (read-only). Expect no fault:

```bash
tezca_job tezca-refresh-official 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; s = get_storage_backend(); from django.core.management import call_command; d = Path(\"/tmp/official\"); d.mkdir(exist_ok=True); [(d / k.split(\"/\")[-1]).write_bytes(s.get(k)) for k in s.list_keys(\"ops-staging/registry-2027/\")]; call_command(\"check_article_siblings\", all=True, official_dir=str(d))"'
```

If step 7 was skipped, `lielec` is listed as not indexed. That is right.

10c. From outside. API answers are cached for one hour; the version parameter avoids a
cached one at the edge. The anonymous limit is 10 requests a minute:

```bash
for id in lif_2027 pef_2027 ledpde lfrcf lmeum lgtaip 215 152; do curl -s "https://api.tezca.mx/api/v1/laws/$id/?v=2" | cut -c1-260; echo; sleep 7; done
```

The last one must not be found.

10d. Read article 1 of `lif_2027` on the site next to the Chamber's PDF.

10e. Delete what was staged under `ops-staging/registry-2027/`. Keep
`ops-staging/registry-2027-before/` until the owner closes the matter.

## Run of 2027-01-01 (on the owner's word)

On the image of `bdddf13`, 19:08 to 19:25 UTC. Nothing was quarantined.

| Step | Result |
| --- | --- |
| 2 | 17 PDFs staged, checksums and printed titles confirmed; `lielec` staged before step 7 |
| 3 | 8 texts and the registry kept in `ops-staging/registry-2027-before/` |
| 4 | `1` after each of the four ids |
| 5, 6 | 17 laws `completed` and indexed: grade A, `215` grade B. 5b `[1, 1]`; 5c `ladua 1 1`, `lfd 1 1` |
| 9 | The copy in storage has the checksum of `data/law_registry.json` on `main` |
| 7 | `lielec`, about 22:55 UTC: grade A, 169 articles in order and 71 transitory ones, «abrogada». The served text matches the PDF |
| 8 | `152` and `lfrcf_200521`, about 22:45 UTC. Nothing pointed to them. Both addresses answer 404 and left the sitemap. Their rows and documents are in `ops-staging/retired-before/` |
| 10a | The versions of the table. The two ids of step 8 still had their rows then |
| 10b | 0 of 17 laws with a fault |

Besides step 10b, `check_source_parity` compared every article of the 17 laws with its
PDF: 7,595 of 7,596 match. The other is article 615 of `ccom`, repealed, which ends with
the heading of the next title. It is cosmetic and was left.

**Neither check reads the transitory articles, and this load lost some.** `ccf`, `215`
and `103_220321` were parsed again by a parser that dropped every transitory article not
headed «PRIMERO.-». `ccom`, `lmeum` and `218` lacked some too, not because of this load.
The parser was corrected the same day
([`transitory-article-headings.md`](./transitory-article-headings.md)) and the six laws
were loaded again on the image of `f6c98d6`. What the public API serves for each of them
was then compared with a local parse of the same PDF: no difference in any article or
transitory article. One provision of `ccom` is still not read (same runbook, «Loaded again»). The texts served between the two loads are in
`ops-staging/registry-2027-before-2/`.

Before loading any law over an older text, compare its transitory articles too, before
and after.

## Going back

- **A removed id (step 8b).** As in
  [`registry-law-identity.md`](./registry-law-identity.md#going-back), with the rows
  printed by 8b.
- **A text (step 6).** The copy of step 3, put back as
  `federal/mx-fed-<law_id>-v2.xml` and indexed with `dataops.reindex_law`.
- **The dates (steps 4 and 5c).** The same command with each pair reversed.
- **A new law (steps 5 to 7).** `remove_law_id --law-id <id> --reset`, read, then again
  with `--apply`.

## Keeping it from happening again

This gap was found by hand. Since then `.github/workflows/registry-index-watch.yml`
compares the two every Monday, outside the cluster, and opens an issue with what differs:
a new law, an address that moved, an abrogated law, another publication date. It never
edits the registry. By hand, with no dependencies and only two pages read:

```bash
python3 scripts/check_registry_index.py
```

Do not copy its answer into the registry without opening the PDF: the two pages do not say
which day a decree starts. They also say nothing of the reglamentos or of reforms.

Do not close it with `scripts/ingestion/merge_discovery.py`. It matches by file code and
writes the address it finds: the old `data/discovered_laws.json` would bring the dead
addresses back, and a fresh one would put the cinematography law under `lfc`. The tests
of `tests/scraper/test_registry_pdf_titles.py` fail in both cases.

## Open items (found on the way, not done here)

- **`cfpc` is abrogated on 2027-04-01 at the latest**, says the Chamber's index. Its
  entry needs the date then.
- **`lorcme` has 2025-03-18 as `abrogation_date`**, the day the decree was published. In
  the same decree the Ley del Sector Eléctrico started the next day; the transitorio that
  abrogates it was not read here. `lh` had the same date: it is 2025-03-19, by the first
  two transitorios of `lsh`.
- **Article 25, fraction XIX, of `lif_2027` starts on 2027-07-01.** It is served with the
  rest of the article, and nothing marks it.
- **A new law that starts later than its publication** is dated by its publication
  (`apps/ingestion/db_saver.py`; `reforms_in_force` covers reforms only). Step 5b corrects
  two by hand.
- **`lfda` changes on 2027-06-16.** Its reform of 2026-12-18 is already in the Chamber's
  PDF. The API image has this registry since 2027-01-01, so an ingest keeps that text as a
  version of its own, waiting for its day. On 2027-06-16 the law must be indexed again with
  `dataops.reindex_law`: nothing switches by itself. It has not been ingested yet.
- **`lfiiedb`, transitorio 1**, carries the second article of its decree, which reforms the
  Ley Federal de Presupuesto y Responsabilidad Hacendaria. The articles of the law itself
  are right.
- **`LIF_2026.pdf`, `PEF_2026.pdf` and `LFC.pdf`** are still in the index of laws in force.
  When the Chamber moves them to `abro/`, as it does, these three addresses die.
- **The articles of a law were paged in text order** (1, 10, 100, 11…). Corrected the same
  day: since #375 `/laws/<id>/articles/` and the exports follow the order of the law.
- **The website shows only the first 500 articles of a law.** 143 laws have more, among
  them the Código Civil Federal. The API gives them all, page by page. Corrected on
  2027-01-02: since #380 the page shows the later articles in folded blocks, and a link
  opens any article.
- **The annexes of the two budgets** (`pef_2026`, `pef_2027`), where the detailed amounts
  are, are at least partly missing from the corpus. Not measured.
