# Runbook — article numbers that show another article's text (Bis, Ter, 27-A, transitorios)

Operator runbook for branch `claude/articles-with-suffix-2027-01-01`. The steps
marked **write** change Elasticsearch, and step 5 also Postgres and storage. Run
them only on the owner's explicit word. None of them is a side effect of a merge.

The laws, one per row, are in
[`suffixed-articles-reindex.csv`](./suffixed-articles-reindex.csv), as they were
before any step. **All of them were repaired on 2027-01-01**, in two runs (see «Run of
2027-01-01» below). **5,694 state laws were repaired on 2027-01-02**, 5,689 and then 5 more (see «Scan of
2027-01-02»); 642 more have the fault and were left alone, because their real numbers are
right, and 39 are held. The municipal laws are **not repaired yet**: 181 have the fault (see
«Measurement of 2027-01-01»); their repair is not decided.

## What is wrong

Read on 2027-01-01, `GET /laws/lfpc/articles/76/` answers with the text of
article **76 BIS 1** of the Ley Federal de Protección al Consumidor, and nothing
in the answer says so. Against the Chamber of Deputies' PDF («Última Reforma DOF
12-12-2025»), for the whole law:

| LFPC | |
| --- | ---: |
| Articles in the official text | 190, of which 47 with a suffix |
| Entries served | 162, none with a suffix |
| Numbers that show a sibling (10, 18, 25, 29, 63, 65, 73, 76, 86, 87, 90, 92, 97, 98, 114, 124, 128, 129, 134) | 19 |
| Numbers that show a transitorio (1 to 9) | 9 |
| Suffixed articles missing | 47, all of them |

The text itself is current. Only the numbering is wrong.

**Cause.** The index was written on 2026-02-23 and not since. The parser of that
month read «ARTÍCULO 76 BIS» as `76` and «SÉPTIMO.-» as `7`; the `_id` of a
document is `{law}-{article}`, so the last text written under a number won. The
code was corrected between August and December 2026, but corrected code changes
nothing until a law is indexed again, and only `reg_reg_lfpdppp` (2026-08-28),
`lisr`, `liva`, `cff` and `lgsm` (2026-12-11) were. Replaying the February code
on the official text gives the 162 ids production serves, with the same faults.

**Why indexing again is enough for most laws.** The February XML kept each
heading inside the text («ARTÍCULO 76 BIS.- …» under `<num>Artículo 76</num>`),
and today's `index_laws` reads the id from there. No download is needed.

**What this branch changes in the code:**

- headings main's parser still lost: Sexties to Vicies and their variants
  («Sexíes», «Séptimus», «Un-Decies»), «Bis-1», «77 bis 35 A», «228 b.-»,
  «69 C Bis.-», «1/o BIS», «Artículo 1,000.-»; and wrapped references it took for
  headings («Artículo 33 Bis de esta Ley;», «Artículo 27 Constitucional»);
- at index time, a transitorio filed as `1` in a law that prints «Artículo 1o.»:
  the ids differ, so nothing collided and it was served as «Artículo 1»;
- at index time, **LSS**: its February XML hangs every article from a wrapped
  sentence that cites «el artículo Primero Transitorio». With the code before this
  branch, indexing `lss` or `lssi` again files all 319 plain articles as
  transitorios. **Do not run step 6 on an image without this change.**

## The laws

Of the 341 federal laws in `data/law_registry.json`, 337 are in production and 327
could be compared with the Chamber's PDF. **307 of them have the fault**:

| | Laws | Extent |
| --- | ---: | ---: |
| Affected | 307 | |
| … read from the public API on 2027-01-01 | 29 | |
| … predicted by replaying the February code on the official text | 278 | |
| Have suffixed articles and serve none of them | 134 | 3,811 articles missing |
| Show a sibling's text under a number | 127 | 1,192 numbers |
| Show a transitorio or decree text under a number | 305 | 2,399 numbers |
| Repaired by indexing again (`repair` = `index`) | 256 | |
| Need a new parse first (`repair` = `parse`) | 51 | |

In the 29 laws read, the replay had predicted the missing suffixed articles exactly,
and the numbers showing a sibling or a transitorio exactly in 19, within two in nine
and ten too many in one (`lgs`: 64 siblings served, 74 predicted). Some ids share a
PDF (`lft`, `lsv`, `ltpd`): the 307 laws are 293 documents.

The other 20 of the 327: `cff`, `lgsm`, `liva` and 13 laws without a collision are
right; `lisr` waits for its own 2027 switch; `lacp`, `lpi` and `lgimh` have another
problem («Open items»). Not compared: 7 laws whose PDF does not answer at
its URL (`lce`, `28`, `lfrcf_200521`, `88_200521`, `103_220321`, `152`, `215`), 3
without numbered articles (`79`, `204`, `176_210618`) and the 232 federal instruments
outside the registry (NOMs and others).

