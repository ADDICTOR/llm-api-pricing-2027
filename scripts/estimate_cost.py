#!/usr/bin/env python3
"""Zero-dependency CLI estimator for late-2026 to 2027 LLM API pricing.

Models prompt-cache hit rates, async Batch / off-peak discounts, step-function
context pricing cliffs (Claude Haiku 5.5 >100K, Grok 4.7 >200K), and the
scheduled Jan 1, 2027 Gemini 3.8 Flash 2x rate standardization.
"""

from __future__ import annotations

import argparse
import json
import math
import sys
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

DEFAULT_DATA_PATH = (
    Path(__file__).resolve().parent.parent / "data" / "models-pricing-2026-12.json"
)
DAYS_PER_MONTH = 30
DAYS_PER_YEAR = 365


@dataclass(frozen=True)
class CostEstimate:
    """Computed cost breakdown and active pricing alerts for one model."""

    slug: str
    name: str
    provider: str
    tier: str
    context_k: int
    effective_input_per_m: float
    effective_cached_per_m: float
    effective_output_per_m: float
    blended_input_per_m: float
    cost_per_call_usd: float
    uncached_cost_per_call_usd: float
    cache_savings_pct: float
    daily_cost_usd: float
    monthly_cost_usd: float
    annual_cost_usd: float
    exceeds_context_window: bool
    cliff_triggered: bool
    warnings: list[str]


def load_models(data_path: Path = DEFAULT_DATA_PATH) -> list[dict[str, Any]]:
    """Load model records from either a wrapped feed object or a bare JSON list."""
    with data_path.open("r", encoding="utf-8") as fh:
        payload = json.load(fh)
    if isinstance(payload, dict) and isinstance(payload.get("models"), list):
        return payload["models"]
    if isinstance(payload, list):
        return payload
    raise ValueError(f"Unexpected pricing JSON structure in {data_path}")


def resolve_effective_rates(
    model: dict[str, Any],
    input_tokens: int,
    jan2027: bool = False,
    batch: bool = False,
) -> tuple[float, float, float, bool, list[str]]:
    """Return (input_rate, cached_rate, output_rate, cliff_triggered, warnings)."""
    input_rate = float(model["input_per_m"])
    cached_rate = float(model["cached_per_m"])
    output_rate = float(model["output_per_m"])
    warnings: list[str] = []
    cliff_triggered = False

    scheduled = model.get("scheduled_change")
    if scheduled:
        if jan2027:
            input_rate = float(scheduled["new_input_per_m"])
            cached_rate = float(scheduled["new_cached_per_m"])
            output_rate = float(scheduled["new_output_per_m"])
            warnings.append(
                f"Applied Jan 1, 2027 schedule: ${input_rate:.2f}/${output_rate:.2f} per 1M."
            )
        else:
            warnings.append(
                f"Jan 1, 2027 alert: rates double to ${scheduled['new_input_per_m']:.2f}/"
                f"${scheduled['new_output_per_m']:.2f} per 1M (use --jan2027 to model)."
            )

    cliff = model.get("context_cliff")
    if cliff and input_tokens > int(cliff["threshold_tokens"]):
        cliff_triggered = True
        input_rate = float(cliff["over_threshold_input_per_m"])
        cached_rate = float(cliff["over_threshold_cached_per_m"])
        output_rate = float(cliff["over_threshold_output_per_m"])
        warnings.append(
            f"Context cliff triggered (>{int(cliff['threshold_tokens']):,} tokens): "
            f"{cliff['multiplier']:g}x rate jump to ${input_rate:.2f}/${output_rate:.2f} per 1M."
        )

    if batch:
        discount_pct = float(model.get("batch_discount_pct", 0))
        if discount_pct > 0:
            factor = 1.0 - (discount_pct / 100.0)
            input_rate *= factor
            cached_rate *= factor
            output_rate *= factor
        else:
            warnings.append(
                f"Batch discount requested, but {model['name']} offers 0% async batch discount."
            )

    return input_rate, cached_rate, output_rate, cliff_triggered, warnings


