# LLM API Pricing 2026–2027 (Open Dataset & Cost Estimator CLI)

[![License: MIT](https://img.shields.io/badge/License-MIT-green.svg)](./LICENSE)
[![Python 3.9+](https://img.shields.io/badge/Python-3.9%2B-blue.svg)](./scripts/estimate_cost.py)
[![JSON Feed](https://img.shields.io/badge/Open%20Feed-models--pricing--2026--12.json-orange.svg)](https://calctokens.com/models-pricing-2026-12.json)
[![Interactive Calculator](https://img.shields.io/badge/Live%20Calculator-calctokens.com-black.svg)](https://calctokens.com)

An open-source, machine-readable **2026–2027 LLM API pricing dataset** and **zero-dependency Python CLI estimator** built for engineers tracking token economics, prompt-cache hit rates, async batch discounts, and hidden context-length pricing cliffs.

> **Interactive Web Tools (100% client-side, no login):**
> - [CalcTokens API & Cache Cost Calculator](https://calctokens.com) — Interactive token, cache-hit, and batch bill simulator
> - [Cloud GPU Hourly & Monthly Pricing Comparator](https://calctokens.com/gpu-pricing/) — Compare RTX 4090, L40S, A100, H100, H200, B200 & B300 hourly/monthly cloud rates
> - [LLM VRAM & Self-Hosting GPU Calculator](https://calctokens.com/vram-calculator/) — Compute exact FP16/FP8/Q4_K_M weights + KV-Cache VRAM (1B–700B) & cheapest fitting cloud GPUs
> - [Self-Hosted GPU vs. Serverless API Breakeven](https://calctokens.com/calculators/self-host-gpu-vs-api/) — Compare RTX 4090 / L40S / H100 TCO against API bills
> - [AI Coding Agent Session Cost Calculator](https://calctokens.com/calculators/ai-coding-agent-cost/) — Model multi-turn repo context growth and cache TTL expiry
> - [Canonical Live JSON Feeds](https://calctokens.com/models-pricing-2026-12.json) — Hosted edge endpoints for CI/CD cost monitoring ([GPU & VRAM JSON](https://calctokens.com/gpu-pricing-2026-12.json))

---

## 2026–2027 Flagship LLM API Pricing Comparison (USD per 1M Tokens)

Snapshot: **December 2026** (`2026-12-11`). All rates below are standard on-demand API rates per 1,000,000 tokens.

| Model | Provider | Tier | Input / 1M | Cached Input / 1M | Output / 1M | Context | Batch / Off-Peak | Pricing Notes & Cliffs |
| :--- | :--- | :--- | ---: | ---: | ---: | ---: | :--- | :--- |
| **GPT-6.2 Astra** | OpenAI | Frontier | $8.00 | $0.40 | $40.00 | 256K | -50% (Batch API) | Internal reasoning tokens bill at full $40/1M output |
| **GPT-6.2 Sol** | OpenAI | Workhorse | $2.00 | $0.10 | $10.00 | 256K | -50% (Batch API) | 95% cache discount ($0.10/1M) |
| **GPT-6 Luna** | OpenAI | Budget | $0.10 | $0.05 | $0.50 | 128K | -50% (Batch API) | Ultra-low router/classifier tier |
| **Claude Opus 5.5** | Anthropic | Frontier | $4.00 | $0.20 | $20.00 | 200K | -50% (Message Batches) | 95% cache discount; stacks with Message Batches |
| **Claude Sonnet 5.5** | Anthropic | Workhorse | $2.00 | $0.10 | $10.00 | 200K | -50% (Message Batches) | 5-min default cache write TTL |
| **Claude Haiku 5.5** | Anthropic | Budget | $0.10* | $0.01* | $0.50* | 200K | -50% (Message Batches) | **⚠️ >100K tokens jumps 5x to $0.50 / $2.50** |
| **Gemini 4 Carbon** | Google | Frontier | $4.00 | $0.20 | $20.00 | 1,000K | -50% (Batch Mode) | Standardizing at $4/$20 entering Jan 2027 |
| **Gemini 4 Hydrogen** | Google | Workhorse | $1.50 | $0.075 | $7.50 | 1,000K | -50% (Batch Mode) | 25% cheaper than $2/$10 rivals at 1M context |
| **Gemini 3.8 Flash** | Google | Budget | $0.75** | $0.075** | $3.75** | 1,000K | -50% (Batch Mode) | **🚨 Doubles 2x to $1.50 / $7.50 on 2027-01-01** |
| **DeepSeek Pro (R1-Class)** | DeepSeek | Workhorse | $1.32 | $0.044 | $3.96 | 128K | -50% (Off-Peak UTC) | Time-window off-peak discount (no async queue) |
| **DeepSeek Flash (V3-Class)** | DeepSeek | Budget | $0.30 | $0.006 | $1.20 | 128K | -50% (Off-Peak UTC) | Lowest cache-hit rate ($0.006/1M, -98%) |
| **Grok 4.7** | xAI | Workhorse | $2.00* | $0.50* | $6.00* | 256K | 0% (No Batch API) | **⚠️ >200K tokens doubles 2x to $4.00 / $1.00 / $12.00** |

---

## Three Hidden Cost Traps to Model Before 2027

Most naive token calculators multiply flat list prices and miss step-function cliffs or scheduled promo expirations:

1. **🚨 January 1, 2027 Gemini 3.8 Flash 2x Price Standardization**
   - Promotional late-2026 pricing (`$0.75` input / `$3.75` output per 1M) **doubles to `$1.50` input / `$7.50` output** on **2027-01-01**.
   - Any 2027 annual budget modeled on December 2026 promo pricing underestimates spend by **2x**. Run the CLI with `--jan2027` to simulate post-Jan 1 invoices.
2. **⚠️ Claude Haiku 5.5 100K Context 5x Cliff**
   - Prompts `<= 100,000` input tokens bill at `$0.10` input / `$0.01` cached / `$0.50` output per 1M.
   - Crossing `100,000` tokens in a single call triggers a **5x step-change** across the call (`$0.50` input / `$0.05` cached / `$2.50` output). Cap sliding windows below ~95K tokens.
3. **⚠️ Grok 4.7 200K Context 2x Cliff (+ 0% Async Batch Discount)**
   - Prompts `<= 200,000` input tokens bill at `$2.00` input / `$0.50` cached / `$6.00` output per 1M.
   - Exceeding `200,000` tokens doubles every tier to `$4.00 / $1.00 / $12.00`. In addition, Grok 4.7 offers no async `-50%` Batch API discount and charges `$0.50/1M` for cached input (5x higher than `$0.10/1M` on Claude Sonnet 5.5 and GPT-6.2 Sol).

---

## Prompt Caching Savings Formula

In multi-turn coding agents and RAG pipelines, **80%–95%** of input tokens are repeated system prompts, tool schemas, or repository context.

Let:
- $T_{\text{in}}$ = input tokens per call
- $T_{\text{out}}$ = output tokens per call
- $h \in [0, 1]$ = prompt-cache hit rate
- $R_{\text{in}}, R_{\text{cached}}, R_{\text{out}}$ = effective per-1M token rates (after any context cliff or batch multiplier)

Then:

$$\text{Blended Input Rate} = (1 - h) \cdot R_{\text{in}} + h \cdot R_{\text{cached}}$$

$$\text{Cost per Call (USD)} = \frac{T_{\text{in}} \cdot \text{Blended Input Rate} + T_{\text{out}} \cdot R_{\text{out}}}{1{,}000{,}000}$$

### Worked Example (Claude Sonnet 5.5 at 85% Cache Hit Rate)
- Uncached input rate: `$2.00 / 1M`, cached input rate: `$0.10 / 1M`
- $\text{Blended Input Rate} = (1 - 0.85) \times 2.00 + 0.85 \times 0.10 = 0.30 + 0.085 = \$0.385 / 1\text{M}$
- **Input cost drops by 80.75%** compared to uncached calls.
- On **DeepSeek Flash**, an 85% cache hit rate drops blended input from `$0.30/1M` to `$0.0501/1M` (**83.3% savings**).

To simulate multi-turn conversation growth and cache TTL misses interactively, see the [AI Coding Agent Cost Calculator](https://calctokens.com/calculators/ai-coding-agent-cost/).

---

## Zero-Dependency Python CLI (`scripts/estimate_cost.py`)

Requires only Python 3.9+ standard library (`pip install` not needed).

### Compare all 12 models for a production workload
```bash
python3 scripts/estimate_cost.py \
  --compare \
  --input-tokens 50000 \
  --output-tokens 2000 \
  --cache-hit 0.85 \
  --requests-per-day 1000
```

### Trigger & inspect the Claude Haiku 5.5 100K 5x cliff
```bash
python3 scripts/estimate_cost.py \
  --model claude-haiku-5-5 \
  --input-tokens 120000 \
  --output-tokens 4000 \
  --cache-hit 0.8 \
  --requests-per-day 1000
```

### Model Gemini 3.8 Flash after the Jan 1, 2027 2x rate hike
```bash
python3 scripts/estimate_cost.py \
  --model gemini-3-8-flash \
  --input-tokens 50000 \
  --output-tokens 2000 \
  --cache-hit 0.85 \
  --requests-per-day 1000 \
  --jan2027
```

### Enforce a monthly AI spend ceiling in CI/CD
Exits with status code `2` if projected 30-day spend exceeds `--budget-monthly-usd`:
```bash
python3 scripts/estimate_cost.py \
  --model gpt-6-2-sol \
  --input-tokens 40000 \
  --output-tokens 1500 \
  --cache-hit 0.80 \
  --requests-per-day 500 \
  --budget-monthly-usd 600 \
  --json
```

### Run Unit Tests
```bash
python3 -m unittest discover -s tests -v
```

---

## Machine-Readable JSON Feed

Fetch the structured dataset directly in scripts or GitHub Actions:

- **GitHub Raw:**
  ```bash
  curl -s https://raw.githubusercontent.com/ADDICTOR/llm-api-pricing-2027/main/data/models-pricing-2026-12.json | jq '.models[] | {slug, input_per_m, cached_per_m, output_per_m}'
  ```
- **Live Edge Mirror (CalcTokens):**
  ```bash
  curl -s https://calctokens.com/models-pricing-2026-12.json
  ```

---

## Repository Structure

```text
.
├── README.md
├── LICENSE
├── .gitignore
├── data/
│   └── models-pricing-2026-12.json   # 12 models, cliffs, & Jan 2027 schedule
├── scripts/
│   └── estimate_cost.py              # Zero-dependency CLI + CI budget guard
└── tests/
    └── test_estimate_cost.py         # Unittest suite for cliffs, caching, & CLI
```

## Contributing

Pull requests to update provider price drops, add new flagship models, or extend CLI flags are welcome. Please run `python3 -m unittest discover -s tests -v` before opening a PR.

## License

[MIT](./LICENSE)
