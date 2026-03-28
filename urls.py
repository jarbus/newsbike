"""
Parser for ~/.newsboat/urls config file.

Handles:
  - Real feed URLs with tags
  - query: virtual/meta feeds
  - exec: and filter: entries (parsed but skipped in UI)
  - ~ prefix on tag: custom display title
  - ! prefix on tag: hidden feed
  - Quoted tags (may contain spaces)
  - # comment lines
"""

from __future__ import annotations

import shlex
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class Feed:
    url: str
    display_name: str        # from ~tag, or empty string (caller fills from DB)
    tags: set[str] = field(default_factory=set)
    is_hidden: bool = False
    is_query: bool = False
    query_expr: str | None = None
    # exec:/filter: entries are kept but flagged so the UI can skip them
    is_exec: bool = False
    is_filter: bool = False


def _parse_tags(tokens: list[str]) -> tuple[str, bool, set[str]]:
    """
    Given the list of tag tokens (everything after the URL on a line),
    return (display_name, is_hidden, plain_tags).

    display_name is extracted from the first ~-prefixed token found.
    is_hidden is True if any token starts with '!'.
    plain_tags contains all tokens that are not ~ or ! prefixed.
    """
    display_name = ""
    is_hidden = False
    plain_tags: set[str] = set()

    for token in tokens:
        if token.startswith("!~"):
            is_hidden = True
            name = token[2:].strip()
            if name and not display_name:
                display_name = name
        elif token.startswith("~"):
            name = token[1:].strip()
            if name and not display_name:
                display_name = name
        elif token.startswith("!"):
            is_hidden = True
            # bare '!' — no name embedded
        else:
            plain_tags.add(token)

    return display_name, is_hidden, plain_tags


def parse_urls(path: Path | str | None = None) -> list[Feed]:
    """
    Parse the newsboat urls config file and return a list of Feed objects.
    Feeds are returned in file order.
    """
    if path is None:
        path = Path.home() / ".newsboat" / "urls"
    path = Path(path)

    feeds: list[Feed] = []

    with path.open("r", encoding="utf-8", errors="replace") as fh:
        for raw_line in fh:
            line = raw_line.strip()

            # skip blank lines and comments
            if not line or line.startswith("#"):
                continue

            # ---- query: virtual feeds ----------------------------------------
            # Format: query:<name>:<filter expression>
            # The whole line may be wrapped in quotes in the file, e.g.
            #   "query:unread:unread = \"yes\""
            # shlex handles the outer quotes; we then split on ':' max twice.
            if line.startswith('"'):
                # strip surrounding quotes and unescape inner quotes
                try:
                    tokens = shlex.split(line)
                except ValueError:
                    tokens = [line.strip('"')]
                inner = tokens[0] if tokens else line.strip('"')
            else:
                inner = line

            if inner.startswith("query:"):
                # split into at most 3 parts: "query", name, filter_expr
                parts = inner.split(":", 2)
                if len(parts) == 3:
                    _, name, expr = parts
                else:
                    name = parts[1] if len(parts) > 1 else "query"
                    expr = ""
                feeds.append(Feed(
                    url=inner,
                    display_name=name.strip(),
                    is_query=True,
                    query_expr=expr.strip(),
                ))
                continue

            # ---- exec: entries -----------------------------------------------
            if inner.startswith("exec:"):
                try:
                    tokens = shlex.split(line)
                except ValueError:
                    tokens = line.split()
                url_token = tokens[0] if tokens else inner
                tag_tokens = tokens[1:] if len(tokens) > 1 else []
                display_name, is_hidden, plain_tags = _parse_tags(tag_tokens)
                feeds.append(Feed(
                    url=url_token,
                    display_name=display_name,
                    tags=plain_tags,
                    is_hidden=is_hidden,
                    is_exec=True,
                ))
                continue

            # ---- filter: entries ---------------------------------------------
            if inner.startswith("filter:"):
                try:
                    tokens = shlex.split(line)
                except ValueError:
                    tokens = line.split()
                url_token = tokens[0] if tokens else inner
                tag_tokens = tokens[1:] if len(tokens) > 1 else []
                display_name, is_hidden, plain_tags = _parse_tags(tag_tokens)
                feeds.append(Feed(
                    url=url_token,
                    display_name=display_name,
                    tags=plain_tags,
                    is_hidden=is_hidden,
                    is_filter=True,
                ))
                continue

            # ---- real feed URLs ---------------------------------------------
            try:
                tokens = shlex.split(line)
            except ValueError:
                # shlex fails on some malformed lines; fall back to split
                tokens = line.split()

            if not tokens:
                continue

            url_token = tokens[0]
            tag_tokens = tokens[1:]
            display_name, is_hidden, plain_tags = _parse_tags(tag_tokens)

            feeds.append(Feed(
                url=url_token,
                display_name=display_name,
                tags=plain_tags,
                is_hidden=is_hidden,
            ))

    return feeds


def feeds_for_tag(tag: str, feeds: list[Feed]) -> list[str]:
    """
    Return the list of feed URLs (rssurl values) that carry the given tag.
    Skips query/exec/filter entries and hidden feeds.
    """
    return [
        f.url for f in feeds
        if not f.is_query
        and not f.is_exec
        and not f.is_filter
        and tag in f.tags
    ]