With this branch the parser reads all 48,508 articles of the 327 PDFs under their own
number, with no fault left. Main's parser leaves 22 of those laws with one.

State (29,802) and municipal (208) laws were indexed the same day by the same
code and have the same fault. They are measured, not repaired: step 7.

## The check

`check_article_siblings` is read-only. It reports, per law, the numbers that show
a sibling or a transitorio, the suffixed articles that are missing, and the laws
that serve none of theirs.

```bash
# Index against the stored XML as today's indexer reads it (in the cluster)
python manage.py check_article_siblings --law-id lfpc
python manage.py check_article_siblings --all --tier federal --json
# Official PDFs against dumps of /laws/<id>/articles/ (no database, no cluster)
python manage.py check_article_siblings --all --official-dir pdfs --corpus-dir dumps
```

Without `--official-dir` a fault means the index is older than the code, and
step 6 repairs it. A cut that is already in the stored XML shows only against the
official text; step 5 repairs those. `check_source_parity` stays the strict test
of one law.

## Steps

Each command runs in the `tezca-api` image as a one-off Enclii job, never inside
the worker pod (2 Gi limit; a comparison there restarted it on 2026-12-11). Define
this once in the shell. It starts the job and leaves its id in `JOB_ID`:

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

1. **Confirm the image** (read-only). Merging this branch deploys the API. Wait
   for the rollout in Enclii, then `tezca-siblings-help`:

   ```bash
   tezca_job tezca-siblings-help 'python manage.py check_article_siblings --help'
   ```

   «Unknown command» means the old image is still running: stop.

2. **Baseline** (read-only), `tezca-siblings-before`. Keep the output:

   ```bash
   tezca_job tezca-siblings-before 'python manage.py check_article_siblings --all --tier federal'
   ```

   `lfpc` must be listed with 19 numbers showing a sibling and 47 missing.

3. **LFPC, dry run** (read-only), `tezca-reindex-dry-lfpc`:

   ```bash
   tezca_job tezca-reindex-dry-lfpc 'python manage.py shell -c "from apps.scraper.scheduling.tasks import reindex_law; print(reindex_law(law_id=\"lfpc\", dry_run=True))"'
   ```

   Expect «Would index 687 articles» (190 articles and 497 transitorios; the
   February XML holds some transitorios twice). A few more or fewer transitorios
   is fine. Fewer than 600 is not: stop and read the output.

4. **LFPC, write**, `tezca-reindex-lfpc`, only after reading step 3:

   ```bash
   tezca_job tezca-reindex-lfpc 'python manage.py shell -c "from apps.scraper.scheduling.tasks import reindex_law; print(reindex_law(law_id=\"lfpc\"))"'
   ```

   Then `tezca-siblings-lfpc` (read-only), which must print `0 of 1 laws have a
   fault`:

   ```bash
   tezca_job tezca-siblings-lfpc 'python manage.py check_article_siblings --law-id lfpc --fail-on-fault'
   ```

   And from outside. API answers are cached for one hour; the version parameter
   avoids a cached one at the edge:

   ```bash
   curl -s "https://api.tezca.mx/api/v1/laws/lfpc/articles/?page_size=1000&v=1" | python3 -c "import sys, json; a = {x['article_id']: x['text'] for x in json.load(sys.stdin)['articles']}; print(len(a)); [print(k, '|', a.get(k, 'MISSING')[:90]) for k in ('7', 'T-7', '76', '76-BIS', '76-BIS 1')]"
   ```

   Steps 3 and 4 need nothing from this branch. They can run on the image that is
   live today, without the check, if LFPC should not wait for the merge.

