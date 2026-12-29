#!/usr/bin/env python3
"""Behaviour tests for GeneDesk.

Every external API is mocked from tests/fixtures, so the suite is offline,
deterministic, and tests this site's own logic rather than whether NCBI is up.
That matters for ClinVar in particular: over its rate limit NCBI answers with a
page that carries no CORS header, so a live test would fail intermittently for
reasons that have nothing to do with the code.

    python3 tests/run_tests.py            # headless, prints a summary
    python3 tests/run_tests.py -v         # also prints each passing check
"""
import collections
import json
import urllib.parse
import pathlib
import re
import sys
import threading
import time
import functools
import http.server
import socketserver

from playwright.sync_api import sync_playwright

ROOT = pathlib.Path(__file__).resolve().parent.parent
FIX = ROOT / "tests" / "fixtures"
VERBOSE = "-v" in sys.argv

failures = []
checks = 0


def check(label, got, want):
    global checks
    checks += 1
    ok = want(got) if callable(want) else got == want
    if ok:
        if VERBOSE:
            print(f"  pass  {label}")
    else:
        print(f"  FAIL  {label}\n          got: {got!r}")
        failures.append(label)


def fixture(name):
    return (FIX / name).read_text()


# Set to a number of seconds to make ClinVar answer slowly, so the loading
# state is observable rather than a race.
SLOW_CLINVAR = 0.0

# Hosts to fail, for the failure-path checks. The page carries a written
# message for every API it calls; without these, none of those messages is
# ever executed and they could rot unnoticed.
FAIL_HOSTS = set()
# Hosts to answer with an HTTP error rather than a dropped connection.
STATUS_HOSTS = {}
# Every outbound request the page makes, counted by host, so the cache can be
# shown to prevent a second one rather than merely claimed to.
REQUESTS = collections.Counter()


# ---------------------------------------------------------------- mock router
def route_all(route):
    """Answer every external request from a fixture, by what was asked for."""
    url = route.request.url
    body = None
    REQUESTS[urllib.parse.urlsplit(url).hostname or url] += 1

    for host in STATUS_HOSTS:
        if host in url:
            route.fulfill(status=STATUS_HOSTS[host], content_type="text/plain",
                          body="error",
                          headers={"access-control-allow-origin": "*",
                                   "cache-control": "no-store"})
            return
    for host in FAIL_HOSTS:
        if host in url:
            route.abort()
            return

    if "mygene.info" in url:
        q = route.request.url.split("q=")[1].split("&")[0]
        q = __import__("urllib.parse", fromlist=["unquote"]).unquote_plus(q)
        if "HLA-V" in q:
            body = fixture("mygene_hlav.json")
        elif "TRB" in q and "TPTEP1" not in q:
            body = fixture("mygene_trb.json")
        elif "SHOX" in q:
            body = fixture("mygene_shox.json")
        elif "MT-CO1" in q:
            body = fixture("mygene_mtco1.json")
        elif "TPTEP1" in q:
            body = fixture("mygene_tptep1.json")
        elif "LINC00115" in q:
            body = fixture("mygene_linc00115.json")
        elif "MALAT1" in q:
            body = fixture("mygene_malat1.json")
        elif q.startswith("symbol:") and q.endswith("*"):
            body = (fixture("mygene_brca_prefix.json") if "BRCA" in q.upper()
                    else fixture("mygene_empty.json"))
        elif "CD20" in q:
            body = fixture("mygene_cd20.json")
        elif "TP53" in q:
            body = fixture("mygene_tp53.json")
        elif "BRCA1" in q:
            body = fixture("mygene_brca1.json")
        elif q.startswith('name:"insulin"'):
            body = fixture("mygene_insulin.json")
        else:
            body = fixture("mygene_empty.json")

    elif "rest.uniprot.org" in url:
        body = fixture("uniprot_ins.json" if "P01308" in url else "uniprot_tp53.json")

    elif "proteinatlas.org" in url:
        body = fixture("hpa_ins.json" if "ENSG00000254647" in url else "hpa_tp53.json")

    elif "eutils.ncbi.nlm.nih.gov" in url:
        if SLOW_CLINVAR:
            __import__("time").sleep(SLOW_CLINVAR)
        if "TPTEP1" in url:
            # Every bucket is zero for this gene, which is what the live page
            # shows. clinvar_zero.json had been sitting here unused.
            body = fixture("clinvar_zero.json")
        elif "clinsig+pathogenic" in url or "clinsig%20pathogenic" in url:
            body = fixture("clinvar_pathogenic.json")
        elif "clinsig+vus" in url or "clinsig%20vus" in url:
            body = fixture("clinvar_vus.json")
        elif "clinsig+benign" in url or "clinsig%20benign" in url:
            body = fixture("clinvar_benign.json")
        else:
            body = fixture("clinvar_total.json")

    elif "opentargets.org" in url:
        post = route.request.post_data or ""
        if "entityNames" in post:
            term = json.loads(post).get("variables", {}).get("q", "").lower()
            known = ("breast cancer", "cystic fibrosis", "hyperproinsulinemia",
                     "diabetes", "li-fraumeni")
            body = fixture("ot_search.json" if any(k in term for k in known)
                           else "ot_search_empty.json")
        elif "drugAndClinicalCandidates" in post:
            body = fixture("ot_drugs_empty.json" if "MONDO_0006777" in post
                           else "ot_drugs.json")
        elif "MONDO_0005148" in post:
            body = fixture("ot_disease_complete.json")
        elif "MONDO_0019609" in post:
            body = fixture("ot_disease_big.json")
        elif "MONDO_0006777" in post:
            body = fixture("ot_disease_empty.json")
        else:
            body = fixture("ot_disease.json")

    if body is None:
        # An unmocked external call is itself a finding: fail loudly rather
        # than let the page quietly fall back.
        print(f"  FAIL  unmocked request: {url}")
        failures.append(f"unmocked request: {url}")
        route.abort()
        return
    # no-store: without it Chromium serves later navigations from its HTTP
    # cache and the route handler never runs, so a host set to fail would
    # quietly keep returning its fixture.
    route.fulfill(status=200, content_type="application/json", body=body,
                  headers={"access-control-allow-origin": "*",
                           "cache-control": "no-store"})


