"""G11: the research path must never reach an execution, wallet, or alerting module.

Isolation is pinned two ways. An AST test fixes the direct intra-package imports of
every research module, and a subprocess test proves that importing them all leaves
`bitpin.broker`, `bitpin.runner`, `bitpin.notify`, `bitpin.paper_first`, `bitpin.llm`,
`bitpin.capital`, and `bitpin.risk` out of `sys.modules`.

`bitpin.api`/`bitpin.markets` are deliberately not asserted absent: the read-only
adapter reaches `bitpin.api` through `bitpin.markets` by design, and that transitive
edge must not be broken to satisfy an isolation test.
"""
import ast
import os
import subprocess
import sys
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))

FORBIDDEN_MODULES = (
    "bitpin.broker", "bitpin.runner", "bitpin.notify", "bitpin.paper_first",
    "bitpin.llm", "bitpin.capital", "bitpin.risk",
)

RESEARCH_MODULES = (
    "memecoin_research", "memecoin_policy", "memecoin_market_data",
    "market_integrity", "candle_analysis", "news_risk", "token_risk",
    "contract_evidence", "execution_feasibility", "research_forecast_journal",
    "research_forecast", "forecast_evaluation", "paper_fill_simulation",
    "research_snapshot", "forecast_governance", "market_regime_evaluation",
)

ALLOWED_INTRA_PACKAGE_IMPORTS = {
    "memecoin_research": (
        "candle_analysis", "contract_evidence", "execution_feasibility",
        "market_integrity", "memecoin_policy", "news_risk", "token_risk",
    ),
    "memecoin_policy": (),
    "memecoin_market_data": ("markets",),
    "market_integrity": (),
    "candle_analysis": (),
    "news_risk": ("memecoin_policy", "news"),
    "token_risk": (),
    "contract_evidence": (),
    "execution_feasibility": (),
    "research_forecast_journal": (),
    "research_forecast": (),
    "forecast_evaluation": (),
    "paper_fill_simulation": ("execution_feasibility",),
    "research_snapshot": (),
    "forecast_governance": ("forecast_evaluation",),
    "market_regime_evaluation": ("market_regime",),
}


def _direct_intra_package_imports(module):
    path = os.path.join(ROOT, "bitpin", module + ".py")
    with open(path, encoding="utf-8") as handle:
        tree = ast.parse(handle.read())
    found = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.ImportFrom):
            if node.level:
                found.add(node.module or "")
            elif (node.module or "").startswith("bitpin"):
                found.add(node.module.split(".")[1] if "." in node.module else node.module)
        elif isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "bitpin" or alias.name.startswith("bitpin."):
                    parts = alias.name.split(".")
                    found.add(parts[1] if len(parts) > 1 else "")
    return found


class ResearchImportAllowlistTests(unittest.TestCase):
    def test_direct_imports_match_the_pinned_allowlist(self):
        for module in RESEARCH_MODULES:
            with self.subTest(module=module):
                self.assertEqual(
                    _direct_intra_package_imports(module),
                    set(ALLOWED_INTRA_PACKAGE_IMPORTS[module]),
                )

    def test_no_research_module_imports_a_forbidden_target(self):
        forbidden = {name.split(".", 1)[1] for name in FORBIDDEN_MODULES}
        for module in RESEARCH_MODULES:
            with self.subTest(module=module):
                self.assertEqual(
                    _direct_intra_package_imports(module) & forbidden, set()
                )

    def test_importing_all_research_modules_loads_no_execution_path(self):
        code = (
            "import sys\n"
            + "".join("import bitpin.%s\n" % module for module in RESEARCH_MODULES)
            + "forbidden = [name for name in %r if name in sys.modules]\n"
            % (FORBIDDEN_MODULES,)
            + "print(','.join(forbidden))\n"
        )
        completed = subprocess.run(
            [sys.executable, "-c", code], cwd=ROOT, capture_output=True, text=True,
            env=dict(os.environ, PYTHONPATH=ROOT), check=True,
        )
        self.assertEqual(completed.stdout.strip(), "")

    def test_memecoin_research_imports_the_feasibility_model(self):
        self.assertIn("execution_feasibility",
                      _direct_intra_package_imports("memecoin_research"))

    def test_paper_fill_simulation_reuses_the_cost_model_only(self):
        self.assertEqual(_direct_intra_package_imports("paper_fill_simulation"),
                         {"execution_feasibility"})
