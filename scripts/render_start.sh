#!/usr/bin/env bash
set -euo pipefail
python -c "from security.prepare_runtime import prepare_runtime; prepare_runtime()"
exec streamlit run app.py --server.address 0.0.0.0 --server.port "${PORT:-8501}" --server.headless true
