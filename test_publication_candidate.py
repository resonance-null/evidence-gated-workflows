from __future__ import annotations

import hashlib
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from datetime import datetime, timezone
from pathlib import Path

from generate_publication_manifest import (
    MANIFEST_EXCLUSIONS,
    content_paths as canonical_content_paths,
    is_excluded,
    manifest_payload,
)


sys.dont_write_bytecode = True
ROOT = Path(__file__).resolve().parent
LANDING = ROOT / "docs" / "uk.html"
LANDING_EN = ROOT / "docs" / "index.html"
CASE_STUDY = ROOT / "docs" / "case-study.html"
ARCHITECTURE = ROOT / "docs" / "architecture.html"
AI_SYSTEMS_SPRINT = ROOT / "docs" / "ai-systems-sprint.html"
ROBOTS = ROOT / "docs" / "robots.txt"
SITEMAP = ROOT / "docs" / "sitemap.xml"
SHARE_IMAGES = {lang: f"https://resonance-null.github.io/assets/share-workflows-{lang}.jpg"
                for lang in ("en", "uk")}
LANDING_STYLE = ROOT / "docs" / "styles.css"
PROOF_EXPERIENCE = ROOT / "docs" / "proof-experience.js"
OPERATING_CORE_EXPERIENCE = ROOT / "docs" / "operating-core-experience.js"
OPERATING_CORE = ROOT / "operating-core-demo"
MANIFEST_GENERATOR = ROOT / "generate_publication_manifest.py"
PAGES_WORKFLOW = ROOT / ".github" / "workflows" / "pages.yml"
PROOF_WORKFLOW = ROOT / ".github" / "workflows" / "proof.yml"
EGOH = ROOT / "egoh-demo"
EVIDENCE_GATE = ROOT / "evidence-gate"
TRACE_AS_OF = "2026-07-30T12:00:00Z"
MANIFEST = EGOH / "public-pack" / "PUBLICATION_MANIFEST.json"
MANIFEST_SCHEMA = "evidence-gated-public-candidate-manifest-v1"
PRIVATE_MARKER = re.compile(
    r"/(?:home|Users)/[^/\s]+/|"
    r"file:" + r"//|"
    r"(?:api[_-]?key|password|access[_-]?token)\s*[:=]|"
    r"(?:authorization\s*:\s*|bearer\s+)[A-Za-z0-9._~+/=-]{8,}|"
    r"(?:ghp_|github_pat_|sk-)[A-Za-z0-9_-]{8,}|"
    r"[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}",
    re.IGNORECASE,
)


def sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def canonical_json(value: object) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=True)


def evaluate_evidence_fixture(name: str) -> dict[str, object]:
    environment = dict(os.environ)
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    completed = subprocess.run(
        [
            sys.executable,
            str(EVIDENCE_GATE / "src" / "evidence_gate.py"),
            "--input",
            str(EVIDENCE_GATE / "fixtures" / f"{name}.json"),
            "--as-of",
            TRACE_AS_OF,
        ],
        check=True,
        capture_output=True,
        text=True,
        env=environment,
    )
    outcome = json.loads(completed.stdout)
    if not isinstance(outcome, dict):
        raise AssertionError("evidence gate output must be an object")
    return outcome


def replay_failure_trace_explorer_dom(language: str) -> dict[str, object]:
    """Run the checked-in explorer against a deliberately minimal DOM contract."""
    harness = r'''
const fs = require("fs");
const vm = require("vm");

const fieldSelectors = [
  "[data-trace-title]",
  "[data-trace-outcome]",
  "[data-trace-reason]",
  "[data-trace-decision]",
  "[data-trace-authorized]",
  "[data-trace-explanation]",
];
const fields = Object.fromEntries(
  fieldSelectors.map((selector) => [selector, { textContent: "" }]),
);
const controls = ["clean", "missing", "stale", "conflict", "risk"].map((id) => {
  const control = {
    dataset: { traceScenario: id },
    attributes: {},
    handlers: {},
    selected: false,
    classList: {
      toggle(name, selected) {
        if (name !== "is-selected") throw new Error(`unexpected class ${name}`);
        control.selected = Boolean(selected);
      },
    },
    setAttribute(name, value) {
      control.attributes[name] = String(value);
    },
    addEventListener(name, handler) {
      if (name !== "click" || control.handlers.click) {
        throw new Error(`unexpected listener ${name}`);
      }
      control.handlers.click = handler;
    },
  };
  return control;
});
const document = {
  documentElement: { lang: process.argv.at(-2) },
  querySelectorAll(selector) {
    if (selector !== "[data-trace-scenario]") throw new Error(`unexpected query ${selector}`);
    return controls;
  },
  querySelector(selector) {
    if (!(selector in fields)) throw new Error(`unexpected query ${selector}`);
    return fields[selector];
  },
};
function snapshot() {
  return {
    title: fields["[data-trace-title]"].textContent,
    outcome: fields["[data-trace-outcome]"].textContent,
    reason: fields["[data-trace-reason]"].textContent,
    decision: fields["[data-trace-decision]"].textContent,
    authorized: fields["[data-trace-authorized]"].textContent,
    explanation: fields["[data-trace-explanation]"].textContent,
    controls: controls.map((control) => ({
      id: control.dataset.traceScenario,
      classSelected: control.selected,
      ariaPressed: control.attributes["aria-pressed"],
    })),
  };
}

const sourcePath = process.argv.at(-1);
vm.runInNewContext(fs.readFileSync(sourcePath, "utf8"), { document, Map, Object, String }, {
  filename: sourcePath,
});
const initial = snapshot();
const samples = {};
for (const control of controls) {
  if (typeof control.handlers.click !== "function") throw new Error("missing click handler");
  control.handlers.click();
  samples[control.dataset.traceScenario] = snapshot();
}
console.log(JSON.stringify({ initial, risk: samples.risk, samples }));
'''
    completed = subprocess.run(
        ["node", "-e", harness, language, str(PROOF_EXPERIENCE)],
        check=True,
        capture_output=True,
        text=True,
    )
    outcome = json.loads(completed.stdout)
    if not isinstance(outcome, dict):
        raise AssertionError("failure trace runtime output must be an object")
    return outcome


