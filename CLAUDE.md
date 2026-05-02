# CLAUDE.md

This file provides guidance to Claude Code (claude.ai/code) when working with code in this repository.

## Setup

Requires Python 3.14 and [uv](https://github.com/astral-sh/uv).

```bash
uv sync          # install dependencies into .venv
```

Set `ANTHROPIC_API_KEY` in `.env` (already present, gitignored).

## Running the scripts

Each ring is a standalone script. Run with:

```bash
uv run python ring1_single_tool.py
uv run python ring2_agentic_loop.py [location] [--use-metric | --no-use-metric]
uv run python ring3_multiple_tools.py [location] [--use-metric | --no-use-metric]
uv run python ring4_error_handling.py [location] [--use-metric | --no-use-metric]
uv run python ring5_tool_runner.py [location] [--use-metric | --no-use-metric]
```

`location` defaults to `"Minneapolis"`. All scripts write final output to `weather_report.txt`.

## Architecture: The Ring Progression

This project is a teaching sequence, each ring adding one concept over the previous:

| Ring | File | What's new |
|------|------|------------|
| 1 | `ring1_single_tool.py` | Single tool (`get_weather`), hardcoded coords, two explicit API turns |
| 2 | `ring2_agentic_loop.py` | `while` agentic loop, CLI args, processes all `tool_use` blocks per response |
| 3 | `ring3_multiple_tools.py` | Adds `geocode_location` tool; Claude chains geocode → weather |
| 4 | `ring4_error_handling.py` | `run_tool` returns `(result, is_error)`; errors forwarded via `is_error=True` in `tool_result` |
| 5 | `ring5_tool_runner.py` | `@anthropic.beta_tool` infers schema from type hints + docstring; `client.beta.messages.tool_runner(...).until_done()` replaces the loop |

**Tool pattern (rings 1–4):** Define tools as `TOOLS` dicts → call `client.messages.create` → detect `stop_reason == "tool_use"` → execute tools → append results as `tool_result` content blocks → repeat.

**Tool pattern (ring 5):** Decorate functions with `@anthropic.beta_tool` — schema is auto-generated from Python type hints and the docstring. Use a closure (`make_weather_tool`) to capture runtime config (`use_metric`) without exposing it as a tool parameter Claude must fill.

## External APIs (no auth required)

- Weather: `https://api.open-meteo.com/v1/forecast`
- Geocoding: `https://geocoding-api.open-meteo.com/v1/search`
