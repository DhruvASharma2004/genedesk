# Validation (27 Nov 2026)

Tested on the live site in a real browser.

## 1. Gene data vs. independent sources
GeneDesk output was compared with the Ensembl REST API (location, strand, Ensembl ID) and a UniProt search (reviewed human protein accession).

| Gene | Chromosome | Start (Mb) | Length (kb) | Strand | Ensembl ID | UniProt |
|---|---|---|---|---|---|---|
| TP53 | ✓ | ✓ 7.66 | ✓ 25.8 | ✓ | ✓ | ✓ P04637 |
| BRCA1 | ✓ | ✓ 43.04 | ✓ 126.0 | ✓ | ✓ | ✓ P38398 |
| MALAT1 (non-coding) | ✓ | ✓ 65.50 | ✓ 10.5 | ✓ | ✓ | ✓ none (correct) |
| SRY (chr Y) | ✓ | ✓ 2.79 | ✓ 0.8 | ✓ | ✓ | ✓ Q05066 |
| MT-CO1 (mitochondrial) | ✓ | ✓ | ✓ 1.5 | ✓ | ✓ | ✓ P00395 |

5/5 genes match on every field.

## 2. Tricky inputs
| Input | Result |
|---|---|
| `brca1` (lowercase) | BRCA1 ✓ |
| `p53` (alias) | TP53, with "matched p53" note ✓ |
| `HER2` (alias) | ERBB2 ✓ |
| `xyzgene123` | "No human gene found" message ✓ |
| `qwertyuiop` (disease) | "No disease found" message ✓ |

## 3. Disease search vs. well-established disease genes
Checked whether well-known causal genes appear in GeneDesk's top 15.

