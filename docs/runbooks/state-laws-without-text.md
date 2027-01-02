# Runbook — state laws served with a name and no text

Operator runbook. Its code is in main since 2027-01-01: #369 (the repair), #374 (laws that show
only their transitorios) and #376 (the 25 with incomplete articles). The steps marked
**write** change Postgres, Elasticsearch or storage. Run them only on the owner's explicit
word. None of them is a side effect of a merge.

## Where this stands (2027-01-02, 02:00 UTC)

**All three groups are loaded**, each on the owner's word. Every loaded law was compared with
its file in the archive, in production: all of them show it, and none shows a person's
identifier.

| Group | Records | Texts collected | Loaded | Left as they were |
| --- | ---: | ---: | --- | --- |
| A name and no text, or file bytes | 10,278 | 8,709 | 8,707 on 2027-01-02, 00:22 to 01:37 UTC: 8,672 as whole text, 35 with articles | 1,569 without a text in the source; 2 that show another text |
| Only transitorios or clauses | 646 | 644 | 641 on 2027-01-02, 01:39 to 01:51 UTC: 615 as whole text, 26 with articles | 2 without a text in the source; 3 that show another text |
| Incomplete articles | 25 | 25 | 25 on 2027-01-02, 01:52 to 01:55 UTC: 22 with articles, 3 as whole text | none |

The index has 28,237 state laws now, and had 19,533 (both are estimates of Elasticsearch, off by
a few). 56 texts had 599 identifiers of persons; notes stand in their place.

Of the 1,569: 1,488 files hold a title and nothing else, most of them from Querétaro, where the
file is a title and a link to the gazette; 79 hold no text, and 2 pages have no file.

**The load of the 646 passed one limit of step 4**: 26 of 641 come out with articles, 4.0 %, and the
limit is 3 %. All 26 were read: regulations, and one set of guidelines, whose articles start
at 1, run in order and hold 89 % or more of the text. The owner said to load them. The
limit was set on the first group, which has few regulations.

The records, one per row, are in
[`state-laws-without-text.csv`](./state-laws-without-text.csv), as they were on
2027-01-01. `stored` says what production has on file; `sample` says what the source
gave, for the 354 that were read.

## What is wrong

Of 29,802 state records, **10,266 have a name and no article**: 9,094 agreements,
decrees, regulations and plans, and 1,172 marked `legislative`. They are in 29 of the 32
states (none in Ciudad de México, Durango or San Luis Potosí). Their text exists: it is a Word file on the Orden Jurídico Nacional
site, whose number for it is the last part of our id (`17_nl_86884` → `idArchivo=86884`).

**Cause.** The text was read and then thrown away. The XML the parser writes holds
headings, numbered articles («Artículo 1») and transitorios, and nothing else. A document
without numbered articles came out empty, was stored as a success, and was indexed with
zero articles. Three forms of it, each confirmed on the original files:

| | In the sample |
| --- | --- |
| The document has no «Artículo N»: «ARTÍCULO PRIMERO», «ARTÍCULO ÚNICO», «PRIMERO.-», clauses, plans, manuals | almost all |
| The table of contents lists «TRANSITORIOS», and the articles end at the first line that says so | `15_nl_68798`: 145 articles lost |
| Word's soft line breaks were deleted instead of becoming line breaks, so every article was on one line | `23_nl_2504`: 28 articles lost |

**How it was confirmed.** 352 of the 10,266 files were downloaded again, from the 29
states and both types. 347 have text. The parser of February 2026, when the corpus was
indexed, was run on them: it finds no transitorio in any, and no article in 346. In the
other one (`23_nl_2504`) it finds none either once the soft breaks are deleted, as the
pipeline did that month.

**Parsing again is not the repair.** Today's parser reads «PRIMERO.-» under
«TRANSITORIOS». In 49 of the 347 it would store those lines and nothing else, and the site would
show one or two transitorios as if they were the whole decree.

## The repair

The indexer could already serve a law as one document, «Texto completo», when the
stored file is text and not XML. This branch uses that:

