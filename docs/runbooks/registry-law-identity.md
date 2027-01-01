# Runbook — laws served under another law's name, and laws served under two ids

Operator runbook for the registry correction of 2027-01-01. The code and
`data/law_registry.json` change with the merge; **production does not**. The steps
marked **write** change Postgres, Elasticsearch or storage. Run them only on the
owner's explicit word. None of them is a side effect of a merge.

**All of it was run on 2027-01-01**, see the two runs below. Do not run it again. It left
one thing open: some old transitory articles are no longer served («Open items»).

## What is wrong

On 2027-01-01 each entry of `data/law_registry.json` was compared with the title printed
on the first page of its official PDF, except five with a dead URL («Open items») and
the instruments published only in the DOF. The corpus was read from the public API.

| | Ids | What a reader gets today |
| --- | ---: | --- |
| One law under another law's name | `lie` | Name «Ley de la Industria Eléctrica», text of the **Ley de Inversión Extranjera** |
| Same, and the right law nowhere | `lacp` | Name and text of the procurement law, under the address of the **Ley de Ahorro y Crédito Popular**, which is not served at all |
| A name that is no law's | `lda`, `lsv`, `ltpd` | «Ley de Desarrollo Agrario» is the Ley Agraria. «Ley de la Silla» and «Ley de Trabajadores de Plataformas Digitales» are reforms of the Ley Federal del Trabajo: both ids serve all of it |
| A name the law no longer has | `lgamvlv` | «…Vida Libre de Violencia»; the reform in force says «Violencias» |
| A name with no text | `lpi`, `lh`, `lftaip`, `lgimh`, `lif`, `lce` | 0 articles and no version |
| One law under two or three ids | 17 groups | The same text twice in search and in the counts. One copy has the right name and no category, the other the category |

**Cause.** The first entries were written by hand, with the id taken from the
Chamber's file name and the law guessed from the initials (LIE, LACP, LDA). The
catalogue spider later added the same PDFs under their own ids.

## The laws

The id is the code of the Chamber's file. No id was changed or removed: three
states say what each one is.

- `active`: the law the PDF holds.
- `abrogated`, with `abrogation_date`: a law no longer in force, with its own text.
- `retired`: a second id for a law another entry holds (`duplicate_of`). Nothing
  ingests it (`IngestionPipeline.ingest_law` refuses it) and production must not
  serve it.

### Another law, or its own law again

| Id | Was named | Is | Official text | Step |
| --- | --- | --- | --- | ---: |
| `lie` | Ley de la Industria Eléctrica | Ley de Inversión Extranjera (1993-12-27) | `pdf/LIE.pdf`, 47 articles | 4 |
| `lacp` | Ley de Adquisiciones, Arrendamientos y Servicios del Sector Público | Ley de Ahorro y Crédito Popular (2001-06-04) | `pdf/LACP.pdf`, 232 | 5 |
| `lce` | Ley de Comercio Exterior, with a dead URL | The same law | `pdf/LCE.pdf`, 109 | 6 |
| `lpi` | Ley Federal de Protección a la Propiedad Industrial, which is `lfppi` | Ley de la Propiedad Industrial, abrogated 2020-11-05 | `abro/lpi/LPI_abro.pdf`, 330 | 7 |
| `lh` | Ley del Sector Hidrocarburos, which is `lsh` | Ley de Hidrocarburos, abrogated 2025-03-19 | `abro/lhidro/LHidro_abro.pdf`, 132 | 7 |
| `lgamvlv` | …Libre de Violencia | …Libre de Violencias | `pdf/LGAMVLV.pdf` | 6 |
| `lif_2026` | Ley de Ingresos 2026, in force | Abrogated 2027-01-01, in the Chamber's index | `pdf/LIF_2026.pdf` | 6 |

### Retired (step 8)