5. **The laws whose stored XML is itself cut** (`repair` = `parse` in the CSV).
   Indexing alone leaves them wrong in places, and in a few it would put a wrapped
   reference under a number that is right today (`207`-27, `219`-93, `lfzee`-5).
   So parse them first and index once, in step 6.

   Do not stage `lacp` or `lie` here. Their rows in production carry another law's
   name and history, and have to be removed before the new parse. That is
   [`registry-law-identity.md`](./registry-law-identity.md), which also retires 16
   second ids of this list.

   5a. The Chamber's site refuses the cluster, so the PDFs go in through storage.
   Outside the cluster, download each `official_url` of the CSV, note its SHA-256,
   and put it in the documents bucket as `ops-staging/siblings/<law_id>.pdf`. No pod
   shell is needed: most PDFs are already in the bucket under `raw/pdfs/`, and a job can
   copy those whose SHA-256 is the official one. For the others, a job prints a
   presigned `put_object` link with the file's `ContentMD5` and a short expiry, and
   `curl -T` uploads the file from outside. The link accepts that file and no other.

   Before staging a PDF, read the last decree's transitorios in it. The Chamber prints
   a reform on publication, also when it enters into force months later.

   5b. **Write** (storage only): keep a copy of every XML file of each law, not only the
   one in force. A load writes `mx-fed-<id>-v2.xml`, and in 75 laws (2027-01-01) an older
   version points to that same file. Use a new folder for each run: the folders of earlier
   runs hold texts that exist nowhere else.

   ```bash
   tezca_job tezca-keep-xml 'python manage.py shell -c "from datetime import date; from apps.api.models import Law; from apps.api.storage import get_storage_backend; from apps.api.utils.paths import read_data_content; s = get_storage_backend(); f = \"ops-staging/xml-before-\" + str(date.today()) + \"/\"; old = s.list_keys(f); laws = [k.split(\"/\")[-1][:-4] for k in s.list_keys(\"ops-staging/siblings/\")]; files = sorted({(l, v.xml_file_path) for l in laws for v in Law.objects.get(official_id=l).versions.all() if v.xml_file_path}); print(\"STOP, the folder is in use:\", f) if old else [print(s.put(f + l + \"/\" + p.split(\"/\")[-1], x.encode()) if x else \"MISSING \" + l + \" \" + p) for l, p in files for x in [read_data_content(p)]]"'
   ```

   It must print at least one key per staged law. `MISSING` is a version whose file is not
   in storage: write it down before going on. If it says STOP, the folder of the day holds
   the copy of an earlier run: write another name in the command.

   5c. **Write** (database and storage, not the index): parse every staged law.

   ```bash
   tezca_job tezca-ingest-siblings 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; s = get_storage_backend(); from apps.scraper.scheduling.tasks import ingest_law; d = Path(\"/app/data/raw/pdfs\"); d.mkdir(parents=True, exist_ok=True); keys = s.list_keys(\"ops-staging/siblings/\"); [(d / k.split(\"/\")[-1]).write_bytes(s.get(k)) for k in keys]; [print(ingest_law(law_id=k.split(\"/\")[-1][:-4], index=False)) for k in keys]"'
   ```

   Every law must say `'status': 'completed'` and `'quarantined': False`. Go on
   only with those that do.

6. **Every federal law, from the stored XML.** In place, law by law: no new index,
   no alias swap.

   6a. Dry run (read-only), `tezca-reindex-dry-federal`:

   ```bash
   tezca_job tezca-reindex-dry-federal 'python manage.py index_laws --all --tier federal --dry-run'
   ```

   `docs_if_indexed` and `docs_if_parsed` in the CSV are the counts to expect,
   within a few transitorios. Note the laws it skips as quarantined (grades D and
   F). They stay as they are until someone accepts their parse with
   `--include-quarantined`.

   6b. Write, `tezca-reindex-federal`, only after reading 6a:

   ```bash
   tezca_job tezca-reindex-federal 'python manage.py index_laws --all --tier federal'
   ```

   It also deletes the documents a law no longer has (`lfpc/PRIMERO`). Never add
   `--reindex` together with `--law-id`: it would swap the alias to an index that
   holds one law. If the job stops half way, run it again; it is idempotent.

   LISR: from 2027-01-01 the version in force is the one of the reform of
   13-11-2026, so this pass also does step 6 of
   [`federal-fiscal-laws-source-parity.md`](./federal-fiscal-laws-source-parity.md)
   (expect 262 for `lisr`).

   6c. Check (read-only), `tezca-siblings-after`. Expect no fault except in the
   quarantined laws:

   ```bash
   tezca_job tezca-siblings-after 'python manage.py check_article_siblings --all --tier federal'
   ```

   6d. Check the laws of step 5 against the official text (read-only):

   ```bash
   tezca_job tezca-siblings-official 'python manage.py shell -c "from pathlib import Path; from apps.api.storage import get_storage_backend; s = get_storage_backend(); from django.core.management import call_command; d = Path(\"/tmp/official\"); d.mkdir(exist_ok=True); [(d / k.split(\"/\")[-1]).write_bytes(s.get(k)) for k in s.list_keys(\"ops-staging/siblings/\")]; call_command(\"check_article_siblings\", all=True, official_dir=str(d))"'
   ```

   6e. Delete the PDFs this run staged (`ops-staging/siblings/`). **Keep every `…-before…`
   folder under `ops-staging/`**, of this run and of the others: they are the only way back.