def estimate_model_cost(
    model: dict[str, Any],
    input_tokens: int,
    output_tokens: int,
    cache_hit_rate: float = 0.0,
    requests_per_day: int = 1,
    jan2027: bool = False,
    batch: bool = False,
) -> CostEstimate:
    """Calculate per-call, daily, 30-day monthly, and annual costs for a model."""
    if input_tokens < 0 or output_tokens < 0:
        raise ValueError("Token counts must be non-negative.")
    if not math.isfinite(cache_hit_rate) or not 0.0 <= cache_hit_rate <= 1.0:
        raise ValueError("cache_hit_rate must be a finite number between 0.0 and 1.0.")
    if requests_per_day < 1:
        raise ValueError("requests_per_day must be at least 1.")

    in_rate, cached_rate, out_rate, cliff_triggered, warnings = resolve_effective_rates(
        model=model,
        input_tokens=input_tokens,
        jan2027=jan2027,
        batch=batch,
    )

    context_k = int(model["context_k"])
    exceeds_context = input_tokens > (context_k * 1000)
    if exceeds_context:
        warnings.append(
            f"Input ({input_tokens:,} tokens) exceeds {context_k}K context window."
        )

    blended_input = (1.0 - cache_hit_rate) * in_rate + cache_hit_rate * cached_rate
    input_m = input_tokens / 1_000_000.0
    output_m = output_tokens / 1_000_000.0

    cost_per_call = input_m * blended_input + output_m * out_rate
    uncached_per_call = input_m * in_rate + output_m * out_rate
    savings_pct = (
        ((uncached_per_call - cost_per_call) / uncached_per_call) * 100.0
        if uncached_per_call > 0
        else 0.0
    )

    daily = cost_per_call * requests_per_day
    monthly = daily * DAYS_PER_MONTH
    annual = daily * DAYS_PER_YEAR

    return CostEstimate(
        slug=str(model["slug"]),
        name=str(model["name"]),
        provider=str(model["provider"]),
        tier=str(model["tier"]),
        context_k=context_k,
        effective_input_per_m=round(in_rate, 6),
        effective_cached_per_m=round(cached_rate, 6),
        effective_output_per_m=round(out_rate, 6),
        blended_input_per_m=round(blended_input, 6),
        cost_per_call_usd=round(cost_per_call, 8),
        uncached_cost_per_call_usd=round(uncached_per_call, 8),
        cache_savings_pct=round(savings_pct, 2),
        daily_cost_usd=round(daily, 6),
        monthly_cost_usd=round(monthly, 4),
        annual_cost_usd=round(annual, 2),
        exceeds_context_window=exceeds_context,
        cliff_triggered=cliff_triggered,
        warnings=warnings,
    )


def find_model(models: list[dict[str, Any]], query: str) -> dict[str, Any]:
    """Match a model by exact slug or case-insensitive substring."""
    normalized = query.strip().lower()
    for model in models:
        if model["slug"].lower() == normalized or model["name"].lower() == normalized:
            return model
    matches = [
        m
        for m in models
        if normalized in m["slug"].lower() or normalized in m["name"].lower()
    ]
    if len(matches) == 1:
        return matches[0]
    if len(matches) > 1:
        slugs = ", ".join(m["slug"] for m in matches)
        raise ValueError(f"Ambiguous model '{query}'; matches: {slugs}")
    available = ", ".join(m["slug"] for m in models)
    raise ValueError(f"Unknown model '{query}'. Available slugs: {available}")