- **Parser** (`state_parser.py`, `raw_text.py`): a document without numbered articles is
  stored as its whole text, never as an XML of fragments. Soft breaks, table cells and
  Word field codes are cleaned. The «TRANSITORIOS» line of a table of contents no longer
  ends the articles.
- **Indexer** (`index_laws.py`): whole texts were cut at 50,000 characters without a
  word; 17 of the 280 usable ones in the sample are longer. The limit is now 990,000 (Elasticsearch
  refuses to highlight more than 1,000,000), and a cut says so in the text and in the
  log. A PDF or Word file stored by mistake is refused, not served as text.
- **Search**: a result still carries at most 50,000 characters of a whole law.
- **Collector** (`scripts/scraping/fetch_state_source_text.py`): downloads the originals
  outside the cluster and keeps their text. The API image cannot read a Word 97 file.
- **Archive** (`scripts/scraping/build_state_text_archive.py`): hides people's identifiers.
  The parser does not: a law parsed again from its original shows them again.
- **Loader** (`manage.py load_law_texts`): puts the texts in production. Dry run by
  default, can be undone, and never touches a law that has numbered articles.

The loader takes articles only if they start at 1 and never go back. `7_nl_96004` is a
Supreme Court ruling on a border between states; the parser reads the laws it quotes as
34 articles of its own (2, 30, 66, 16…). It is loaded as whole text.

## How many records it fills

**About 8,950 of the 10,266 (87 %); between 8,650 and 9,260 with 95 % confidence.** About
99 % of them as whole text and 1 % as articles.

| Group | Records | Read | With text | Filled, estimate |
| --- | ---: | ---: | ---: | ---: |
| Marked `legislative` | 1,172 | 70 | 68 | 1,139 |
| Others, every state but Querétaro | 5,634 | 79 | 77 | 5,491 |
| Others, Querétaro, number below 70000 | 1,585 | 62 | 60 | 1,534 |
| Others, Querétaro, number 70000 and up | 1,875 | 109 | 46 | 791 |

The records read for this table were drawn at random; 32 more were chosen by hand so
that every state is in the sample.

**What stays empty, about 1,300 records, most of them from Querétaro.** The file on the site
has only the title, and then a scanned picture or «puede ser consultado en la siguiente
liga» with a link to the state gazette. The collector marks them `title_only` or
`no_text`, and neither it nor the loader publishes a title as if it were the law. The
rule is strict: a court agreement of two sentences (`22_nl_77658`) was left out too. They
need the gazette or OCR, which is not part of this branch.

| State | Without text | Read | With text | Title only | Empty or scanned |
| --- | ---: | ---: | ---: | ---: | ---: |
| Querétaro | 3,817 | 197 | 131 | 64 | 2 |
| Morelos | 1,665 | 21 | 20 | 1 | |
| Guerrero | 1,212 | 18 | 17 | 1 | |
| Nayarit | 621 | 19 | 19 | | |
| Hidalgo | 474 | 8 | 7 | | 1 |
| Yucatán | 402 | 16 | 16 | | |
| Sonora | 392 | 9 | 9 | | |
| Chiapas | 360 | 9 | 9 | | |
| Puebla | 259 | 11 | 10 | | 1 |
| Colima | 235 | 2 | 2 | | |
| Tlaxcala | 160 | 6 | 6 | | |
| Guanajuato | 120 | 3 | 3 | | |
| Veracruz | 103 | 2 | 2 | | |
| 16 others | 446 | 31 | 29 | 1 | 1 |

Twelve more records serve the bytes of a PDF or Word file («%PDF-1.5…») as their text
(`stored` = `file_bytes`). The loader repairs two, `13_nl_77135` and `7_nl_96004`. Eight are scans.
`9_3955842400` and `9_173552476` come from another site.

## Steps

Define this once in the shell. It starts a one-off Enclii job in the `tezca-api` image
and leaves its id in `JOB_ID`:

```bash
SERVICE_ID=$(enclii releases tezca-api --project tezca --limit 1 | awk '/^Resolved /{gsub(/[()]/, "", $NF); print $NF}')
```