7. **State and municipal laws.** Measured on 2027-01-01, read-only; the results are in
   «Measurement of 2027-01-01». **Do not run step 6 with `--tier state` or `--tier
   municipal` with an indexer older than PR #367.** Some stored files hold the recitals of
   the decree («PRIMERO.- Que en diversas fechas…») as if they were articles. That indexer
   files them as articles 1, 2, 3 and renames the real ones `1-dup1`, `2-dup1`, `3-dup1`,
   so laws that are right today would become wrong. With PR #367 merged and live, compare a
   fresh sample with the original documents, then index. Both were done for the state laws:
   continue with «Scan of 2027-01-02». The municipal laws are a separate decision for the
   owner.

   To measure again, split the tier in parts that run at the same time and call the
   functions of `check_article_siblings` per law: the command with `--all` prints every law,
   and `enclii jobs logs` cuts the output (about 1,000 lines, and the first 1 MB). Six parts with four
   threads each took 16 minutes for the 29,802 state laws and did not slow the public API.

## Run of 2027-01-01 (LFPC only, on the owner's word)

Steps 3 and 4, on the image already live, before this branch was merged.

| | |
| --- | --- |
| Dry run, job `df0b20f5` | 687 documents, as expected; no ordinary article renumbered as a duplicate |
| Write, job `508eb7ad` | 687 indexed, 19 stale documents pruned (`PRIMERO`…) |
| Check against the official PDF, before | 28 wrong numbers, 47 articles missing |
| Check against the official PDF, after | 190 of 190 articles match in `check_article_siblings` and `check_source_parity` |

The public address answered with the new text a few minutes after the write.

Left over: 233 of the 497 transitorios have ids such as `T-8-dup18`. The February XML
does not say which decree each belongs to, so they are kept apart by a counter. Their
text is there. Parsing LFPC again (step 5) gives 301 with proper ids.

## Run of 2027-01-01 (the other federal laws, on the owner's word)

Steps 1, 2, 5 and 6, on the image of the merge `d92faea`. Jobs were split in three or
four parts that ran at the same time, one call of the command per law.

| | Before | After |
| --- | ---: | ---: |
| Federal laws compared with their stored text | 328 | 328 |
| Laws with a fault | 309 | 0 |
| Numbers showing another provision's text | 3,713 | 0 |
| Suffixed articles missing | 4,177 | 0 |

- **Indexed:** 331 laws, 60,802 documents, 2,451 stale ones pruned, no errors.
- **Parsed again first:** the 51 laws marked `parse`, less `218`, which has no version in
  the database and serves nothing. Grades A (45) and B (5), none quarantined.
- **Parsed again afterwards, same fault:** `lftse`, `208_190118` and
  `lrart3_mmce_300919`. The list had them as `index`, but their stored XML was cut too. In
  `lftse` the page header cites «artículo 123», and 28 loose pieces of the law were
  filed under that number.
- **Parsed again, another fault (old text):** 14 laws whose official PDF was newer than
  the stored one: `cpeum`, `lcm`, `lcne`, `lfpca`, `lfppi`, `lgcdc`, `lgcg`, `lgeepa`,
  `lgipe`, `lgpgir`, `lgt`, `ligie_2022`, `lissfam`, `lviv`. LFPCA's reform of 09-06-2026
  is in force, but its new maximum time limits apply only from about 2027-02-04 (third
  transitorio).
- **Checked against the official PDF:** 326 laws match article by article, the 67
  parsed in this run against the PDF of the day and the rest against the stored copy
  (same size as the official one, except LFDA and `lie`). `lacp` is the matter of
  [`registry-law-identity.md`](./registry-law-identity.md). Three entries have no articles
  (`176_210618`, `204`, `79`), and `rmf_2026` has no PDF there.
- **Side effects of the parse:** the 67 laws went from status «unknown» to «vigente»,
  lost the «DOF …» debris in their names, and, where there is a reform, got a version
  dated by the last one.
- **Kept:** the previous XML of the 67 laws, under `ops-staging/xml-before/`. The staged
  PDFs were deleted.

**What this run lost (found the same day; repair below).** «0 faults» above means that no
number shows another provision's text. It does not mean that every text is there: the
parser drops three kinds of text, and the checks of this runbook do not see it. Measured
against the previous XML of 62 of the 67 laws:

- **Transitorios headed «ARTÍCULO PRIMERO.-» or «Artículo Único.»:** 375 of 607 texts, in
  33 laws (`lieps` 58, `lic` 47, `cpeum` 41, `lfd` 41, `cfpc` 18, `cnpcf` 18, `ccom` 16,
  `lfrsp` 15). The parser only reads «PRIMERO.-».
