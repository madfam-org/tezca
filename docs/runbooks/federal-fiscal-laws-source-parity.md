# Runbook — LISR, LIVA, CFF and LGSM: parity with the official text, and the LISR 2027 version

Operator runbook for branch `fix/federal-corpus-source-parity`. Every step
below writes to production (Postgres, R2, Elasticsearch) except the ones
marked **read-only**. Run them only on an explicit operator request, after the
API image with this change is live (merging deploys the API through
`deploy-api.yml`; confirm the rollout in Enclii before step 1). They are
never an unattended side effect of a merge.

## What was wrong (read-only checks, 2026-12-10/11)

Live `api.tezca.mx` against the Chamber of Deputies' consolidated PDFs
(LISR «Última Reforma DOF 13-11-2026», LIVA «12-11-2021», CFF «09-04-2026»,
LGSM «20-10-2023»), with the new `check_source_parity` command:

| Law | Official articles | Served | Matched | Missing | Mismatched | Transitorio / decree / fe de erratas text under a substantive id |
| --- | ---: | ---: | ---: | ---: | ---: | --- |
| `lisr` | 242 | 215 | 169 | 27 (4-A, 4-B, 78-A…F, 82-Bis…, 113-A…J, 183-Bis…) | 36 | 1–10 |
| `liva` | 80 | 67 | 30 | 37 (every «1o.-A»-style and 18-A…18-M) | 12 | 1–10, plus word ids `PRIMERO`… |
| `cff` | 421 | 286 | 193 | 158 (4-A, 14-A, 17-A…L, 29-A…) | 68 | 1–10; `82` is a fe de erratas |
| `lgsm` | 277 | 283 | 243 | 4 (8-A, 228-Bis, 249-Bis, 249-Bis 1) | 30 | 1–4 |

The same PDFs parsed offline with this branch (no DB, no ES; extraction,
parse and index-extraction exactly as the pipeline and `index_laws` run them)
match the official text in full: LISR 242/242, LIVA 80/80, CFF 421/421, LGSM
277/277 (and, as a regression check, LFT 1265/1265, Ley de Amparo 272/272,
LSS 385/385, CPEUM 136/136).

Parser gaps fixed (`apps/parsers/patterns/articles.py`,
`apps/parsers/akn_generator_v2.py`, `apps/parsers/patterns/metadata.py`):
«Artículo 1o.-A.-» (letter after the ordinal's full stop), «1o. -B.-» and
«17 -B.-» (space before the dash), «1o.-A BIS» and «18-H QUÁTER/QUINTUS»
(letter plus Latin suffix), «Artículo 5 A.» (LSS); wrapped references read
as headings («Artículo 192 de este Código.», «Título V de esta Ley…»,
«Capítulo II Secciones I o II del mismo…»); section headings and captions
appended to the article before them; reform notes with several dates; the
LISR decree's own provisions («DISPOSICIONES DE VIGENCIA TEMPORAL…»,
«ARTÍCULO OCTAVO.») filed as art. 215. At index time, a legacy XML that
serialised «Artículo 113-E.» as `<num>Artículo 113</num>` now gets the id
from the article's own heading (`suffixed_id_from_heading`).

## The LISR 2027 version (point in time)

The LISR reform published in the DOF on 13-11-2026 enters into force on
01-01-2027 (its «Único» transitorio). The Chamber's PDF already carries it:
art. 206 says «Podrán» and 50 million, arts. 59–71 are derogated, 78-A…78-F
exist. Until 01-01-2027 that is not the law in force.

- `data/law_registry.json` → `lisr.reforms_in_force = {"2026-11-13": "2027-01-01"}`.
- `DatabaseSaver` saves the parse as a new `LawVersion` (publication
  2026-11-13, `valid_from` 2027-01-01) and closes the prior version's
  `valid_to` at 2027-01-01 (half-open).
- `IngestionPipeline` writes that XML to `mx-fed-lisr-v2-2027-01-01.xml`, so
  the in-force version's XML is not overwritten.
