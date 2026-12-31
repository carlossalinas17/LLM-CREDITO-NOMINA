"""Look for the keys of AWS and Anthropic in the files whose names arrive on the standard input.

`git ls-files -z | python3 tools/secret_scan.py` checks every tracked file. It shows the file and
the kind of key, never the key.
"""

import os
import re
import sys
from pathlib import Path

# `tools/container_smoke.py` runs alone inside the image, so it has a copy. A test compares them.
KEY_FORMATS = {
    "AWS access key id": rb"(?<![A-Za-z0-9])A(KIA|BIA|CCA)[A-Z0-9]{16}(?![A-Za-z0-9])",
    "AWS temporary key id": rb"(?<![A-Za-z0-9])ASIA[A-Z0-9]{16}(?![A-Za-z0-9])",
    # These two look like any other base64, so they are found by the name before them.
    # Forty letters in a row are words, as in the text inside a program.
    "AWS secret access key": rb"(?i:secret[ _-]?(access[ _-]?)?key)(?![A-Za-z0-9])(?s:.{0,40}?)"
    rb"(?<![A-Za-z0-9/+])(?![A-Za-z]{40})[A-Za-z0-9/+]{40}",
    "AWS session token": rb"(?i:session[ _-]?token)(?s:.{0,40}?)[A-Za-z0-9/+=]{100}",
    # Written from memory: nobody compared these two prefixes with the documentation of AWS.
    "Amazon Bedrock API key": rb"(?<![A-Za-z0-9])(ABSK|bedrock-api-key-)[A-Za-z0-9/+]{40}",
    "Anthropic API key": rb"sk-ant-[A-Za-z0-9_-]{20}",
}


def keys_in(content: bytes) -> list[str]:
    """Name the kinds of key in a file. It is read without its zero bytes too, for UTF-16 text."""
    text = content + b"\n" * 50 + content.replace(b"\0", b"")  # too far apart to match as one
    return [name for name, pattern in KEY_FORMATS.items() if re.search(pattern, text)]


def main() -> int:
    """Return the exit code: 1 when there is a key, and when something could not be checked."""
    names = [os.fsdecode(name) for name in sys.stdin.buffer.read().split(b"\0") if name]
    if not names:
        print("no file to check: the list is empty")
        return 1
    found = []
    for name in names:
        try:
            problems = keys_in(Path(name).read_bytes())
        except OSError:
            problems = ["it cannot be read"]
        found += [f"{name}: {problem}" for problem in problems]
    print("\n".join(found) or f"{len(names)} files, no key")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