- **Articles numbered «58-1» or «195-K-1»:** `lfpca` lacks 58-1 to 58-29 (the summary
  trial) and `lfd` 78 articles in force. The parser reads 58 and 195-K, finds the number
  used and skips the article. The reading of the official text does the same. No other
  federal law has such numbers.
- **The tariff of `ligie_2022`:** Artículo 1o ends at «TARIFA». Text under a Sección or
  Capítulo heading, with no article of its own, is dropped.

The rest of the body was compared word by word with the official PDF in `lfd`, `lfpca`,
`cpf`, `lgs`, `lft`, `lfppi` and `lviv`: only these articles and repealed ones are absent.
The repair is a parser fix and a new parse of these laws: see the next section. The last of them
was loaded the same day. `ops-staging/xml-before/` holds the previous text.

## Run of 2027-01-01 (the lost text, on the owner's word)

**24 laws, loaded and checked.** They needed only the parser that reads every transitory
heading ([`transitory-article-headings.md`](transitory-article-headings.md)), live since
20:18 UTC. Each was parsed again from its stored PDF, which was the official one of that day
by SHA-256, and indexed. Transitory articles went from 2,584 to 3,065:

| Law | Before | After | Law | Before | After |
| --- | ---: | ---: | --- | ---: | ---: |
| `lic` | 214 | 312 | `lplan` | 67 | 73 |
| `cpf` | 368 | 447 | `207` | 3 | 9 |
| `cpeum` | 568 | 636 | `lopgjdf` | 3 | 9 |
| `loapf` | 364 | 396 | `larefagn` | 44 | 50 |
| `lgeepa` | 101 | 130 | `136_300118` | 34 | 40 |
| `lgs` | 372 | 400 | `219` | 20 | 25 |
| `cfpc` | 67 | 91 | `124` | 0 | 4 |
| `cnpcf` | 18 | 38 | `lgp` | 36 | 40 |
| `lncm` | 19 | 39 | `lopdc` | 10 | 13 |
| `lft` | 130 | 145 | `lram` | 2 | 5 |
| `lcid_061120` | 30 | 39 | `lcm` | 35 | 37 |
| `reg_senado` | 39 | 46 | `lfi` | 40 | 41 |

- Every document of the 24 laws in the index (10,497) has the text of the new parse, and no
  other document is left. The laws' own articles are the same ones, and the versions, dates
  and status did not change.
- Of the 224 transitory texts these laws had lost, 221 are back. The other three are
  articles of reform decrees, not transitory ones: two in `cpf` (1941 and 1985) and the
  interpretation of 22-03-2024 in `cpeum`.
- The XML of before this run is in `ops-staging/xml-before-run2/`.
- `lss` and `lgamvlv` were loaded in the run of the nine laws, and `ccom` in the registry
  run of the same day.

The other seven of the 31 needed #371 and were loaded with it: see the next section.

## Run of 2027-01-01 (with the parser of #371, on the owner's word)

#371 was merged at 20:42 UTC (`8afa02d`) and was live in the five API pods before the first
write. It reads «58-2» and «195-K-1», text under a heading inside an article, and the
transitory sections that name their law («Disposiciones Transitorias de la Ley Aduanera»).

**16 laws parsed again and indexed.** Their stored PDFs were the official ones of that day by
SHA-256. Each matched its dry run, and the index holds the text of the new parse in all
4,394 documents.

| Law | Articles before | After | Transitory before | After |
| --- | ---: | ---: | ---: | ---: |
| `lfd` | 697 | 787 | 191 | 302 |
| `lfpca` | 106 | 135 | 47 | 47 |
| `ligie_2022` | 2 | 2 | 54 | 54 |
| `lieps` | 68 | 68 | 94 | 175 |
| `ladua` | 277 | 277 | 82 | 111 |
| `lfprh` | 124 | 124 | 146 | 148 |
| `lfrsp` | 94 | 94 | 47 | 68 |
| `liva` | 80 | 80 | 84 | 144 |
| `cff` | 421 | 421 | 159 | 192 |
| `lisr` | 242 | 242 | 20 | 28 |
| `lcf` | 68 | 67 | 158 | 124 |
| `lfisan` | 15 | 14 | 16 | 26 |
| `lgsmime` | 119 | 118 | 44 | 42 |
| `lpab` | 96 | 95 | 40 | 42 |
| `lifnvt` | 96 | 95 | 142 | 151 |
| `74` | 73 | 73 | 60 | 48 |

- `lfpca` has its summary trial (58-1 to 58-29) and `lfd` its 90 articles such as 195-K-1.
  Article 1o of `ligie_2022` has the whole tariff in the XML (1.8 million characters). The
  index serves the first 990,000 and a note, because a longer text breaks the search.
