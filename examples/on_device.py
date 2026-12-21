"""Optional local model example. Run as python3 -m examples.on_device BINARY."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from soc_eval.agent import Investigator
from soc_eval.runner import run
from soc_eval.suite import load_suite


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("binary", type=Path, help="Compiled OnDevice.swift executable")
    binary = parser.parse_args().binary.resolve()

    def complete(messages):
        result = subprocess.run(
            [binary], input=json.dumps(messages), text=True,
            stdout=subprocess.PIPE, check=True, timeout=90,
        )
        return result.stdout

    try:
        trace = run(Investigator(complete), load_suite())
    except (OSError, subprocess.SubprocessError, ValueError) as exc:
        print(f"Collection stopped: {exc}", file=sys.stderr)
        return 2
    print(json.dumps(trace, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