- `index_laws` and `spot_check` use `Law.version_in_force()`: the newest
  version whose `valid_from` has arrived. Elasticsearch holds one text per
  article, so on 01-01-2027 LISR must be **re-indexed** (step 6); nothing
  switches by itself.

LISR's in-force text cannot be re-parsed: the Chamber publishes no
consolidated PDF of the text before 13-11-2026 (only the reform decrees, at
`LeyesBiblio/ref/lisr.htm`). Until 01-01-2027 the served LISR comes from the
existing (legacy) XML re-indexed with the new index code: transitorio
collisions and page furniture are removed and suffixed ids recovered, but
the legacy parse's own cuts (arts. 76, 149, 215) stay until the 2027
re-index.

## Steps (operator; production writes unless marked read-only)

Each command runs in the `tezca-api` image with the Enclii form documented at
the top of `corpus-mechanism-fixes-reindex.md`. A job pod starts with an
empty `/app/data`, so the pipeline downloads the current PDF (no stale cached
PDF or extracted text). Set the service id once:

```bash
SERVICE_ID=$(enclii releases tezca-api --project tezca --limit 1 | awk '/^Resolved /{gsub(/[()]/, "", $NF); print $NF}')
```

Then, for each command below, run it as:

```bash
JOB_ID=$(enclii jobs run-once --name <name> --command "sleep 20 && <command>" --service-id "$SERVICE_ID" --project tezca --network-identity service | awk '/^  ID:/{print $2}')
enclii jobs get "$JOB_ID"
enclii jobs logs "$JOB_ID"
```

