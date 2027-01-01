# Runbook — transitory articles the parser did not read

## What was wrong

The parser took a transitory article for one only when its heading was the bare
ordinal, «PRIMERO.-». Many decrees print it another way, and the text under those
headings was dropped without a warning. Found in production on 2027-01-01, when
16 duplicate ids were removed: `lbogm` served as `T-1` … `T-9` the articles of a
2020 decree, and the eight of its own decree were missing.

| Printed | Example |
| --- | --- |
| With the word before it | «ARTÍCULO PRIMERO.-», «Artículo Segundo.» |
| In one word | «ARTICULO DECIMOQUINTO.-», «Artículo Decimoctavo.» |
| With a numeral | «Artículo 1o.-», «Artículo 13.-» (`lft`), «1º-» |
| With a colon | «Primero:» |
| With no number | `lrcdn`: «ARTICULO TRANSITORIO:», then the text |
| Section headed another way | «TRANSITORIOS:», «T R A N S I T O R I O S» |

In the last case, when it was the law's first such heading, the whole section was
served as part of the law's last article (`cpf` 434, `ladua` 203).

## What the parser does now

- A section is read in the form of its first heading. Sections headed «PRIMERO.-»
  are read as before.
- A reform decree heads its own articles the same way («ARTÍCULO PRIMERO.- Se
  reforma …»). They are left out: a section ends at the signatures, the next
  decree's title, its «Publicado en el Diario Oficial …» line, or an article whose
  new wording is only dots.
- An ordinal that lists points inside an article stays in that article.

## Measured

Both versions of the parser over 327 federal PDFs already downloaded (read with
pypdfium2; on the 80 smallest and on `lbogm`, `lagra`, `lce` and `liva` the
pipeline's own pdfplumber gives the same articles). The laws that change, one by
one, are in [`transitory-article-headings.csv`](transitory-article-headings.csv).

- The laws' own numbered articles are the same ones in all 327.
- No transitory article served before is lost. What leaves the corpus was filed
  under a wrong heading: signatures, decree titles, passages of four court rulings
  (`lopdc`, `lsint_300519`, `lfsv`, `10_270614`) and Appendix 1 of `cpf`,
  which was inside article 434 and which the code itself declares without effect.

Not measured: state and municipal laws, which go through the same parser, and 12
registry entries with no local PDF.

## Before loading a law again

Nothing changes in production until a law is loaded again. **Loading it moves
addresses**: a section that is now read takes its place in the order of decrees,
so the ones after it shift. `lbogm` `T-1` becomes `T-R2-1`, and `T-1` becomes the
first transitory article of the law itself. The `addresses_changed` column counts
them per law. Before the load:

1. Count the rows of `Annotation` and `CrossReference` that point to a `T-…`
   address of the laws to be loaded; a user's note would end up on another text.
2. Tell whoever keeps links to `T-…` addresses.

The load itself is the one in
[`suffixed-articles-reindex.md`](suffixed-articles-reindex.md): a production
write, on the owner's word.

## Run of 2027-01-01 (nine laws, on the owner's word)

The parser was live from about 20:18 UTC (`f6c98d6`). The nine laws loaded that
morning in [`registry-law-identity.md`](registry-law-identity.md) that it changes were
loaded again between 20:25 and 20:27 UTC, from the same official PDFs (same sha256).

| Law | Articles | Transitory before | Transitory after |
| --- | --- | --- | --- |
| `lacp` | 232 | 109 | 113 |
| `lagra` | 201 | 28 | 36 |
| `lbogm` | 124 | 23 | 35 |
| `lce` | 109 | 20 | 22 |
| `lgamvlv` | 107 | 82 | 90 |
| `lgismh` | 52 | 32 | 34 |
| `lie` | 47 | 138 | 139 |
| `lpi` | 330 | 55 | 76 |
| `lss` | 385 | 199 | 202 |
| Total | 1,587 | 686 | 747 |

- Before: no row of `Annotation` or `UserAlert` for the nine, and no `CrossReference`
  row with a `T-…` address.
- Jobs: `c42ba497` (`lss`, `lce`), `d421b637` (`lpi`, `lacp`, `lgismh`), `2bb712ba`
  (`lie`, `lagra`, `lgamvlv`, `lbogm`). All nine completed, grade A, indexed.
- After: every article and every transitory article the public API serves has the text
  and the number that the official PDF gives. Against the previous text, no numbered
  article changed and no transitory article was lost (job `c21a752d`).
- The previous texts are in `ops-staging/nine-before/`. To go back, put a law's file
  back in its place and index it.

`lce` still lacked one transitory article after that run; see the next section.

## `lce`, once more (2027-01-01, on the owner's word)

«Artículo Décimo Primero», under «Disposiciones Transitorias de la Ley Orgánica del
Tribunal Fiscal de la Federación» in the decree of 31 December 2000, is read since #371.
`lce` was loaded again at 21:02 UTC from the same official PDF (job `37536c7f`): 109
articles as before, and 23 transitory articles instead of 22. The new one is `T-R3-11`,
and the 14 after it moved by one decree (`T-R3-1` is now `T-R4-1`, and so on). No
`Annotation` and no `CrossReference` row pointed to a `T-…` address. What the public API
serves is the text of the PDF, article by article. The previous text is in
`ops-staging/lce-2-before/`.

## Older versions share the file of the current one

Loading a law writes `mx-fed-<id>-v2.xml`. In 75 federal laws an older version points to
that same file (job `91a6437e`), so the older version now opens the new text. Readers do not
see it: only the version in force is indexed, and the API gives no more than the file's name.

Ten of the laws of [`registry-law-identity.md`](registry-law-identity.md) are among the 75.
The text they had before is kept: `lfppi`, `lfprh`, `lgamvlv` and `lss` in
`ops-staging/xml-before/`, and `lagra`, `lbogm`, `lfce`, `lgismh`, `lmigra` and `lopjf` in
`ops-staging/registry-before/`. Before a load, copy the file of every version of the law,
not only the one in force.

## Six more laws loaded again

On 2027-01-01, on the owner's word and on the image of `f6c98d6`. No `Annotation` and no
`CrossReference` row pointed to a `T-…` address of any law.

| Law | Transitory articles before | After |
| --- | ---: | ---: |
| `ccf` | 81 | 128 |
| `ccom` | 125 | 171 |
| `lmeum` | 52 | 70 |
| `103_220321` | 44 | 51 |
| `215` (not in the table of laws: it had no local PDF) | 9 | 14 |
| `218` | 3 | 7 |

What the public API serves was compared with a local parse of each PDF: the same text in
every article and transitory article. The laws' own articles did not change.

That comparison cannot see what the parser does not read. The headings of the 17 laws of
the registry refresh were therefore read in their PDFs too, and one provision is still
missing: in `ccom`, the decree of DOF 23-01-1981 has its only transitory article on the
line of its heading, «ARTICULO TRANSITORIO.- El presente decreto entrará en vigor el día
primero de enero de 1981.» The parser does not read that form.

## Left as it was

Signatures in an older form («México, D. F., a 22 de diciembre de 1978.- …») stay
at the end of the last article of some decrees. The parser already did that (267
articles in 84 laws).
