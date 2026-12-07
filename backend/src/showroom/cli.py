"""Command line: `showroom serve` and `showroom validate <path>`."""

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

    args = parser.parse_args(argv)
    if args.command == "serve":
        return _serve(args)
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


if __name__ == "__main__":
    sys.exit(main())