Break-glass fallback only if the Enclii form fails for Tezca (madfam-org/enclii#455):
`ssh ssh.madfam.io 'sudo -n kubectl -n tezca exec deploy/tezca-worker -c worker -- <command>'`.

1. **Read-only baseline**, one job per law (`--name tezca-parity-<law>`):

   ```
   python manage.py check_source_parity --law-id liva --source-url https://www.diputados.gob.mx/LeyesBiblio/pdf/LIVA.pdf
   python manage.py check_source_parity --law-id cff --source-url https://www.diputados.gob.mx/LeyesBiblio/pdf/CFF.pdf
   python manage.py check_source_parity --law-id lgsm --source-url https://www.diputados.gob.mx/LeyesBiblio/pdf/LGSM.pdf
   python manage.py check_source_parity --law-id lisr --source-url https://www.diputados.gob.mx/LeyesBiblio/pdf/LISR.pdf
   ```

   Expect the «What was wrong» table. If a fetch fails, the Chamber is
   unreachable from the cluster; stop and read the LFPDPPP runbook's notes on
   egress before going on.

2. **Re-ingest LIVA, CFF, LGSM** (`--name tezca-ingest-<law>`). Saves the
   version dated by the PDF's last reform, the curated LIVA name and category,
   and the XML; does not index:

   ```
   python manage.py shell -c "from apps.scraper.scheduling.tasks import ingest_law; print(ingest_law(law_id='liva', index=False))"
   python manage.py shell -c "from apps.scraper.scheduling.tasks import ingest_law; print(ingest_law(law_id='cff', index=False))"
   python manage.py shell -c "from apps.scraper.scheduling.tasks import ingest_law; print(ingest_law(law_id='lgsm', index=False))"
   ```

   Expect `'status': 'completed'` and `'quarantined': False`. Otherwise stop.

3. **Dry-run the re-index** (`--name tezca-reindex-dry-<law>`):

   ```
   python manage.py shell -c "from apps.scraper.scheduling.tasks import reindex_law; print(reindex_law(law_id='liva', dry_run=True))"
   ```

   and the same for `cff`, `lgsm`. Expect «Would index 164 articles» (liva:
   80 + 84 transitorios), 580 (cff: 421 + 159), 305 (lgsm: 277 + 28) — the
   counts of the offline parse of the PDFs current on 2026-12-11. A different
   count means the Chamber's PDF changed or the parse differs: stop and read
   the parse before indexing.

4. **Re-index in place** (`--name tezca-reindex-<law>`; prunes the stale
   docs such as `liva/1`, `cff/PRIMERO`):

   ```
   python manage.py shell -c "from apps.scraper.scheduling.tasks import reindex_law; print(reindex_law(law_id='liva'))"
   ```

   and the same for `cff`, `lgsm`.

5. **LISR now**: save the 2027 version without serving it, then re-index the
   version in force from its existing XML. Three separate runs, each read
   before the next; never paste them as one block (a dry run and the write it
   previews are never run back to back).

   5a. Save the 2027 version and read the versions (`--name tezca-ingest-lisr`):

   ```
   python manage.py shell -c "from apps.scraper.scheduling.tasks import ingest_law; print(ingest_law(law_id='lisr', index=False))"
   ```

   then (`--name tezca-lisr-versions`, read-only):

   ```
   python manage.py shell -c "from apps.api.models import Law; l = Law.objects.get(official_id='lisr'); print([(str(v.publication_date), str(v.valid_from), str(v.valid_to), v.xml_file_path) for v in l.versions.all()]); print('in force:', l.version_in_force().publication_date)"
   ```

   It must list a 2026-11-13 version with `valid_from` 2027-01-01 and XML
   `…mx-fed-lisr-v2-2027-01-01.xml`, the prior version with `valid_to`
   2027-01-01, and print `in force:` the prior version's date. If it prints
   2026-11-13, stop here: do not run 5b or 5c.

   5b. Dry run (`--name tezca-reindex-dry-lisr`):

   ```
   python manage.py shell -c "from apps.scraper.scheduling.tasks import reindex_law; print(reindex_law(law_id='lisr', dry_run=True))"
   ```

   It indexes the version in force from its existing XML, so the count is
   that legacy parse's, not step 6's 262. Read it and the ids it names; if it
   names the 2027 XML, stop.

   5c. Only after reading 5b, re-index (`--name tezca-reindex-lisr`):

   ```
   python manage.py shell -c "from apps.scraper.scheduling.tasks import reindex_law; print(reindex_law(law_id='lisr'))"
   ```

6. **LISR on or after 2027-01-01** (calendar it): the same `reindex_law`
   dry run (expect 262 = 242 + 20 transitorios) and then `reindex_law`
   for `lisr`.
   Still pending on 2027-01-01. Step 6 of
   [`suffixed-articles-reindex.md`](./suffixed-articles-reindex.md) includes it.

7. **Post-verify (read-only)**, the step-1 commands with `--fail-on-diff`:

   - `liva`, `cff`, `lgsm`: «OK», nothing missing, mismatched or foreign.
   - `lisr` before 2027-01-01: the report says «the official text is newer
     than the version in force»; expect differences in the articles the
     13-11-2026 decree changed (22, 25, 27, 28, 36, 59–71, 74, 77, 78,
     113-E, 113-F, 113-H, 147, 153, 206, 209, 214), 78-A…78-F missing, and
     the legacy-parse cuts (76, 149, 215). Nothing under substantive ids
     may be `transitorio`/`decreto`/`fe_de_erratas`.
   - `lisr` after step 6: «OK».

   Public read:

   ```bash
   curl -s "https://api.tezca.mx/api/v1/laws/liva/articles/?page_size=1000" | python3 -c "import sys, json; ids = [a['article_id'] for a in json.load(sys.stdin)['articles']]; print(len(ids), [i for i in ids if i.startswith(('1-', '5-', '18-H'))])"
   curl -s "https://api.tezca.mx/api/v1/laws/liva/" | python3 -c "import sys, json; d = json.load(sys.stdin); print(d['name'], '|', d['short_name'], '|', d['category'], '|', d['status'])"
   ```

## Run of 2026-12-11 (operator request: «Re-ingest and re-index whatever is necessary»)

Steps 1 to 5 and 7 were run on 2026-12-11 against the API image of `6fdae35`.

| Law | Re-ingest | Dry run | Re-index | Post-verify against the official PDF |
| --- | --- | --- | --- | --- |
| `liva` | completed, grade A | 164 | 164, pruned 24 stale docs | **OK**: 80 official, 80 served, 80 matched |
| `cff` | completed, grade A | 580 | 580, pruned 23 | **OK**: 421 / 421 / 421 |
| `lgsm` | completed, grade B | 305 | 305, pruned 10 | **OK**: 277 / 277 / 277 |
| `lisr` | 2027 version saved (`valid_from` 2027-01-01, its own XML); in force stays DOF 2013-12-11 | 251 | 251 | Differs, as expected before 2027: 242 official, 239 served, 213 matched |

LISR until step 6: missing `78-A`…`78-F` (they exist from 2027); mismatched 59–71,
74, 206, 209 (the reform), 76, 149, 215 (legacy-parse cuts), and four not on this
runbook's expected list, 90, 113-G, 142, 151 (similarity 0.76 to 0.87; not
investigated); three legacy duplicate ids are still served, `2-dup1`, `3-dup1`
(decree text) and `7-dup1`. Step 6 on or after 2027-01-01 replaces all of it.