```bash
tezca_job() { JOB_ID=$(enclii jobs run-once --name "$1" --command "sleep 20 && $2" --service-id "$SERVICE_ID" --project tezca --network-identity service --timeout 7200 | awk '/^  ID:/{print $2}'); echo "$JOB_ID"; }
```

After each job, read its state and its output before going on. The logs give about the
last 1,000 lines; the counts are at the end.

```bash
enclii jobs get "$JOB_ID" && enclii jobs logs "$JOB_ID"
```

A dry run and the write it previews are two separate jobs. Read the first before
starting the second; never paste them together.

### 1. Collect the texts (outside the cluster, about five hours)

On a Mac (`textutil` reads the Word files; with `antiword`, only the .doc ones). It
needs about 750 MB of free disk: the texts take 230 MB, and it stops when less than 500 MB
are left (`--min-free-mb`). Two connections at a time: the site is slow. If it stops, run
it again and it goes on.

```bash
mkdir -p ~/tezca-state-texts && cut -d, -f1 docs/runbooks/state-laws-without-text.csv | tail -n +2 > ~/tezca-state-texts/ids.txt
```

```bash
LOCAL_LEGAL_DATA_OPS=yes poetry run python scripts/scraping/fetch_state_source_text.py --ids ~/tezca-state-texts/ids.txt --out ~/tezca-state-texts/out
```

Expect about 8,950 `ok`. Run it again while there are `page_failed` or `download_failed`.
Then count what each record gave:

```bash
python3 -c "import json, collections, os; R = {r['id']: r for r in map(json.loads, open(os.path.expanduser('~/tezca-state-texts/out/manifest.jsonl')))}; print(collections.Counter(r['status'] for r in R.values()))"
```

Build the archive, about 60 MB. **Never zip the folder by hand.** Some texts print the RFC,
the CURP or the voter key of private persons, and the owner ruled on 2027-01-01 that Tezca
does not serve them. This command puts a note in the place of each one (`[RFC omitido]`) and
stops if anything else would change:

```bash
poetry run python scripts/scraping/build_state_text_archive.py --ids ~/tezca-state-texts/ids.txt --out ~/tezca-state-texts/out --archive ~/tezca-state-texts/state-texts.zip
```

### 2. Image and state before (read-only)

Merging this branch deploys the API. Wait for the rollout in Enclii. «Unknown command»
means the old image is still running: stop.

```bash
tezca_job tezca-texts-help 'python manage.py load_law_texts --help'
```

State laws with something in the index, and the free disk of Elasticsearch. Expect about
19,530 laws. The texts are about 190 MB; do not go on with less than 2 GB free.

```bash
tezca_job tezca-texts-before 'python manage.py shell -c "from apps.api.config import es_client as es; print(es.search(index=\"articles\", size=0, query={\"term\": {\"tier\": \"state\"}}, aggs={\"laws\": {\"cardinality\": {\"field\": \"law_id\", \"precision_threshold\": 40000}}})[\"aggregations\"]); print(es.cat.allocation(v=True))"'
```

### 3. Put the archive in storage (**write**, one staging key)

A job prints a link that accepts this file and no other, for one hour:

```bash
MD5=$(openssl md5 -binary ~/tezca-state-texts/state-texts.zip | base64)
```

```bash
tezca_job tezca-texts-link 'python manage.py shell -c "from apps.api.storage import get_storage_backend; s = get_storage_backend(); print(s._client.generate_presigned_url(\"put_object\", Params={\"Bucket\": s.bucket_name, \"Key\": \"ops-staging/state-texts.zip\", \"ContentMD5\": \"'"$MD5"'\"}, ExpiresIn=3600))"'
```

When the job has finished, upload from the same shell:

```bash
curl -sSf -T ~/tezca-state-texts/state-texts.zip -H "Content-MD5: $MD5" "$(enclii jobs logs "$JOB_ID" | grep -o 'https://[^ ]*X-Amz-[^ ]*' | tail -1)" && echo uploaded
```