- `lcf`, `lpab`, `lfisan`, `lgsmime`, `lifnvt` and `74` had never been parsed again since
  February. Besides the transitory articles, they lost repeated ones, two false articles
  (`lgsmime` 5o, `lifnvt` 123) and the remains of page breaks. They have a new version dated
  on their last reform, a clean name, and the status `vigente` in place of `unknown`.
- What `lfd`, `lieps`, `lfrsp` and `ligie_2022` had before the first run of that day and do
  not show now are articles of reform decrees, agreements that update the rates of LIEPS, and the
  import decree printed after LIGIE.

**12 laws only indexed again**, for the 22 false entries: `lgpas`, `lrsic`, `lfcdo`,
`lpdusf`, `lvgc`, `amparo`, `lcpaf`, `lnep`, `lgtoc`, `lfra`, `ldefagn` and `lfsv`. No text
was lost. The false passage leaves the number (`6`) and stays in the list as `6-dup1`. The
other three of the 15 (`lpab`, `lcf`, `lfisan`) were in the 16.

**LISR lost the file of its 2026 text, and has it again since 21:21 UTC.** The version in force until 2026-12-31 had its own
XML, `mx-fed-lisr-v2.xml`, and the 2027 text was in `mx-fed-lisr-v2-2027-01-01.xml`.
`IngestionPipeline.xml_file_name` uses the dated name only while the reform is still to come,
so on 2027-01-01 the load wrote the 2027 text over the 2026 one. The backup of the run held
the current version only. The text served was right, and no endpoint reads the older file. On the
owner's word the text was parsed again from `raw/lisr_extracted.txt`, the official text with
the reforms to 01-04-2024, the last one before 13-11-2026: 236 articles and 25 transitory ones
(grade A). The 29 articles that differ from the 2027 text are the ones that reform changed. It
is `federal/mx-fed-lisr-v2-until-2026-12-31.xml`, and the version of 2013-12-11 points to it
(job `12598f43`; nothing indexed, the 2027 file not touched). **Before a load, back up the file
of every version, not only the current one.**

**Still not served:**

- One article in `lfd` and one in `lfprh` that set transitory rules inside a reform decree:
  «Se establecen las siguientes disposiciones transitorias de la Ley…».
- «ARTICULO TRANSITORIO.- El presente decreto…» on one line: one in `ccom` (DOF 23-01-1981)
  and one in `cpf` (DOF 24-03-1944).
- Three articles in force: `lft` 353-Ñ, `lgoaac` 87-Ñ and `lgoaac` 81-B (printed «Artículo 81-
  B.-»). Before #376 they were read as repeats of 353-N, 87-N and 81. The parser reads them now,
  and they will be served when those two laws are loaded again. The same goes for three
  repealed ones: `lfd` 29-Ñ and 195-Ñ, and `lieps` 26-Ñ. `lieps` 26-LL, also repealed, is still
  read as 26-L.

**`lftse` can be loaded again.** The second line of its page header is «ARTÍCULO 123
CONSTITUCIONAL». A comparison that read the PDF without `join_pages` cut its articles there. The
pipeline removes that header: checked with pdfplumber on its first 14 pages. Since #376
the same line in the law's title opens no article either. Its index, from an older load, is complete.

**Title and chapter are wrong in most laws in the index.** Before #376 the parser wrote every
heading before the first article, so the articles of 297 of the 319 federal laws with 10 or more
hang from the last one (all of LISR from «TÍTULO VII, CAPÍTULO XII»). Numbers and texts are not
affected. The parser is corrected; each law shows its right headings once it is parsed and
indexed again, and that waits for the owner's word.

## Measurement of 2027-01-01 (state and municipal laws, read-only)

What the index serves against the stored XML as today's indexer reads it, for every law.

| | State | Municipal |
| --- | ---: | ---: |
| Laws | 29,802 | 208 |
| Comparable | 18,849 | 197 |
| With the fault | 6,323 (34 %) | 181 (92 %) |
| Numbers showing another provision's text | 37,033 in 5,669 laws | 1,139 in 175 laws |
| Suffixed articles missing | 15,824 in 1,939 laws | 494 in 66 laws |
| Faulty, stored file clean | 3,879 | 129 |
| Faulty, stored file repeats numbers | 2,444 | 52 |

Among state instruments marked `legislative`, 6,054 of the 10,183 comparable ones have the
fault (59 %).

**Against the original documents.** 60 random state laws were compared with the Word files
of the Orden Jurídico site; 39 could be (the rest had no file there, or one that does not
split into articles).

| Group | Compared | Wrong today | Wrong after indexing with today's code |
| --- | ---: | ---: | ---: |
| No fault reported | 18 | 1 | 1 |
| Fault, stored file clean | 11 | 11 | 2 |
| Fault, stored file repeats numbers | 10 | 7 | 7 |