| Retired | Kept | Law | Why that one is kept |
| --- | --- | --- | --- |
| `lda` | `lagra` | Ley Agraria | File code |
| `lgimh` | `lgismh` | Ley General para la Igualdad Sustantiva entre Mujeres y Hombres | File code |
| `lpjf` | `lopjf` | Ley Orgánica del Poder Judicial de la Federación | File code |
| `lssi` | `lss` | Ley del Seguro Social | File code; the web and the labour data use `lss` |
| `lfc` | `lfce` | Ley Federal de Competencia Económica | File code; `LFC` is now the Chamber's code for cinematography |
| `lgsns` | `lgsnsp` | Ley General del Sistema Nacional de Seguridad Pública | File code |
| `lm` | `lmigra` | Ley de Migración | File code |
| `lbs` | `lbogm` | Ley de Bioseguridad de Organismos Genéticamente Modificados | File code |
| `lfrfp` | `lfprh` | Ley Federal de Presupuesto y Responsabilidad Hacendaria | File code |
| `lif` | `lif_2026` | Ley de Ingresos de la Federación 2026 | A new law each year needs its year |
| `lsv`, `ltpd` | `lft` | Ley Federal del Trabajo | The web and the labour data use `lft` |
| `iva` | `liva` | Ley del Impuesto al Valor Agregado | The web uses `liva`; `iva` still serves the parse of February 2026 |
| `lamp` | `amparo` | Ley de Amparo | The web uses `amparo` |
| `28` | `lce` | Ley de Comercio Exterior | `28` is a position in an old index. **It holds the only text until step 6** |
| `lftaip` | none | Was named as the law of `lmtr`, and its URL is the abrogated telecommunications law of 2014 | `LFTAIP` is the Chamber's code for a third law, on transparency. No law can be put under it without repeating the fault |

`laassp`, `lfppi`, `lsh` and `lmtr` were right. They took the category, the type and
the clean name that the wrong entry was holding.

## Before starting

1. The pull request is merged and the API image is live (step 1 checks it).
2. The owner has said yes to the writes, and has answered two questions:
   - **Publish the two abrogated laws** (`lpi`, `lh`)? Their text would be served,
     and marked «abrogada». If not, skip step 7: they stay with no text.
   - **Accept that the retired addresses answer 404?** Nothing redirects
     `/leyes/lda` to `/leyes/lagra`.
3. Steps 5 and 6 of [`suffixed-articles-reindex.md`](./suffixed-articles-reindex.md)
   are not running. Never overlap the two: both write the same laws. **Do not merge this
   pull request while step 5 runs either.** The merge deploys the API, and the new image
   refuses five ids of that step, retired here: `lsv`, `ltpd`, `lssi`, `lfrfp`, `lgsns`.
   If this goes first, leave the 16 retired ids out of that step.

Commands run in the `tezca-api` image as one-off Enclii jobs. Define this once in
the shell:

```bash
SERVICE_ID=$(enclii releases tezca-api --project tezca --limit 1 | awk '/^Resolved /{gsub(/[()]/, "", $NF); print $NF}')
tezca_job() { JOB_ID=$(enclii jobs run-once --name "$1" --command "sleep 20 && $2" --service-id "$SERVICE_ID" --project tezca --network-identity service --timeout 7200 | awk '/^  ID:/{print $2}'); echo "$JOB_ID"; }
```

After each job, read its state and its output before going on:

```bash
enclii jobs get "$JOB_ID" && enclii jobs logs "$JOB_ID"
```

A dry run and the write it previews are two separate jobs. Read the first before
starting the second; never paste them together.

## Steps

### 1. Image and state (read-only)

«Unknown command» means the old image is still running: stop.

```bash
tezca_job tezca-identity-help 'python manage.py remove_law_id --help'
```

What production holds against the registry: every law whose name, category or status
differs, and every retired id still there. Keep the output.

```bash
tezca_job tezca-identity-before 'python manage.py shell -c "from apps.api.models import Law; from apps.ingestion.db_saver import DatabaseSaver as D; from apps.scraper.utils.law_registry import LawRegistry; rows = {r.official_id: r for r in Law.objects.filter(tier=\"federal\")}; [print(e[\"id\"], r.name, r.category, r.status, r.versions.count(), e[\"status\"], sep=\" | \") for e in LawRegistry().all() for r in [rows.get(e[\"id\"])] if r and (e[\"status\"] == \"retired\" or (r.name, r.category, r.status) != (e[\"name\"], e[\"category\"], D._resolve_status(e[\"status\"])))]"'
```

