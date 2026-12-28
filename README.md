# GeneDesk

**Live site:** https://dhruvasharma2004.github.io/genedesk/

| Gene search | Disease search |
|---|---|
| ![GeneDesk gene search showing TP53](images/gene-search-tp53.png) | ![GeneDesk disease search showing Alzheimer's disease](images/disease-search-alzheimers.png) |

Look up any human gene or disease and get a plain-language summary, pulled live from public databases, plus direct links to that gene's page on every major bioinformatics platform.

**Who it's for:** students, wet-lab scientists without coding experience, and curious non-scientists who find NCBI, UCSC, Ensembl and UniProt hard to navigate.

## What it shows
- Gene identity: symbol, full name, gene type, chromosome position (GRCh38)
- What the gene does (NCBI RefSeq summary)
- What its protein does, where it works in the cell, and linked diseases (UniProt)
- Where in the body the gene is switched on: whether it is made everywhere or mainly in one tissue, cell type or blood cell, with values where it favours particular ones (Human Protein Atlas)
- Biological processes (Gene Ontology)
- Plain-language explanations: jargon such as "apoptosis" or "tumor suppressor" is underlined, and tapping it shows a short definition
- Forgiving search: the official symbol, an older alias, the plain name ("insulin"), British spelling ("haemoglobin") or a stray space ("BRCA 1") all work, and a disease typed into the gene box opens the disease page instead of failing
- One-click links to NCBI Gene, GenBank/RefSeq, UCSC Genome Browser, Ensembl, UniProt, AlphaFold, GTEx, Human Protein Atlas, ClinVar, OMIM, GeneCards and PubMed

## Search by disease
Type a disease (e.g. Alzheimer's disease) to see the 15 genes most strongly linked to it, ranked by the Open Targets association score, with links to Open Targets, ClinVar, OMIM, GWAS Catalog, ClinicalTrials.gov and PubMed. Tap any gene to open its full profile.

On a disease page it also shows the features clinicians have recorded (Human
Phenotype Ontology, each tappable for its definition), narrower forms of the
condition to drill into, the condition's other names, and — on request, because
the list is large — every drug that has reached a clinical trial for it, grouped
by the furthest stage it got to.

## Tests

```
pip install playwright && python -m playwright install chromium
python3 tests/run_tests.py
```

92 behaviour checks covering search, the disease fallback, ClinVar counts,
the drug list, history, the glossary, loading states, caching, keyboard reach
mobile layout, and the home page's own claim about how many databases it links to. Every external API is mocked from `tests/fixtures`, so the
suite is offline and deterministic — it tests this site's logic, not whether
NCBI is up. They run on every push.

Among them, seven checks cover the case where more than one gene matches a
search equally well, and eleven break each database in turn and assert that the page
says so: that a failed ClinVar call explains NCBI's rate limit rather than
blaming the reader, that a missing Human Protein Atlas page is distinguished
from an unreachable one, that no card is left spinning, and that a failure
raises no uncaught exception. Every one of those messages was previously
unexercised and could have rotted silently.

## How to use
Visit https://dhruvasharma2004.github.io/genedesk/ or open `index.html` in any modern browser. No install, no login, no server. Every lookup goes directly from your browser to the public APIs.

## Feedback
Found something missing, wrong or confusing? [Open an issue](https://github.com/DhruvASharma2004/genedesk/issues/new) or use the feedback button on the site.

## Data sources
- [MyGene.info](https://mygene.info) (aggregates NCBI Gene, Ensembl, Gene Ontology)
- [UniProt REST API](https://rest.uniprot.org)
- [Open Targets Platform](https://platform.opentargets.org) (disease–gene associations)
- [Human Protein Atlas](https://www.proteinatlas.org) (tissue, cell type and blood expression)
- [Human Phenotype Ontology](https://hpo.jax.org) via Open Targets (recorded features of a condition)
- [ClinVar](https://www.ncbi.nlm.nih.gov/clinvar/) via NCBI E-utilities (counts of reported variants by what labs concluded)

Each gene page also links straight to that gene's page on up to fifteen
databases, including gnomAD (population variant frequencies), Reactome
(pathways) and IntAct (measured protein interactions). Each URL pattern was
checked in a browser against a real gene before being added, and a test pins
the patterns so a later edit cannot quietly point them somewhere that 404s.

GeneDesk stores no data and uses only public databases. It is not medical advice.

Responses are cached in memory for the life of a page load, so returning to a
gene does not re-ask every database. This matters most for NCBI, which answers
an over-rate-limit request with a header-less error page that a browser reports
as a CORS failure. A failed request is not cached, so a retry is a real retry.

The typefaces are served from this repository rather than from Google Fonts, so
visiting GeneDesk announces nothing to a third party. The only hosts the page
contacts are the five data APIs above, and a test asserts it.

## Status
Early prototype. Human genes only.

## License
MIT
