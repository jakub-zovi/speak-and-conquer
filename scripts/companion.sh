#!/usr/bin/env bash
# Start the voice companion on http://localhost:8000 (open it in Chrome).
# LLM_PROVIDER=claude (default, uses your Claude Code login) or grok (needs XAI_API_KEY).
set -euo pipefail
cd "$(dirname "$0")/../companion"
exec uv run uvicorn app:app --port 8000
