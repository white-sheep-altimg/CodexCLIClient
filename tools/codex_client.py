#!/usr/bin/env python
"""
Codex App-Server Client — CLI tool to interact with a logged-in Codex CLI.

Uses `codex exec` for non-interactive prompt execution (works in sandboxed
environments where Unix socket access is blocked).

No API key required — uses the existing CLI session.

Features:
  - Send prompts and receive responses via `codex exec`
  - File operations (read, write, list) — local execution
  - Shell command execution — local execution
  - Web search — via agent prompt
  - Safe working directory isolation

Usage:
  # Send a single prompt
  python codex_client.py --prompt "Explain the code in main.py"

  # File operations
  python codex_client.py --read-file path/to/file
  python codex_client.py --write-file path/to/file --content "hello"
  python codex_client.py --list-dir path/to/dir
  python codex_client.py --exec "ls -la"

  # Web search (via agent)
  python codex_client.py --web-search "Python 3.14 new features"

  # Set working directory
  python codex_client.py --cwd /path/to/project

  # Interactive mode
  python codex_client.py
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import shlex
import sys
from dataclasses import dataclass, field
from typing import Optional


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

EXEC_CMD = ["codex", "exec"]


# ---------------------------------------------------------------------------
# Types
# ---------------------------------------------------------------------------

@dataclass
class ExecResult:
  """Result of a codex exec invocation."""
  output: str
  exit_code: int
  error: Optional[str] = None


# ---------------------------------------------------------------------------
# CodexClient
# ---------------------------------------------------------------------------

class CodexClient:
  """
  Client for Codex CLI via `codex exec`.

  Spawns `codex exec` as a subprocess for each prompt. Responses are
  returned as complete strings (no streaming).
  """

  def __init__(
      self,
      cwd: str = os.getcwd(),
      model: Optional[str] = None,
      sandbox: str = "workspace-write",
      ephemeral: bool = True,
  ):
    self.cwd = os.path.abspath(cwd)
    self.model = model
    self.sandbox = sandbox
    self.ephemeral = ephemeral

  # -- Prompt execution ---------------------------------------------------

  async def send_prompt(
      self,
      prompt: str,
      cwd: str | None = None,
      model: str | None = None,
      effort: str | None = None,
  ) -> ExecResult:
    """
    Send a prompt via `codex exec` and return the response.

    Args:
        prompt: The user message to send.
        cwd: Working directory override for this execution.
        model: Model override for this execution.
        effort: Reasoning effort (passed as config).

    Returns:
        ExecResult with the agent's output.
    """
    cmd = list(EXEC_CMD)

    # Working directory
    target_cwd = cwd or self.cwd
    cmd.extend(["-C", target_cwd])

    # Sandbox
    cmd.extend(["-s", self.sandbox])

    # Ephemeral
    if self.ephemeral:
      cmd.append("--ephemeral")

    # Model
    if model or self.model:
      cmd.extend(["-m", model or self.model])

    # Add prompt
    cmd.append(prompt)

    # Run the command
    proc = await asyncio.create_subprocess_exec(
      *cmd,
      stdin=asyncio.subprocess.DEVNULL,
      stdout=asyncio.subprocess.PIPE,
      stderr=asyncio.subprocess.PIPE,
      cwd=target_cwd,
    )

    stdout, stderr = await proc.communicate()
    output = stdout.decode("utf-8", errors="replace")
    error = stderr.decode("utf-8", errors="replace").strip()

    # Combine stderr warnings into output if no real output
    if not output and error:
      output = error
      error = ""

    return ExecResult(
      output=output.strip(),
      exit_code=proc.returncode,
      error=error if error and proc.returncode != 0 else None,
    )

  # -- File operations (local) --------------------------------------------

  async def read_file(self, path: str) -> str:
    """Read a file locally."""
    abs_path = os.path.abspath(path)
    try:
      with open(abs_path, "r", encoding="utf-8") as f:
        return f.read()
    except FileNotFoundError:
      raise FileNotFoundError(f"File not found: {abs_path}")
    except PermissionError:
      raise PermissionError(f"Permission denied: {abs_path}")

  async def write_file(self, path: str, content: str) -> None:
    """Write a file locally."""
    abs_path = os.path.abspath(path)
    # Ensure parent directory exists
    os.makedirs(os.path.dirname(abs_path), exist_ok=True)
    with open(abs_path, "w", encoding="utf-8") as f:
      f.write(content)

  async def list_dir(self, path: str = ".") -> str:
    """List directory contents locally."""
    abs_path = os.path.abspath(path)
    proc = await asyncio.create_subprocess_exec(
      "ls", "-la", abs_path,
      stdout=asyncio.subprocess.PIPE,
      stderr=asyncio.subprocess.PIPE,
    )
    stdout, stderr = await proc.communicate()
    output = stdout.decode("utf-8", errors="replace")
    if proc.returncode != 0:
      error = stderr.decode("utf-8", errors="replace").strip()
      raise RuntimeError(f"ls failed: {error}")
    return output

  async def exec_command(self, command: str, cwd: str | None = None) -> dict:
    """Execute a shell command locally."""
    target_cwd = cwd or self.cwd
    proc = await asyncio.create_subprocess_shell(
      command,
      stdout=asyncio.subprocess.PIPE,
      stderr=asyncio.subprocess.PIPE,
      cwd=target_cwd,
    )
    stdout, stderr = await proc.communicate()
    return {
      "output": stdout.decode("utf-8", errors="replace"),
      "error": stderr.decode("utf-8", errors="replace").strip(),
      "exit_code": proc.returncode,
    }

  # -- Web search (via agent) ---------------------------------------------

  async def web_search(self, query: str) -> ExecResult:
    """
    Trigger a web search through the agent.

    The Codex agent handles web search internally when instructed.
    """
    prompt = (
      f"Please search the web for: \"{query}\". "
      "Use the web_search tool to find relevant information. "
      "Summarize your findings."
    )
    return await self.send_prompt(prompt)

  # -- Thread operations (via codex CLI) ----------------------------------

  async def list_threads(self, limit: int = 20) -> str:
    """List recent threads via `codex resume --last` info."""
    # Use `codex exec` to ask the agent to list threads
    prompt = (
      f"List the {limit} most recent Codex threads. "
      "For each thread, show: thread ID, preview text, status, and creation date. "
      "Format as a markdown table."
    )
    result = await self.send_prompt(prompt)
    return result.output

  async def resume_thread(self, thread_id: str) -> str:
    """Resume an existing thread by sending a prompt to continue it."""
    prompt = (
      f"Continue the conversation in thread {thread_id}. "
      "Acknowledge that you're resuming this thread."
    )
    result = await self.send_prompt(prompt)
    return result.output

  async def delete_thread(self, thread_id: str) -> str:
    """Delete a thread via agent instruction."""
    prompt = f"Please note: thread {thread_id} should be deleted. " \
             f"(Note: actual deletion may require `codex delete {thread_id}`)"
    result = await self.send_prompt(prompt)
    return result.output


# ---------------------------------------------------------------------------
# CLI
# ---------------------------------------------------------------------------

def create_parser() -> argparse.ArgumentParser:
  parser = argparse.ArgumentParser(
    description="Codex CLI Client — Interact with Codex via `codex exec`",
    formatter_class=argparse.RawDescriptionHelpFormatter,
    epilog=__doc__,
  )
  parser.add_argument("--prompt", "-p", help="Send a single prompt and exit")
  parser.add_argument("--read-file", metavar="PATH", help="Read a file")
  parser.add_argument("--write-file", metavar="PATH", help="Write a file (use with --content)")
  parser.add_argument("--content", "-c", help="Content for --write-file")
  parser.add_argument("--list-dir", metavar="PATH", help="List directory contents")
  parser.add_argument("--exec", metavar="CMD", help="Execute a shell command")
  parser.add_argument("--web-search", metavar="QUERY", help="Search the web via the agent")
  parser.add_argument("--cwd", metavar="DIR", help="Working directory")
  parser.add_argument("--model", help="Model override (e.g., o3, o4-mini)")
  parser.add_argument("--sandbox", choices=["read-only", "workspace-write", "danger-full-access"],
                      default="workspace-write", help="Sandbox mode (default: workspace-write)")
  parser.add_argument("--resume-thread", metavar="ID", help="Resume existing thread")
  parser.add_argument("--list-threads", action="store_true", help="List recent threads")
  parser.add_argument("--delete-thread", metavar="ID", help="Delete a thread")
  parser.add_argument("--ephemeral", action="store_true", default=True,
                      help="Run without persisting session (default)")
  parser.add_argument("--no-ephemeral", action="store_true",
                      help="Persist session to disk")
  return parser


async def cmd_single_prompt(client: CodexClient, prompt: str) -> None:
  """Send a single prompt and display the response."""
  print(f"\n{'='*60}", flush=True)
  print(f"  PROMPT: {prompt[:100]}{'...' if len(prompt) > 100 else ''}", flush=True)
  print(f"{'='*60}\n", flush=True)

  result = await client.send_prompt(prompt)

  if result.exit_code == 0:
    print(result.output, flush=True)
  else:
    print(f"[error] Exit code: {result.exit_code}", flush=True)
    if result.error:
      print(f"[error] {result.error}", flush=True)
    if result.output:
      print(result.output, flush=True)

  print("\n" + "="*60, flush=True)
  print(f"  Exit code: {result.exit_code}", flush=True)
  print("="*60, flush=True)


async def cmd_interactive(client: CodexClient) -> None:
  """Run the interactive REPL."""
  print("\n" + "="*60, flush=True)
  print("  Codex CLI Client — Interactive Mode", flush=True)
  print(f"  CWD: {client.cwd}", flush=True)
  print(f"  Sandbox: {client.sandbox}", flush=True)
  print("  Type a prompt and press Enter to send.", flush=True)
  print("  Commands: /threads, /quit, /help", flush=True)
  print("="*60 + "\n", flush=True)

  try:
    while True:
      try:
        line = input("> ")
      except (EOFError, KeyboardInterrupt):
        print("\n", flush=True)
        continue

      line = line.strip()
      if not line:
        continue

      if line == "/quit" or line == "/exit":
        break
      elif line == "/threads":
        result = await client.list_threads()
        print(result, flush=True)
      elif line == "/help":
        print("  Commands:", flush=True)
        print("    /threads    - List recent threads", flush=True)
        print("    /quit       - Exit", flush=True)
        print("    /help       - Show this help", flush=True)
      else:
        await cmd_single_prompt(client, line)

  except KeyboardInterrupt:
    print("\n", flush=True)


async def main() -> None:
  parser = create_parser()
  args = parser.parse_args()

  # Validate mutually exclusive options
  action_count = sum([
    args.prompt is not None,
    args.read_file is not None,
    args.write_file is not None,
    args.list_dir is not None,
    args.exec is not None,
    args.web_search is not None,
    args.list_threads,
    args.delete_thread is not None,
    args.resume_thread is not None,
  ])
  if action_count > 1:
    parser.error(
      "Only one action option is allowed at a time "
      "(use --prompt for chat)"
    )
  if args.content and not args.write_file:
    parser.error("--content requires --write-file")

  cwd = args.cwd or os.getcwd()
  ephemeral = not args.no_ephemeral

  client = CodexClient(
    cwd=cwd,
    model=args.model,
    sandbox=args.sandbox,
    ephemeral=ephemeral,
  )

  # Execute the requested action
  if args.prompt:
    await cmd_single_prompt(client, args.prompt)
  elif args.read_file:
    try:
      content = await client.read_file(args.read_file)
      print(content, flush=True)
    except (FileNotFoundError, PermissionError) as e:
      print(f"[error] {e}", file=sys.stderr, flush=True)
      sys.exit(1)
  elif args.write_file and args.content is not None:
    await client.write_file(args.write_file, args.content)
    print(f"[fs] Written: {os.path.abspath(args.write_file)} "
          f"({len(args.content)} bytes)", flush=True)
  elif args.list_dir:
    try:
      output = await client.list_dir(args.list_dir)
      print(output, flush=True)
    except RuntimeError as e:
      print(f"[error] {e}", file=sys.stderr, flush=True)
      sys.exit(1)
  elif args.exec:
    result = await client.exec_command(args.exec)
    if result["output"]:
      print(result["output"], flush=True)
    if result["error"]:
      print(result["error"], file=sys.stderr, flush=True)
    sys.exit(result["exit_code"])
  elif args.web_search:
    result = await client.web_search(args.web_search)
    if result.exit_code == 0:
      print(result.output, flush=True)
    else:
      print(f"[error] Exit code: {result.exit_code}", flush=True)
      if result.error:
        print(f"[error] {result.error}", flush=True)
  elif args.list_threads:
    result = await client.list_threads()
    print(result, flush=True)
  elif args.resume_thread:
    result = await client.resume_thread(args.resume_thread)
    print(result, flush=True)
  elif args.delete_thread:
    result = await client.delete_thread(args.delete_thread)
    print(result, flush=True)
  else:
    # Default: interactive mode
    await cmd_interactive(client)


if __name__ == "__main__":
    asyncio.run(main())