### 4. Dry run of everything (read-only)

```bash
tezca_job tezca-texts-dry 'python manage.py load_law_texts --archive ops-staging/state-texts.zip'
```

It ends with the counts. Go on only if all of this is so:

- the job completed, with 0 `failed` and 0 `not in the database`;
- `whole text` and `with articles` together are the texts in the archive, but for 1 % at most
  (`has articles, left as it is`: laws repaired some other way since; `not a full text`);
- `with articles` is under 3 % (14 of the first 3,511 texts).

### 5. Fifty laws first (**write**)

```bash
tezca_job tezca-texts-first 'LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_texts --archive ops-staging/state-texts.zip --limit 50 --apply'
```

Read three of them in production. `loaded` lists them:

```bash
tezca_job tezca-texts-loaded 'python manage.py shell -c "from apps.api.models import LawVersion; [print(*v) for v in LawVersion.objects.filter(xml_file_path__startswith=\"data/state_laws/full_text/\").values_list(\"law__official_id\", \"xml_file_path\")[:50]]"'
```

Open `https://tezca.mx/leyes/<law_id>` for three. The page must show «Texto completo» with the
document from its first line to its signatures. One law takes about 2 seconds, nearly all of
it in two writes to storage, and a job stops after two hours.

Go on only if the job ended with 50 loaded and 0 `failed`; the indexed text of all 50 is the
text in the archive, or their articles cover it; the three pages are right; a search that finds one
of them answers 200; and the API's pods log no new errors. If not, load nothing more.

### 6. All of them (**write**)

```bash
tezca_job tezca-texts-all 'LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_texts --archive ops-staging/state-texts.zip --apply'
```

8,700 laws do not fit in one job. They were loaded by four jobs at once, each with an archive of
its own and no law in common, in 68 minutes. Do not run two jobs over the same laws.

If the job stops or ends with `failed`, run it again: what is loaded is skipped
(`already loaded`), and a law that failed has been left as it was.

### 7. Check, and clean up

Run step 2's count again. It must have grown by what step 4 announced: about 28,480
laws. API answers are cached for one hour; the version parameter avoids a cached one:

```bash
curl -s "https://api.tezca.mx/api/v1/laws/22_nl_73248/articles/?v=1" | python3 -c "import sys, json; a = json.load(sys.stdin)['articles']; print(len(a), a[0]['article_id'], len(a[0]['text']))"
```

Expect `1 full_text` and about 171,400 characters. Compare 100 of the loaded laws, drawn at
random, with their text in the archive, and run a search on the site.

If all of it is right, and `~/tezca-state-texts/state-texts.zip` is intact, delete the archive
(**write**, that key only; other keys under `ops-staging/` belong to other work):

```bash
tezca_job tezca-texts-clean 'python manage.py shell -c "from apps.api.storage import get_storage_backend; print(get_storage_backend().delete(\"ops-staging/state-texts.zip\"))"'
```

Keep the local folder until the result has been accepted: going back needs the archive.

## The records that show only their transitorios or clauses

The measurement of 2027-01-01 put 671 state records under «only transitorios». Read in
the index the same day, they are two groups:

- **646 show entries named in words and nothing else** («PRIMERO», «SEGUNDA»): the
  transitorios of a decree, or a few clauses of an agreement. They are in
  [`state-laws-only-transitorios.csv`](./state-laws-only-transitorios.csv); `entries` is how
  many each one shows. It is the same fault as above.
- **25 have numbered articles**, among them the Penal, Civil and Criminal Procedure Codes
  of Nuevo León and the Constitution of Colima. The whole text must not take their place: see
  «The 25 records with incomplete articles».

43 originals were read, from 21 states, 36 of them of the first group. All 36 have their text. In
those, a record shows between 0.4 % and 94 % of its document, half of them less than 15 %, and
the document holds what the record shows.

The index of February 2026 does not mark transitorios, so the loader tells the two groups
apart by the id: a number is an article, a word is not. It also leaves a law alone when the
new text lacks what the law shows today (`shows another text, left as it is`).