Most of the list is laws with debris in the name or no status, which is an older and
separate matter. The ids of the two tables above must be in it.

### 2. Stage the official PDFs

The Chamber's site refuses the cluster, so the PDFs go in through storage. From the
root of this repository, outside the cluster, download the 20 of them and note their
SHA-256:

```bash
mkdir -p /tmp/tezca-registry && python3 -c "import json; E = {e['id']: e for e in json.load(open('data/law_registry.json'))['federal_laws']}; [print(E[i]['url'], i) for i in 'lie lacp lce lpi lh lagra lgismh lopjf lss lfce lgsnsp lmigra lbogm lfprh laassp lfppi lmtr lsh lif_2026 lgamvlv'.split()]" | while read -r url id; do curl -sSf --retry 5 --retry-delay 5 -A 'Mozilla/5.0' -o "/tmp/tezca-registry/$id.pdf" "$url" || echo "FAILED $id"; sleep 1; done; shasum -a 256 /tmp/tezca-registry/*.pdf
```

Put each one in the documents bucket as `ops-staging/registry/<law_id>.pdf`. It needs no
pod shell: a job prints a presigned `put_object` link for that key, with the file's
`ContentMD5` and 15 minutes of life, and `curl -T` uploads from outside. Compare the
SHA-256 in the bucket before going on. Do not take a PDF from `raw/pdfs/` instead without
comparing it: on 2027-01-01 `raw/pdfs/lacp.pdf` was the procurement law.

### 3. Keep what will be overwritten (write, storage only)

The ingest writes a new XML over the stored one. It must print one key per law that
has text today, 15 without `lie` and `lacp`, and the key of the registry.

```bash
tezca_job tezca-identity-keep 'python manage.py shell -c "from apps.api.models import Law; from apps.api.storage import get_storage_backend; from apps.api.utils.paths import read_data_content; s = get_storage_backend(); ids = [k.split(\"/\")[-1][:-4] for k in s.list_keys(\"ops-staging/registry/\")]; [print(s.put(\"ops-staging/registry-before/\" + w.official_id + \".xml\", read_data_content(w.version_in_force().xml_file_path).encode())) for w in Law.objects.filter(official_id__in=ids) if w.versions.exists()]; print(s.exists(\"law_registry.json\") and s.put(\"ops-staging/registry-before/law_registry.json\", s.get(\"law_registry.json\")))"'
```

### 4. `lie`, the Ley de Inversión Extranjera

Ingesting over the row would keep the category «energy» and a version dated
2014-08-11, the day of another law. So the row goes first.

4a. Dry run (read-only). Expect 1 version and 70 articles, as on 2027-01-01, or about 190
if step 6 of the other runbook has run since (it counts transitorios too):

```bash
tezca_job tezca-lie-dry 'python manage.py remove_law_id --law-id lie --reset'
```

4b. **Write**, after reading 4a. Keep the output: it holds the removed rows. From here
to the end of 4c, `lie` answers 404. That is the right answer meanwhile.

```bash
tezca_job tezca-lie-remove 'LOCAL_LEGAL_DATA_OPS=yes python manage.py remove_law_id --law-id lie --reset --apply'
```

4c. **Write**: ingest and index.

```bash
tezca_job tezca-lie-ingest 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; from apps.scraper.scheduling.tasks import ingest_law; s = get_storage_backend(); d = Path(\"/app/data/raw/pdfs\"); d.mkdir(parents=True, exist_ok=True); ids = \"lie\".split(); [(d / (i + \".pdf\")).write_bytes(s.get(\"ops-staging/registry/\" + i + \".pdf\")) for i in ids]; [print(ingest_law(law_id=i)) for i in ids]"'
```

Expect `'status': 'completed'`, `'quarantined': False`, `'indexed': True`, and 47
articles. References that other laws make to `lie` were unlinked in 4b: they meant the
Ley de la Industria Eléctrica, abrogated in 2025, which the corpus does not hold.

### 5. `lacp`, the Ley de Ahorro y Crédito Popular