What the run found, and how each step was actually run:

- **The Chamber's site refuses the cluster.** From a job pod and from the worker,
  `www.diputados.gob.mx` times out on connect, while other HTTPS hosts answer and
  the same URL answers from outside the cluster. Egress is not the cause. Every
  download step therefore needs the PDF pre-placed.
- **Pre-placing through storage, no pod shell for the heavy work.** The four PDFs
  were downloaded outside the cluster, checksummed, and put in the documents bucket
  under `ops-staging/<date>/<law_id>.pdf` (one small `storage.put` through the
  worker, break-glass). Each Enclii job then started with
  `get_storage_backend().get('ops-staging/<date>/<law_id>.pdf')` written to
  `/app/data/raw/pdfs/<law_id>.pdf`, followed by the step's command, and
  `check_source_parity` took `--source` instead of `--source-url`. The staging keys
  were deleted afterwards.
- **Do not run `check_source_parity` or an ingest inside the worker pod.** The CFF
  comparison run there exceeded the container's 2 Gi and the worker restarted once
  (exit 137). In a job pod the same command completes.
- **`enclii jobs run-once --network-identity service` works for Tezca** (first use;
  see the note at the top of `corpus-mechanism-fixes-reindex.md`).
- **A fresh pod could not find a just-ingested XML.** The pipeline records a new
  version's file as `/app/data/federal/…`; from another pod that became the storage
  key `app/data/federal/…`, so `index_laws` printed «File not found» and indexed 0.
  Worked around in this run by fetching the XML to that path first; fixed in
  `apps/api/utils/paths.py` (`_storage_key`). Without the fix, step 6 would have
  failed the same way for `mx-fed-lisr-v2-2027-01-01.xml`.

## Open items (not done by this branch)

- **Duplicate law `iva`.** `api.tezca.mx/api/v1/laws/iva/` is a second Law for
  the same PDF (`LIVA.pdf`), 67 articles with the same defects. `liva` is
  the id other code uses (`publish_law_articles`, HCM). Retiring `iva`
  (`dedup_laws`, or deleting its Law and ES docs) is an operator decision;
  until then `check_source_parity --law-id iva` shows it is stale.
- **Automatic switch on `valid_from`.** Nothing re-indexes LISR on
  2027-01-01 by itself (step 6). A daily task that re-indexes laws whose
  in-force version changed since the last index would close this.
- **Transitorios are not checked** against the official text; the decree
  articles of the LISR 2013 decree (Artículos Octavo, Noveno) are no longer
  misfiled under art. 215 but are not yet served as their own provisions.
- **History by date.** The API's article endpoints serve the indexed (in
  force) text only; earlier versions are listed in `/laws/<id>/` but their
  text is not served.
- **RMF 2026.** Checked 2026-12-11 on
  `www.sat.gob.mx/minisitio/NormatividadRMFyRGCE/normatividad_rmf_rgce2026.html`:
  SAT lists compiladas through the Tercera RMRMF only; the Cuarta (DOF
  30-10-2026) is still `pending` in `apps/parsers/rmf/manifests/rmf_2026.json`.
  The Quinta exists only as «versiones anticipadas» (latest 10-12-2026).
