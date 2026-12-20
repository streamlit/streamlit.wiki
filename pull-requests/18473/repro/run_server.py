"""Start ``streamlit run`` in-process, optionally with a prototype eviction fix.

Usage: python run_server.py <develop|lite|full|production> <streamlit run args...>
``develop`` runs the checkout as is.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))

import prototype_fix

variant = sys.argv[1]
prototype_fix.install(variant)

from streamlit.web import cli  # noqa: E402

sys.argv = ["streamlit", *sys.argv[2:]]
cli.main()
