# Runbook: the STPS agreements on training

Four agreements of the Secretaría del Trabajo y Previsión Social that exist only in the
DOF, loaded article by article. Merging the code loads nothing. The
steps marked **write** change storage, Postgres or Elasticsearch: run them only on the
owner's explicit word.

**Loaded on 2027-01-02**, on the owner's word. None of the four was in production before, so
there was nothing to back up.

| Step | Job | Ended (UTC) | Result |
|---|---|---|---|
| 1, dry run | `abf64f61` | 03:08:35 | Four lines `as pinned`, each with `no row, no file` |
| 3, load | `0d471659` | 03:10:05 | `4 loaded` |
| 4, index | `aa3cceac` | 03:11:36 | 39, 2, 8 and 16 articles |

Read in public at 03:12: the four totals are those, and each of the 309 paragraphs of the
texts in `tests/fixtures/dof/` is in the API's answer, word for word, leaving line breaks out.

## What is loaded

| Id | DOF | Codigo | In force | Reads as |
|---|---|---|---|---|
| `stps-acuerdo-capacitacion-2013` | 14-06-2013 | 5302582 | 15-06-2013; chapters 2 to 5, 9 and 10 ninety calendar days after publication | `1` to `31`, `T-1` to `T-8` |
| `stps-acuerdo-capacitacion-2017` | 16-11-2017 | 5504803 | 16-11-2017 | `ÚNICO`, `T-1` |
| `stps-acuerdo-simplificacion-2025` | 04-04-2025 | 5754179 | 07-04-2025 | `PRIMERO` to `CUARTO`, `T-1` to `T-4` |
| `jcf-acuerdo-simplificacion-2026` | 27-05-2026 | 5788734 | 28-05-2026 | `PRIMERO` to `NOVENO`, `T-1` to `T-7` |

The last one was already in the registry as a document of Jóvenes Construyendo el Futuro
and keeps its id and its category. `ingest_jcf` and this load write the same row and the
same file.

### What a later agreement changed

Each text is served as published. Tezca writes no consolidated text of its own; the note
of the version says what changed, and the law page shows it.

| Agreement | Changed by |
|---|---|
| 2013 | 2017: articles 2-III, 5, 15 (first paragraph), 16, 17, 18 and 27. 28-12-2015 (codigo 5421470, **not loaded**): forms DC-4 and DC-5, no article. 2025, article `CUARTO`: form DC-4 without effect. 2026, article `SEXTO`: ends the procedure «Constitución de la comisión mixta…», and says that article 153-E of the Ley Federal del Trabajo still applies |
| 2017 | No later agreement was found that changes it |
| 2025 | 2026, article `QUINTO`: numeral 4 of its article `TERCERO` without effect |
| 2026 | No later agreement was found that changes it. Its `T-5` and `T-6` announce two more changes |

The notes are text for the public, in `apps/scraper/federal/stps_acuerdos.py` and, for
2026, in `apps/scraper/federal/jcf_scraper.py`. Change one only after reading the
agreement that makes it wrong.

## How a text is checked

`apps/parsers/dof_acuerdo.py` opens an article only with the next number of its series,
so an article that an amending agreement quotes stays inside the article that quotes it.
The command refuses a text whose title, articles or fingerprint (SHA-256 of the text, not
of the page) are not the pinned ones, and then writes nothing for any of the four.

- **Tables** become one paragraph a row, with ` | ` between cells. Rows that share a cell
  come first and the shared cell after them.
- **The annexed forms** of 2013 (DC-1 to DC-5 and others) are not loaded.
- **2026, article `PRIMERO`, rows 2 to 4.** In the DOF's page the requirements 1 and 2
  share a cell with rows 2 and 3, and 3 to 8 are in the cell of row 4. It is kept as the
  page has it.

## Steps

Each command runs in the `tezca-api` image as a one-off Enclii job. Define this once in
the shell; it starts the job and leaves its id in `JOB_ID`:

```bash
SERVICE_ID=$(enclii releases tezca-api --project tezca --limit 1 | awk '/^Resolved /{gsub(/[()]/, "", $NF); print $NF}')
tezca_job() { JOB_ID=$(enclii jobs run-once --name "$1" --command "sleep 20 && $2" --service-id "$SERVICE_ID" --project tezca --network-identity service --timeout 7200 | awk '/^  ID:/{print $2}'); echo "$JOB_ID"; }
```

After each job, read its state and its output before going on:

```bash
enclii jobs get "$JOB_ID" && enclii jobs logs "$JOB_ID"
```

1. **Read and check** (writes nothing). Wait until the merge is deployed. The record of
   releases can miss a deploy, as it did on 2027-01-02: what counts is the image that the
   pods run. Then:

   ```bash
   tezca_job tezca-stps-check 'LOCAL_LEGAL_DATA_OPS=yes python manage.py ingest_stps_acuerdos --dry-run'
   ```

   It must print four lines that say `as pinned`. Each one ends with what production has
   before the load: `no row, no file` is what is expected.

2. **Backup.** With `no row, no file` in all four there is nothing to copy. For anything
   else the load makes the copy itself, before it writes: the file goes to
   `ops-staging/xml-before-<date>/`, and the rows are printed in the output of the job as a
   `loaddata` fixture. Save that output: it is the only copy of the rows.

3. **Load** (**write**: storage and Postgres, not the index):

   ```bash
   tezca_job tezca-stps-load 'LOCAL_LEGAL_DATA_OPS=yes python manage.py ingest_stps_acuerdos'
   ```

   It must end with `4 loaded`.

4. **Index** (**write**: Elasticsearch, only these four laws):

   ```bash
   tezca_job tezca-stps-index 'python manage.py index_laws --law-id stps-acuerdo-capacitacion-2013 && python manage.py index_laws --law-id stps-acuerdo-capacitacion-2017 && python manage.py index_laws --law-id stps-acuerdo-simplificacion-2025 && python manage.py index_laws --law-id jcf-acuerdo-simplificacion-2026'
   ```

5. **Look** (public pages, read-only). The four totals must be 39, 2, 8 and 16:

   ```bash
   for id in stps-acuerdo-capacitacion-2013 stps-acuerdo-capacitacion-2017 stps-acuerdo-simplificacion-2025 jcf-acuerdo-simplificacion-2026; do curl -s "https://api.tezca.mx/api/v1/laws/$id/articles/?page_size=1" | head -c 300; echo; done
   ```

   Then open the law page of 2013 and read its note and one article with a table of 2026.

## Going back

For an agreement that was not there before, this takes its row, its articles and its
references out. Without `--apply` it only says what it would delete:

```bash
tezca_job tezca-stps-undo-dry 'python manage.py remove_law_id --law-id stps-acuerdo-capacitacion-2013 --reset'
```

Its XML stays in storage, where nothing reads it. For one that had a file before, put the
copy of step 2 back under its key and index that law again.

## A new agreement

1. Find its codigo in the DOF index and read all of it, above all the articles that change
   an earlier one.
2. Add it to `STPS_ACUERDOS` and to `data/law_registry.json`. Run the command with
   `--dry-run --source-dir`: it prints the fingerprint it read. Pin it only after comparing
   the text with the page.
3. Correct the notes of the agreements it changes.
4. Add the note to `tests/fixtures/dof/`; the tests take it from the list.