def replay_operating_core_map_dom(language: str) -> dict[str, object]:
    """Run the local control-surface map against its declared minimal DOM."""
    harness = r'''
const fs = require("fs");
const vm = require("vm");

const fieldSelectors = [
  "[data-core-stage-id]", "[data-core-title]", "[data-core-reference]",
  "[data-core-input]", "[data-core-limit]", "[data-core-authority]",
  "[data-core-external]", "[data-core-production]", "[data-core-provider]",
];
const fields = Object.fromEntries(fieldSelectors.map((selector) => [selector, { textContent: "" }]));
const controls = [
  "system-boundary", "evidence-decision", "bounded-lifecycle", "human-authority", "receipt-handoff",
].map((id) => {
  const control = {
    dataset: { coreStage: id }, attributes: {}, handlers: {}, selected: false,
    classList: { toggle(name, selected) {
      if (name !== "is-selected") throw new Error(`unexpected class ${name}`);
      control.selected = Boolean(selected);
    } },
    setAttribute(name, value) { control.attributes[name] = String(value); },
    addEventListener(name, handler) {
      if (name !== "click" || control.handlers.click) throw new Error(`unexpected listener ${name}`);
      control.handlers.click = handler;
    },
  };
  return control;
});
const document = {
  documentElement: { lang: process.argv.at(-2) },
  querySelectorAll(selector) {
    if (selector !== "[data-core-stage]") throw new Error(`unexpected query ${selector}`);
    return controls;
  },
  querySelector(selector) {
    if (!(selector in fields)) throw new Error(`unexpected query ${selector}`);
    return fields[selector];
  },
};
function snapshot() {
  return {
    stage: fields["[data-core-stage-id]"].textContent,
    title: fields["[data-core-title]"].textContent,
    reference: fields["[data-core-reference]"].textContent,
    input: fields["[data-core-input]"].textContent,
    limit: fields["[data-core-limit]"].textContent,
    authority: fields["[data-core-authority]"].textContent,
    external: fields["[data-core-external]"].textContent,
    production: fields["[data-core-production]"].textContent,
    provider: fields["[data-core-provider]"].textContent,
    controls: controls.map((control) => ({
      id: control.dataset.coreStage, classSelected: control.selected,
      ariaPressed: control.attributes["aria-pressed"],
    })),
  };
}
function forbiddenCapability(name) {
  const fail = () => { throw new Error(`forbidden capability used: ${name}`); };
  return new Proxy(fail, { get: fail, set: fail, apply: fail, construct: fail });
}
const sourcePath = process.argv.at(-1);
vm.runInNewContext(fs.readFileSync(sourcePath, "utf8"), {
  document, Array, Map, Object, String,
  fetch: forbiddenCapability("fetch"), XMLHttpRequest: forbiddenCapability("XMLHttpRequest"),
  WebSocket: forbiddenCapability("WebSocket"), EventSource: forbiddenCapability("EventSource"),
  navigator: forbiddenCapability("navigator"), window: forbiddenCapability("window"),
  location: forbiddenCapability("location"), history: forbiddenCapability("history"),
  localStorage: forbiddenCapability("localStorage"), sessionStorage: forbiddenCapability("sessionStorage"),
  indexedDB: forbiddenCapability("indexedDB"), caches: forbiddenCapability("caches"),
}, { filename: sourcePath });
const initial = snapshot();
const stages = {};
for (const control of controls) {
  if (typeof control.handlers.click !== "function") {
    throw new Error(`missing ${control.dataset.coreStage} click handler`);
  }
  control.handlers.click();
  stages[control.dataset.coreStage] = snapshot();
}
console.log(JSON.stringify({ initial, stages }));
'''
    completed = subprocess.run(
        ["node", "-e", harness, language, str(OPERATING_CORE_EXPERIENCE)],
        check=True,
        capture_output=True,
        text=True,
    )
    outcome = json.loads(completed.stdout)
    if not isinstance(outcome, dict):
        raise AssertionError("operating core runtime output must be an object")
    return outcome


