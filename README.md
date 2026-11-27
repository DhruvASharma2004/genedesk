# GeneDesk

Look up any human gene or disease and get a plain-language summary, pulled live from public databases, plus direct links to that gene's page on every major bioinformatics platform.

**Who it's for:** students, wet-lab scientists without coding experience, and curious non-scientists who find NCBI, UCSC, Ensembl and UniProt hard to navigate.

## What it shows
- Gene identity: symbol, full name, gene type, chromosome position (GRCh38)
- What the gene does (NCBI RefSeq summary)
- What its protein does, where it works in the cell, and linked diseases (UniProt)
- Biological processes (Gene Ontology)
- One-click links to NCBI Gene, GenBank/RefSeq, UCSC Genome Browser, Ensembl, UniProt, AlphaFold, GTEx, Human Protein Atlas, ClinVar, OMIM, GeneCards and PubMed

## Search by disease
Type a disease (e.g. Alzheimer's disease) to see the 15 genes most strongly linked to it, ranked by the Open Targets association score, with links to Open Targets, ClinVar, OMIM, GWAS Catalog, ClinicalTrials.gov and PubMed. Tap any gene to open its full profile.

## How to use
Visit https://dhruvasharma2004.github.io/genedesk/ or open `index.html` in any modern browser. No install, no login, no server. Every lookup goes directly from your browser to the public APIs.

## Data sources
- [MyGene.info](https://mygene.info) (aggregates NCBI Gene, Ensembl, Gene Ontology)
- [UniProt REST API](https://rest.uniprot.org)
- [Open Targets Platform](https://platform.opentargets.org) (disease–gene associations)

GeneDesk stores no data and uses only public databases. It is not medical advice.

## Status
Early prototype. Human genes only.

## License
MIT