The same three jobs. The references go to `laassp`, the law the old name meant.

5a. Dry run (read-only). Expect 1 version and 130 articles, as on 2027-01-01, or a few
more if step 6 of the other runbook has run since:

```bash
tezca_job tezca-lacp-dry 'python manage.py remove_law_id --law-id lacp --reset --move-to laassp'
```

5b. **Write**, after reading 5a. Keep the output.

```bash
tezca_job tezca-lacp-remove 'LOCAL_LEGAL_DATA_OPS=yes python manage.py remove_law_id --law-id lacp --reset --move-to laassp --apply'
```

5c. **Write**: ingest and index. Expect 232 articles.

```bash
tezca_job tezca-lacp-ingest 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; from apps.scraper.scheduling.tasks import ingest_law; s = get_storage_backend(); d = Path(\"/app/data/raw/pdfs\"); d.mkdir(parents=True, exist_ok=True); ids = \"lacp\".split(); [(d / (i + \".pdf\")).write_bytes(s.get(\"ops-staging/registry/\" + i + \".pdf\")) for i in ids]; [print(ingest_law(law_id=i)) for i in ids]"'
```

### 6. `lce` and the kept ids (write)

Before any retired id goes, the kept one must have its text, name, category and
status. `lce` gets its first text here.

```bash
tezca_job tezca-kept-ingest 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; from apps.scraper.scheduling.tasks import ingest_law; s = get_storage_backend(); d = Path(\"/app/data/raw/pdfs\"); d.mkdir(parents=True, exist_ok=True); ids = \"lce lagra lgismh lopjf lss lfce lgsnsp lmigra lbogm lfprh laassp lfppi lmtr lsh lif_2026 lgamvlv\".split(); [(d / (i + \".pdf\")).write_bytes(s.get(\"ops-staging/registry/\" + i + \".pdf\")) for i in ids]; [print(ingest_law(law_id=i)) for i in ids]"'
```

Sixteen lines, all `'completed'`, `'quarantined': False` and `'indexed': True`.
Each PDF has this many articles, transitorios aside:

`lce` 109, `lagra` 201, `lgismh` 52, `lopjf` 307, `lss` 385, `lfce` 153, `lgsnsp` 147,
`lmigra` 162, `lbogm` 124, `lfprh` 124, `laassp` 120, `lfppi` 427, `lmtr` 299, `lsh`
166, `lif_2026` 34, `lgamvlv` 107.

Do not go on to step 8 with a law that failed here: leave its retired id in place.

`lft`, `liva` and `amparo` need nothing: they already hold their text and category.

### 7. The two abrogated laws (write, only if the owner said yes)

Their rows exist, with no version, so there is nothing to remove first. Expect 330
and 132 articles, and «abrogada» in both.

```bash
tezca_job tezca-abrogated-ingest 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; from apps.scraper.scheduling.tasks import ingest_law; s = get_storage_backend(); d = Path(\"/app/data/raw/pdfs\"); d.mkdir(parents=True, exist_ok=True); ids = \"lpi lh\".split(); [(d / (i + \".pdf\")).write_bytes(s.get(\"ops-staging/registry/\" + i + \".pdf\")) for i in ids]; [print(ingest_law(law_id=i)) for i in ids]"'
```

If the answer was no, this leaves them without text but under their own status:
**write**, `dataops.sync_law_status` for `lpi` and for `lh`.

```bash
tezca_job tezca-abrogated-status 'python manage.py shell -c "from apps.scraper.scheduling.tasks import sync_law_status; print(sync_law_status(law_id=\"lpi\")); print(sync_law_status(law_id=\"lh\"))"'
```

### 8. The 16 retired ids

`remove_law_id` moves notes, alerts, bookmarks, webhook filters and incoming
references to the kept id, then deletes the row, its versions and its documents. It
refuses when the kept id has no version or no article in the index.

8a. Dry run (read-only):

```bash
tezca_job tezca-retired-dry 'for id in lda lgimh lpjf lssi lfc lgsns lm lbs lfrfp lif lsv ltpd iva lamp 28 lftaip; do python manage.py remove_law_id --law-id $id || echo REFUSED $id; done'
```