Steps 1 to 7 repair them, with three differences. The list and the folder in step 1:

```bash
mkdir -p ~/tezca-state-texts/only-transitorios && cut -d, -f1 docs/runbooks/state-laws-only-transitorios.csv | tail -n +2 > ~/tezca-state-texts/only-transitorios/ids.txt
```

```bash
LOCAL_LEGAL_DATA_OPS=yes poetry run python scripts/scraping/fetch_state_source_text.py --ids ~/tezca-state-texts/only-transitorios/ids.txt --out ~/tezca-state-texts/only-transitorios/out
```

The archive is built from that list and folder, and gets a name of its own,
`state-only-transitorios.zip`, here and in storage. And the
count of state laws in step 7 does not grow: these laws are in the index already. What
changes is that each one has the article `full_text` and no `PRIMERO`. `--undo` shows their
transitorios again, read from the previous file, with today's ids (`T-1`).

## The 25 records with incomplete articles

The ids: `13_nl_79910 14_nl_81470 14_nl_81471 14_nl_81959 14_nl_81960 14_nl_82002 17_nl_102807
17_nl_102808 17_nl_102836 17_nl_96094 17_nl_98739 17_nl_98763 17_nl_99769 17_nl_99885 19_6152
19_6307 19_6321 22_nl_57677 22_nl_57680 22_nl_57878 27_nl_17802 29_nl_54830 6_23728 6_44747
6_nl_77478`.

Most of them show every article number, and little of the text: the Penal Code of Nuevo León
showed 153,000 of its 672,000 characters, and its Criminal Procedure Code shows a reform note
in place of about 90 articles. Indexing their stored file again is **worse**: with the
parser before #376, 22 of them come out with all their articles as transitorios (`T-1`, `T-2`…).

All 25 originals were read and compared on 2027-01-01. 22 load with their articles, and 3 as
whole text (`13_nl_79910`, `14_nl_81470`, `14_nl_81471`: agreements and a decree whose
recitals are a third of the document). What they showed is in the new articles, but for the
reform notes of `19_6307`. In that code the articles 157, 174 and 175 have no number of their own:
the source writes «Artículo175» without a space, and their text is at the end of the article before.

Steps 1, 3, 4 and 5 repair them, with these differences:

1. The archive is built from a list with these 25 ids and nothing else. It is
   `state-incomplete-articles.zip`.
2. The command needs `--replace-articles`. Without it, it leaves them as they are. Never use
   the flag with another archive: it skips the check that protects laws with good articles.
3. **Save what they show first.** `--undo` points each law to its previous file and indexes it
   again, and that is not what they showed before (see above). The copy of their 5,502 search
   documents is in storage, `ops-staging/state-incomplete-before.json.gz`.

## Going back

Nothing is overwritten. The texts are under `state_laws/full_text/`, and next to each one
`<law_id>.previous` keeps the path its version had. The archives were removed from storage after
the loads; build and upload them again (steps 2 and 3). Then this lists what would be put back
(read-only):

```bash
tezca_job tezca-texts-undo-dry 'python manage.py load_law_texts --archive ops-staging/state-texts.zip --undo'
```

And this puts it back (**write**). The laws serve a name and no text again:

```bash
tezca_job tezca-texts-undo 'LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_texts --archive ops-staging/state-texts.zip --undo --apply'
```

Both commands take `--law-id` for a single law.

## Open items (found on the way, not done)

- **The records that stay empty** need the state gazettes or OCR.
- **Title and chapter of state and municipal laws already in the index** are those of the last
  heading. #376 corrects the parser; each law needs to be parsed and indexed again. The same is
  true of the federal laws: see [`suffixed-articles-reindex.md`](suffixed-articles-reindex.md).
- **Headings written without a space** («Artículo175») are not read as headings.
- **Ten records serve file bytes** and the loader has no text for them (see above). The new indexer no
  longer writes such a document, but the old one stays in the index until somebody
  deletes it.
- **Dates and status.** See [`state-law-dates.md`](./state-law-dates.md).