Three laws of the last group are right today and would become wrong: the recitals of step
7. So the 2,444 are an upper bound.

With the indexer of PR #367 those three are right. Of 75 fresh laws whose stored file
repeats numbers, 60 could be compared with their original: 24 would be right with the old
indexer and 53 with the new one.

`mun_cdmx_ley-de-protección-y-bienestar-de-los-animales-de-l` was compared with its
official PDF: 19 wrong numbers and 23 missing articles, the same as against the stored XML.

**Not this fault: laws with no text.** 10,266 state records have a name and no article:
9,952 files with an empty body, 299 with headings only, 15 with no file. 9,094 are not
legislative (agreements, resolutions, notices), but 149 are named «ley», «código» or
«constitución». The four opened at the source do have their full text there.

**Sources for a new parse.** Of the municipal PDF links, 96 of Guadalajara's 97 answer 404,
as do 6 of Monterrey's; Mexico City's 26 work. In storage, only Morelos keeps original
files (1,480 `.doc`).

## Fresh sample of 2027-01-02 (state laws, read-only)

The sample step 7 asks for, with #367 and #376 live and the state texts loaded. 1,500 state
laws taken at random, without the 9,373 loaded that night: 1,386 could be compared with their
stored file and **459 have the fault (33 %)**, as on the day before.

55 of the faulty ones were downloaded again from Orden Jurídico. 42 of them split into
articles, 4,165 in all. «After» is what today's indexer writes from the stored file:

| | Today | After indexing again |
| --- | ---: | ---: |
| Article numbers that show another provision's text | 200 | 0 |
| Articles missing | 91 | 16 |
| Laws with every article right | 3 | 39 |
| Laws that get worse | | 0 |

16 of the 42 get extra documents named `1-dup1`, `2-dup1`…: transitorios or repeated headings
of the stored file, which the number alone does not identify. They show a real text under a
name that is not an article. The 16 missing articles are 14 of `16_nl_519` and one each of
`21_nl_10411` and `31_nl_34493`: the stored file does not have them, and only a new parse of
the original would.

## Scan of 2027-01-02 (all the state laws) and the repair that follows

The scan read the 29,802 state laws, with the indexer of #367, #376 and #383, in six jobs of
about nine minutes. It wrote no law and no search document.

| | Laws |
| --- | ---: |
| Right | 12,557 |
| Whole text, or no file | 9,317 |
| Nothing to compare | 1,549 |
| Not indexed | 4 |
| **With the fault** | **6,375** |
| – to repair | 5,689 |
| – left alone: every real number is right, only `-dup` documents would change | 642 |
| – held: the new documents would lose text | 42 |
| – held: the new documents would show a person's ID number | 2 |

In storage, under `ops-staging/state-siblings-before/` (**keep it**, it is the way back):
`list-0.json` to `list-5.json`, one entry per law with its group in `k`, and
`part-0.jsonl.gz` to `part-5.jsonl.gz`, the 534,351 search documents that the 5,733 laws to
repair or held had that day, with their `_id`.

The rules that made the groups:

- A law is indexed again only if the number of a real article (not a `-dup` one) shows
  another text or is missing.
- Text is lost when a run of eight words of today's documents is in none of the new ones.
  The first pass accepted up to 5 %, because it also counts ordinals and split words as lost
  (4,895 laws). The 836 above that were read again without counting those, and up to 1 % was
  accepted: 794 passed, with 173 runs missing of 849,449.
- ID numbers are found with the patterns of `scripts/scraping/build_state_text_archive.py`.

**Why 42 are held.** Their last transitorio has the index, the signatures and, in some, the
reform decrees of later years stuck to it. `trim_decree_tail` cuts a transitorio at the closing
of the decree, which is right for the federal files and too much here. Correct that rule
first, then index them.

**The 2 with ID numbers** are `17_97054` (56) and `22_53063` (1). Today nobody sees them. Hide
them in the stored file first, as was done with the seven laws of Morelos.

### The repair (approved by the owner on 2027-01-02, run the same day)

No other load or indexing job may be running, and no deploy of the API may start meanwhile.

1. **Write** 50 laws of the group «repair»: for each one
   `index_laws.Command().index_law(law, es, prune_stale=True)`, with
   `LOCAL_LEGAL_DATA_OPS=yes`. Stop after five failures.
2. Check the 50: the documents served are the same as `extract_articles_from_xml` gives for
   the stored file, no ID number is served, and three of them look right on the site.
3. **Write** the rest, in four jobs with different laws. Check all of them in the same way.
4. Scan again: the group «repair» must be empty. Compare about 50 laws with originals
   downloaded that day.

