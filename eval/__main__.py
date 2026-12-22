"""python -m eval          runs the evaluation set against the real local model (Ollama)
python -m eval --fake   runs it offline with the rule-based fake model, as CI does"""

from __future__ import annotations

import argparse
import sys

from itinerary_builder import build_builder
from itinerary_builder.config import chat_model_name

from .runner import format_report, load_cases, run_eval


def main() -> int:
    parser = argparse.ArgumentParser(description="Score the builder on the evaluation set.")
    parser.add_argument("--fake", action="store_true",
                        help="use the offline rule-based fake model (no Ollama needed)")
    args = parser.parse_args()

    if args.fake:
        mode = "rule-based fake model (checks the plumbing, not the model)"
    else:
        mode = f"local model {chat_model_name()}"
    builder = build_builder(fake=args.fake)
    report = run_eval(builder, load_cases(), skip_needs_model=args.fake)
    print(format_report(report, mode=mode))
    return 0 if report.passed else 1


if __name__ == "__main__":
    sys.exit(main())
