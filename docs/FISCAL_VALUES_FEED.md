# Fiscal Values Feed

> **Correction prepared 2026-10-07 — production repair not yet verified.** The
> September publication below incorrectly reused the 2025 employment-subsidy
> rule for 2026. [DOF 31-12-2025, decree 5777649](https://dof.gob.mx/nota_detalle.php?codigo=5777649&fecha=31/12/2025)
> sets an income ceiling of 11,492.66 and a monthly-UMA factor of 15.59% for
> January 2026, then 15.02%. Derived monthly amounts: 536.21 and 535.65.
> The corrected publisher preserves 2025 values. It refuses obsolete published
> 2026 rows until an operator explicitly selects the correction, preserving
> the entire prior row in its audit notes. See the dated correction appended
> to [the publication record](fiscal/2026-publicacion-dof.md).

Tezca is the MADFAM ecosystem's Mexican-law oracle. Until now it served law
*text*; this feed makes it serve law-derived *values* — so consumers
(`symbiosis-hcm` first, `karafiel` second) never re-implement fiscal-value
lookup or hardcode a UMA in a default argument.

**Base path:** `/api/v1/fiscal/`
**Auth:** API key (`X-API-Key`) or Janua JWT, with the `read` scope — the same
key scheme as `/changelog/` and `/bulk/articles/`. Usage is recorded in
`APIUsageLog` by the global usage-logging middleware.

---

## The honesty contract

This feed's defining property is that **it states how well it knows each
number**. Every row carries a `provenance`:

| `provenance` | `is_verified` | Meaning |
|---|---|---|
| `published` | `true` | Transcribed from the cited DOF publication. Safe to cite. |
| `seed-unverified` | `false` | A well-known published figure, entered so the feed is useful on day one, **not verified against a DOF document by Tezca**. |
| `operator` | `false` | Entered by a staff operator via the admin, e.g. between a DOF publication and the ingestion run. |

Consumers **must not** present a value whose provenance is not `published` as
a compliance assertion. Tezca states what it knows and how well; the caller
decides what to assert. Every response repeats this as a `disclaimer` field.

### Status

The seed (2026-08-22) entered every row as `seed-unverified`: Tezca's law
corpus carries law text, not fiscal values — there is no UMA figure, no
CONASAMI resolution and no LISR Art. 96 bracket table anywhere under `data/`.
So no seed could be derived from the corpus, and none claimed to be.

**2026 has since been verified against the DOF** (2026-09-05) and published.
See [`fiscal/2026-publicacion-dof.md`](fiscal/2026-publicacion-dof.md) for the
full table, the pending items and the operator's deploy record.

**The 2025 ISR tables were verified on the same date and turned out to be
WRONG** — six of the eleven monthly fixed fees, plus a repealed subsidio table
and a missing annual tarifa. See
[`fiscal/2025-errata-isr-dof.md`](fiscal/2025-errata-isr-dof.md). The seed had
always declared itself unverified, which is why that was a finding and not an
incident; the upstream source of the error is
`symbiosis-hcm/packages/mx-payroll/mx_payroll/isr.py`.

**Both years are live in production.** The operator ran the two publish
commands on 2026-09-05 at ~17:45 CDMX against the `tezca-api` pod: 2026 wrote 6
new rows and 2025 wrote 4, each reporting 0 rows left intact — that is, neither
run found an already-`published` row it had to respect. The rows below marked
**`published`** are what the production feed serves today. What is *not* listed
as published below is still genuinely missing, and `all_published` is `false`
for both years accordingly.

| Dataset | Coverage | Provenance |
|---|---|---|
| UMA | 2016–2025 | `seed-unverified` |
| UMA | **2026** (117.31 / 3,566.22 / 42,794.64) | **`published`**, DOF 09-01-2026 codigo 5778072 |
| Salario mínimo | 2016–2025 general; 2019–2025 ZLFN | `seed-unverified` |
| Salario mínimo | **2026** general 315.04 · ZLFN 440.87 | **`published`**, DOF 09-12-2025 codigo 5775534 |
| `isr_monthly` | **2025** (11 tramos, 6 cuotas corregidas) | **`published`**, DOF 30-12-2024 codigo 5746354 |
| `isr_monthly` | **2026** (11 tramos) | **`published`**, DOF 28-12-2025 codigo 5777219 |
| `isr_annual` | **2025** (11 tramos) | **`published`**, DOF 30-12-2024 codigo 5746354 |
| `subsidio_monthly` | — | **retirada**: derogada por el decreto DOF 01-05-2024 |
| `subsidio_rule` | **2025**, two vigencias (474.95 / 474.65) | **`published`**, DOF 31-12-2024 codigo 5746529 |
| `subsidio_rule` | **2026**, two vigencias (474.65 / 492.14) | **`published`**, DOF 31-12-2024 codigo 5746529 |
| `imss_rates` | **2026** (9 conceptos + tope; employer CEV by SBC band, 3.150 % … 7.513 %) | **`published`** when `publish_fiscal_values_2026` runs; CEV from DOF 16-12-2020 codigo 5607729, Trans. 2° (`fiscal_cuotas_2026.py`) |
| UDI (`/fiscal/udi/`) | 2026-11-11 to 2027-01-10, one row per day (61 rows) | **`published`** when `publish_fiscal_referencias` runs, DOF 10-11-2026 codigo 5803350, DOF 25-11-2026 codigo 5805263, DOF 10-12-2026 codigo 5807260 and DOF 24-12-2026 codigo 5808933 |
| Retención sobre intereses (`/fiscal/retencion-intereses/`) | **2026** 0.90 % · **2027** 0.68 % | **`published`** by the same command, DOF 07-11-2025 codigo 5772357 and DOF 13-11-2026 codigo 5803757 |
| ISN (`/fiscal/isn/`) | MOR 2.5 % (2025), MOR 3.0 % (from 2026-01-01), CMX 4 % (from 2025-01-01) | **`published`** by the same command; citation = the state gazette, not the DOF |

Still absent for 2026, because no primary source was read for them: the annual
Art. 152 tarifa (the verification captured only its two extreme rows, not the
intermediate ones) and the 61 salarios mínimos profesionales. For 2025:
`imss_rates`, plus the 7/10/15-day and
Art. 106 tarifas. They return `null` — absent, never substituted — so
`all_published` is `false` for both years even though what is there is verified.
The 2025 and 2026 UMA/salario-mínimo scalars listed as `seed-unverified` above
stayed that way; publishing the ISR work did not touch them.

One caveat outlives the publication: both years were read from the **text**
served by the DOF's endpoints, not from the facsimile PDF of the morning
edition. Cross-checking against that PDF is still pending and is what a formal
seal would require.

**Never reuse one year's ISR table for another.** The 2026 lane assumed
2025 ≡ 2026; reading the RMF 2025 disproved it (the 2026 figures have zero
occurrences in that text). The rates match across years; the brackets do not.

[`fiscal/README.md`](fiscal/README.md) indexes both verification lanes, lists
every gap in one place, and carries the transferable method for reading the DOF
(which endpoints work for old dates, the apartado-C trap, why one year's tarifa
must never be reused for another).

### Coherence gate

`apps/api/fiscal_coherence.py` checks that every seeded or published ISR
tarifa — monthly or annual, any year — satisfies the progressive-tariff
identity `fixed_fee[n] == fixed_fee[n-1] + rate[n-1] × (lower[n] − lower[n-1])`
within two centavos. It is falsifiable without consulting the DOF and would
have caught four of the six 2025 errors on its own. Tarifas are discovered by
reflection over `apps.api.fiscal_*`, so a future year is covered the day it is
added.

---

## Endpoints

### `GET /fiscal/uma/`

Unidad de Medida y Actualización — daily, monthly and annual, per year. Set by
INEGI, DOF-published each January, in force from 1 February (LFVUMA).

> **UMA is not the minimum wage.** LFVUMA Art. 4 (DOF 27-01-2016) severed them:
> obligations, fines and caps are denominated in UMA; wages in salario mínimo.
> They are separate endpoints on purpose.

| Query param | Meaning |
|---|---|
| `on=YYYY-MM-DD` | **Primary query shape** — the value in force on that date |
| `year=YYYY` | Filter to one fiscal year |

```bash
curl -H "X-API-Key: tzk_..." \
  "https://api.tezca.mx/api/v1/fiscal/uma/?on=2025-06-15"
```

```json
{
  "count": 1,
  "on": "2025-06-15",
  "value": "113.1400",
  "year": 2025,
  "effective_date": "2025-02-01",
  "provenance": "seed-unverified",
  "results": [
    {
      "year": 2025,
      "value": "113.1400",
      "daily_value": "113.1400",
      "monthly_value": "3439.4600",
      "annual_value": "41273.5200",
      "unit": "MXN/day",
      "vigencia_from": "2025-02-01",
      "vigencia_to": "2026-01-31",
      "in_force": false,
      "provenance": "seed-unverified",
      "is_verified": false,
      "source_citation": "INEGI, valor de la UMA 2025 (DOF, enero 2025); LFVUMA Art. 4",
      "dof_date": null
    }
  ],
  "disclaimer": "..."
}
```

When `?on=` is given, the flat top-level `value` / `year` / `effective_date`
keys mirror what `symbiosis-hcm`'s `TezcaFiscalClient.get_uma_for_date()`
reads, so the client needs no reshaping.

### `GET /fiscal/uma/current/`

The UMA in force today, as a single object with the same flat keys
(`TezcaFiscalClient.get_current_uma()`).

**Returns 404 when no row covers today.** This is deliberate: a consumer must
never silently fall back to a stale hardcoded UMA. A 404 here means an
operator has to publish the current value — which is a loud, fixable problem,
unlike a silently wrong IMSS cap.

### `GET /fiscal/minimos/`

Salario mínimo general and Zona Libre de la Frontera Norte, per CONASAMI
resolutions published in the DOF, in force each 1 January.

| Query param | Meaning |
|---|---|
| `on=YYYY-MM-DD` | Value(s) in force on that date |
| `year=YYYY` | Filter to one year |
| `zone=general\|zlfn` | Filter to one zone |

### `GET /fiscal/tables/`

Structured tables that do not reduce to a scalar.

| `kind` | Contents | Legal basis |
|---|---|---|
| `isr_monthly` | Retention brackets: `lower`, `upper`, `fixed_fee`, `rate` | LISR Art. 96 |
| `isr_annual` | Annual tarifa, same bracket shape | LISR Art. 152 |
| `subsidio_monthly` | `lower`, `upper`, `subsidio` — the pre-2025 bracket table | Decreto de subsidio al empleo |
| `subsidio_rule` | `rate_of_uma`, `uma_monthly`, `monthly_amount`, `income_cap`, `days_divisor`, `formula` | Decreto DOF 01-05-2024 (mod. 31-12-2024) |
| `imss_rates` | Cuotas obrero-patronales, one row per `concepto`: `patron`, `trabajador` (decimal fractions of `base`), `base` (`uma_diaria` / `sbc` / `sbc_excedente` with `umbral`), its own `articulo`/`fuente`/`provenance`. `cesantia_vejez` carries `bandas_patron`: `{texto, desde, hasta: {veces, unidad: uma\|salario_minimo}, tasa_patron}`, `hasta: null` = open-ended. How to treat an SBC between two printed limits is the consumer's declared rule. Riesgo de trabajo is per employer and is not published | LSS 25, 28, 106, 107, 147, 168, 211, 212; LINFONAVIT 29 II |
| `isn_rates` | Always `null`: ISN lives in `GET /fiscal/isn/` | — |

A bracket's `upper` is `null` in the top (open-ended) row. Filter with
`?kind=`, `?year=` or `?on=`.

> **`subsidio_rule` is not a bracket table.** The DOF 01-05-2024 decreto
> replaced the subsidio's rate table with a single amount — 13.8 % of the
> monthly UMA, payable while the ingreso base does not exceed a fixed cap — so
> it gets its own `kind` instead of being flattened into fake brackets. A
> consumer that only knows `subsidio_monthly` sees no row for such a year and
> fails closed, which is correct: it must not apply repealed brackets. Because
> the amount derives from the UMA, and the UMA changes on 1 February, a year
> holds **more than one `subsidio_rule` vigencia** — use `?on=` to pin a day.

### `GET /fiscal/isn/`

State payroll tax (impuesto sobre nóminas), one row per (entidad, vigencia)
(`ImpuestoNominaEstatal`). `value` is the rate in percent, as the law writes it;
`tasa` is the same figure as a decimal fraction. Each row cites its state
gazette in `source_citation` / `publicacion_fecha` (`dof_*` stay empty).

| Param | Effect |
|---|---|
| `entidad=MOR` | ISO 3166-2:MX key (= SAT `c_Estado`); invalid → 400 |
| `on=YYYY-MM-DD` | The rate in force that day; with `entidad`, flat keys `value`/`tasa`/`effective_date`/`provenance` too |
| `year=YYYY` | Every rate in force on some day of that year |

An entidad with no row in force is `count: 0`: not published, never
substituted by another entidad or year. Only the states whose law was read are
published (MOR, CMX).

### `GET /fiscal/tables/<year>/`

Every table for one fiscal year, grouped under the field names
`symbiosis-hcm`'s `TezcaFiscalClient.get_fiscal_tables(year)` consumes:

```json
{
  "year": 2025,
  "isr_brackets": [ ... ],
  "subsidio": [ ... ],
  "imss_rates": null,
  "isn_rates": null,
  "tables": { "isr_monthly": { ...with provenance... } },
  "provenance_summary": { "isr_monthly": "seed-unverified" },
  "all_published": false,
  "disclaimer": "..."
}
```

`all_published` is the single boolean a consumer can gate on before treating a
year's tables as citable. A kind with no row for that year is `null` — absent,
never substituted from another year. A year with no tables at all returns 404.

This endpoint also accepts **`?on=YYYY-MM-DD`**. Without it, a kind holding
several vigencias in one year (the UMA-derived `subsidio_rule` does) reports
its **latest** period at the top level and lists the earlier ones under
`superseded_within_year`. With `?on=`, you get exactly the row in force that
day. Pass `?on=` whenever the figure feeds a dated calculation.

### `GET /fiscal/udi/`

The value in pesos of one Unidad de Inversión, per day, as Banco de México
publishes it in the DOF. One row per day; `value` carries the six decimals of
the notice.

| Query | Meaning |
|---|---|
| `?on=YYYY-MM-DD` | The value for that day. A day with no row returns `count: 0`; it is **not** filled with the previous value. |
| `?from=YYYY-MM-DD&to=YYYY-MM-DD` | A range, inclusive, at most 366 days. Both or neither. |
| *(none)* | The 31 most recent days on file. |

`GET /fiscal/udi/current/` returns today's row, or **404** with
`latest_on_file` when today has none. That is deliberate: a limit stated in
UDIS (deposit-protection limits, disclosure thresholds) must not be converted
with another day's value without the caller knowing. Tezca serves the unit;
the conversion, and the date it was done with, belong to the consumer.

Banco de México publishes the values twice a month, ahead of the days they
cover (the 11th to the 25th, then the 26th to the 10th). Each notice is added
to `apps/api/fiscal_dof_referencias.py` with its `codigo`.

### `GET /fiscal/retencion-intereses/`

The yearly rate of ISR withholding on the capital that gives rise to interest
(LISR arts. 54 and 135), set each year by the Ley de Ingresos de la
Federación. One row per fiscal year; `?year=YYYY` narrows to one.

`value` is the rate in percent as the law writes it (`"0.9000"`); `tasa` is
the same figure as a decimal fraction (`"0.009000"`). A year whose Ley de
Ingresos is not published has **no row**: a consumer must refuse to compute
that year rather than carry the previous rate forward.

### Provenance fields

Every row in every response carries:

| Field | Meaning |
|---|---|
| `provenance` / `is_verified` | The honesty contract above |
| `dof_date` | Publication date in the DOF |
| `dof_codigo` | The DOF `nota_detalle` identifier, e.g. `"5778072"` |
| `source_url` | The resolved `nota_detalle` URL |
| `source_citation` | Human-readable citation |
| `notes` | Caveats — including anything the row deliberately does not assert |

`dof_codigo` with `dof_date` resolves to exactly one document:
`https://dof.gob.mx/nota_detalle.php?codigo=<codigo>&fecha=<dd/mm/yyyy>`. It is
the same identity discipline `apps.scraper` applies to pinned corpus documents:
an opaque codigo can resolve to the wrong instrument, so it is pinned together
with its date. Empty when a row is not tied to a single DOF publication.

---

## Data model

Four models in `apps/api/fiscal_models.py`: `UMAValue`, `MinimumWage`,
`TipoDeCambio`, `FiscalTable`. All share the same provenance and vigencia
shape.

**Append-only.** A value is never edited in place once published; a correction
is a new row with a later `vigencia_from`. `vigencia_from` / `vigencia_to`
(inclusive; `null` = still in force) make "what was the UMA on 2019-03-04"
answerable forever. The admin refuses to delete a `published` row — an
operator retracting one closes its `vigencia_to` instead of erasing history.

## Operator workflow

Staff CRUD lives in the Django admin at `/admin/` (gated to `is_staff`):

1. Read the DOF publication.
2. Create the row (or edit the `seed-unverified` one), filling
   `source_citation`, `source_url` and `dof_date`.
3. Set `provenance` to `published`.
4. Close the previous row's `vigencia_to` to the day before the new one starts.

To publish the UDI notices and the interest withholding rates transcribed in
`apps/api/fiscal_dof_referencias.py`:

```bash
python manage.py publish_fiscal_referencias --dry-run    # report only
LOCAL_DB=yes python manage.py publish_fiscal_referencias # write
```

It is idempotent. A row already on file with a **different** value stops the
command without writing anything: neither source corrects silently, so a
difference is a transcription error on one side and a person decides.

To load the initial seed:

```bash
python manage.py seed_fiscal_values --dry-run    # report only
LOCAL_DB=yes python manage.py seed_fiscal_values # write
```

The command is idempotent and, per AGENTS.md, refuses to write without the
`LOCAL_DB=yes` guard.

Both DOF publication commands below **have already been run against production**
(2026-09-05, ~17:45 CDMX). They are idempotent, so the recipes stand for any
other environment — a fresh database, staging, or a local checkout.

To publish the DOF-verified 2026 values (see
[`fiscal/2026-publicacion-dof.md`](fiscal/2026-publicacion-dof.md)):

```bash
python manage.py publish_fiscal_values_2026 --dry-run    # report only
LOCAL_DB=yes python manage.py publish_fiscal_values_2026 # write
```

It writes `published` rows with their `dof_codigo`, promotes the matching
`seed-unverified` rows rather than duplicating them, closes the prior year's
vigencia, and **never touches a row that is already `published`** — an
operator's hand correction is respected.

In production it reported `6 filas nuevas, 0 promovidas… Intactas: 0`. The six
are the UMA, the two salarios mínimos, the ISR tarifa and the two
`subsidio_rule` vigencias; the two 2025 vigencia closures the doc also describes
are edits to existing rows, not new ones.

To publish the DOF-verified 2025 correction (see
[`fiscal/2025-errata-isr-dof.md`](fiscal/2025-errata-isr-dof.md)):

```bash
python manage.py publish_fiscal_values_2025 --dry-run    # report only
LOCAL_DB=yes python manage.py publish_fiscal_values_2025 # write
```

Same discipline, plus one thing the 2026 command never has to do: it **retires**
the repealed `subsidio_monthly` bracket table from an already-seeded database.
That row is not history worth preserving — it was never in force during 2025,
it is a mistranscription — so it is deleted rather than vigencia-closed. If an
operator promoted it to `published` by hand, the command leaves it alone and
says so. No migration is required: both `isr_annual` and `subsidio_rule` already
exist in the model.

In production it reported `4 filas nuevas, 0 promovidas, 0 retiradas por
derogación… Intactas: 0`. The zero retirements mean the production database had
never been seeded with the repealed bracket table in the first place — there was
nothing to delete, not a deletion that failed.

## Provenance of this feed's existence

Built per gate **G1** of
`internal-devops/docs/strategy/2026-08-22-symbiosis-hcm-benchmarking-scoping.md`,
which recorded that `symbiosis-hcm` calls `/api/v1/fiscal/uma/current/`,
`/fiscal/uma/` and `/fiscal/tables/{year}/` against a Tezca URLconf that had no
`fiscal/` routes at all — so every UMA-dependent number in that product came
from a hardcoded 2025 default. The owner's resolution was that Tezca builds the
feed, because it serves the whole ecosystem rather than one consumer.
