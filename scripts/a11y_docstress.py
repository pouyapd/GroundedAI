r"""Accessibility scan of the DocStress interface with axe-core (WCAG 2.1 A and AA rules).

    npm install --prefix /tmp/axe axe-core@4          # not a project dependency
    python -m http.server 4796 --bind 127.0.0.1 --directory frontend/dist-docstress-browser
    python scripts/a11y_docstress.py http://127.0.0.1:4796/docstress.html \
        /tmp/axe/node_modules/axe-core/axe.min.js

Scans every page (and the fact-by-edit matrix and one failure detail) in the dark and light
themes, at 1440 x 900 and on a 390 px phone. The page's Content-Security-Policy is bypassed in
the test browser only, so that axe can be injected. Exit status 0 means no violations.
Needs ``playwright`` with Chromium, like scripts/e2e_docstress.py.
"""

from __future__ import annotations

import sys
from pathlib import Path
from typing import Any

ROUTES = [
    "overview",
    "suites",
    "systems",
    "runs",
    "failures",
    "failures?view=matrix",
    "analytics",
    "reports",
    "settings",
]
TAGS = ["wcag2a", "wcag2aa", "wcag21a", "wcag21aa"]
VIEWPORTS = [{"width": 1440, "height": 900}, {"width": 390, "height": 844}]


def scan(base: str, axe: str) -> dict[tuple[str, str], dict[str, Any]]:
    from playwright.sync_api import sync_playwright

    found: dict[tuple[str, str], dict[str, Any]] = {}
    with sync_playwright() as p:
        browser = p.chromium.launch()
        for theme in ("dark", "light"):
            for viewport in VIEWPORTS:
                context = browser.new_context(viewport=viewport, bypass_csp=True)
                page = context.new_page()
                page.add_init_script(f"localStorage.setItem('docstress.theme', '{theme}')")
                page.goto(base + "#/failures")
                page.wait_for_selector("main h1")
                page.wait_for_timeout(1500)
                routes = list(ROUTES)
                link = page.locator("main table a.ds-mono").first
                if link.count():
                    routes.append((link.get_attribute("href") or "").lstrip("#/"))
                for route in routes:
                    page.goto(base + "#/" + route)
                    page.wait_for_selector("main h1")
                    page.wait_for_timeout(1200)
                    if route.endswith("view=matrix"):
                        button = page.get_by_role("button", name="Fact × edit matrix")
                        if button.count():
                            button.first.click()
                            page.wait_for_timeout(500)
                    page.add_script_tag(content=axe)
                    result = page.evaluate(
                        "tags => axe.run(document, {runOnly: {type: 'tag', values: tags}})", TAGS
                    )
                    name = "failure-detail" if route.startswith("failures/") else route
                    for violation in result["violations"]:
                        entry = found.setdefault(
                            (violation["id"], violation["impact"]),
                            {"help": violation["help"], "where": set(), "nodes": []},
                        )
                        entry["where"].add(f"{theme} {viewport['width']} px {name}")
                        for node in violation["nodes"][:3]:
                            if len(entry["nodes"]) < 6:
                                entry["nodes"].append(
                                    (node["target"], node.get("failureSummary", "")[:200])
                                )
                context.close()
        browser.close()
    return found


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")  # type: ignore[union-attr]
    if len(sys.argv) != 3:
        print(__doc__)
        return 2
    base, axe_path = sys.argv[1], Path(sys.argv[2])
    found = scan(base, axe_path.read_text(encoding="utf-8"))
    if not found:
        print(f"No WCAG 2.1 A/AA violations found by axe-core on {base}")
        return 0
    for (rule, impact), entry in sorted(found.items()):
        print(f"\n[{impact}] {rule}: {entry['help']}\n  where: {sorted(entry['where'])}")
        for target, summary in entry["nodes"]:
            print("   ", target, "|", summary.replace("\n", " "))
    return 1


if __name__ == "__main__":
    sys.exit(main())