No line may say `REFUSED`. Read the counts of notes, alerts, lists and webhook
filters: those belong to people.

8b. **Write**, after reading 8a. Keep the output: it holds the removed rows.

```bash
tezca_job tezca-retired-remove 'for id in lda lgimh lpjf lssi lfc lgsns lm lbs lfrfp lif lsv ltpd iva lamp 28 lftaip; do LOCAL_LEGAL_DATA_OPS=yes python manage.py remove_law_id --law-id $id --apply || exit 1; done'
```

It stops at the first failure. Each id is complete by itself and the command can run
again.

### 9. The registry copy in storage (write, storage only)

`scripts/ingestion/ingest_federal_from_r2.py` reads `law_registry.json` from storage,
not from the image. With the old copy it would bring the removed ids back.

```bash
tezca_job tezca-registry-copy 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; print(get_storage_backend().put(\"law_registry.json\", Path(\"/app/data/law_registry.json\").read_bytes()))"'
```

### 10. Check

10a. Run the second job of step 1 again. No id of the two tables may be left in it,
except `lpi` and `lh` if step 7 was declined.

10b. The text against the official PDFs (read-only). Expect no fault:

```bash
tezca_job tezca-identity-official 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; s = get_storage_backend(); from django.core.management import call_command; d = Path(\"/tmp/official\"); d.mkdir(exist_ok=True); [(d / k.split(\"/\")[-1]).write_bytes(s.get(k)) for k in s.list_keys(\"ops-staging/registry/\")]; call_command(\"check_article_siblings\", all=True, official_dir=str(d))"'
```

10c. From outside. API answers are cached for one hour; the version parameter avoids a
cached one at the edge. The anonymous limit is 10 requests a minute:

```bash
for id in lie lacp lce lda 28 lftaip; do curl -s "https://api.tezca.mx/api/v1/laws/$id/?v=1" | cut -c1-200; echo; sleep 7; done
```

`lie` must say «Ley de Inversión Extranjera», `lacp` «Ley de Ahorro y Crédito
Popular», `lce` «Ley de Comercio Exterior», and the other three must not be found.

10d. Read article 1 of `lie` and of `lacp` on the site next to the Chamber's PDF.

10e. Delete what was staged under `ops-staging/registry/`. Keep
`ops-staging/registry-before/` until the owner closes the matter.

## Run of 2027-01-01 (`lie` and `lacp`, on the owner's word)

Steps 2 to 5 for these two ids, on the image of `4fec2dc`, after the run of
[`suffixed-articles-reindex.md`](./suffixed-articles-reindex.md) had ended.

| | `lie` | `lacp` |
| --- | --- | --- |
| Dry run | 1 version, 180 documents | 1 version, 137 documents |
| Notes, alerts, lists, webhook filters | none | none |
| References from other laws | 1, unlinked: `lfd` cites the Ley de la Industria Eléctrica (row 3547) | none |
| Removal, job | `f45c3a5f`, 09:46 UTC | `464e4ccd`, 09:49 UTC |
| Ingest, job | `ad7ff998`, done 09:48 UTC, grade A | `c9770fc5`, done 09:51 UTC, grade A |
| Served now | Ley de Inversión Extranjera, reform of 2026-11-19 | Ley de Ahorro y Crédito Popular, reform of 2025-11-14 |
| `check_source_parity` against the official PDF | 47 of 47 articles | 232 of 232 articles |
| SHA-256 of that PDF | `894055609aa9c4f2…` | `d7c97f38c1dfe7db…` |

The two staged PDFs were deleted. The XML both ids had, and the storage copy of the
registry, are in `ops-staging/registry-before/`. The removed rows, for «Going back»:

