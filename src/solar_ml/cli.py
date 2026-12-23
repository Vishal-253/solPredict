"""Command-line entry point."""
import argparse
import json
from pathlib import Path

from .data import audit, prepare
from . import eda, forecasting, measured, power, replay, simulation


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("stage", choices=["audit", "prepare", "eda", "train-measured", "train-forecast", "simulate", "train-power", "replay"])
    parser.add_argument("--data-dir")
    parser.add_argument("--config", type=Path, default=Path("config/default.json"))
    args = parser.parse_args()
    settings = json.loads(args.config.read_text())
    artifacts, reports = map(Path, (settings["artifacts"], settings["reports"]))
    root = audit.resolve_data_dir(args.data_dir) if args.stage in {"audit", "prepare"} else None
    if args.stage == "audit":
        audit.run(root, reports, artifacts / "extracted")
    elif args.stage == "prepare":
        prepare.run(root, artifacts / "processed", reports, artifacts / "extracted")
    elif args.stage == "eda":
        eda.run(artifacts / "processed", reports, settings)
    elif args.stage == "train-measured":
        measured.run(artifacts / "processed", artifacts, reports, settings)
    elif args.stage == "train-forecast":
        forecasting.run(artifacts / "processed", artifacts, reports, settings)
    else:
        try:
            if args.stage == "simulate":
                simulation.run(artifacts / "processed", artifacts, reports, settings)
            elif args.stage == "train-power":
                power.run(artifacts, reports, settings)
            else:
                replay.run(artifacts, reports, settings)
        except (RuntimeError, FileNotFoundError) as exc:
            parser.exit(1, f"{exc}\n")


if __name__ == "__main__":
    main()
