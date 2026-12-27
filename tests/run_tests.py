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
import json
import pathlib
import re
import sys
import threading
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


# ---------------------------------------------------------------- mock router
def route_all(route):
    """Answer every external request from a fixture, by what was asked for."""
    url = route.request.url
    body = None

    if "mygene.info" in url:
        q = route.request.url.split("q=")[1].split("&")[0]
        q = __import__("urllib.parse", fromlist=["unquote"]).unquote_plus(q)
        if "TP53" in q:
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
        if "clinsig+pathogenic" in url or "clinsig%20pathogenic" in url:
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
            known = ("breast cancer", "cystic fibrosis", "hyperproinsulinemia", "diabetes")
            body = fixture("ot_search.json" if any(k in term for k in known)
                           else "ot_search_empty.json")
        elif "drugAndClinicalCandidates" in post:
            body = fixture("ot_drugs.json")
        else:
            body = fixture("ot_disease.json")

    elif "fonts.googleapis.com" in url or "fonts.gstatic.com" in url:
        # Webfonts are not under test and the network is not available here.
        route.fulfill(status=200, content_type="text/css", body="")
        return

    if body is None:
        # An unmocked external call is itself a finding: fail loudly rather
        # than let the page quietly fall back.
        print(f"  FAIL  unmocked request: {url}")
        failures.append(f"unmocked request: {url}")
        route.abort()
        return
    route.fulfill(status=200, content_type="application/json", body=body,
                  headers={"access-control-allow-origin": "*"})


def serve(directory):
    class Quiet(http.server.SimpleHTTPRequestHandler):
        def log_message(self, *a):
            pass

    handler = functools.partial(Quiet, directory=str(directory))
    httpd = socketserver.TCPServer(("127.0.0.1", 0), handler)
    threading.Thread(target=httpd.serve_forever, daemon=True).start()
    return httpd, f"http://127.0.0.1:{httpd.server_address[1]}"


# --------------------------------------------------------------------- checks
def gene_page(page, base, term, wait=6000):
    page.goto(f"{base}/#{term}")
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
            page.goto(f"{base}/#disease=MONDO_0014535")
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
            page.goto(f"{base}/#TP53")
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