```json
[{"model": "api.law", "pk": 35, "fields": {"official_id": "lie", "name": "Ley de la Industria Eléctrica", "short_name": "Ley de Industria Eléctrica", "category": "energy", "domains": [], "tier": "federal", "municipality": null, "state": null, "source_url": "https://www.diputados.gob.mx/LeyesBiblio/pdf/LIE.pdf", "last_verified": null, "status": "unknown", "law_type": "legislative", "created_at": "2026-02-23T21:22:57.597Z", "updated_at": "2026-02-23T21:23:31.893Z"}}, {"model": "api.lawversion", "pk": 31, "fields": {"law": 35, "publication_date": "2014-08-11", "valid_from": null, "valid_to": null, "dof_url": "https://www.diputados.gob.mx/LeyesBiblio/pdf/LIE.pdf", "xml_file_path": "federal/mx-fed-lie-v2.xml", "change_summary": null, "quality_grade": null, "quality_score": null, "amendment_year": null, "amendment_tags": [], "created_at": "2026-02-23T21:23:31.898Z", "updated_at": "2026-02-27T08:11:38.543Z"}}]
[{"model": "api.law", "pk": 22, "fields": {"official_id": "lacp", "name": "Ley de Adquisiciones, Arrendamientos y Servicios del Sector Público", "short_name": "Ley de Adquisiciones Públicas", "category": "administrative", "domains": ["civil"], "tier": "federal", "municipality": null, "state": null, "source_url": "https://www.diputados.gob.mx/LeyesBiblio/pdf/LACP.pdf", "last_verified": null, "status": "unknown", "law_type": "legislative", "created_at": "2026-02-23T21:22:57.523Z", "updated_at": "2026-02-23T21:23:31.779Z"}}, {"model": "api.lawversion", "pk": 22, "fields": {"law": 22, "publication_date": "1993-05-04", "valid_from": null, "valid_to": null, "dof_url": "https://www.diputados.gob.mx/LeyesBiblio/pdf/LACP.pdf", "xml_file_path": "federal/mx-fed-lacp-v2.xml", "change_summary": null, "quality_grade": null, "quality_score": null, "amendment_year": null, "amendment_tags": [], "created_at": "2026-02-23T21:23:31.783Z", "updated_at": "2026-02-27T08:11:38.543Z"}}]
```

Two things follow from stopping here:

- **Step 9 is now pending for these two as well.** The registry copy in storage still has
  the old names. `ingest_federal_from_r2.py` would write them back; do not run it before
  step 9.
- The procurement law has no category until step 6: `lacp` was holding «administrative».

## Second run of 2027-01-01 (steps 6, 7 and 8, on the owner's word)

On the image of `bdddf13`, while
[`registry-refresh-2027-01.md`](./registry-refresh-2027-01.md) ran on other laws. Step 9
was run from that runbook: the registry copy in storage equals the one in the image.

| Step | Jobs | Result |
| --- | --- | --- |
| 6 | `e28bd703`, `b83a8fd9`, `4edeb24c`, `75725cb0` | 16 of 16 laws, grade A, each with the number of articles of step 6 |
| 7 | `b1bb6684` | `lpi` 330 articles and `lh` 132, both «abrogada» |
| 8a | `26ae92b5`, `5146ec16`, `6de18655`, `df9a7a97` | No id refused. No note, alert, list or webhook filter on any of the 16 |
| Rows kept | `4e81bfe7` | 16 laws, 17 versions, 814 references |
| 8, not in the steps | `694baad1` | 8 references unlinked before the removal, see below |
| 8b | `f8419107`, `96c9e12e`, `460600b9`, `cf00af36` | 16 of 16 removed |
| 10 | `791d51d1` and `check_source_parity` | 0 of 18 laws with a fault; `lce`, `lpi`, `lh` and `laassp` match their PDF article by article. No row, reference or document left under the 16 ids, and no reference points to a missing law |

- **Steps 6 and 8 were split into four jobs each**, of four ids. Nothing else changed in
  the commands.
- **Eight references were unlinked, not moved.** Four cite the Ley de Ingresos of 2014
  and `lif` would have sent them to the law of 2026. Four cite the competition law of
  1992 and `lfc` would have sent them to the one of 2014. Rows 970, 1766, 2667 and 4628;
  2626, 2628, 5931 and 5933.
- **`remove_law_id` prints the law and its versions, not the references** it deletes or
  moves. They were saved first, all in `ops-staging/registry-before/rows-step8.json`.
- The 177 references to `lftaip` cite the telecommunications law of 2014, which is not
  in the corpus. They are unlinked.