def serve(directory):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    handler = functools.partial(Quiet, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


# --------------------------------------------------------------------- checks
_nav = [0]


def text_of(page, sel):
    """Text of a selector, or a marker if it is not on the page at all.

    inner_text waits 30s and aborts the run when an element is missing, which
    turns 'someone deleted this element' into a hang instead of a failure.
    """
    return page.inner_text(sel) if page.locator(sel).count() else "(no such element)"


def gene_page(page, base, term, wait=6000):
    """Load a gene page as a genuinely new document.

    page.goto() to a URL that differs only in its fragment is a
    same-document navigation: nothing reloads and no request is made, so a
    second visit to #TP53 would silently re-assert against the previous
    render. A changing query string forces a real load every time.
    """
    _nav[0] += 1
    page.goto(f"{base}/?n={_nav[0]}#{term}")
    page.wait_for_timeout(wait)


def main():
    httpd, base = serve(ROOT)
    errors = []
    try:
        with sync_playwright() as p:
            browser = p.chromium.launch(args=["--no-sandbox"])
            ctx = browser.new_context(viewport={"width": 1250, "height": 900})
            ctx.route("**://**", lambda r: r.continue_() if "127.0.0.1" in r.request.url
                      else route_all(r))
            page = ctx.new_page()
            page.on("pageerror", lambda e: errors.append(str(e)))
            page.on("console", lambda m: m.type == "error" and errors.append(m.text))

            print("\nsearch")
            gene_page(page, base, "insulin")
            check("a plain gene name resolves (insulin -> INS)",
                  page.inner_text("#sym"), "INS")
            check("the status line says what was matched",
                  page.inner_text("#status"), lambda s: "insulin" in s)
            check("other matches are offered",
                  page.eval_on_selector_all("#galts button", "e=>e.length"), lambda n: n > 0)

            gene_page(page, base, "TP53")
            check("an exact symbol resolves", page.inner_text("#sym"), "TP53")
            check("an exact symbol offers no alternatives",
                  page.eval_on_selector_all("#galts button", "e=>e.length"), 0)

            gene_page(page, base, "BRCA 1")
            check("a stray space is collapsed (BRCA 1 -> BRCA1)",
                  page.inner_text("#sym"), "BRCA1")

            print("\ndisease fallback")
            gene_page(page, base, "breast cancer", wait=5000)
            check("a disease typed in the gene box opens the disease page",
                  page.is_visible("#dname"), True)
            check("and does not land on a gene named after it",
                  page.is_visible("#sym"), False)

            print("\nnot found")
            gene_page(page, base, "xyzgene123", wait=5000)
            check("an unknown term explains itself",
                  page.inner_text("#status"), lambda s: "Nothing found" in s)

            print("\nvariants (ClinVar)")
            gene_page(page, base, "TP53", wait=8000)
            rows = page.eval_on_selector_all("#cvar .tis b", "e=>e.map(x=>x.textContent)")
            check("three buckets are shown", len(rows), 3)
            check("counts are rendered, not raw JSON",
                  page.inner_text("#cvar"), lambda s: "1,242" in s and "992" in s)
            check("the total is cited", page.inner_text("#cvarsrc"),
                  lambda s: "4,073" in s and "clinvar" in s.lower())

            print("\nlinked diseases")
            gene_page(page, base, "insulin")
            check("linked diseases are tappable",
                  page.eval_on_selector_all("#dis button", "e=>e.length"), lambda n: n > 0)
            page.eval_on_selector("#dis button", "e=>e.click()")
            page.wait_for_timeout(2500)
            check("tapping one opens a disease page", page.is_visible("#dname"), True)

            print("\nhistory")
            check("the hash follows the disease",
                  page.evaluate("location.hash"), lambda h: h.startswith("#disease="))
            page.go_back()
            page.wait_for_timeout(6000)
            check("Back returns to the gene", page.inner_text("#sym"), "INS")
            page.evaluate("location.hash='#TP53'")
            page.wait_for_timeout(6000)
            check("editing the hash re-runs the lookup", page.inner_text("#sym"), "TP53")

            print("\nglossary")
            page.eval_on_selector(".term", "e=>e.click()")
            page.wait_for_timeout(400)
            check("a term opens its definition", page.is_visible("#pop"), True)
            check("the term is marked expanded",
                  page.eval_on_selector(".term", "e=>e.getAttribute('aria-expanded')"), "true")
            check("the definition is announced to screen readers",
                  page.eval_on_selector(".term", "e=>e.getAttribute('aria-describedby')"), "pop")
            page.keyboard.press("Escape")
            page.wait_for_timeout(300)
            check("Escape closes it", page.is_visible("#pop"), False)

            print("\nexpression")
            gene_page(page, base, "insulin")
            check("tissue expression renders",
                  page.inner_text("#gtex"), lambda s: "pancreas" in s.lower())

            print("\ndrugs tested (disease page)")
            page.goto(f"{base}/?n={_nav[0]}#disease=MONDO_0014535"); _nav[0] += 1
            page.wait_for_timeout(3000)
            check("the drug list is not loaded until asked for",
                  page.inner_text("#ddrugs").strip(), "")
            check("the button offers it", page.is_visible("#ddrugbtn"), True)
            page.click("#ddrugbtn")
            page.wait_for_timeout(2000)
            names = page.eval_on_selector_all("#ddrugs .drow b", "e=>e.map(x=>x.textContent)")
            check("salt forms fold into the parent molecule",
                  names, lambda n: "Donepezil" in n and not any("Hydrochloride" in x for x in n))
            check("stages are grouped, approved first",
                  page.eval_on_selector_all("#ddrugs .exph", "e=>e[0] && e[0].textContent"),
                  lambda t: "Approved" in (t or ""))
            check("shouted names are title-cased", names, lambda n: "Caffeine" in n)
            check("the count is honest about folding",
                  page.inner_text("#ddrugs"), lambda s: "2 drugs" in s)

            print("\nloading states")
            global SLOW_CLINVAR
            SLOW_CLINVAR = 1.5
            # wait_until="commit" returns as soon as the document starts,
            # rather than after every request finishes. Without it the
            # observation window opens only once loading is already over, and
            # the check silently tests nothing.
            _nav[0] += 1
            page.goto(f"{base}/?n={_nav[0]}#TP53", wait_until="commit")
            page.wait_for_timeout(1200)
            check("a card still loading is marked busy for screen readers",
                  page.eval_on_selector("#cvar", "e=>e.getAttribute('aria-busy')"), "true")
            check("and says what it is doing",
                  page.inner_text("#cvar"), lambda s: "ClinVar" in s)
            page.wait_for_timeout(9000)
            check("busy is cleared once the counts arrive",
                  page.eval_on_selector("#cvar", "e=>e.getAttribute('aria-busy')"), None)
            check("so is the tissue card",
                  page.eval_on_selector("#gtex", "e=>e.getAttribute('aria-busy')"), None)
            SLOW_CLINVAR = 0.0

            # Every API the page calls has a written failure message. Without
            # these checks none of that text is ever executed, so it could
            # break or disappear and CI would stay green.
            print("\nwhen a database is down")
            global FAIL_HOSTS, STATUS_HOSTS
            errs_before = len(errors)

            FAIL_HOSTS = {"mygene.info"}
            gene_page(page, base, "TP53", wait=4000)
            check("a gene lookup that cannot reach MyGene says so",
                  page.inner_text("#status"),
                  lambda s: "Could not reach the databases" in s)
            check("and tells the reader what to do about it",
                  page.inner_text("#status"), lambda s: "internet connection" in s)

            FAIL_HOSTS = {"rest.uniprot.org"}
            gene_page(page, base, "TP53", wait=7000)
            check("the protein card names UniProt when UniProt is down",
                  page.inner_text("#func"),
                  lambda s: "Could not load protein details" in s)
            check("and does not sit there marked busy",
                  page.eval_on_selector("#func", "e=>e.closest('[aria-busy]')"), None)
            check("the rest of the page still renders",
                  page.inner_text("#sym"), "TP53")

            FAIL_HOSTS = {"eutils.ncbi.nlm.nih.gov"}
            gene_page(page, base, "TP53", wait=9000)
            check("the variants card explains a ClinVar failure",
                  page.inner_text("#cvar"), lambda s: "Could not reach ClinVar" in s)
            check("and points at the rate limit rather than blaming the reader",
                  page.inner_text("#cvar"), lambda s: "how often" in s)
            check("the variants card is no longer busy",
                  page.eval_on_selector("#cvar", "e=>e.getAttribute('aria-busy')"), None)

            # HPA answers 404 for genes it has no page for, which is a
            # different thing from being unreachable, and says so.
            FAIL_HOSTS = set()
            STATUS_HOSTS = {"proteinatlas.org": 404}
            gene_page(page, base, "TP53", wait=7000)
            check("a missing Human Protein Atlas page is explained, not blamed",
                  page.inner_text("#gtex"), lambda s: "no page for this gene" in s)
            STATUS_HOSTS = {}

            FAIL_HOSTS = {"opentargets.org"}
            gene_page(page, base, "breast cancer", wait=6000)
            check("a disease search that cannot reach Open Targets says so",
                  page.inner_text("#status"),
                  lambda s: "Could not reach Open Targets" in s
                  or "Nothing found" in s)

            page.goto(f"{base}/?n={_nav[0]}#disease=MONDO_0014535"); _nav[0] += 1
            page.wait_for_timeout(5000)
            check("a disease page that cannot load says so",
                  page.inner_text("#status"),
                  lambda s: "Could not load this disease" in s)
            FAIL_HOSTS = set()

            # The drugs list is fetched on demand, so its failure path is
            # separate from the rest of the disease page.
            page.goto(f"{base}/?n={_nav[0]}#disease=MONDO_0014535"); _nav[0] += 1
            page.wait_for_timeout(4000)
            FAIL_HOSTS = {"opentargets.org"}
            page.eval_on_selector("#ddrugbtn", "e=>e.click()")
            page.wait_for_timeout(3500)
            check("a failed drug lookup explains itself",
                  page.inner_text("#ddrugs"), lambda s: "Could not load" in s)
            check("and the button comes back so it can be retried",
                  page.eval_on_selector("#ddrugbtn", "e=>e.disabled"), False)
            FAIL_HOSTS = set()

            check("no card anywhere is left marked busy after a failure",
                  page.eval_on_selector_all("[aria-busy='true']", "e=>e.length"), 0)

            # This section deliberately breaks the network, so failed requests
            # are the point and not a finding. An uncaught exception still is:
            # keep those and drop the rest before the console check at the end.
            provoked = errors[errs_before:]
            del errors[errs_before:]
            check("a database failure raises no uncaught exception",
                  [e for e in provoked
                   if "Failed to load resource" not in e], [])

            print("\ncaching")
            # The cache lives for one page load, so the repeat has to happen
            # inside the same document: follow a linked disease and come back.
            gene_page(page, base, "insulin", wait=8000)
            before = REQUESTS.copy()
            page.eval_on_selector("#dis button", "e=>e.click()")
            page.wait_for_timeout(3000)
            page.go_back()
            page.wait_for_timeout(6000)
            check("returning to a gene re-asks MyGene nothing",
                  REQUESTS["mygene.info"] - before["mygene.info"], 0)
            check("nor UniProt",
                  REQUESTS["rest.uniprot.org"] - before["rest.uniprot.org"], 0)
            check("nor ClinVar, which is the rate-limited one",
                  REQUESTS["eutils.ncbi.nlm.nih.gov"]
                  - before["eutils.ncbi.nlm.nih.gov"], 0)
            check("and the gene page still shows its data",
                  page.inner_text("#sym"), "INS")

            # Opening a linked disease must add exactly one history entry, or
            # Back either does nothing or skips the gene page entirely.
            for gene, sym in (("insulin", "INS"), ("TP53", "TP53")):
                gene_page(page, base, gene, wait=8000)
                if not page.eval_on_selector_all("#dis button", "e=>e.length"):
                    continue
                n0 = page.evaluate("history.length")
                page.eval_on_selector("#dis button", "e=>e.click()")
                page.wait_for_timeout(3000)
                check(f"opening a disease from {gene} adds one history entry",
                      page.evaluate("history.length") - n0, 1)
                page.go_back()
                page.wait_for_timeout(6000)
                check(f"and Back returns to {sym}",
                      page.inner_text("#sym") if page.is_visible("#sym")
                      else "(gene page not shown)", sym)

            # A failed request must not be cached, or the card could never
            # recover without a reload.
            FAIL_HOSTS = {"eutils.ncbi.nlm.nih.gov"}
            gene_page(page, base, "BRCA1", wait=8000)
            FAIL_HOSTS = set()
            n = REQUESTS["eutils.ncbi.nlm.nih.gov"]
            page.evaluate("() => { location.hash = '#TP53'; }")
            page.wait_for_timeout(7000)
            check("a failed lookup is not cached, so a retry really retries",
                  REQUESTS["eutils.ncbi.nlm.nih.gov"] - n, lambda k: k > 0)
            errs = [e for e in errors if "Failed to load resource" not in e]
            del errors[:]
            errors.extend(errs)

            print("\nwhen more than one gene matches")
            # Both KRT20 and MS4A1 list CD20 as an alias, so nothing in the
            # data says which was meant and whichever the database returns
            # first would otherwise be presented as the answer. Someone after
            # the B-cell marker should not be shown keratin 20 with MS4A1
            # demoted to a chip underneath.
            gene_page(page, base, "CD20", wait=7000)
            check("an equal match is called out, not quietly resolved",
                  page.is_visible("#ambig"), True)
            amb = " ".join(page.inner_text("#ambig").split())
            check("the notice says how many genes matched",
                  "2 genes match" in amb, True)
            check("it admits this may not be the gene that was meant",
                  "may not be the one you meant" in amb, True)
            check("it names the gene being shown",
                  page.inner_text("#sym") in amb, True)
            others = page.eval_on_selector_all(
                "#ambig button", "e=>e.map(x=>x.textContent.trim())")
            check("and offers the other match by name",
                  sorted(others), ["MS4A1"] if page.inner_text("#sym") == "KRT20"
                  else ["KRT20"])
            check("the status line does not repeat the notice",
                  "matched" in page.inner_text("#status"), False)
            check("the duplicate 'Did you mean' chip is not shown as well",
                  page.eval_on_selector_all("#galts button",
                                            "e=>e.map(x=>x.textContent.trim())"), [])
            page.eval_on_selector("#ambig button", "e=>e.click()")
            page.wait_for_timeout(5000)
            check("choosing the other match actually goes there",
                  page.inner_text("#sym"), lambda s: s in ("MS4A1", "KRT20"))

            # An unambiguous term must not raise the notice.
            gene_page(page, base, "TP53", wait=7000)
            check("a single clear match raises no ambiguity notice",
                  page.is_visible("#ambig"), False)

            # Without the notice, the short "matched" line is the only thing
            # explaining why a different symbol came back, so it must stay.
            gene_page(page, base, "insulin", wait=7000)
            check("a renamed match still says what it matched",
                  "matched" in page.inner_text("#status"), True)

            # Nor may a term where nothing matched exactly. Five genes come
            # back for "insulin" and none is called insulin, so they tie only
            # on a heuristic; saying five match equally well would be alarming
            # and wrong when INS is plainly the answer.
            gene_page(page, base, "insulin", wait=7000)
            check("a heuristic ranking is not announced as a tie",
                  page.is_visible("#ambig"), False)
            check("and those alternatives are still offered as chips",
                  page.eval_on_selector_all("#galts button", "e=>e.length"),
                  lambda n: n > 0)

            print("\na gene that makes no protein")
            # MALAT1 is a long non-coding RNA. The page labels it "makes RNA,
            # not protein" and then used to head the next card "What its
            # protein does", telling the reader both things on one screen.
            gene_page(page, base, "MALAT1", wait=7000)
            check("the gene is shown as non-coding",
                  "NON-CODING" in page.inner_text("#tags").upper(), True)
            check("the card does not assert a protein the page just denied",
                  page.inner_text("#funch"), "Does it make a protein?")
            check("and it answers the question plainly",
                  "makes RNA" in page.inner_text("#func"), True)
            check("the location card drops its protein wording too",
                  "the protein works in" in page.inner_text("#locw"), False)
            check("no protein-only database is linked for it",
                  [n for n in page.eval_on_selector_all(
                      "#links a b", "e=>e.map(x=>x.textContent)")
                   if "Reactome" in n or "IntAct" in n or "AlphaFold" in n], [])

            # A protein-coding gene must keep the original wording.
            gene_page(page, base, "TP53", wait=7000)
            check("a coding gene still says what its protein does",
                  page.inner_text("#funch"), "What its protein does")
            check("and keeps the protein wording on the location card",
                  "the protein works in" in page.inner_text("#locw"), True)

            print("\na disease with nothing in it")
            # Hairy tongue has no linked genes, no phenotypes and no more
            # specific forms. Every section on the page takes its empty
            # branch, and nothing in the suite had ever rendered one.
            page.goto(f"{base}/?e=1#disease=MONDO_0006777")
            page.wait_for_timeout(7000)
            check("the disease still renders", page.inner_text("#dname"),
                  "hairy tongue")
            dc = page.inner_text("#dcount")
            check("no linked genes reads as a sentence, not a counter",
                  "top 0 of 0" in dc.lower(), False)
            # CSS uppercases this line, so compare case-insensitively.
            check("and says plainly that nothing is linked",
                  "no gene has been linked" in dc.lower(), True)
            # The drugs card loads on click, so its empty branch had never run.
            page.click("#ddrugbtn")
            page.wait_for_timeout(2500)
            dd = page.inner_text("#ddrugs").lower()
            check("an empty drug list is explained, not left blank",
                  "no drug has reached a clinical trial" in dd, True)
            check("and the button that would reopen it is gone",
                  page.locator("#ddrugbtn").is_hidden(), True)
            check("no count of zero drugs is printed",
                  "0 drugs" in dd, False)
            check("absent phenotypes are explained",
                  "None recorded" in page.inner_text("#dphen"), True)
            check("so is the absence of more specific forms",
                  "most specific term" in page.inner_text("#dkids"), True)
            check("the page raises no error on an empty disease",
                  [e for e in errors if "Failed to load resource" not in e], [])

            # A disease whose whole list fits should not say "top N of N".
            page.goto(f"{base}/?e=2#disease=MONDO_0014535")
            page.wait_for_timeout(6000)
            full = page.inner_text("#dcount")
            check("a complete list is not described as a top slice",
                  bool(re.search(r"top (\d+) of \1\b", full)), False)

            print("\nlists on the gene page that are only a slice")
            # The fixtures could not have caught this: capturing them trimmed
            # go.BP to five rows, so no test gene ever had more than eight
            # terms. TP53 really has 76.
            gene_page(page, base, "TP53", wait=7000)
            check("eight processes are listed", page.locator("#go li").count(), 8)
            check("and the card says how many there are",
                  text_of(page, "#goct").lower(),
                  "showing 8 of 76 processes on record.")
            # A gene whose list fits must not be described as a slice.
            gene_page(page, base, "MALAT1", wait=7000)
            ct = text_of(page, "#goct").lower()
            check("a single process is not called a slice", "showing" in ct, False)
            check("and is counted in the singular", ct, "all 1 process on record.")

            print("\na disease with far more on record than fits")
            # Zellweger spectrum disorders: 306 features on record, 13 narrower
            # forms. The gene card said "top 15 of 2,249" while these two showed
            # 11 and 12 as though that were everything.
            page.goto(f"{base}/?e=1#disease=MONDO_0019609")
            page.wait_for_timeout(8000)
            check("the disease renders", page.inner_text("#dname"),
                  "Zellweger spectrum disorders")
            # One of the twelve rows has a null phenotypeHPO, so eleven render.
            check("eleven features are listed",
                  page.locator("#dphen li").count(), 11)
            check("and the card says how many are on record",
                  text_of(page, "#dphenct").lower(),
                  "showing 11 of 306 features on record.")
            check("twelve narrower forms are shown",
                  page.locator("#dkids button").count(), 12)
            check("and the thirteenth is no longer dropped in silence",
                  text_of(page, "#dkidsct").lower(), "showing 12 of 13.")

            # A disease whose lists fit entirely must not claim to be a slice.
            page.goto(f"{base}/?e=2#disease=MONDO_0005148")
            page.wait_for_timeout(8000)
            ct = text_of(page, "#dphenct").lower()
            check("a complete feature list is not called a slice",
                  "showing" in ct, False)
            check("it is named as complete instead",
                  ct, "all 5 features on record.")
            check("and a disease with no narrower forms says nothing of counts",
                  text_of(page, "#dkidsct").strip(), "")
            # 47 synonyms, twelve shown; the rest used to vanish.
            syn = page.inner_text("#dsyn")
            # 47 raw terms in the fixture, 19 after the card's filters keep
            # only exact synonyms and drop bracketed, comma-bearing, NOS and
            # shouty ones -- so twelve show and seven are hidden. Hard-coded
            # deliberately: if those filters change, this should fail.
            check("the hidden synonyms are accounted for",
                  "and 7 more" in syn, True)
            check("and only twelve are actually listed",
                  len(syn.split(" \u00b7 ")) - 1, 12)

            print("\nthe assembly the whole page assumes")
            # Nothing was wrong here; these pin it. The page has three
            # independent coordinate assumptions -- the CHR length map, db=hg38
            # in the UCSC link, and gnomAD r4 -- and MyGene's genomic_pos is a
            # fourth. hg19 lengths differ by under half a percent, so a swap
            # would misplace the ideogram marker without looking wrong.
            # CHR is not a global, so read it where the reader does: the
            # label prints the value straight out of the map.
            gene_page(page, base, "TP53", wait=7000)
            ucsc = next((h for h in page.locator("#links a").evaluate_all(
                "els => els.map(e => e.href)") if "genome.ucsc.edu" in h), "")
            check("the UCSC link still names hg38", "db=hg38" in ucsc, True)
            check("and carries this gene's GRCh38 coordinates",
                  "chr17%3A7661779" in ucsc or "chr17:7661779" in ucsc, True)
            lab = page.inner_text("#chrlabel")
            check("the label gives chromosome 17 its hg38 length",
                  "83.26 million" in lab, True)
            check("not its hg19 length", "81.19" in lab or "81.2" in lab, False)

            print("\na gene that exists only on an alt haplotype")
            # Ensembl places HLA-V on HSCHR6_MHC_COX_CTG1. hg38 has no sequence
            # of that name; UCSC calls the same contig chr6_GL000250v2_alt.
            gene_page(page, base, "HLA-V", wait=7000)
            lab = page.inner_text("#chrlabel")
            hrefs = page.locator("#links a").evaluate_all(
                "els => els.map(e => e.href)")
            ucsc = [h for h in hrefs if "genome.ucsc.edu" in h]
            check("no link is built for a scaffold hg38 does not name",
                  any("HSCHR" in h for h in ucsc), False)
            # The point of the fix: these two can no longer disagree.
            check("the panel and the links agree the gene is unplaced",
                  (lab == "Location not available", ucsc == []),
                  (True, True))
            # Exact, not a floor: HLA-V has an Ensembl ID but no UniProt,
            # OMIM or Entrez entry, so nine links should remain -- and its NCBI
            # Gene link exercises the symbol-search fallback as well.
            check("its other database links survive", len(hrefs), 9)
            check("including the Ensembl-keyed ones",
                  sorted({h.split("/")[2] for h in hrefs}),
                  ["gnomad.broadinstitute.org", "gtexportal.org",
                   "pubmed.ncbi.nlm.nih.gov", "www.ensembl.org",
                   "www.genecards.org", "www.ncbi.nlm.nih.gov",
                   "www.proteinatlas.org"])

            print("\na locus with no coordinates at all")
            # A V(D)J locus has no single span, so MyGene reports no
            # genomic_pos. The UCSC card cannot keep its promise without one.
            gene_page(page, base, "TRB", wait=7000)
            check("the page still renders", page.inner_text("#sym"), "TRB")
            check("the location panel says so rather than guessing",
                  page.inner_text("#chrlabel"), "Location not available")
            hrefs = page.locator("#links a").evaluate_all(
                "els => els.map(e => e.href)")
            check("no UCSC link is offered without coordinates",
                  any("genome.ucsc.edu" in h for h in hrefs), False)
            check("and none carries a bare symbol as a position",
                  any("position=TRB" in h for h in hrefs), False)
            # Not a guessed floor: TRB has no Ensembl, UniProt or OMIM entry
            # either, so exactly the six symbol-keyed links should survive.
            hosts = sorted({h.split("/")[2] for h in hrefs})
            check("the links that need only a symbol survive",
                  hosts, ["gtexportal.org", "pubmed.ncbi.nlm.nih.gov",
                          "www.genecards.org", "www.ncbi.nlm.nih.gov"])
            check("six of them, with nothing silently dropped",
                  len(hrefs), 6)

            print("\na gene on both sex chromosomes")
            # SHOX sits in PAR1 at identical coordinates on X and Y. The panel
            # named only X, while the summary below it said "X and Y".
            gene_page(page, base, "SHOX", wait=7000)
            lab = page.inner_text("#chrlabel")
            check("the panel does not name one sex chromosome alone",
                  lab.strip().lower().startswith("chromosome x"), False)
            check("it names both", "x and y" in lab.lower(), True)
            check("and does not contradict the summary on the same screen",
                  "x and y" in page.inner_text("#summary").lower()
                  and "x and y" in lab.lower(), True)
            check("the note warns against reading it as X-linked",
                  "x-linked" in page.inner_text("#chrnote").lower(), True)
            # An ordinary X gene must not pick up the pseudoautosomal wording.
            gene_page(page, base, "TP53", wait=7000)
            check("an autosomal gene keeps its plain chromosome label",
                  page.inner_text("#chrlabel").lower().startswith("chromosome 17"),
                  True)

            print("\na gene on the mitochondrial chromosome")
            # UCSC calls it chrM, MyGene calls it MT, and hg38 has no chrMT.
            gene_page(page, base, "MT-CO1", wait=7000)
            hrefs = page.locator("#links a").evaluate_all(
                "els => els.map(e => e.href)")
            ucsc = next((h for h in hrefs if "genome.ucsc.edu" in h), "")
            check("the UCSC link does not use a chromosome hg38 lacks",
                  "chrMT" in ucsc, False)
            check("it uses chrM, with the gene's real coordinates",
                  "chrM%3A5904-7445" in ucsc or "chrM:5904-7445" in ucsc, True)
            # The location panel had its own MT branch all along; keep it.
            check("and the location panel still names mitochondrial DNA",
                  "mitochondrial dna" in page.inner_text("#chrlabel").lower(),
                  True)

            print("\ngenes that are neither protein-coding nor functional RNA")
            # The MALAT1 fix answered "does it make a protein?" with "No, it
            # makes RNA that does its job as RNA" for everything non-coding.
            # That is true of a lncRNA and false of the other two cases.
            gene_page(page, base, "TPTEP1", wait=7000)
            fn = page.inner_text("#func").lower()
            check("a pseudogene is not described as making working RNA",
                  "does its job as rna" in fn, False)
            check("it is named as a pseudogene instead",
                  "pseudogene" in fn, True)
            check("and the heading still asks rather than asserts",
                  page.inner_text("#funch"), "Does it make a protein?")
            # Neither of these cards had ever been rendered empty. Both turned
            # out to read correctly on the live page; these hold them there.
            check("a gene with no GO terms says so plainly",
                  page.inner_text("#go").lower(), "no processes recorded")
            cv = page.inner_text("#cvar").lower()
            check("a gene with no ClinVar variants says so in a sentence",
                  "no variant in this gene has been submitted" in cv, True)
            check("and prints no row of zero counts",
                  any(ch.isdigit() for ch in cv), False)

            # MyGene omits type_of_gene for plenty of genes. Saying "No, it
            # makes RNA" there invents a fact; so does saying it makes a protein.
            gene_page(page, base, "LINC00115", wait=7000)
            fn = page.inner_text("#func").lower()
            check("an unrecorded gene type is not reported as making RNA",
                  "does its job as rna" in fn, False)
            check("it says the sources do not answer",
                  "not recorded" in fn, True)
            check("the why-line does not claim it is non-coding either",
                  "not recorded" in page.inner_text("#funcw").lower(), True)
            # MyGene gives no entrezgene for this one, so _id is the Ensembl
            # ID. The page printed it as "NCBI ID ENSG...", repeated it as the
            # Ensembl tag, and built a gene/ENSG... link that NCBI 404s.
            tags = page.locator("#tags .tag").all_text_contents()
            check("no Ensembl ID is labelled as an NCBI ID",
                  any(t.startswith("NCBI ID ENSG") for t in tags), False)
            # Not a set comparison: "NCBI ID ENSG..." and "ENSG..." are
            # distinct strings carrying the same identifier twice.
            ensg = next((t for t in tags if t.startswith("ENSG")), "")
            check("and that ID is carried by only one tag",
                  sum(1 for t in tags if ensg and ensg in t), 1)
            hrefs = page.locator("#links a").evaluate_all(
                "els => els.map(e => e.href)")
            ncbi = [h for h in hrefs if "ncbi.nlm.nih.gov/gene/" in h]
            check("the NCBI Gene link is not a dead /gene/ENSG... URL",
                  any("/gene/ENSG" in h for h in ncbi), False)
            check("it falls back to a symbol search instead",
                  any("term=LINC00115" in h for h in ncbi), True)

            check("a gene with no NCBI summary explains the gap",
                  "no written summary" in page.inner_text("#summary").lower(),
                  True)

            print("\ndisease page links")
            # Five of the six links here used to be name searches. Open Targets
            # carries this disease's ids in other databases, so where one
            # exists the link can go to the record rather than to a search box.
            # Each pattern below was opened in a browser against cystic
            # fibrosis before being added.
            page.goto(f"{base}/?dl=1#disease=MONDO_0014535")
            page.wait_for_timeout(6000)
            dl = dict(page.eval_on_selector_all(
                "#dlinks a",
                "e=>e.map(x=>[x.querySelector('b').textContent"
                ".replace(' \u2197','').trim(), x.href])"))
            check("the disease page offers more than the gene-list source",
                  len(dl), lambda n: n >= 8)
            check("OMIM goes to the entry, not a search box",
                  "omim.org/entry/" in dl.get("OMIM", ""), True)
            check("MedGen is keyed on the id Open Targets gave",
                  "ncbi.nlm.nih.gov/medgen/" in dl.get("MedGen", ""), True)
            check("plain-language patient information is offered",
                  "medlineplus" in dl.get("MedlinePlus", ""), True)
            check("Orphanet is absent when this disease has no Orphanet id",
                  "Orphanet" in dl, False)
            check("every disease link is an absolute https URL",
                  [k for k, v in dl.items() if not v.startswith("https://")], [])

            print("\nhalf a gene name")
            # Nobody who types BRCA means nothing; they mean BRCA1 or BRCA2.
            # A prefix search also returns the family's debris - antisense
            # transcripts, pseudogenes - so the ranking matters as much as
            # the suggestion.
            gene_page(page, base, "BRCA", wait=7000)
            st = page.inner_text("#status")
            check("a half-typed symbol is recognised as such",
                  "No gene is called" in st and "Did you mean" in st, True)
            near = page.eval_on_selector_all(
                "#galts button", "e=>e.map(x=>x.textContent.trim())")
            check("the real genes are offered first",
                  near[:2], ["BRCA1", "BRCA2"])
            check("pseudogenes and antisense transcripts rank below them",
                  [n for n in near[:2] if "P1" in n or "-OT" in n], [])
            page.eval_on_selector("#galts button", "e=>e.click()")
            page.wait_for_timeout(6000)
            check("choosing one looks it up", page.inner_text("#sym"), "BRCA1")
            check("and it is not mistaken for a disease",
                  page.is_visible("#dout"), False)

            # A single-word disease must still reach the disease lookup: the
            # gene-fragment shortcut only fires on a protein-coding prefix hit.
            gene_page(page, base, "diabetes", wait=7000)
            check("a one-word disease still resolves as a disease",
                  page.is_visible("#dout") or "disease" in page.inner_text("#status"),
                  True)

            print("\nthe home page's own claim")
            # The hero promises links to a number of databases. That number was
            # three too high: it said "twelve more" beside UCSC, GenBank and
            # GTEx, which would be fifteen, while the table holds twelve in
            # total. A tool whose whole pitch is being straight about evidence
            # cannot overstate its own coverage, so the claim is pinned here
            # and will fail if either side drifts.
            WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5,
                     "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10,
                     "eleven": 11, "twelve": 12, "thirteen": 13, "fourteen": 14,
                     "fifteen": 15}
            page.goto(f"{base}/?claim=1")
            page.wait_for_timeout(1500)
            hero = " ".join(page.inner_text("body").split())
            m = re.search(r"the exact page on (.+?) and (?:up to )?(\w+) more databases",
                          hero)
            check("the home page states how many databases it links to",
                  bool(m), True)
            named = [n.strip() for n in m.group(1).split(",")] if m else []
            claimed = len(named) + WORDS.get(m.group(2), -1) if m else -1

            gene_page(page, base, "TP53", wait=8000)
            offered = page.eval_on_selector_all(
                "#links a b",
                "e=>e.map(x=>x.textContent.replace(' \u2197','').trim())")
            check("the gene page links out to every database it can",
                  len(offered), 15)
            check("and the home page does not promise more than that",
                  claimed, lambda c: 0 < c <= len(offered))
            check("the databases it names by name are actually among them",
                  [n for n in named
                   if not any(n.split()[0] in o for o in offered)], [])

            # These three were added after checking each URL pattern resolved
            # to the right page in a real browser. Pin the patterns so a later
            # edit cannot quietly point them somewhere that 404s.
            hrefs = dict(page.eval_on_selector_all(
                "#links a",
                "e=>e.map(x=>[x.querySelector('b').textContent"
                ".replace(' \u2197','').trim(), x.href])"))
            for name, must in (
                    ("gnomAD", ["gnomad.broadinstitute.org/gene/ENSG", "dataset="]),
                    ("Reactome", ["reactome.org/content/query?q=P04637",
                                  "species=Homo"]),
                    ("IntAct", ["ebi.ac.uk/intact/search?query=P04637"])):
                href = hrefs.get(name, "")
                check(f"the {name} link points where it was verified to",
                      [p for p in must if p not in href], [])
            check("every outbound link is an absolute https URL",
                  [n for n, h in hrefs.items() if not h.startswith("https://")], [])

            # The privacy line and the cache have to agree. Adding the cache
            # made "every lookup goes straight to the public databases" false
            # and nothing caught it, so the claim is now tied to the behaviour:
            # the checks above prove a repeat lookup is served from memory, and
            # this proves the page says so rather than promising otherwise.
            page.goto(f"{base}/?privacy=1")
            page.wait_for_timeout(1200)
            promise = " ".join(page.inner_text("body").split())
            check("the page does not claim every lookup reaches the databases",
                  "every lookup goes straight" in promise, False)
            check("and it says results are held in memory for the session",
                  "held in memory" in promise, True)
            check("while still promising nothing is saved",
                  "Nothing is saved" in promise, True)

            print("\nthird parties")
            # The page used to pull webfonts from Google, so every visitor's
            # browser announced itself there before a gene was looked up. The
            # fonts are now served from this origin; these pin that down.
            allowed = {"mygene.info", "rest.uniprot.org", "www.proteinatlas.org",
                       "eutils.ncbi.nlm.nih.gov", "api.platform.opentargets.org"}
            check("the page talks to no host but the data APIs",
                  sorted(set(REQUESTS) - allowed), [])
            check("and to Google in particular, not at all",
                  [h for h in REQUESTS if "google" in h or "gstatic" in h], [])

            gene_page(page, base, "TP53", wait=7000)
            fonts = page.evaluate("""() => performance.getEntriesByType('resource')
                .filter(r => r.name.includes('.woff2'))
                .map(r => r.name.split('/').pop())""")
            check("the self-hosted fonts are actually fetched",
                  len(fonts), lambda n: n >= 2)
            check("and all of them come from this origin",
                  page.evaluate("""() => performance.getEntriesByType('resource')
                      .filter(r => r.name.includes('.woff2'))
                      .every(r => r.name.startsWith(location.origin))"""), True)
            check("the display face is the one that was asked for",
                  page.evaluate("getComputedStyle(document.querySelector('h1'))"
                                ".fontFamily"), lambda f: "Instrument Serif" in f)

            print("\nkeyboard")
            page.goto(f"{base}/")
            page.wait_for_timeout(1500)
            check("every example chip is reachable by keyboard",
                  page.eval_on_selector_all(
                      "#chips button",
                      "e=>e.every(b=>b.tabIndex>=0 && !b.disabled)"), True)

            print("\nlayout")
            m = ctx.new_page()
            m.set_viewport_size({"width": 390, "height": 844})
            m.goto(f"{base}/#TP53")
            m.wait_for_timeout(8000)
            check("no horizontal overflow at 390px",
                  m.evaluate("document.documentElement.scrollWidth"
                             "-document.documentElement.clientWidth"), lambda n: n <= 0)

            print("\nfirst screen on phones")
            for w, h in [(390, 844), (360, 740), (375, 667)]:
                ph = ctx.new_page()
                ph.set_viewport_size({"width": w, "height": h})
                ph.goto(f"{base}/")
                ph.wait_for_timeout(1500)
                g = ph.evaluate("""()=>{
                    const q=document.getElementById('q').getBoundingClientRect();
                    const nav=document.querySelector('.top').getBoundingClientRect();
                    const h1=document.querySelector('.hero h1').getBoundingClientRect();
                    const sb=parseFloat(getComputedStyle(document.querySelector('.hero')).getPropertyValue('--sb'))||0;
                    const rows=new Set([...document.querySelectorAll('.top nav a')].map(a=>Math.round(a.getBoundingClientRect().top))).size;
                    return {box:q.bottom, vh:innerHeight, nav:nav.bottom, h1:h1.top, sb:sb, rows:rows};}""")
                check(f"{w}x{h}: the search box is on screen without scrolling", g["box"] <= g["vh"], True)
                check(f"{w}x{h}: the nav stays on one row", g["rows"], 1)
                check(f"{w}x{h}: the headline starts below the sphere", g["h1"] >= g["sb"] > g["nav"], True)
                ph.close()
            check("the brand keeps its spaces",
                  page.eval_on_selector(".top .home", "e=>getComputedStyle(e).columnGap"),
                  lambda v: v not in ("normal", "0px"))

            check("no console errors anywhere", errors, [])
            browser.close()
    finally:
        httpd.shutdown()

    print(f"\n{checks - len(failures)}/{checks} checks passed")
    if failures:
        print("failed: " + "; ".join(failures))
    return 1 if failures else 0


if __name__ == "__main__":
    sys.exit(main())
