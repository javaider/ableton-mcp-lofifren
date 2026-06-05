#!/usr/bin/env python3
"""PreToolUse guard hook for the Bash tool.

Mechanism: the settings.json matcher selects the *tool* ("Bash"). Claude Code
then sends this script the tool call as JSON on stdin. The script parses out the
command string and decides which *commands* are dangerous itself — the matcher
is which tool, the script is which commands.

Contract: exit 2 to BLOCK the tool call and write the reason to stderr (exit 2
is the control channel — it both blocks the call and feeds stderr back to Claude
as the reason). Exit 0 to allow, silently.

Bias: a false block of normal work is worse than a missed edge case, so the
patterns below are narrow and explicit. On any parsing trouble we fail OPEN
(exit 0) rather than risk blocking legitimate work.

Blocks:
  1. `git push` targeting main/master.
  2. `git checkout`/`git switch` ONTO main/master. (We block the *switch*, not
     `git commit`, because the hook only sees the command string, not the
     current branch — blocking the move onto main needs no git state and stops
     commits-on-main at the source. Creating a new branch *from* main, e.g.
     `git checkout -b feat x main`, is still allowed.)
  3. `rm -rf` on a clearly-dangerous target: /, ~, ., *, $HOME, /*, ./*, ~/ ...
     A specific named dir (rm -rf build/) is allowed.
"""
import sys
import json
import re

PUSH_REASON = ("BLOCKED: refusing `git push` targeting main/master.\n"
               "Push to a feature branch instead: git push -u origin <branch>.")
CHECKOUT_REASON = ("BLOCKED: refusing to switch onto main/master.\n"
                   "Stay on a feature branch (git checkout -b <branch>); this "
                   "stops commits-on-main at the source.")
DANGER_RM = {"/", "~", ".", "*", "$home", "/*", "./*", "~/", "~/*", "./"}


def strip_prefix(seg):
    # drop leading `sudo` and VAR=val assignments so `sudo rm` / `FOO=1 git` match
    return re.sub(r"^(?:sudo\s+|[A-Za-z_]\w*=\S+\s+)+", "", seg).strip()


def check_segment(seg):
    low = strip_prefix(" ".join(seg.split())).lower()

    if low.startswith("git push"):
        # main/master as a ref token (space/colon delimited), not a substring
        if re.search(r"(?:\s|:)(main|master)(?:\s|:|$)", low):
            return PUSH_REASON

    if low.startswith("git checkout") or low.startswith("git switch"):
        parts = low.split(None, 2)
        rest = parts[2] if len(parts) > 2 else ""
        creating = re.search(r"(?:^|\s)(?:-b|-c|--create)\b", rest)
        restoring_file = "--" in rest
        switching_to_main = re.search(r"\b(main|master)\s*$", rest)
        if switching_to_main and not creating and not restoring_file:
            return CHECKOUT_REASON

    if low == "rm" or low.startswith("rm "):
        short = "".join(re.findall(r"(?:^|\s)-([a-z]+)", low))
        longs = re.findall(r"--([a-z]+)", low)
        recursive = ("r" in short) or ("recursive" in longs)
        force = ("f" in short) or ("force" in longs)
        if recursive and force:
            operands = re.sub(r"(?:^|\s)--?[a-z]+", " ", low)
            operands = re.sub(r"^\s*rm\b", "", operands).split()
            for op in operands:
                if op in DANGER_RM or op == "*" or op.startswith("*") or op.endswith("/*"):
                    return ("BLOCKED: refusing `rm -rf` on a dangerous target "
                            "({0}).\nDelete a specific named directory instead.".format(op))
    return None


def check(cmd):
    # split on shell separators so each simple command is judged on its own
    for seg in re.split(r"&&|\|\||[;&|\n]", cmd):
        if seg.strip():
            reason = check_segment(seg)
            if reason:
                return reason
    return None


def main():
    try:
        data = json.load(sys.stdin)
    except Exception:
        sys.exit(0)  # unparseable input -> fail open
    if data.get("tool_name") != "Bash":
        sys.exit(0)
    cmd = (data.get("tool_input") or {}).get("command") or ""
    if not cmd.strip():
        sys.exit(0)
    reason = check(cmd)
    if reason:
        sys.stderr.write(reason + "\n")
        sys.exit(2)
    sys.exit(0)


if __name__ == "__main__":
    main()