| Disease | Expected genes found |
|---|---|
| Breast cancer | 5/5 (BRCA1, BRCA2, PALB2, TP53, CHEK2) |
| Alzheimer's disease | 4/4 (APP, PSEN1, PSEN2, APOE) |
| Cystic fibrosis | 1/1 (CFTR, ranked #1) |
| Huntington disease | 1/1 (HTT, ranked #1) |
| Sickle cell anemia | 1/1 (HBB, ranked #1) |
| Gaucher disease | 1/1 (GBA1, ranked #1) |
| Parkinson's disease | 5/5 (LRRK2 #1, SNCA #3, PRKN #4, PINK1 #5, PARK7 #8) |
| Duchenne muscular dystrophy | 1/1 (DMD, ranked #1) |
| Marfan syndrome | 1/1 (FBN1, ranked #1) |
| Type 2 diabetes | 2/3 (TCF7L2 not in top 15) |

22/23 overall. Known limitation: rankings come from Open Targets, which weights drug and rare-variant evidence, so some common-variant GWAS genes (e.g. TCF7L2 for type 2 diabetes) rank lower. Lower-ranked genes can reflect weaker or indirect evidence.

## 4. Outbound links (TP53 and a sample disease)
| Link | Result |
|---|---|
| NCBI Gene | ✓ correct gene page |
| GenBank / RefSeq | ✓ 30 TP53 RefSeq records |
| Ensembl | ✓ (redirects to Ensembl's new gene viewer) |
| UniProt | ✓ correct entry |
| AlphaFold | ✓ (redirects to a search listing the TP53 structures) |
| GTEx | ✓ |
| Human Protein Atlas | ✓ |
| ClinVar (gene and disease) | ✓ |
| OMIM (gene entry and disease search) | ✓ |
| GeneCards | ✓ |
| PubMed (gene and disease) | ✓ |
| Open Targets | ✓ |
| GWAS Catalog | ✓ |
| ClinicalTrials.gov | ✓ |
| UCSC Genome Browser | ✓ Coordinates confirmed via the UCSC API: hg38 chr17:7,661,779–7,687,546 holds TP53 (28 RefSeq transcripts; WRAP53 overlaps it). The browser page itself shows a bot check to automated browsers. |

## 5. Layout
Phone width (375 px): no horizontal scrolling; gene list and disease cards readable.

## Fixed during validation
- Mitochondrial genes showed "position 0.01 million"; now shown in exact letters.

## 5. Where-in-the-body card (20 Dec 2026)

Checked against what the Human Protein Atlas page shows for the same gene.

| Gene | GeneDesk says | Expected |
|---|---|---|
| INS | tissues: made mainly in one tissue — pancreas 12,197 nTPM; cells: pancreatic islet cells 85,601; blood: not detected | ✓ matches HPA |
| ALB | tissues: made mainly in one tissue — liver 198,524 nTPM; cells: hepatocytes 83,726 | ✓ matches HPA |
| TP53 | made at similar levels across tissues, found in every one measured; no numbers shown | ✓ HPA reports low tissue specificity, so no tissue-specific value exists |
| MALAT1 (non-coding) | "The Human Protein Atlas has no page for this gene. It covers protein-coding genes, so many non-coding genes are missing." | ✓ HPA returns 404 for this gene |

Known limitation: HPA reports a number only where a gene favours particular tissues. For
a gene expressed evenly the card gives the words and no bars, which is the honest answer
rather than a flat chart.

GTEx was tried first and rejected: its API sends no CORS header, so a browser cannot call
it from a static site. Routing through a proxy would have meant running a server, which
GeneDesk does not do.

## 6. Accessibility audit (20 Dec 2026)

axe-core 4.x run against the home screen, a gene result (TP53) and a disease result
(Alzheimer's disease), in Chromium at 1250x1100.

| Page | Violations |
|---|---|
| Home | 0 |
| Gene result | 0 |
| Disease result | 0 |

One violation was found and fixed in this run: the gene page went from the `h1` hero
straight to the `h3` card titles, skipping a level, because the gene symbol was a `div`.
It is now the `h2` of that view, which is also what it is.

An automated audit catches roughly half of what matters. It does not replace trying the
site with a keyboard and a screen reader.

## 7. Search terms a non-scientist would actually type

Before this round, the gene search queried only `symbol:` and `alias:`, so every
one of these returned "no human gene found":

| Typed | Before | Now |
|---|---|---|
| `insulin` (gene name, not symbol) | nothing | INS |
| `haemoglobin` (British spelling) | nothing | HBZ, with HBB/HBD/HBM offered |
| `BRCA 1` (stray space) | nothing | BRCA1 |
| `p53` (alias) | TP53 | TP53 |
| `breast cancer` (a disease, typed in gene mode) | "switch to disease search" | the disease page itself |
| `xyzgene123` | error message | error message |

Three changes did it: a `name:"…"` query after the symbol/alias one, a
British→American spelling map (haemoglobin, tumour, oestrogen, anaemia,
leukaemia, …), and collapsing internal whitespace before the symbol attempt.

A plain `name:` fallback is not safe on its own: `name:"breast cancer"` matches
*prostate and breast cancer overexpressed 1* (PBOV1) and *breast cancer
anti-estrogen resistance 4* (BCAR4). Two guards were added. A name hit is kept
only when the gene's name begins with what was typed, and a multi-word term
that matches no gene symbol is checked against Open Targets' disease list
first, so `breast cancer` lands on the disease page rather than on a gene named
after it. Verified in Chromium against the live APIs, and the disease path
against a stubbed Open Targets response (the sandbox cannot reach that host).

Where more than one gene matches a name, the others appear as "Did you mean"
buttons in the identity card (`insulin` → INS, with INSR, INSL4, INSL6, IDE).

Re-checked at 390 px: no horizontal overflow, nothing clipped.

## 8. Glossary popovers from the keyboard

Each underlined term is a real `<button>`, so Tab reaches it and Enter or Space
opens its definition. Three gaps were closed: the popover now carries an id and
the open term points at it with `aria-describedby`, so a screen reader reads the
definition instead of announcing a button with no effect; `aria-expanded` starts
at `false` rather than appearing only once a term has been opened; and Escape
returns focus to the term it was opened from instead of dropping it to the body.

Checked in Chromium on the TP53 page: Enter opens, the popover is associated and
`aria-expanded` is true, Escape closes and refocuses the term, Space reopens.

## 9. The disease page

The disease page had one card (linked genes) against the gene page's seven.
Three were added, all from fields on the same Open Targets query, so the page
still makes one request: features on record (Human Phenotype Ontology), more
specific forms (ontology children, clickable), and other names (exact
synonyms).

Three things were wrong on the first pass and were fixed before committing:

- **The card was titled "Signs and symptoms".** The HPO list for Alzheimer
  disease also holds "Autosomal dominant inheritance", "Mitochondrial
  inheritance" and "Late onset", which are not symptoms. Retitled "Features on
  record", and the note now says the list can hold inheritance patterns and age
  of onset. The note also says it is what has been seen, not a checklist.
- **Printed in full, the definitions ran to 2,159 px** and swamped the page.
  Each feature is now a glossary-style term: tap the name, read the definition.
  337 px, and it reuses the gesture the rest of the site already teaches.
- **The synonym list was mostly coding-system artefacts** — `[X]Dementia in
  Alzheimer's disease`, `ALZHEIMER DIS`, `Dementia, Alzheimer Type`, and the
  same name twice but for an apostrophe. Bracketed terms, inverted forms with
  commas, `(disorder)`/`NOS` suffixes, shouted abbreviations and case-only
  duplicates are dropped; 31 entries become 12 readable ones.

A long feature name also dragged the list bullet down to its second line: a
button lays its text out as one block even when its computed display is
`inline`, so the marker aligned to the last line. `#dphen` now draws its own
bullet in a baseline-aligned flex row.

Checked in Chromium against the live Open Targets response for Alzheimer
disease, captured by curl and replayed into the page (the sandbox browser
cannot reach that host).

## 10. Back button and shareable links

The hash was written with `replaceState` and read once at load, so the site kept
no history of its own. Back left the site instead of returning to the previous
gene, and pasting a GeneDesk link into the address bar of a tab already showing
GeneDesk changed the URL without changing the page — confirmed on the live site,
where `#cystic fibrosis` left an earlier INS page on screen.

Each lookup is now a history entry, a `hashchange` listener routes, and a guard
stops the site's own `setHash` from pushing a duplicate. Checked in Chromium:
load `#TP53` → set the hash to `#BRCA1` → search CFTR → Back shows BRCA1 → Forward
shows CFTR, four history entries, no console errors.

## 11. Drugs tested for a condition

The most common question a disease page invites is "what is being tried for
this?", and Open Targets has the answer in `drugAndClinicalCandidates`. Three
things had to be settled before it could go on the page.

**It is heavy.** The field takes no pagination argument, so it returns
everything: 441 rows for Alzheimer disease, 1,032 for breast cancer, 285 KB.
Adding that to every disease page would have slowed the common case for a card
most readers never open. It now loads only when asked for.

**It is not a treatment list, and must not read as one.** Reaching a trial is
not evidence that a drug works; caffeine sits at phase 3 for Alzheimer disease,
and several approved entries are imaging agents rather than treatments. The
card says so above the button, before anything loads, and the rows are grouped
by the furthest stage reached so an approved drug is never confused with one
that failed in phase 1.

**Salt forms double the list.** Donepezil and donepezil hydrochloride, memantine
and memantine hydrochloride, galantamine and galantamine hydrobromide are one
drug to a reader. Folding by `parentMolecule` and keeping the furthest stage
either form reached takes Alzheimer disease from 441 entries to 417, and the
approved group from 24 to 21.

Names are title-cased (Open Targets shouts them) and a drug with no recorded
mechanism falls back to its type, or to "mechanism not recorded" rather than
Open Targets' literal "Unknown".

Checked in Chromium against the live response for Alzheimer disease, replayed
into the page; `.drow` styling added because the row style it first borrowed
was built for the expression bars and clipped the mechanism text. 390 px: no
overflow, name and mechanism stack.

## 12. Variants reported in a gene

Someone arriving from a ClinVar result had nowhere to land: the gene page
linked to ClinVar but said nothing about it. The page now counts the records
for the gene in three buckets — reported as disease-causing, uncertain,
reported as harmless — with the total underneath.

Getting the query right took some care. `"pathogenic"[Clinical significance]`
looks like a field filter but NCBI silently reduces it to `"pathogenic"[All
Fields]`, which also matches *likely pathogenic* and *conflicting*; the
translation stack in the response is what gives it away. The working filter is
`"clinsig pathogenic"[Properties]`, and the uncertain bucket is
`"clinsig vus"`, not `"clinsig uncertain"`, which matches nothing.

The buckets use `OR` rather than summing two counts, because 217 TP53 records
match both *pathogenic* and *likely pathogenic* and would otherwise be counted
twice: 1,240 distinct records, not 1,457.

Rate limiting shows up as a CORS error, not a 429 — over its limit NCBI returns
an error page with no `Access-Control-Allow-Origin` header, so the browser
reports a plain network failure. The four requests are spaced 350 ms apart and
each retries once after 900 ms; the failure message now says NCBI limits how
often one computer may ask and points at the ClinVar link below.

Checked in Chromium against the live API: TP53 1,240 / 992 / 1,172 of 4,072,
BRCA1 4,750 / 2,654 / 3,770 of 16,170, both matching the same queries run
directly, and OR4F5 (23 records) renders without a special case.

The wording does the work the numbers cannot: these are records and not
frequencies, a variant can appear in two rows when labs disagree, and almost
everyone carries none of the disease-causing ones.

## 13. The examples on the home page

The home page offered five examples — TP53, BRCA1, CFTR, HTT, APOE — which say
nothing at all to someone who does not already know gene symbols, and that is
the audience the site is for. Each example now says what it is (TP53 · cancer,
APOE · Alzheimer's risk), and one of them is the plain word *insulin*, to show
that the official symbol is not required. BRCA1 was dropped to keep the row
short; it is the one symbol a non-specialist is most likely to know already.

Checked at 1250 px and 390 px: no overflow, the row wraps to three lines on a
phone, and clicking the *insulin* chip resolves to INS.

## 14. How long each card takes

Measured at 390 px, time from navigation until each card is readable:

| Card | Before | After |
|---|---|---|
| Gene symbol and identity | 0.9 s | 0.9 s |
| Where in the body | 1.5 s | 1.5 s |
| What its protein does | 2.0 s | 2.0 s |
| Variants reported | **4.6 s** | **1.7–3.2 s** |

The variants card was the slowest thing on the page, and the cause was this
file's own rate-limit caution: four ClinVar requests, each awaiting the one
before, with a deliberate 350 ms gap between them. NCBI's three-a-second limit
needs the gaps, not the waiting. The three bucket requests now start 350 ms
apart but run concurrently, so the card costs one round trip plus 700 ms rather
than four round trips plus a second of sleeping. Request count is unchanged, and
so is the spacing NCBI sees.

Counted on the gene page: nine external requests in all — four to ClinVar, two
for fonts, one each to MyGene, UniProt and the Human Protein Atlas.

axe-core reports 0 violations on the home and gene views after everything added
in sections 9 to 13. The disease view could not be audited here: the sandbox
browser cannot reach Open Targets, so the page never renders and the audit
passes vacuously. It needs checking against the live site.

## 15. Walking the live site as a first-time visitor

Two findings, one fixed here.

**The gene page was a dead end for diseases.** The disease page tells you to
tap a gene to see its profile, and that works; the gene page listed its linked
diseases as plain text. The two halves of the site only joined up in one
direction. Each linked disease is now a button that opens the disease page.
UniProt writes these as "Hyperproinsulinemia (HPRI)", and the bracketed
abbreviation is not what Open Targets indexes, so it is stripped from the
lookup while staying on the label.

Making those buttons `.term` reused the glossary class and therefore the
glossary click handler, which threw `Cannot read properties of undefined` on
`dataset.key` for a button with no definition attached. Caught in the browser
before committing. They now have their own `.dlink` class, and the glossary
handler ignores any `.term` with no definition rather than throwing.

**The search box sits below the fold on a narrow screen.** At 606 px (Chrome's
narrowest window) the hero canvas fills the top of the viewport and the search
field — the whole point of the page — is not visible until you scroll. Not
fixed: the hero is a deliberate design choice and shrinking it on small screens
is the owner's call, not a bug to quietly patch.

Checked after the change at 390 px: no overflow, tapping a disease opens the
disease page, Back returns to the gene, the glossary popovers still work, and
no console errors.

## 16. A test suite, and proof that it fails

Everything above this line was checked by hand, once, by driving a browser and
writing down what happened. That catches a bug the day it is made and nothing
after. `tests/run_tests.py` now makes 24 checks over search, the disease
fallback, ClinVar counts, linked diseases, history, the glossary, expression
and mobile layout.

Every external API is mocked from `tests/fixtures`. That is deliberate rather
than lazy: a live suite would test whether NCBI is up, and ClinVar in
particular answers a burst with a header-less error page that a browser reports
as a CORS failure, so live tests would fail intermittently for reasons that have
nothing to do with this code. An unmocked request fails the run rather than
passing silently, so a new API call cannot slip in untested.

A suite that has never failed is not evidence of anything, so two real
regressions were reintroduced and the suite was run against them: removing the
`name:` query that makes "insulin" work, and reverting the history fix to
`replaceState`. Six checks failed, 18 of 24 passed, and restoring both files
returned it to 24 of 24. The suite catches the two bugs this project actually
had.

## 17. Loading states, and eleven more checks

"Counting…" in flat grey read as a finished answer rather than work in
progress, which is why the variants card looked stuck for its two or three
seconds. Every loading placeholder now says what it is doing in full
("Counting variants in ClinVar…", "Reading the protein entry…", "Measuring
tissue activity…"), carries `aria-busy` so a screen reader is told the card is
still filling, and breathes slowly — suppressed under
`prefers-reduced-motion`.

`aria-busy` has to be cleared on every path out, including the error and
not-found ones, or a screen reader is left waiting for a card that already
finished. That is the kind of thing nobody notices by looking, so it is tested
rather than trusted.

The suite went from 24 checks to 35, covering the drug list on the disease page
(loaded only on request, salt forms folded, stages grouped, names title-cased),
the loading states, and keyboard reach of the example chips. The drug list
needed a click rather than a page load, which is why it had no coverage before.

Checked by breaking two more things on purpose: dropping `done(box)` so
`aria-busy` is never cleared, and disabling the `parentMolecule` fold so
Donepezil and Donepezil Hydrochloride both appear. Three checks failed, 32 of
35 passed, and restoring the file returned it to 35.

## 18. The search box on a phone's first screen

On a phone the hero pushed the headline down by 52% of the viewport so the
sphere could show above it, which put the search field — the point of the page —
below the fold. Measured before the change: not visible on arrival at 390×844,
360×740 or 375×667.

The first attempt simply shrank and lifted the sphere by fixed fractions of the
height. That cleared the fold and put the sphere behind the navigation:
"GitHub" was printed across it on every phone, a legibility regression caught
only by looking at a screenshot, since every number checked was fine.

What fixed it properly:

- **One geometry, shared.** The drawing code measures where the nav ends and
  hangs the sphere just below it, then publishes the sphere's bottom edge as a
  CSS variable. The headline starts 8 px below that. The two cannot drift
  apart, because the layout reads the drawing's own number rather than a
  parallel guess at it.
- **The nav stays on one row.** Below 480 px it had been wrapping onto a second
  line, 40 px taller.
- **On short phones only** (narrow and under 760 px tall), the decorative
  eyebrow line is hidden and the sphere also shrinks with the height.

Nothing changes above 900 px wide: the laptop view is untouched.

| Screen | Search box bottom / viewport | On arrival |
| --- | --- | --- |
| iPhone 14, 390×844 | 737 / 844 | visible |
| Android, 360×800 | 754 / 800 | visible |
| Small Android, 360×740 | 578 / 740 | visible |
| iPhone SE, 375×667 | 567 / 667 | visible, with the button and the first example chips |
| iPhone Plus, 414×896 | 681 / 896 | visible |
| Laptop, 1280×800 | 607 / 800 | visible, unchanged |

Phones in landscape (around 800×400) still need a scroll: a headline and a
search box do not fit in 400 px, and shrinking the type to force it would hurt
every other size.

Two older defects in the same strip were fixed alongside. The brand link read
"←DHRUVASYSTEM" because it is `inline-flex`, which discards the spaces between
its parts; it now has an explicit gap. And on 360 px screens the two mode
buttons wrapped to two lines each.

The suite gained ten checks (45 in all): at three phone sizes, the search box is
on screen without scrolling, the nav is one row, and the headline starts below
the sphere, which starts below the nav. Putting the old 52vh padding back fails
all three fold checks; restoring the change returns the suite to 45 of 45.

**CI caught a margin that was too thin.** The first version of this change
passed all 45 checks here and failed one in CI: the iPhone SE fold check. The
search box had cleared the bottom edge by 11 px on this machine, and the CI
runner's fallback fonts wrap the intro a little longer. Real phones vary the
same way, so the fix was more room rather than a looser test. On short phones
only, the headline drops to 44 px (it now sets on two lines rather than three)
and the intro to 16 px. That left 100 px to spare on the iPhone SE and 162 px
on the small Android.

It also exposed a bug in the first version: the rule meant to tighten the gap
under the intro never applied, because a later rule in the stylesheet set the
same margin and won on source order. The short-phone rules now sit at the end of
the stylesheet, with a comment saying why.