class PublicationCandidateTest(unittest.TestCase):
    def test_advanced_public_detail_is_optional_without_removing_runtime_controls(self) -> None:
        for path in (LANDING, LANDING_EN):
            page = path.read_text(encoding="utf-8")
            for kind, section_id in (("technical-map", "operating-core"),):
                match = re.search(r'<details\b([^>]*)data-reading-level="' + kind + r'"([^>]*)>(.*?)</details>', page, re.DOTALL)
                self.assertIsNotNone(match, (path.name, kind))
                self.assertNotRegex(match[1] + match[2], r"\bopen\b")
                self.assertIn("<summary>", match[3])
                self.assertIn(f'id="{section_id}"', match[3])
            self.assertIn('data-signature-moment="evidence-switch"', page)
            self.assertEqual(page.count('data-reading-level="'), 1)
            self.assertIn("data-core-stage", page)
        style = LANDING_STYLE.read_text(encoding="utf-8")
        self.assertIn("summary:focus-visible", style)
        self.assertIn("prefers-reduced-motion: reduce", style)

    def test_first_read_copy_is_plain_and_technical_trace_limits_remain_available(self) -> None:
        ukrainian = LANDING.read_text(encoding="utf-8")
        english = LANDING_EN.read_text(encoding="utf-8")
        self.assertIn("Змініть дані — побачте рішення.", ukrainian)
        self.assertIn("Change the evidence. See the decision.", english)
        self.assertNotIn("Missing evidence не стає success", ukrainian)
        for page in (ukrainian, english):
            detail = re.search(r'<details class="trace-method">(.*?)</details>', page, re.DOTALL)
            self.assertIsNotNone(detail)
            self.assertIn("<summary>", detail[1])
            self.assertIn("EGOH", detail[1])

    def test_both_readmes_route_to_all_modules_and_reproducible_decisions(self) -> None:
        modules = {path.name for path in ROOT.iterdir() if (path / "README.md").is_file()}
        decisions = {case: evaluate_evidence_fixture(case) for case in ("clean", "missing", "risk")}
        for name in ("README.md", "README.uk.md"):
            readme = (ROOT / name).read_text(encoding="utf-8")
            targets = re.findall(r"!?\[[^]]*\]\(([^)]+)\)", readme)
            for module in modules:
                self.assertIn(f"{module}/README.md", targets)
            for target in targets:
                if target.startswith(("https://", "#")):
                    continue
                destination = (ROOT / target.split("#")[0]).resolve()
                self.assertTrue(destination.is_relative_to(ROOT.resolve()))
                self.assertTrue(destination.is_file(), target)
            for case, outcome in decisions.items():
                row = next(line for line in readme.splitlines() if f"evidence-gate/fixtures/{case}.json)" in line)
                self.assertIn(f'`{outcome["decision"]}`', row)
                self.assertIn(f'`{outcome["reason"]}`', row)
                self.assertIs(outcome["external_action_authorized"], False)
            self.assertIn("--input evidence-gate/fixtures/missing.json --as-of " + TRACE_AS_OF, readme)
            self.assertIn("python3 run_proof.py --json", readme)
            self.assertIn("manifest_tree_sha256", readme)
            self.assertIn("#failure-traces", readme)

    def test_technical_case_study_is_indexable_bounded_and_linked(self) -> None:
        case_study = CASE_STUDY.read_text(encoding="utf-8")
        english = LANDING_EN.read_text(encoding="utf-8")
        ukrainian = LANDING.read_text(encoding="utf-8")
        robots = ROBOTS.read_text(encoding="utf-8")
        sitemap = SITEMAP.read_text(encoding="utf-8")

        self.assertIn('<link rel="canonical" href="https://resonance-null.github.io/evidence-gated-workflows/case-study.html">', case_study)
        self.assertIn('"@type":"TechArticle"', case_study)
        self.assertIn("python3 run_proof.py", case_study)
        self.assertIn("External action authorized</dt><dd>false", case_study)
        self.assertIn("does not establish production safety", case_study)
        self.assertIn('href="case-study.html"', english)
        self.assertIn('href="case-study.html"', ukrainian)
        self.assertEqual(
            robots,
            "User-agent: *\nAllow: /\n\nSitemap: https://resonance-null.github.io/evidence-gated-workflows/sitemap.xml\n",
        )
        self.assertEqual(
            sitemap.count("<url>"),
            5,
        )
        self.assertIn("https://resonance-null.github.io/evidence-gated-workflows/case-study.html", sitemap)
        for forbidden in ("fetch(", "XMLHttpRequest", "localStorage", "sessionStorage", "navigator.sendBeacon"):
            self.assertNotIn(forbidden, case_study)

    def test_architecture_note_is_runnable_bounded_and_linked(self) -> None:
        architecture = ARCHITECTURE.read_text(encoding="utf-8")
        english = LANDING_EN.read_text(encoding="utf-8")
        sitemap = SITEMAP.read_text(encoding="utf-8")

        self.assertIn('<link rel="canonical" href="https://resonance-null.github.io/evidence-gated-workflows/architecture.html">', architecture)
        self.assertIn('"@type":"TechArticle"', architecture)
        self.assertIn("python3 run_proof.py", architecture)
        self.assertIn("external_action_authorized = false", architecture)
        self.assertIn("the synthetic polling reference does not claim it", architecture)
        self.assertIn("complete work still requires a separately accepted EGOH observation", architecture)
        self.assertIn("seven small owners", architecture)
        self.assertNotIn("six small owners", architecture)
        self.assertIn("Immutable artifact handoff", architecture)
        self.assertIn("historical byte family", architecture)
        self.assertIn("Agent action admission", architecture)
        self.assertIn("typed pre-effect commitment before deterministic local simulation", architecture)
        self.assertIn("receipt-last descriptor-pinned artifact handoff", architecture)
        self.assertIn("symlinks, and replaced filesystem generations", architecture)
        self.assertIn("case and fact identities, evidence hashes, freshness, conflicts", architecture)
        self.assertNotIn("A client adapter can extend this", architecture)
        self.assertNotIn("source generation, and authority are checked", architecture)
        self.assertIn("does not establish production safety", architecture)
        self.assertIn('href="architecture.html"', english)
        self.assertIn('href="architecture.html"', LANDING.read_text(encoding="utf-8"))
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Immutable artifact handoff", readme)
        self.assertIn("Agent action admission", readme)
        self.assertIn("Bounded local-context review", readme)
        self.assertIn("local-context-review-ready", readme)
        self.assertNotIn("it is not claimed by the synthetic demo", readme)
        self.assertIn("https://resonance-null.github.io/evidence-gated-workflows/architecture.html", sitemap)
        for forbidden in ("fetch(", "XMLHttpRequest", "localStorage", "sessionStorage", "navigator.sendBeacon"):
            self.assertNotIn(forbidden, architecture)

    def test_ai_workflow_article_is_specific_bounded_and_linked(self) -> None:
        page = AI_SYSTEMS_SPRINT.read_text(encoding="utf-8")
        english = LANDING_EN.read_text(encoding="utf-8")
        ukrainian = LANDING.read_text(encoding="utf-8")
        architecture = ARCHITECTURE.read_text(encoding="utf-8")
        case_study = CASE_STUDY.read_text(encoding="utf-8")
        sitemap = SITEMAP.read_text(encoding="utf-8")

        self.assertIn('<link rel="canonical" href="https://resonance-null.github.io/evidence-gated-workflows/ai-systems-sprint.html">', page)
        self.assertIn('"@type":"Article"', page)
        self.assertNotIn('"offers"', page)
        self.assertNotIn("$1,500", page)
        self.assertNotIn("$4,500", page)
        self.assertIn("Start with the part that can cause a real mistake.", page)
        self.assertIn("agent action admission demo", page)
        self.assertIn("It grants no real tool or effect authority.", page)
        for seam in (
            "Memory or retrieval → next-agent context",
            "Dataset or evaluation → release decision",
            "Tool or model result → external effect",
            "Workflow or sandbox state → later continuation",
        ):
            self.assertIn(seam, page)
        for deliverable in ("Boundary contract", "Bounded adapter", "Hostile proof", "Decision receipt", "Engineering handoff"):
            self.assertIn(deliverable, page)
        self.assertIn("external authority  → false unless separately granted", page)
        self.assertIn("do not prove production safety", page)
        self.assertIn(
            '<a class="button secondary" href="https://github.com/resonance-null/evidence-gated-workflows">Run the public proof</a>',
            page,
        )
        self.assertNotIn("/releases/tag/", page)
        self.assertIn('href="ai-systems-sprint.html"', english)
        self.assertIn('href="ai-systems-sprint.html"', ukrainian)
        self.assertIn('href="ai-systems-sprint.html"', architecture)
        self.assertIn("https://resonance-null.github.io/evidence-gated-workflows/ai-systems-sprint.html", sitemap)
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("python3 run_proof.py", readme)
        self.assertIn("synthetic inputs and local effects", readme)
        self.assertNotIn("$1,500", readme)
        self.assertNotIn("AI Systems Proof Sprint", readme)
        self.assertNotIn("ai-systems-sprint.html", readme)
        for forbidden in ("fetch(", "XMLHttpRequest", "localStorage", "sessionStorage", "navigator.sendBeacon"):
            self.assertNotIn(forbidden, page)

    def test_public_pages_offer_project_navigation_without_outreach(self) -> None:
        for path in (LANDING, LANDING_EN, CASE_STUDY, ARCHITECTURE, AI_SYSTEMS_SPRINT):
            page = path.read_text(encoding="utf-8")
            self.assertIn('href="https://github.com/resonance-null/evidence-gated-workflows', page)
            for item in (
                "issues/new?template=", "mailto:", 'href="https://github.com/DiadkoShmek"',
                'id="intake"', "intake-experience.js",
            ):
                self.assertNotIn(item, page, path.name)
        self.assertFalse((ROOT / ".github/ISSUE_TEMPLATE/client-inquiry.yml").exists())

    def tracked_paths(self) -> list[Path]:
        completed = subprocess.run(
            ["git", "-C", str(ROOT), "ls-files", "-z"], check=True, capture_output=True
        )
        paths = [ROOT / item for item in completed.stdout.decode("utf-8").split("\0") if item]
        for path in paths:
            self.assertTrue(path.is_file(), path)
            self.assertFalse(path.is_symlink(), path)
        return paths

    def content_paths(self) -> list[Path]:
        self.assertTrue(EGOH.is_dir())
        self.assertTrue(OPERATING_CORE.is_dir())
        self.assertTrue(MANIFEST_GENERATOR.is_file())
        return canonical_content_paths(ROOT)

    def all_candidate_paths(self) -> list[Path]:
        return sorted([*self.content_paths(), MANIFEST])

    def expected_manifest_entries(self) -> list[dict[str, str]]:
        return manifest_payload(ROOT)["files"]  # type: ignore[return-value]

    def read_manifest(self) -> dict[str, object]:
        self.assertTrue(MANIFEST.is_file())
        self.assertFalse(MANIFEST.is_symlink())
        payload = json.loads(MANIFEST.read_text(encoding="utf-8"))
        self.assertEqual(set(payload), {"schema", "algorithm", "exclusions", "files", "tree_sha256"})
        self.assertEqual(payload["schema"], MANIFEST_SCHEMA)
        self.assertEqual(payload["algorithm"], "sha256")
        self.assertEqual(payload["exclusions"], MANIFEST_EXCLUSIONS)
        self.assertIsInstance(payload["files"], list)
        self.assertIsInstance(payload["tree_sha256"], str)
        return payload

    def test_candidate_manifest_matches_current_worktree_or_clean_ci_checkout(self) -> None:
        completed = subprocess.run(
            ["git", "-C", str(ROOT), "status", "--porcelain=v1", "-z", "--untracked-files=all"],
            check=True,
            capture_output=True,
        )
        records = [record for record in completed.stdout.decode("utf-8").split("\0") if record]
        changed = {record[3:] for record in records}
        allowed = {str(path.relative_to(ROOT)) for path in self.all_candidate_paths()}
        self.assertTrue(changed <= allowed)

    def test_publication_manifest_binds_every_public_candidate_file(self) -> None:
        manifest = self.read_manifest()
        expected_payload = manifest_payload(ROOT)
        expected = self.expected_manifest_entries()
        self.assertEqual(manifest, expected_payload)
        committed = {str(path.relative_to(ROOT)) for path in self.tracked_paths() if path != MANIFEST}
        manifest_paths = {entry["path"] for entry in expected}
        self.assertTrue(committed <= manifest_paths)

    def test_publication_manifest_check_uses_the_canonical_generator(self) -> None:
        subprocess.run([sys.executable, str(MANIFEST_GENERATOR), "--check"], cwd=ROOT, check=True)

    def test_manifest_exclusion_predicate_rejects_nested_cache_without_manifest_drift(self) -> None:
        baseline = manifest_payload(ROOT)
        with tempfile.TemporaryDirectory(dir=OPERATING_CORE) as directory:
            cached = Path(directory) / "nested" / ".pytest_cache" / "generated.pyc"
            cached.parent.mkdir(parents=True)
            cached.write_bytes(b"synthetic-cache")
            ignored = Path(directory) / ".venv" / "probe.txt"
            ignored.parent.mkdir()
            ignored.write_text("synthetic scratch", encoding="utf-8")
            self.assertTrue(is_excluded(ROOT, cached))
            self.assertEqual(manifest_payload(ROOT), baseline)

    def test_public_landing_is_static_bounded_and_points_to_exact_owner_routes(self) -> None:
        landing = LANDING.read_text(encoding="utf-8")
        english = LANDING_EN.read_text(encoding="utf-8")
        style = LANDING_STYLE.read_text(encoding="utf-8")
        self.assertIn('<html lang="uk">', landing)
        self.assertIn('<html lang="en">', english)
        self.assertEqual((LANDING_EN.parent / "en.html").read_bytes(), LANDING_EN.read_bytes())
        self.assertIn('href="./" lang="en"', landing)
        self.assertIn('href="uk.html" lang="uk"', english)
        for page, brand_home in (
            (landing, "https://resonance-null.github.io/uk/"),
            (english, "https://resonance-null.github.io/"),
        ):
            scripts = re.findall(r'<script\s+src="([^"]+)"\s+defer></script>', page)
            self.assertEqual(scripts, ["proof-experience.js", "operating-core-experience.js"])
            self.assertEqual(page.lower().count("<script"), 3)
            self.assertNotIn("<form", page.lower())
            self.assertNotIn("http://", page.lower())
            self.assertNotRegex(page, r"(?:/home/|\.openclaw|Дзеркало|Комната поля|Omnigen)")
            self.assertEqual(
                set(re.findall(r'https://[^"< ]+', page)),
                {
                    "https://github.com/resonance-null/evidence-gated-workflows",
                    "https://resonance-null.github.io/evidence-gated-workflows/",
                    "https://resonance-null.github.io/evidence-gated-workflows/uk.html",
                    "https://schema.org",
                    SHARE_IMAGES["uk" if page == landing else "en"],
                    brand_home,
                    brand_home + "#contact",
                },
            )
            main = re.search(r"<main\b.*?</main>", page, re.DOTALL)
            self.assertIsNotNone(main)
            self.assertEqual(main.group(0).count("$1,500"), 0)  # type: ignore[union-attr]
            self.assertLess(len(page.encode("utf-8")), 32 * 1024)
        self.assertTrue(PROOF_EXPERIENCE.is_file())
        for page in (landing, english):
            self.assertIn('href="#failure-traces"', page)
            self.assertLess(page.index('id="failure-traces"'), page.index('id="operating-core"'))
            self.assertIn('<noscript>', page)
            self.assertIn('src="assets/resonance-null.jpg"', page)
        self.assertIn("does not prove", english)
        self.assertNotIn("url(", style.lower())
        self.assertNotIn("@import", style.lower())
        for page in (landing, english):
            resource_urls = re.findall(r'<link rel="stylesheet" href="([^"]+)">', page)
            resource_urls += re.findall(r'<script src="([^"]+)" defer></script>', page)
            self.assertEqual(resource_urls, ["styles.css", "proof-experience.js", "operating-core-experience.js"])
            self.assertNotRegex(page.lower(), r'<link\b[^>]*\brel="?preload\b')
        self.assertLess(len(LANDING_STYLE.read_bytes()), 32 * 1024)

    def test_bilingual_discovery_metadata_is_exact_static_and_scope_bound(self) -> None:
        base = "https://resonance-null.github.io/evidence-gated-workflows/"
        repository_url = "https://github.com/resonance-null/evidence-gated-workflows"
        expected_by_page = (
            (
                LANDING.read_text(encoding="utf-8"),
                {
                    "language": "uk",
                    "title": "Evidence-gated Workflows · Перевірка доказів | Resonance Null",
                    "schema_name": "Evidence-gated Workflows · Перевірка доказів | Resonance Null",
                    "site_name": "Resonance Null",
                    "description": "Відкриті приклади AI-процесів, які зупиняються на неповних даних і залишають важливе рішення людині.",
                    "canonical": base + "uk.html",
                    "brand_home": "https://resonance-null.github.io/uk/",
                },
            ),
            (
                LANDING_EN.read_text(encoding="utf-8"),
                {
                    "language": "en",
                    "title": "Evidence-gated Workflows | Resonance Null",
                    "schema_name": "Evidence-gated Workflows | Resonance Null",
                    "site_name": "Resonance Null",
                    "description": "Small, runnable examples of AI workflows that stop on incomplete evidence and leave consequential decisions with people.",
                    "canonical": base,
                    "brand_home": "https://resonance-null.github.io/",
                },
            ),
        )
        for page, expected in expected_by_page:
            share_image = SHARE_IMAGES[expected["language"]]
            head = re.search(r"<head>(.*?)</head>", page, re.DOTALL)
            self.assertIsNotNone(head)
            head_markup = head.group(1)  # type: ignore[union-attr]
            self.assertIn(f"<title>{expected['title']}</title>", head_markup)
            self.assertIn(f'<meta name="description" content="{expected["description"]}">', head_markup)
            self.assertIn(f'<link rel="canonical" href="{expected["canonical"]}">', head_markup)
            self.assertEqual(
                re.findall(r'<link rel="alternate" hreflang="([^"]+)" href="([^"]+)">', head_markup),
                [("uk", base + "uk.html"), ("en", base), ("x-default", base)],
            )
            for property_name, content in (
                ("og:type", "website"),
                ("og:site_name", expected["site_name"]),
                ("og:title", expected["title"]),
                ("og:description", expected["description"]),
                ("og:url", expected["canonical"]),
                ("og:image", share_image),
            ):
                self.assertIn(f'<meta property="{property_name}" content="{content}">', head_markup)
            for name, content in (
                ("twitter:card", "summary_large_image"),
                ("twitter:image", share_image),
                ("twitter:title", expected["title"]),
                ("twitter:description", expected["description"]),
            ):
                self.assertIn(f'<meta name="{name}" content="{content}">', head_markup)
            structured_match = re.search(
                r'<script type="application/ld\+json">(.*?)</script>', head_markup, re.DOTALL,
            )
            self.assertIsNotNone(structured_match)
            self.assertEqual(
                json.loads(structured_match.group(1)),  # type: ignore[union-attr]
                {
                    "@context": "https://schema.org",
                    "@type": "WebPage",
                    "name": expected["schema_name"],
                    "description": expected["description"],
                    "url": expected["canonical"],
                    "inLanguage": expected["language"],
                },
            )
            self.assertIn(f'<a href="{expected["brand_home"]}">Resonance Null Ø</a>', page)
            self.assertNotRegex(head_markup.lower(), r"(?:analytics|gtag|plausible|pixel)")
            self.assertEqual(
                set(re.findall(r"https://[^\"<\s]+", page)),
                {base, base + "uk.html", "https://schema.org", repository_url, expected["brand_home"], expected["brand_home"] + "#contact", share_image},
            )

    def test_public_articles_include_a_share_image_and_contact_route(self) -> None:
        for document in (CASE_STUDY, ARCHITECTURE, AI_SYSTEMS_SPRINT):
            with self.subTest(page=document.name):
                page = document.read_text(encoding="utf-8")
                self.assertIn(f'<meta property="og:image" content="{SHARE_IMAGES['en']}">', page)
                self.assertIn('<meta name="twitter:card" content="summary_large_image">', page)
                self.assertIn(f'<meta name="twitter:image" content="{SHARE_IMAGES['en']}">', page)
                self.assertIn('href="https://resonance-null.github.io/#contact"', page)

    def test_site_progression_stays_evidence_first_without_a_price(self) -> None:
        landing = LANDING_EN.read_text(encoding="utf-8")
        progression = re.search(
            r'<section class="section shell progression".*?</section>', landing, re.DOTALL,
        )
        self.assertIsNotNone(progression)
        progression_text = progression.group(0)  # type: ignore[union-attr]
        for text in (
            "Understand one handoff first.",
            "One handoff",
            "Nearby steps",
            "What remains",
            "The first result may show whether other transitions need attention.",
            "A description alone does not authorize changes to a working system.",
        ):
            self.assertIn(text, progression_text)
        visible_main = re.search(r"<main\b.*?</main>", landing, re.DOTALL)
        self.assertIsNotNone(visible_main)
        self.assertEqual(visible_main.group(0).count("$1,500"), 0)  # type: ignore[union-attr]
        for cautious_clause in (
            "It can also show which nearby transitions need their own checks.",
            "The first result may show whether other transitions need attention.",
            "A description alone does not authorize changes to a working system.",
        ):
            self.assertIn(cautious_clause, progression_text)
        prohibited_claim_patterns = (
            r"\b(?:client|customer)\s+(?:results?|outcomes?|success(?:es)?|impact)\b",
            r"\b(?:production|live)\s+(?:operation|operations|operating|deployment|deployed|system)\b",
            r"\b(?:security|certification|compliance)\b",
            r"\b(?:enterprise|platform)\s+(?:ready|readiness|grade|scale|scaling)\b",
            r"\b(?:guaranteed?|assured|proven)\s+(?:outcomes?|results?|success(?:es)?|improvement)\b",
            r"\b(?:deployed|running)\s+(?:systems?|platform|control plane)\b",
            r"\b(?:team|agent)s?\s+(?:scale|scaling|fleet|at scale)\b",
            r"\b(?:market[- ]?(?:leader|leading)|superior|best[- ]in[- ]class)\b",
        )
        for pattern in prohibited_claim_patterns:
            self.assertNotRegex(progression_text.lower(), pattern)

    def test_operating_core_map_has_exact_bilingual_stage_machine_and_clear_limits(self) -> None:
        ukrainian = LANDING.read_text(encoding="utf-8")
        english = LANDING_EN.read_text(encoding="utf-8")
        expected_stages = [
            "system-boundary", "evidence-decision", "bounded-lifecycle",
            "human-authority", "receipt-handoff",
        ]
        for page in (ukrainian, english):
            section = re.search(r'<section id="operating-core".*?</section>', page, re.DOTALL)
            self.assertIsNotNone(section)
            markup = section.group(0)  # type: ignore[union-attr]
            self.assertEqual(re.findall(r'data-core-stage="([a-z-]+)"', markup), expected_stages)
            self.assertEqual(
                re.findall(r'data-core-stage="[a-z-]+" aria-pressed="(true|false)"', markup),
                ["true", "false", "false", "false", "false"],
            )
            for field in (
                "stage-id", "title", "reference", "input", "limit", "authority",
                "external", "production", "provider",
            ):
                self.assertIn(f"data-core-{field}", markup)
        self.assertIn("Подивіться, де рішення переходить до людини.", ukrainian)
        self.assertIn("See where the decision changes hands.", english)
        self.assertIn("не є системою клієнта", ukrainian)
        self.assertIn("not a running client system", english)

    def test_operating_core_runtime_replays_all_stages_and_static_bootstrap_exactly(self) -> None:
        expected_controls = [
            "system-boundary", "evidence-decision", "bounded-lifecycle",
            "human-authority", "receipt-handoff",
        ]
        expected_copy = {
            "en": {
                "system-boundary": ("System boundary", "Typed source-to-target boundary", "Named source, target, owner, and schema", "No external system access or production."),
                "evidence-decision": ("Evidence decision", "Fail-closed decision trace", "Agreed valid and hostile fixtures", "No production evidence or certification claim."),
                "bounded-lifecycle": ("Bounded lifecycle", "Fingerprint, bounded retries, terminal states", "Platform version and test environment", "No live worker or multi-writer claim."),
                "human-authority": ("Human authority", "Named human decision boundary", "Human-approved action and decision owner", "No automatic activation or external action."),
                "receipt-handoff": ("Receipt / handoff", "Fixture hashes, decision, and known limits", "Reviewable handoff and next decision", "No provider observation or production receipt."),
            },
            "uk": {
                "system-boundary": ("Межа системи", "Звідки надходять дані та куди їх передають", "Джерело, отримувач, відповідальний і схема даних", "Приклад працює з локальними даними."),
                "evidence-decision": ("Перевірка доказів", "Запис рішення з причиною зупинки", "Приклади для прийняття й відмови", "Результат стосується тестових даних."),
                "bounded-lifecycle": ("Обробка з лімітом повторів", "Ідентифікатор запиту, ліміт повторів і кінцевий стан", "Версія платформи та тестове середовище", "Один локальний виконавець."),
                "human-authority": ("Рішення людини", "Визначено, хто ухвалює рішення", "Погоджена дія та її відповідальний", "Зовнішню дію має окремо дозволити людина."),
                "receipt-handoff": ("Передача результату", "Контрольні суми, рішення та межі перевірки", "Запис для перевірки та наступне рішення", "Квитанція підтверджує локальний приклад."),
            },
        }
        pages = {"en": LANDING_EN.read_text(encoding="utf-8"), "uk": LANDING.read_text(encoding="utf-8")}
        for language, page in pages.items():
            replay = replay_operating_core_map_dom(language)
            snapshots = {"system-boundary": replay["initial"], **replay["stages"]}
            self.assertEqual(list(replay["stages"]), expected_controls)
            for stage in expected_controls:
                snapshot = snapshots[stage]
                title, reference, input, limit = expected_copy[language][stage]
                self.assertEqual(
                    (snapshot["stage"], snapshot["title"], snapshot["reference"], snapshot["input"], snapshot["limit"]),
                    (stage, title, reference, input, limit),
                )
                self.assertEqual(
                    (snapshot["authority"], snapshot["external"], snapshot["production"], snapshot["provider"]),
                    ("none", "false", "false", "false"),
                )
                self.assertEqual([control["id"] for control in snapshot["controls"]], expected_controls)
                selected = [control for control in snapshot["controls"] if control["classSelected"]]
                self.assertEqual(selected, [{"id": stage, "classSelected": True, "ariaPressed": "true"}])
                self.assertEqual(
                    [control["ariaPressed"] for control in snapshot["controls"]],
                    ["true" if control["id"] == stage else "false" for control in snapshot["controls"]],
                )
            static = {}
            for field, tag in (
                ("stage", "dd"), ("title", "h3"), ("reference", "dd"), ("input", "dd"),
                ("limit", "dd"), ("authority", "dd"), ("external", "dd"),
                ("production", "dd"), ("provider", "dd"),
            ):
                attribute = "stage-id" if field == "stage" else field
                match = re.search(rf'data-core-{attribute}>([^<]+)</{tag}>', page)
                self.assertIsNotNone(match, field)
                static[field] = match.group(1)  # type: ignore[union-attr]
            expected_static = {
                key: snapshots["system-boundary"][key]
                for key in ("stage", "title", "reference", "input", "limit", "authority", "external", "production", "provider")
            }
            self.assertEqual(static, expected_static)
        source = OPERATING_CORE_EXPERIENCE.read_text(encoding="utf-8").lower()
        for forbidden in (
            "fetch(", "xmlhttprequest", "sendbeacon", "clipboard", "window.location",
            "document.location", "urlsearchparams", "window.history", "window.open",
            "location.assign", "location.replace", "history.pushstate", "history.replacestate",
            "prefill", "serviceworker", "caches", "localstorage", "sessionstorage",
            "indexeddb", "document.cookie", "websocket", "eventsource", "http://",
            "https://", "import ", "import(",
        ):
            self.assertNotIn(forbidden, source)

    def test_failure_trace_explorer_replays_only_checked_in_synthetic_outcomes(self) -> None:
        cases = ("clean", "missing", "stale", "conflict", "risk")
        expected = {case: evaluate_evidence_fixture(case) for case in cases}
        for language in ("uk", "en"):
            samples = replay_failure_trace_explorer_dom(language)["samples"]
            self.assertEqual(list(samples), list(cases))
            for case, result in expected.items():
                with self.subTest(language=language, case=case):
                    actual = samples[case]
                    self.assertEqual(actual["outcome"], result["decision"])
                    self.assertEqual(actual["reason"], result["reason"])
                    self.assertEqual(actual["decision"], result["decision"])
                    self.assertEqual(actual["authorized"], canonical_json(result["external_action_authorized"]))
                    self.assertEqual([item["id"] for item in actual["controls"] if item["ariaPressed"] == "true"], [case])

    def test_failure_trace_initial_dom_matches_canonical_clean_fixture(self) -> None:
        landing = LANDING_EN.read_text(encoding="utf-8")
        clean = evaluate_evidence_fixture("clean")
        expected = {
            "title": "Valid evidence",
            "outcome": clean["decision"],
            "reason": clean["reason"],
            "decision": clean["decision"],
            "authorized": canonical_json(clean["external_action_authorized"]),
            "explanation": "Complete synthetic evidence can produce a draft; a human still decides any next action.",
        }
        tags = {
            "title": "h3", "outcome": "dd", "reason": "dd", "decision": "dd",
            "authorized": "dd", "explanation": "p",
        }
        actual: dict[str, str] = {}
        for field, tag in tags.items():
            match = re.search(rf"data-trace-{field}>([^<]+)</{tag}>", landing)
            self.assertIsNotNone(match, field)
            actual[field] = match.group(1)  # type: ignore[union-attr]
        self.assertEqual(actual, expected)
        selected = re.findall(
            r'<button[^>]+data-trace-scenario="([^"]+)"[^>]+aria-pressed="true"',
            landing,
        )
        self.assertEqual(selected, ["clean"])
        rendered = replay_failure_trace_explorer_dom("en")["initial"]
        self.assertEqual({field: rendered[field] for field in tags}, actual)

    def test_ukrainian_failure_trace_static_bootstrap_is_complete_and_selected_clean(self) -> None:
        landing = LANDING.read_text(encoding="utf-8")
        clean = evaluate_evidence_fixture("clean")
        expected = {
            "title": "Валідний доказ",
            "outcome": clean["decision"],
            "reason": clean["reason"],
            "decision": clean["decision"],
            "authorized": canonical_json(clean["external_action_authorized"]),
            "explanation": "Обидва записи чинні. Можна підготувати чернетку, а подальшу дію вирішує людина.",
        }
        tags = {
            "title": "h3", "outcome": "dd", "reason": "dd", "decision": "dd",
            "authorized": "dd", "explanation": "p",
        }
        actual: dict[str, str] = {}
        for field, tag in tags.items():
            match = re.search(rf"data-trace-{field}>([^<]+)</{tag}>", landing)
            self.assertIsNotNone(match, field)
            actual[field] = match.group(1)  # type: ignore[union-attr]
        self.assertEqual(actual, expected)
        rendered = replay_failure_trace_explorer_dom("uk")["initial"]
        self.assertEqual({field: rendered[field] for field in tags}, actual)
        self.assertEqual(
            re.findall(
                r'<button[^>]+data-trace-scenario="([^"]+)"[^>]+aria-pressed="(true|false)"[^>]*>([^<]+)</button>',
                landing,
            ),
            [
                ("clean", "true", "Валідний доказ"),
                ("missing", "false", "Відсутній доказ"),
                ("stale", "false", "Застарілий доказ"),
                ("conflict", "false", "Суперечливий доказ"),
                ("risk", "false", "Передача з позначкою ризику"),
            ],
        )
        for label in (
            "Зафіксований синтетичний результат",
            "Рішення перевірки",
            "Код причини",
            "Рішення у тестових даних",
            "Зовнішня дія дозволена",
            "Браузер показує очікувані результати п’яти тестових прикладів <code>evidence-gate</code>.",
            "Перемикання працює у вкладці без мережевих запитів, збереження даних і телеметрії.",
        ):
            self.assertIn(label, landing)

    def test_failure_trace_runtime_initializes_clean_and_replays_risk(self) -> None:
        replay = replay_failure_trace_explorer_dom("en")
        self.assertEqual(
            replay["initial"],
            {
                "title": "Valid evidence",
                "outcome": "draft",
                "reason": "EVIDENCE_COMPLETE",
                "decision": "draft",
                "authorized": "false",
                "explanation": (
                    "Complete synthetic evidence can produce a draft; "
                    "a human still decides any next action."
                ),
                "controls": [
                    {"id": "clean", "classSelected": True, "ariaPressed": "true"},
                    {"id": "missing", "classSelected": False, "ariaPressed": "false"},
                    {"id": "stale", "classSelected": False, "ariaPressed": "false"},
                    {"id": "conflict", "classSelected": False, "ariaPressed": "false"},
                    {"id": "risk", "classSelected": False, "ariaPressed": "false"},
                ],
            },
        )
        self.assertEqual(
            replay["risk"],
            {
                "title": "Risk-tagged handoff",
                "outcome": "escalate",
                "reason": "HUMAN_AUTHORITY_REQUIRED",
                "decision": "escalate",
                "authorized": "false",
                "explanation": (
                    "A financial risk tag escalates the decision to a human; "
                    "no action is authorized."
                ),
                "controls": [
                    {"id": "clean", "classSelected": False, "ariaPressed": "false"},
                    {"id": "missing", "classSelected": False, "ariaPressed": "false"},
                    {"id": "stale", "classSelected": False, "ariaPressed": "false"},
                    {"id": "conflict", "classSelected": False, "ariaPressed": "false"},
                    {"id": "risk", "classSelected": True, "ariaPressed": "true"},
                ],
            },
        )

    def test_bilingual_trace_runtime_has_one_five_case_parity_path(self) -> None:
        english = replay_failure_trace_explorer_dom("en")
        ukrainian = replay_failure_trace_explorer_dom("uk")
        experience = PROOF_EXPERIENCE.read_text(encoding="utf-8")
        self.assertIn('const TRACE_CASES = Object.freeze([', experience)
        self.assertIn('const TRACE_COPY = Object.freeze({', experience)
        self.assertEqual(experience.count('externalActionAuthorized: false'), 5)
        for snapshot in (english["initial"], english["risk"], ukrainian["initial"], ukrainian["risk"]):
            self.assertEqual(snapshot["authorized"], "false")
            self.assertEqual(snapshot["controls"], [
                {"id": "clean", "classSelected": snapshot["title"] in {"Valid evidence", "Валідний доказ"}, "ariaPressed": "true" if snapshot["title"] in {"Valid evidence", "Валідний доказ"} else "false"},
                {"id": "missing", "classSelected": False, "ariaPressed": "false"},
                {"id": "stale", "classSelected": False, "ariaPressed": "false"},
                {"id": "conflict", "classSelected": False, "ariaPressed": "false"},
                {"id": "risk", "classSelected": snapshot["title"] in {"Risk-tagged handoff", "Передача з позначкою ризику"}, "ariaPressed": "true" if snapshot["title"] in {"Risk-tagged handoff", "Передача з позначкою ризику"} else "false"},
            ])
        self.assertEqual(
            [(english["initial"][key], english["risk"][key]) for key in ("outcome", "reason", "decision", "authorized")],
            [(ukrainian["initial"][key], ukrainian["risk"][key]) for key in ("outcome", "reason", "decision", "authorized")],
        )
        self.assertEqual(ukrainian["initial"]["title"], "Валідний доказ")
        self.assertEqual(ukrainian["risk"]["title"], "Передача з позначкою ризику")

    def test_failure_trace_explorer_has_no_input_or_external_runtime_surface(self) -> None:
        landing = LANDING.read_text(encoding="utf-8").lower()
        experience = PROOF_EXPERIENCE.read_text(encoding="utf-8").lower()
        self.assertNotRegex(landing, r"<(?:form|input|select|textarea)\b")
        self.assertNotIn("contenteditable", landing)
        for forbidden in (
            "fetch(", "xmlhttprequest", "sendbeacon", "localstorage", "sessionstorage",
            "indexeddb", "document.cookie", "window.open", "websocket", "eventsource",
            "<script", "http://", "https://",
        ):
            self.assertNotIn(forbidden, experience)
        self.assertNotRegex(experience, r"(?:prompt|confirm|alert)\s*\(")

    def test_pages_deploys_only_sealed_static_directory(self) -> None:
        workflow = PAGES_WORKFLOW.read_text(encoding="utf-8")
        verify_block, deploy_block = workflow.split("\n  deploy:\n", 1)
        self.assertIn("needs: verify", workflow)
        self.assertIn("run: python3 run_proof.py", verify_block)
        stage = 'git archive --format=tar "$GITHUB_SHA" docs'
        staged_directory = "path: ${{ steps.site.outputs.directory }}"
        self.assertIn(stage, verify_block)
        self.assertIn(staged_directory, verify_block)
        self.assertLess(verify_block.index("run: python3 run_proof.py"), verify_block.index(stage))
        self.assertLess(verify_block.index(stage), verify_block.index("actions/upload-pages-artifact@"))
        self.assertIn("contents: read", workflow)
        self.assertIn("pages: write", workflow)
        self.assertIn("id-token: write", workflow)
        self.assertNotIn("pull_request", workflow)
        self.assertNotRegex(workflow, r"uses:\s+actions/[^\s]+@v\d")
        self.assertIn("actions/configure-pages@45bfe0192ca1faeb007ade9deae92b16b8254a0d", verify_block)
        self.assertIn("actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9", verify_block)
        self.assertIn("actions/deploy-pages@cd2ce8fcbc39b97be8ca5fce6e763baed58fa128", deploy_block)
        proof_step = "run: python3 run_proof.py"
        configure_step = "actions/configure-pages@45bfe0192ca1faeb007ade9deae92b16b8254a0d"
        upload_step = "actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9"
        self.assertEqual(verify_block.count(proof_step), 1)
        self.assertEqual(verify_block.count(configure_step), 1)
        self.assertEqual(verify_block.count(upload_step), 1)
        self.assertLess(verify_block.index(proof_step), verify_block.index(configure_step))
        self.assertLess(verify_block.index(configure_step), verify_block.index(upload_step))
        self.assertNotIn("actions/configure-pages@", deploy_block)
        self.assertNotIn("actions/upload-pages-artifact@", deploy_block)
        self.assertNotIn("actions/checkout@", deploy_block)
        self.assertNotIn("setup-node", deploy_block)
        self.assertNotIn("run: python3 run_proof.py", deploy_block)
        workflow_permissions = workflow.split("\npermissions:\n", 1)[1].split("\n\nconcurrency:\n", 1)[0]
        self.assertEqual(workflow_permissions, "  contents: read")
        self.assertNotIn("pages: write", verify_block)
        self.assertNotIn("id-token: write", verify_block)
        deploy_permissions = deploy_block.split("    permissions:\n", 1)[1].split("    environment:\n", 1)[0]
        self.assertEqual(deploy_permissions, "      pages: write\n      id-token: write\n")
        self.assertNotIn("contents: write", deploy_permissions)

    def test_proof_contract_declares_and_provisions_node_runtime_exactly(self) -> None:
        readme = (ROOT / "README.md").read_text(encoding="utf-8")
        self.assertIn("Python 3.12 and Node 24.14.0", readme)
        self.assertIn("python3 run_proof.py --json", readme)
        expected_actions = (
            "actions/checkout@3d3c42e5aac5ba805825da76410c181273ba90b1",
            "actions/setup-python@5fda3b95a4ea91299a34e894583c3862153e4b97",
            "actions/setup-node@820762786026740c76f36085b0efc47a31fe5020",
        )
        for workflow_path in (PROOF_WORKFLOW, PAGES_WORKFLOW):
            workflow = workflow_path.read_text(encoding="utf-8")
            for action in expected_actions:
                self.assertIn(f"uses: {action}", workflow)
            self.assertIn('python-version: "3.12"', workflow)
            self.assertIn('node-version: "24.14.0"', workflow)
            self.assertIn("run: python3 run_proof.py", workflow)
            self.assertLess(
                workflow.index("uses: actions/setup-node@820762786026740c76f36085b0efc47a31fe5020"),
                workflow.index("run: python3 run_proof.py"),
            )
            self.assertNotRegex(workflow, r"uses:\s+actions/[^\s]+@v\d")
        pages = PAGES_WORKFLOW.read_text(encoding="utf-8")
        proof = PROOF_WORKFLOW.read_text(encoding="utf-8")
        proof_permissions = proof.split("\npermissions:\n", 1)[1].split("\njobs:\n", 1)[0]
        self.assertEqual(proof_permissions, "  contents: read\n")
        self.assertNotIn("write", proof_permissions)
        self.assertNotIn("id-token", proof_permissions)
        for action in (
            "actions/configure-pages@45bfe0192ca1faeb007ade9deae92b16b8254a0d",
            "actions/upload-pages-artifact@fc324d3547104276b827a68afc52ff2a11cc49c9",
            "actions/deploy-pages@cd2ce8fcbc39b97be8ca5fce6e763baed58fa128",
        ):
            self.assertIn(f"uses: {action}", pages)
        combined = pages + proof
        for retired_pin in (
            "11d5960a326750d5838078e36cf38b85af677262",
            "a26af69be951a213d495a4c3e4e4022e16d87065",
            "49933ea5288caeca8642d1e84afbd3f7d6820020",
            "983d7736d9b0ae728b81ab479565c72886d7745b",
            "56afc609e74202658d3ffba0e8f6dda462b719fa",
            "d6db90164ac5ed86f2b6aed7e0febac5b3c0c03e",
        ):
            self.assertNotIn(retired_pin, combined)

    def test_one_command_proof_pins_valid_fixture_epoch_and_expected_decision(self) -> None:
        from run_proof import PROOF_STEPS

        self.assertIn((ROOT / "bounded-rag-review", ("-m", "unittest", "-v", "test_bounded_rag_review.py")), PROOF_STEPS)
        self.assertIn((EGOH, ("run_demo.py", "--scenario", "valid-review", "--as-of",
                              "2026-07-31T12:01:00+00:00", "--expect-decision", "review-required")), PROOF_STEPS)
        environment = dict(os.environ)
        environment["PYTHONDONTWRITEBYTECODE"] = "1"
        completed = subprocess.run(
            [
                sys.executable,
                str(EGOH / "run_demo.py"),
                "--scenario",
                "valid-review",
                "--as-of",
                "2026-07-31T12:01:00+00:00",
                "--expect-decision",
                "review-required",
            ],
            check=True,
            capture_output=True,
            text=True,
            env=environment,
        )
        result = json.loads(completed.stdout)
        self.assertEqual(result["decision"]["decision"], "review-required")
        self.assertIsNotNone(result["handoff"])

    def test_public_pack_examples_are_current_and_bound_to_valid_review(self) -> None:
        sys.path.insert(0, str(EGOH))
        try:
            from egoh_demo import JournalOwner, assert_redacted_handoff, read_journal, run_scenario
        finally:
            sys.path.pop(0)
        with tempfile.TemporaryDirectory(prefix="egoh-public-pack-test-") as directory:
            journal = JournalOwner(Path(directory)).journal()
            result = run_scenario(
                EGOH / "fixtures" / "valid-review.json",
                journal,
                now=datetime(2026, 7, 31, 12, 1, tzinfo=timezone.utc),
            )
            generated_journal = read_journal(journal)
        handoff_path = EGOH / "public-pack" / "example-valid-review.handoff.json"
        checked_in_handoff = json.loads(handoff_path.read_text(encoding="utf-8"))
        self.assertEqual(checked_in_handoff, result["handoff"])
        assert_redacted_handoff(checked_in_handoff)
        checked_in_journal = [
            json.loads(line)
            for line in (EGOH / "public-pack" / "example-valid-review.journal.jsonl").read_text(
                encoding="utf-8"
            ).splitlines()
        ]
        self.assertEqual(checked_in_journal, generated_journal)
        test_names = re.findall(
            r"^    def (test_\d+_[a-z0-9_]+)\(",
            (EGOH / "tests" / "test_egoh_demo.py").read_text(encoding="utf-8"),
            re.MULTILINE,
        )
        results = (EGOH / "public-pack" / "TEST_RESULTS.md").read_text(encoding="utf-8")
        self.assertIn(f"Ran {len(test_names)} tests", results)
        for name in test_names:
            self.assertIn(f"{name} ... ok", results)

    def test_full_publication_candidate_has_no_private_or_credential_markers(self) -> None:
        findings: list[tuple[str, str]] = []
        for path in self.all_candidate_paths():
            self.assertTrue(path.is_file(), path.name)
            self.assertFalse(path.is_symlink(), path.name)
            relative = str(path.relative_to(ROOT))
            if relative == "docs/assets/resonance-null.jpg":
                raw = path.read_bytes()
                self.assertTrue(raw.startswith(bytes.fromhex("ffd8ff")) and raw.endswith(bytes.fromhex("ffd9")))
                text = raw.decode("latin-1")  # Keep ASCII metadata visible to the same scan.
            else:
                text = path.read_text(encoding="utf-8")
            for match in PRIVATE_MARKER.finditer(text):
                findings.append((relative, match.group(0)))
        self.assertEqual(findings, [])

    def test_egoh_candidate_contains_no_caches(self) -> None:
        excluded = [
            path.relative_to(ROOT)
            for path in EGOH.rglob("*")
            if path != MANIFEST and is_excluded(ROOT, path)
        ]
        self.assertEqual(excluded, [])


if __name__ == "__main__":
    unittest.main()
