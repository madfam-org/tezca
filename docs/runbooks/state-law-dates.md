# Runbook — the real dates of the state laws

Every state and municipal law was ingested without a date and got 2023-01-01, because
`LawVersion.publication_date` cannot be empty. Measured on 2027-01-02: 29,802 state and 208
municipal versions, one per law, and no federal one. The site printed it as the day of
publication, and the date filters of the search believed it: «agua», last five years, gave
5,545 laws, of which 53 have a known date in those years.

Two parts:

1. **The filler is never shown** (`apps/api/law_dates.py`). It takes effect with the deploy
   and writes nothing. The API, the exports and the webhooks send no date; the date filters
   leave these laws out; sorted by date, they go last. The ingest commands no longer add a
   version with the filler to a law that has a date.
2. **The real dates are loaded** (`manage.py load_law_dates`). This one **writes** to Postgres
   and Elasticsearch. Run it only on the owner's explicit word.

## What there is to load

The collector of [`state-laws-without-text.md`](./state-laws-without-text.md) keeps, in
`manifest.jsonl`, the date and the status that the page of each law prints in the national
catalogue (OJN). On 2027-01-02 it had 10,949 laws:

| | Laws |
| --- | --- |
| With a usable date, from 1891 to 2026 | 10,870 |
| «00 de de 0000», or a year such as 0102 | 79 |
| «Abrogado» | 503 |

Where the head of the text prints a gazette date, 746 of 960 are the same day. The others
that were read quote an earlier document, not their own publication.

«Vigente» is not stored. The catalogue is not kept up to date, and Tezca would be stating
that a law is in force.

The other state laws, about 19,000, and the municipal ones have not been collected. They show
no date until they are.

## Steps

**State on 2027-01-02:** steps 1 and 2 are done, and the dry run gave the expected numbers. The
owner approved steps 3 and 4; they run after the repair of the state laws in
[`suffixed-articles-reindex.md`](./suffixed-articles-reindex.md). When step 5 is right, delete
the two manifests from `ops-staging/`.

No other load or indexing job may be running (`enclii jobs list --project tezca`). `tezca_job`
is defined in [`state-laws-without-text.md`](./state-laws-without-text.md), and so is the way
to upload a file to `ops-staging/`.

1. Upload the two manifests as `ops-staging/state-laws.jsonl` and
   `ops-staging/state-laws-transitorios.jsonl`.
2. Dry run (read-only):

   ```bash
   tezca_job tezca-dates-dry 'python manage.py load_law_dates --manifest ops-staging/state-laws.jsonl --manifest ops-staging/state-laws-transitorios.jsonl'
   ```

   Expect 10,870 with their date, 79 without one and 503 marked as repealed. Stop if it
   says otherwise.
3. **Write** 250 laws, and look at three of them on the site:

   ```bash
   tezca_job tezca-dates-250 'LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_dates --manifest ops-staging/state-laws.jsonl --limit 250 --apply'
   ```
4. **Write** the rest:

   ```bash
   tezca_job tezca-dates 'LOCAL_LEGAL_DATA_OPS=yes python manage.py load_law_dates --manifest ops-staging/state-laws.jsonl --manifest ops-staging/state-laws-transitorios.jsonl --apply'
   ```
5. Check: the dry run of step 2 now finds only the 79 without a date. `11_38950` shows
   24 January 1960 and «abrogada». The search with the status «Abrogada» finds state laws.

If a job stops, run it again: a law that has its date is skipped. Before the load every one of
these laws has the filler and the status «unknown», so there is nothing to back up.
