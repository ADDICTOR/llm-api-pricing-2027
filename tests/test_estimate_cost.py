"""Unit tests for the LLM API cost estimator and pricing dataset."""

from __future__ import annotations

import json
import subprocess
import sys
import unittest
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(REPO_ROOT / "scripts"))

import estimate_cost  # noqa: E402


class PricingDatasetTests(unittest.TestCase):
    """Validate structural integrity of data/models-pricing-2026-12.json."""

    def test_dataset_contains_twelve_models_with_valid_rates(self) -> None:
        models = estimate_cost.load_models()
        self.assertEqual(len(models), 12)
        required_keys = {
            "slug",
            "name",
            "provider",
            "tier",
            "input_per_m",
            "cached_per_m",
            "output_per_m",
            "context_k",
            "batch_discount_pct",
        }
        for model in models:
            self.assertTrue(required_keys.issubset(model.keys()))
            self.assertGreaterEqual(model["input_per_m"], 0)
            self.assertGreaterEqual(model["cached_per_m"], 0)
            self.assertGreaterEqual(model["output_per_m"], 0)
            self.assertGreater(model["context_k"], 0)


class CostEstimatorLogicTests(unittest.TestCase):
    """Validate prompt caching, step-function cliffs, batching, and 2027 schedules."""

    @classmethod
    def setUpClass(cls) -> None:
        cls.models = estimate_cost.load_models()

    def test_prompt_caching_blended_math(self) -> None:
        sonnet = estimate_cost.find_model(self.models, "claude-sonnet-5-5")
        est = estimate_cost.estimate_model_cost(
            model=sonnet,
            input_tokens=1_000_000,
            output_tokens=0,
            cache_hit_rate=0.85,
            requests_per_day=1,
        )
        # 0.15 * $2.00 + 0.85 * $0.10 = $0.30 + $0.085 = $0.385
        self.assertAlmostEqual(est.blended_input_per_m, 0.385, places=6)
        self.assertAlmostEqual(est.cost_per_call_usd, 0.385, places=6)
        self.assertAlmostEqual(est.cache_savings_pct, 80.75, places=2)

    def test_claude_haiku_5_5_100k_five_x_cliff(self) -> None:
        haiku = estimate_cost.find_model(self.models, "claude-haiku-5-5")
        under = estimate_cost.estimate_model_cost(
            model=haiku, input_tokens=100_000, output_tokens=10_000
        )
        over = estimate_cost.estimate_model_cost(
            model=haiku, input_tokens=100_001, output_tokens=10_000
        )
        self.assertFalse(under.cliff_triggered)
        self.assertTrue(over.cliff_triggered)
        self.assertAlmostEqual(under.effective_input_per_m, 0.10, places=4)
        self.assertAlmostEqual(over.effective_input_per_m, 0.50, places=4)
        self.assertAlmostEqual(over.effective_output_per_m, 2.50, places=4)

    def test_grok_4_7_200k_two_x_cliff_and_no_batch(self) -> None:
        grok = estimate_cost.find_model(self.models, "grok-4-7")
        under = estimate_cost.estimate_model_cost(
            model=grok, input_tokens=200_000, output_tokens=1_000, batch=True
        )
        over = estimate_cost.estimate_model_cost(
            model=grok, input_tokens=200_001, output_tokens=1_000, batch=True
        )
        self.assertFalse(under.cliff_triggered)
        self.assertTrue(over.cliff_triggered)
        self.assertAlmostEqual(under.effective_input_per_m, 2.00, places=4)
        self.assertAlmostEqual(over.effective_input_per_m, 4.00, places=4)
        self.assertAlmostEqual(over.effective_output_per_m, 12.00, places=4)
        self.assertTrue(any("0% async batch discount" in w for w in under.warnings))

    def test_gemini_3_8_flash_jan_2027_two_x_hike(self) -> None:
        flash = estimate_cost.find_model(self.models, "gemini-3-8-flash")
        dec2026 = estimate_cost.estimate_model_cost(
            model=flash, input_tokens=1_000_000, output_tokens=1_000_000, jan2027=False
        )
        jan2027 = estimate_cost.estimate_model_cost(
            model=flash, input_tokens=1_000_000, output_tokens=1_000_000, jan2027=True
        )
        self.assertAlmostEqual(dec2026.cost_per_call_usd, 4.50, places=4)
        self.assertAlmostEqual(jan2027.cost_per_call_usd, 9.00, places=4)

    def test_batch_discount_halves_supported_model_cost(self) -> None:
        sol = estimate_cost.find_model(self.models, "gpt-6-2-sol")
        standard = estimate_cost.estimate_model_cost(
            model=sol, input_tokens=100_000, output_tokens=10_000, batch=False
        )
        batched = estimate_cost.estimate_model_cost(
            model=sol, input_tokens=100_000, output_tokens=10_000, batch=True
        )
        self.assertAlmostEqual(batched.cost_per_call_usd, standard.cost_per_call_usd * 0.5, places=6)


class CliIntegrationTests(unittest.TestCase):
    """Verify CLI invocations and CI budget exit codes."""

    def test_cli_json_and_budget_guard(self) -> None:
        script = str(REPO_ROOT / "scripts" / "estimate_cost.py")
        ok = subprocess.run(
            [
                sys.executable,
                script,
                "--model",
                "deepseek-flash",
                "--input-tokens",
                "10000",
                "--output-tokens",
                "1000",
                "--requests-per-day",
                "100",
                "--json",
                "--budget-monthly-usd",
                "50",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(ok.returncode, 0, msg=ok.stderr)
        payload = json.loads(ok.stdout)
        self.assertEqual(payload["slug"], "deepseek-flash")

        over_budget = subprocess.run(
            [
                sys.executable,
                script,
                "--model",
                "gpt-6-2-astra",
                "--input-tokens",
                "50000",
                "--output-tokens",
                "5000",
                "--requests-per-day",
                "1000",
                "--budget-monthly-usd",
                "10",
            ],
            capture_output=True,
            text=True,
            check=False,
        )
        self.assertEqual(over_budget.returncode, 2)
        self.assertIn("CI BUDGET EXCEEDED", over_budget.stderr)

    def test_cli_rejects_nan_budget_and_over_context_single_model(self) -> None:
        script = str(REPO_ROOT / "scripts" / "estimate_cost.py")
        nan_proc = subprocess.run(
            [sys.executable, script, "--compare", "--budget-monthly-usd", "nan"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(nan_proc.returncode, 2)

        nan_cache = subprocess.run(
            [sys.executable, script, "--model", "deepseek-flash", "--cache-hit", "nan"],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(nan_cache.returncode, 2)

        over_ctx_single = subprocess.run(
            [
                sys.executable, script, "--model", "deepseek-flash",
                "--input-tokens", "150000", "--output-tokens", "1000",
                "--requests-per-day", "1000", "--cache-hit", "0",
                "--budget-monthly-usd", "1500",
            ],
            capture_output=True, text=True, check=False,
        )
        self.assertEqual(over_ctx_single.returncode, 2)
        self.assertIn("CI CONTEXT GATE FAILED", over_ctx_single.stderr)


if __name__ == "__main__":
    unittest.main()