def format_single_report(est: CostEstimate, args: argparse.Namespace) -> str:
    """Format a human-readable single-model cost summary."""
    daily_label = f"Daily ({args.requests_per_day:,}/d):"
    lines = [
        f"Model:           {est.name} ({est.slug}) [{est.provider} / {est.tier}]",
        f"Workload:        {args.input_tokens:,} in / {args.output_tokens:,} out | "
        f"cache hit {args.cache_hit * 100:.0f}% | {args.requests_per_day:,} req/day"
        + (" | Batch" if args.batch else "")
        + (" | Jan 2027" if args.jan2027 else ""),
        f"Effective Rates: ${est.effective_input_per_m:.3f} in | "
        f"${est.effective_cached_per_m:.3f} cached | ${est.effective_output_per_m:.3f} out (per 1M)",
        f"Blended Input:   ${est.blended_input_per_m:.4f} / 1M "
        f"(cache saves {est.cache_savings_pct:.1f}% vs uncached)",
        f"Per Call:        ${est.cost_per_call_usd:.6f}",
        f"{daily_label:<17}${est.daily_cost_usd:,.4f}",
        f"Monthly (30d):   ${est.monthly_cost_usd:,.2f}",
        f"Annual (365d):   ${est.annual_cost_usd:,.2f}",
    ]
    for warning in est.warnings:
        lines.append(f"[ALERT]          {warning}")
    lines.append("Interactive UI:  https://calctokens.com")
    return "\n".join(lines)


def format_comparison_table(estimates: list[CostEstimate]) -> str:
    """Format a sorted comparison table across all models."""
    header = (
        f"{'Model':<26} {'Provider':<10} {'Blended In':>11} {'Out/1M':>9} "
        f"{'Call ($)':>11} {'Monthly ($)':>13}  Notes"
    )
    rows = [header, "-" * len(header)]
    for est in sorted(estimates, key=lambda item: item.monthly_cost_usd):
        notes: list[str] = []
        if est.exceeds_context_window:
            notes.append(f">ctx({est.context_k}K)")
        if est.cliff_triggered:
            notes.append("CLIFF")
        if any("Jan 1, 2027" in w for w in est.warnings):
            notes.append("2027-2x")
        note_str = ", ".join(notes) if notes else "ok"
        rows.append(
            f"{est.name:<26} {est.provider:<10} "
            f"${est.blended_input_per_m:>9.4f} ${est.effective_output_per_m:>7.2f} "
            f"${est.cost_per_call_usd:>10.5f} ${est.monthly_cost_usd:>12,.2f}  {note_str}"
        )
    rows.append("")
    rows.append("Interactive calculator & GPU breakeven: https://calctokens.com")
    return "\n".join(rows)


def build_parser() -> argparse.ArgumentParser:
    """Create CLI argument parser."""
    parser = argparse.ArgumentParser(
        description="Estimate LLM API costs with prompt caching, batch discounts, and 2027 cliffs."
    )
    parser.add_argument("--data", type=Path, default=DEFAULT_DATA_PATH, help="Path to pricing JSON.")
    parser.add_argument("--list", action="store_true", help="List available model slugs and exit.")
    parser.add_argument("--model", type=str, help="Model slug or partial name (e.g., claude-haiku-5-5).")
    parser.add_argument("--compare", action="store_true", help="Compare all models sorted by monthly cost.")
    parser.add_argument("--input-tokens", type=int, default=50_000, help="Input tokens per call.")
    parser.add_argument("--output-tokens", type=int, default=2_000, help="Output tokens per call.")
    parser.add_argument("--cache-hit", type=float, default=0.0, help="Prompt cache hit ratio (0.0-1.0).")
    parser.add_argument("--requests-per-day", type=int, default=1_000, help="Calls per day.")
    parser.add_argument("--jan2027", action="store_true", help="Model post-Jan 1, 2027 scheduled prices.")
    parser.add_argument("--batch", action="store_true", help="Apply async Batch / off-peak discount.")
    parser.add_argument(
        "--budget-monthly-usd",
        type=float,
        default=None,
        help="Optional CI budget guard: exit with code 2 if monthly spend exceeds this USD amount.",
    )
    parser.add_argument("--json", action="store_true", help="Output structured JSON.")
    return parser