To go back, delete the documents of the law (`term` on `law_id`) and index those of the copy
with their `_id`.

### What the repair did (2027-01-02, 04:32 to 05:00 UTC)

Run on the owner's «All three» and «Run all three», by the session that took the work over.
No deploy of the API began between the first write and the last.

| Step | Jobs | Result |
|---|---|---|
| First 50 | `tezca-sib-50`, then `tezca-sib-v50` | 50 written in 19 s, no failure; 50 «same as the file», identifiers 0; three opened on the site |
| The rest | `tezca-sib-a0` to `a3` | 1,410, 1,410, 1,410 and 1,409 written, no failure, about 500 s each |
| Check of all | `tezca-sib-v0` to `v3` | 5,689 of 5,689 «same as the file»; identifiers 0; old runs not found 22,817 of 8,393,780 (0.27 %) |
| Scan again, `KEEP=0` | `tezca-sib-rescan-0` to `5` | 29,802 laws: right 18,246 (12,557 before, plus the 5,689); left alone 642; whole text or no file 9,317; nothing to compare 1,549; not indexed 4; held 37 and 2; **repair 5** |

**The 5 that the new scan listed as «repair»** were expected to be 0. They are read as five of
the held laws, whose count went from 42 to 37, that the rules now class as safe to repair; why
the rules changed their mind was not looked into. They were not in the first lists and the
owner's first approval did not cover them. On his word of the same day («Repair them too») a
scan with `KEEP=1` named them and saved its list and its copy in a new folder,
`ops-staging/state-siblings-before-2/`, and the same tools repaired and checked them:
`17_665`, `19_6137`, `19_6266`, `21_nl_11327` and `8_78158`. 5 written, 5 «same as the file»,
identifiers 0, old runs not found 280 of 6,553 (4.3 %, against 0.27 % for the 5,689). Keep
that folder too. 37 laws stay held for their text and 2 for ID numbers.

**Not done:** the comparison of about 50 repaired laws with fresh originals, and the count of
API errors with `tools/traffic.py`.

## Going back

Steps 3, 4 and 6 do not change the stored XML: indexing again from the previous image
restores the previous, wrong documents. For a way back that does not depend on the
image, copy the index before step 3. This **writes** a new index and touches nothing
live; check the free disk of the Elasticsearch node first:

```bash
tezca_job tezca-backup-articles 'python manage.py shell -c "from apps.api.config import es_client as es; print(es.reindex(source={\"index\": \"articles\"}, dest={\"index\": \"articles_backup_20270101\"}, wait_for_completion=False))"'
```

Step 5 overwrites `federal/mx-fed-<law_id>-v2.xml`. Its way back is the copy made
in 5b, put in place again and indexed.

## Keeping it from happening again

Nothing compares the age of the index with the age of the code that wrote it: this
fault was repaired in the code in August and served until 2027. Run
`check_article_siblings --all --fail-on-fault` after any change to
`apps/parsers/**`, `apps/api/transitorios.py` or `index_laws`. Scheduling it is not
part of this branch.

## Open items (found on the way, not done by this branch)

- **Laws under another law's name, and laws under two ids.** `lacp` and `lie`
  published one law under the name of another, `lpi` and `lgimh` had no text, and 17
  PDFs were registered twice. The registry was corrected on 2027-01-01; production
  follows when the steps of [`registry-law-identity.md`](./registry-law-identity.md)
  are run.
- **LFDA is out of date, on purpose.** The stored text is older than the reform of
  14-05-2026 (in force). The Chamber's PDF has that one, but also the reform of
  18-12-2026 (arts. 114 Octies, 114 Nonies and 232 Septies), which enters into force 180
  days after publication, about 2027-06-16. Parsing it now would serve those articles as
  law. The registry has the start date (`reforms_in_force`); what is missing is the text
  current to 14-05-2026.
- **Start of validity of two versions.** `lfd` (DOF 13-11-2026) and `ladua` (DOF
  23-10-2026) entered into force on 2027-01-01. Their versions were saved with the
  publication date. The registry now has both dates in `reforms_in_force`, and that of
  `lfda`; the stored ones are corrected by
  [`registry-refresh-2027-01.md`](./registry-refresh-2027-01.md).
- **Nothing notices a newer official PDF.** Comparing `content-length` of the Chamber's
  files with the copies in `raw/pdfs/` found the 14 laws above, and LFDA, in a minute.
- **`trim_decree_tail` cuts too much in some state laws.** 42 are held for it: see «Scan of
  2027-01-02».
- **Articles of a later decree still attached** to the last article of some old laws
  (`109`-17, `35`-21, `211`-207, `lperc`-131, `lritf`-145): not this fault.
