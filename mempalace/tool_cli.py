"""One-shot CLI access to every MemPalace MCP tool.

This is deliberately a thin JSON-RPC client for a fresh local server process.
It provides a fallback when an MCP host cannot connect while keeping tool
validation, safety gates, and behavior identical to the MCP surface.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="mempalace-cli",
        description="Call MemPalace MCP tools without an MCP host.",
    )
    parser.add_argument("--palace", help="Palace path passed to the local server")
    parser.add_argument("--backend", help="Storage backend passed to the local server")
    parser.add_argument(
        "--timeout",
        type=float,
        default=120.0,
        help="Maximum seconds to wait for the one-shot server (default: 120)",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("list", help="List every available tool and its input schema")

    call = sub.add_parser("call", help="Call one tool by its MCP name")
    call.add_argument("tool", help="Tool name, with or without the mempalace_ prefix")
    arguments = call.add_mutually_exclusive_group()
    arguments.add_argument(
        "--arguments",
        default="{}",
        metavar="JSON",
        help="Tool arguments as a JSON object (default: {})",
    )
    arguments.add_argument(
        "--arguments-file",
        metavar="PATH",
        help="Read the tool argument object from a JSON file; use - for stdin",
    )
    return parser


def _load_arguments(args: argparse.Namespace) -> dict:
    if args.arguments_file:
        if args.arguments_file == "-":
            raw = sys.stdin.read()
        else:
            with open(args.arguments_file, encoding="utf-8") as handle:
                raw = handle.read()
    else:
        raw = args.arguments
    value = json.loads(raw)
    if not isinstance(value, dict):
        raise ValueError("tool arguments must be a JSON object")
    return value


def _server_command(args: argparse.Namespace) -> list[str]:
    command = [sys.executable, "-m", "mempalace.mcp_server"]
    if args.palace:
        command.extend(["--palace", os.path.expanduser(args.palace)])
    if args.backend:
        command.extend(["--backend", args.backend])
    return command


def _request(args: argparse.Namespace) -> dict:
    if args.command == "list":
        return {"jsonrpc": "2.0", "id": 1, "method": "tools/list"}
    tool = args.tool
    if not tool.startswith("mempalace_"):
        tool = f"mempalace_{tool}"
    return {
        "jsonrpc": "2.0",
        "id": 1,
        "method": "tools/call",
        "params": {"name": tool, "arguments": _load_arguments(args)},
    }


def _invoke(command: list[str], request: dict, timeout: float) -> dict:
    payload = (json.dumps(request, ensure_ascii=False) + "\n").encode()
    try:
        completed = subprocess.run(
            command,
            input=payload,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=False,
        )
    except subprocess.TimeoutExpired as exc:
        raise RuntimeError(f"MemPalace tool call timed out after {timeout:g}s") from exc

    responses = []
    for line in completed.stdout.decode("utf-8", errors="replace").splitlines():
        try:
            candidate = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(candidate, dict) and candidate.get("id") == request["id"]:
            responses.append(candidate)
    if responses:
        return responses[-1]

    detail = completed.stderr.decode("utf-8", errors="replace").strip()
    if detail:
        detail = detail.splitlines()[-1]
    raise RuntimeError(
        f"MemPalace server exited {completed.returncode} without a JSON-RPC response"
        + (f": {detail}" if detail else "")
    )


def main(argv: list[str] | None = None) -> None:
    parser = _parser()
    args = parser.parse_args(argv)
    if args.timeout <= 0:
        parser.error("--timeout must be greater than zero")
    try:
        response = _invoke(_server_command(args), _request(args), args.timeout)
    except (OSError, ValueError, json.JSONDecodeError, RuntimeError) as exc:
        parser.exit(1, f"mempalace-cli: {exc}\n")

    if "error" in response:
        print(json.dumps(response["error"], indent=2, ensure_ascii=False), file=sys.stderr)
        raise SystemExit(1)
    print(json.dumps(response.get("result"), indent=2, ensure_ascii=False))


if __name__ == "__main__":
    main()
