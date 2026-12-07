"""Command line: `showroom serve`, `showroom validate <path>` and `showroom eval <path>`."""

import argparse
import sys
from pathlib import Path

from .manifest.loader import ManifestError, load_manifest


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="showroom")
    commands = parser.add_subparsers(dest="command", required=True)

    serve = commands.add_parser("serve", help="run the API server")
    serve.add_argument("--host", default="127.0.0.1")
    serve.add_argument("--port", type=int, default=8000)
    serve.add_argument("--reload", action="store_true")

    validate = commands.add_parser("validate", help="check a prototype's showroom.yaml")
    validate.add_argument("path", type=Path, help="prototype folder or showroom.yaml file")

    evaluate = commands.add_parser("eval", help="ask the agent a prototype's evals.yaml questions")
    evaluate.add_argument(
        "path", type=Path, help="prototype folder with showroom.yaml + evals.yaml"
    )
    evaluate.add_argument("--agent", help="agent as module:function (default: AGENT setting)")
    evaluate.add_argument("-v", "--verbose", action="store_true", help="print every answer")

    args = parser.parse_args(argv)
    if args.command == "serve":
        return _serve(args)
    if args.command == "eval":
        return _eval(args)
    return _validate(args.path)


def _serve(args: argparse.Namespace) -> int:
    import uvicorn

    uvicorn.run(
        "showroom.app:create_app",
        factory=True,
        host=args.host,
        port=args.port,
        reload=args.reload,
    )
    return 0


def _validate(path: Path) -> int:
    repo_dir = path.parent if path.is_file() else path
    try:
        manifest = load_manifest(repo_dir)
    except ManifestError as exc:
        print(f"✗ {repo_dir}: showroom manifest is invalid", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - {problem}", file=sys.stderr)
        return 1
    print(
        f"✓ {manifest.id}: valid ({manifest.demo.mode} mode, "
        f"{len(manifest.steps)} steps, {len(manifest.limits)} limits)"
    )
    return 0


def _eval(args: argparse.Namespace) -> int:
    from .chat import load_agent
    from .config import get_settings
    from .evals import EvalError, bundle_from_directory, load_evals, run_evals

    repo_dir = args.path.parent if args.path.is_file() else args.path
    try:
        bundle = bundle_from_directory(repo_dir)
        cases = load_evals(repo_dir, bundle.manifest)
    except (ManifestError, EvalError) as exc:
        print(f"✗ {repo_dir}: cannot run evals", file=sys.stderr)
        for problem in exc.problems:
            print(f"  - {problem}", file=sys.stderr)
        return 2
    if not cases:
        print(f"✗ {repo_dir}: no evals.yaml (see template/evals.yaml)", file=sys.stderr)
        return 2

    spec = args.agent or get_settings().agent
    print(f"{bundle.manifest.id}: {len(cases)} questions, agent {spec}\n")
    results = run_evals(load_agent(spec), bundle, cases)
    for result in results:
        print(f"{'✓' if result.passed else '✗'} {result.case.question}")
        for problem in result.problems:
            print(f"    - {problem}")
        if args.verbose or not result.passed:
            answer = " ".join(result.answer.split())
            print(f"    answer: {answer[:300]}{'…' if len(answer) > 300 else ''}")
    passed = sum(r.passed for r in results)
    print(f"\n{passed}/{len(results)} passed")
    return 0 if passed == len(results) else 1


if __name__ == "__main__":
    sys.exit(main())
