# Benchmarks

`sac-bench` is a separate benchmark harness that consumes Search as Code rather
than living inside the SDK core.

## Supported Suites

- `browsecomp`: OpenAI BrowseComp-style CSV/JSONL rows.
- `hle`: Humanity's Last Exam-style JSON/JSONL rows.
- `dsqa`: DeepSearchQA-style JSON/JSONL rows.
- `widesearch`: WideSearch-style JSON/JSONL rows.
- `jsonl`: generic `{id, question, answer}` JSONL.

The tool ships smoke samples under `benchmarks/samples/`. Full benchmark
datasets should be downloaded separately and passed with `--data`. Downloaded
datasets are written under `benchmarks/data/`, which is ignored by git.

## Usage

```bash
uv sync
uv run sac-bench list
uv run sac-bench inspect --suite browsecomp --limit 1
uv run sac-bench run --suite browsecomp --provider memory --planner template --limit 1
```

Download BrowseComp's public CSV:

```bash
uv run sac-bench fetch --suite browsecomp --output benchmarks/data/browsecomp.csv
```

With Parallel retrieval and OpenAI answer synthesis:

```bash
PARALLEL_API_KEY=... \
OPENAI_ACCESS_TOKEN=... \
OPENAI_MODEL=... \
uv run sac-bench run \
  --suite browsecomp \
  --data path/to/browsecomp.csv \
  --provider parallel \
  --planner model \
  --openai \
  --judge \
  --limit 50 \
  --output runs/browsecomp-parallel.jsonl
```

`OPENAI_ACCESS_TOKEN` is preferred for OAuth-based sessions. `OPENAI_API_KEY`
still works as a fallback for service-key based runs.

Start with small limits. Model-planned benchmarks can require multiple model and
provider calls per sample:

```bash
uv run sac-bench run \
  --suite browsecomp \
  --data benchmarks/data/browsecomp.csv \
  --provider parallel \
  --planner model \
  --openai \
  --judge \
  --limit 5 \
  --output runs/browsecomp-smoke.jsonl
```

OAuth can also be loaded directly from your local Codex/ChatGPT auth file, in
the style of `openai-oauth`:

```bash
uv run sac-openai-oauth status
OPENAI_AUTH_MODE=oauth OPENAI_MODEL=... uv run sac-bench run \
  --suite browsecomp \
  --provider parallel \
  --planner model \
  --limit 10
```

Supported OAuth environment variables:

- `OPENAI_AUTH_MODE=auto|oauth|api-key`
- `OPENAI_OAUTH_FILE=/path/to/auth.json`
- `OPENAI_OAUTH_BASE_URL=https://chatgpt.com/backend-api/codex`
- `OPENAI_OAUTH_TOKEN_URL=https://auth.openai.com/oauth/token`
- `OPENAI_OAUTH_CLIENT_ID=...`
- `OPENAI_OAUTH_WRITE_BACK=true|false`

By default, the module searches `$CHATGPT_LOCAL_HOME/auth.json`,
`$CODEX_HOME/auth.json`, `~/.chatgpt-local/auth.json`, then
`~/.codex/auth.json`. Treat these files as password-equivalent credentials.

## How It Works

For each row, `sac-bench`:

1. Asks the planner to write a Python retrieval pipeline for that exact sample.
   The default `model` planner uses OpenAI. The `template` planner exists only
   for deterministic offline smoke tests.
2. Runs that pipeline through `search_as_code.runner.CodeRunner`.
3. Collects compact evidence from `sdk.search`, `sdk.fetch`, and `sdk.render`.
4. Optionally asks OpenAI to synthesize the final answer from evidence.
5. Scores exact-answer tasks locally and optionally uses OpenAI as a judge for
   equivalent answers.

This is not an exact reproduction of Perplexity's internal benchmark setup. It
is a reproducible public harness for comparing this repo's Search as Code system
against published benchmark numbers when public datasets and graders exist. For
real benchmark runs, use `--planner model`; otherwise the benchmark is measuring
the fallback template, not an agent deciding how to search.

## Output

`--output` writes JSONL incrementally. Each row includes:

- `id`
- `question`
- `prediction`
- `answer`
- `score`
- `evidence`
- `metadata`

Use `--save-code` to include the model-generated retrieval program in
`metadata.generated_code`. Generated code can be useful for debugging but can
also make output files large.

## Caveats

- The runner is sequential today.
- Full BrowseComp has 1,266 samples and can be slow/expensive.
- Provider timeouts and model-generated code errors are recorded as zero-score
  rows unless `--fail-fast` is used.
- Benchmark scores are only comparable when the same dataset, provider, model,
  planner settings, judge, and sampling limits are used.
