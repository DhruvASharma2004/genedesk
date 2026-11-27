# Validation (27 Nov 2026)

Tested on the live site in a real browser.

## 1. Gene data vs. independent sources
GeneDesk output was compared with the Ensembl REST API (location, strand, Ensembl ID) and a UniProt search (reviewed human protein accession).

| Gene | Chromosome | Start (Mb) | Length (kb) | Strand | Ensembl ID | UniProt |
|---|---|---|---|---|---|---|
| TP53 | ✓ | ✓ 7.66 | ✓ 25.8 | ✓ | ✓ | ✓ P04637 |
| BRCA1 | ✓ | ✓ 43.04 | ✓ 126.0 | ✓ | ✓ | ✓ P38398 |
| APC | ✓ | ✓ 112.71 | ✓ 138.8 | ✓ | ✓ | ✓ P25054 |
| CERS2 | ✓ | ✓ 150.96 | ✓ 18.3 | ✓ | ✓ | ✓ Q96G23 |
| PKP2 | ✓ | ✓ 32.79 | ✓ 106.1 | ✓ | ✓ | ✓ Q99959 |
| SPTLC1 | ✓ | ✓ 92.00 | ✓ 115.4 | ✓ | ✓ | ✓ O15269 |
| MALAT1 (non-coding) | ✓ | ✓ 65.50 | ✓ 10.5 | ✓ | ✓ | ✓ none (correct) |
| SRY (chr Y) | ✓ | ✓ 2.79 | ✓ 0.8 | ✓ | ✓ | ✓ Q05066 |
| MT-CO1 (mitochondrial) | ✓ | ✓ | ✓ 1.5 | ✓ | ✓ | ✓ P00395 |

9/9 genes match on every field.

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
| Colorectal cancer | 5/5 (APC, MLH1, MSH2, MSH6, PMS2) |
| Arrhythmogenic cardiomyopathy | 5/5 (PKP2, DSP, DSG2, DSC2, JUP) |
| Breast cancer | 5/5 (BRCA1, BRCA2, PALB2, TP53, CHEK2) |
| Alzheimer's disease | 4/4 (APP, PSEN1, PSEN2, APOE) |
| Cystic fibrosis | 1/1 (CFTR, ranked #1) |
| Huntington disease | 1/1 (HTT, ranked #1) |
| Sickle cell anemia | 1/1 (HBB, ranked #1) |
| Gaucher disease | 1/1 (GBA1, ranked #1) |
| Type 2 diabetes | 2/3 (TCF7L2 not in top 15) |

25/26 overall. Known limitation: rankings come from Open Targets, which weights drug and rare-variant evidence, so some common-variant GWAS genes (e.g. TCF7L2 for type 2 diabetes) rank lower. Lower-ranked genes can reflect weaker or indirect evidence.

## 4. Outbound links (TP53 and colorectal cancer)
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
| ClinicalTrials.gov | ✓ 10,441 studies |
| UCSC Genome Browser | ✓ Coordinates confirmed via the UCSC API: hg38 chr17:7,661,779–7,687,546 holds TP53 (28 RefSeq transcripts; WRAP53 overlaps it). The browser page itself shows a bot check to automated browsers. |

## 5. Layout
Phone width (375 px): no horizontal scrolling; gene list and disease cards readable.

## Fixed during validation
- Mitochondrial genes showed "position 0.01 million"; now shown in exact letters.