- The staged PDFs were deleted. `ops-staging/registry-before/` holds the previous XML of
  15 laws more.

## Rehearsal of 2027-01-01

These commands ran in order on a throwaway copy: SQLite, local storage and a stand-in
for Elasticsearch, loaded with the rows and articles production served that day. What
it does not prove is the Enclii side (`tezca_job`) and the real Elasticsearch.

- All 20 ingests completed with grade A, and the article counts are those given here.
- `28` was refused until `lce` had its text. Then the 16 ids were removed.
- Step 10a listed no id of the two tables.
- Step 10b found no fault in the 20 laws (run in five parts). It reads 20 PDFs and is slow.
- The way back restored `lda`.

## What API users will see

- 16 ids answer 404. No redirect and no webhook tells them: the laws ingested send
  `law.updated` (`lie` and `lacp`, `law.created`), a removal sends nothing.
- **`lacp` changes law.** Who reads public procurement there must read `laassp`.
- `lie` changes name, not text.
- The count of federal laws goes down by 16.

## Going back

**A removed id (steps 4b, 5b and 8b).** The output holds the removed rows as one line
that starts with `[{`. Put that line in the documents bucket as
`ops-staging/registry-before/<law_id>.json`. Then load it and index it (**write**),
here for `lda`:

```bash
tezca_job tezca-restore-lda 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; from django.core.management import call_command; p = Path(\"/tmp/lda.json\"); p.write_bytes(get_storage_backend().get(\"ops-staging/registry-before/lda.json\")); call_command(\"loaddata\", str(p)); call_command(\"index_laws\", law_id=\"lda\")"'
```

For `lie` and `lacp`, take out the new row first (`remove_law_id --reset --apply`) and
put their XML of step 3 back in place, or the old name returns over the new text.
Notes, alerts, bookmarks and references that were moved stay with the kept id, where
the law is the same. `backfill_cross_references --law-id` finds the deleted ones again.

**A text (steps 4c, 5c, 6 and 7).** Each ingest overwrites
`federal/mx-fed-<law_id>-v2.xml`. The copy of step 3, put back in place and indexed
with `dataops.reindex_law`, restores it.

Neither needs the pull request reverted: the index reads the database, not the
registry. Ingesting a retired id does.

## Keeping it from happening again

`tests/scraper/test_registry_pdf_titles.py` fails when a name is not the title printed
in its PDF, when a PDF has no stored title, when two live entries share a PDF, and when
a retired id points to nothing. It downloads nothing: the titles are in
`tests/fixtures/law_registry_pdf_titles.json`, keyed by the address of the PDF. To add
or correct an entry, open the PDF, copy the capital lines above «CÁMARA DE DIPUTADOS
DEL H. CONGRESO DE LA UNIÓN» and store them under that address. Copying the title from
the registry would defeat the test.

It does not notice a PDF that changes after the title was stored: a law renamed by a
reform, as `lgamvlv` was, or a code the Chamber gives to another law, as `LFC`.

## Open items (found on the way, not done here)

- **Old transitory articles are missing.** The parser reads «PRIMERO.-» as a transitory
  article, not «ARTÍCULO PRIMERO.-» or «Artículo Primero.», as older decrees print it
  (`TRANSITORIO_ORDINAL_PATTERN` in `apps/parsers/patterns/structure.py`; tried with both
  forms on 2027-01-01). The previous text kept those passages inside a neighbouring
  article; the present one leaves them out. Seen in `lbogm` (the decree of 2005), `lagra`
  (the decree of 1992), `lce`, and most in `liva`, which was parsed again on 2026-12-11:
  its second id `iva` was the last place that served them. The articles of the laws
  themselves are complete. Any law parsed with this parser can have the same gap: not
  measured. In `lbogm`, `T-1` to `T-9` are of a later decree, not of the law.

The laws missing from the registry, the dead addresses, `pef_2026`, the wrong dates and
the Ley de la Industria Eléctrica were corrected in the registry the same day. Production
needs its own steps: [`registry-refresh-2027-01.md`](./registry-refresh-2027-01.md).
