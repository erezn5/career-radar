"""Redact credentials from the synthetic browser test service logs before upload."""

import re
from pathlib import Path

DATABASE_URL = re.compile(r"postgres(?:ql)?(?:\+[a-z0-9_]+)?://[^\s\"'<>]+", re.IGNORECASE)
SECRET_FIELD = re.compile(
    r"\b(authorization|cookie|set-cookie|[\w-]*password|[\w-]*secret|[\w-]*token|[\w-]*api[_-]?key)"
    r"\b[\"']?\s*[:=].*",
    re.IGNORECASE,
)


def main() -> None:
    for path in Path("apps/frontend/playwright-server-logs").glob("*.log"):
        if path.is_symlink():
            raise ValueError("Refusing to publish a symlinked server log")
        text = path.read_text(errors="replace")
        text = DATABASE_URL.sub("[database URL redacted]", text)
        path.write_text(SECRET_FIELD.sub(r"\1: [redacted]", text))


if __name__ == "__main__":
    main()