def main(argv: list[str] | None = None) -> int:
    """CLI entrypoint."""
    parser = build_parser()
    args = parser.parse_args(argv)
    models = load_models(args.data)

    if args.list:
        if args.json:
            print(json.dumps([{"slug": m["slug"], "name": m["name"], "provider": m["provider"]} for m in models], indent=2, allow_nan=False))
        else:
            for m in models:
                print(f"{m['slug']:<22} {m['provider']:<10} {m['name']} (${m['input_per_m']}/${m['output_per_m']})")
        return 0

    if not math.isfinite(args.cache_hit) or not 0.0 <= args.cache_hit <= 1.0:
        print(f"INVALID INPUT: --cache-hit must be finite in [0.0, 1.0] (got {args.cache_hit!r}).", file=sys.stderr)
        return 2
    if args.input_tokens < 0 or args.output_tokens < 0 or args.requests_per_day < 1:
        print("INVALID INPUT: token counts must be >= 0 and --requests-per-day >= 1.", file=sys.stderr)
        return 2
    if args.budget_monthly_usd is not None and (not math.isfinite(args.budget_monthly_usd) or args.budget_monthly_usd < 0.0):
        print(
            f"INVALID INPUT: --budget-monthly-usd must be a finite number >= 0 (got {args.budget_monthly_usd!r}).",
            file=sys.stderr,
        )
        return 2

    if not args.compare and not args.model:
        args.compare = True

    if args.compare:
        estimates = [
            estimate_model_cost(
                model=m,
                input_tokens=args.input_tokens,
                output_tokens=args.output_tokens,
                cache_hit_rate=args.cache_hit,
                requests_per_day=args.requests_per_day,
                jan2027=args.jan2027,
                batch=args.batch,
            )
            for m in models
        ]
        if args.json:
            print(json.dumps([asdict(e) for e in estimates], indent=2, allow_nan=False))
        else:
            print(format_comparison_table(estimates))
        if args.budget_monthly_usd is not None:
            eligible = [e for e in estimates if not e.exceeds_context_window]
            if not eligible:
                print(
                    f"CI BUDGET FAILED: no model fits {args.input_tokens:,} input tokens.",
                    file=sys.stderr,
                )
                return 2
            cheapest = min(eligible, key=lambda item: item.monthly_cost_usd)
            if cheapest.monthly_cost_usd > args.budget_monthly_usd:
                print(
                    f"CI BUDGET EXCEEDED: cheapest eligible model {cheapest.name} "
                    f"(${cheapest.monthly_cost_usd:,.2f}/mo) > ${args.budget_monthly_usd:,.2f}/mo",
                    file=sys.stderr,
                )
                return 2
        return 0

    model = find_model(models, args.model)
    estimate = estimate_model_cost(
        model=model,
        input_tokens=args.input_tokens,
        output_tokens=args.output_tokens,
        cache_hit_rate=args.cache_hit,
        requests_per_day=args.requests_per_day,
        jan2027=args.jan2027,
        batch=args.batch,
    )

    if args.json:
        print(json.dumps(asdict(estimate), indent=2, allow_nan=False))
    else:
        print(format_single_report(estimate, args))

    if args.budget_monthly_usd is not None:
        if estimate.exceeds_context_window:
            print(
                f"CI CONTEXT GATE FAILED: {estimate.name} ({estimate.context_k}K context) "
                f"cannot fit {args.input_tokens:,} input tokens.",
                file=sys.stderr,
            )
            return 2
        if estimate.monthly_cost_usd > args.budget_monthly_usd:
            print(
                f"CI BUDGET EXCEEDED: ${estimate.monthly_cost_usd:,.2f}/mo > "
                f"${args.budget_monthly_usd:,.2f}/mo",
                file=sys.stderr,
            )
            return 2
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
