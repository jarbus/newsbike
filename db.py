"""
Read-only (except mark_read) access to ~/.newsboat/cache.db.
"""

from __future__ import annotations

import sqlite3
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Optional


@dataclass
class Article:
    id: int
    guid: str
    title: str
    author: str
    url: str
    feedurl: str
    pub_date: int           # Unix timestamp
    content: str
    content_mime_type: str
    unread: bool
    flags: str
    enclosure_url: Optional[str]
    enclosure_type: Optional[str]

    @property
    def pub_date_relative(self) -> str:
        """Human-readable relative time, e.g. '2h ago', 'yesterday'."""
        now = int(time.time())
        delta = now - self.pub_date
        if delta < 0:
            return "just now"
        if delta < 60:
            return f"{delta}s ago"
        if delta < 3600:
            return f"{delta // 60}m ago"
        if delta < 86400:
            return f"{delta // 3600}h ago"
        if delta < 86400 * 2:
            return "yesterday"
        if delta < 86400 * 7:
            return f"{delta // 86400}d ago"
        if delta < 86400 * 30:
            return f"{delta // (86400 * 7)}w ago"
        return f"{delta // (86400 * 30)}mo ago"


@dataclass
class FeedMeta:
    rssurl: str
    url: str
    title: str


_ARTICLE_COLS = """
    id, guid, title, author, url, feedurl, pubDate,
    content, content_mime_type, unread, flags,
    enclosure_url, enclosure_type
"""

_BASE_WHERE = "unread = 1 AND deleted = 0"


def _row_to_article(row: tuple) -> Article:
    return Article(
        id=row[0],
        guid=row[1],
        title=row[2] or "(no title)",
        author=row[3] or "",
        url=row[4] or "",
        feedurl=row[5] or "",
        pub_date=row[6] or 0,
        content=row[7] or "",
        content_mime_type=row[8] or "",
        unread=bool(row[9]),
        flags=row[10] or "",
        enclosure_url=row[11],
        enclosure_type=row[12],
    )


class NewsboatDB:
    def __init__(self, path: Path | str | None = None):
        if path is None:
            path = Path.home() / ".newsboat" / "cache.db"
        self._path = str(path)
        self._conn = sqlite3.connect(self._path, check_same_thread=False)
        self._conn.row_factory = sqlite3.Row

    def close(self):
        self._conn.close()

    # ------------------------------------------------------------------
    # Feeds
    # ------------------------------------------------------------------

    def get_all_feeds(self) -> list[FeedMeta]:
        cur = self._conn.execute(
            "SELECT rssurl, url, title FROM rss_feed ORDER BY title"
        )
        return [FeedMeta(rssurl=r[0], url=r[1], title=r[2]) for r in cur.fetchall()]

    def get_feed_title(self, feedurl: str) -> str:
        cur = self._conn.execute(
            "SELECT title FROM rss_feed WHERE rssurl = ?", (feedurl,)
        )
        row = cur.fetchone()
        return row[0] if row else feedurl

    def get_feed_unread_count(self, feedurl: str) -> int:
        cur = self._conn.execute(
            f"SELECT COUNT(*) FROM rss_item WHERE feedurl = ? AND {_BASE_WHERE}",
            (feedurl,),
        )
        return cur.fetchone()[0]

    def get_feeds_unread_counts(self, feedurls: list[str]) -> dict[str, int]:
        """Batch unread counts for a list of feed URLs."""
        if not feedurls:
            return {}
        placeholders = ",".join("?" * len(feedurls))
        cur = self._conn.execute(
            f"""
            SELECT feedurl, COUNT(*) FROM rss_item
            WHERE feedurl IN ({placeholders}) AND {_BASE_WHERE}
            GROUP BY feedurl
            """,
            feedurls,
        )
        return {row[0]: row[1] for row in cur.fetchall()}

    # ------------------------------------------------------------------
    # Articles
    # ------------------------------------------------------------------

    def get_unread_articles(self) -> list[Article]:
        """All unread, non-deleted articles sorted newest first."""
        cur = self._conn.execute(
            f"SELECT {_ARTICLE_COLS} FROM rss_item WHERE {_BASE_WHERE} ORDER BY pubDate DESC"
        )
        return [_row_to_article(row) for row in cur.fetchall()]

    def get_articles_for_feed(self, feedurl: str) -> list[Article]:
        """Unread articles for a single feed."""
        cur = self._conn.execute(
            f"""
            SELECT {_ARTICLE_COLS} FROM rss_item
            WHERE feedurl = ? AND {_BASE_WHERE}
            ORDER BY pubDate DESC
            """,
            (feedurl,),
        )
        return [_row_to_article(row) for row in cur.fetchall()]

    def get_articles_for_feeds(self, feedurls: list[str]) -> list[Article]:
        """Unread articles for a set of feeds (used by tag-based query feeds)."""
        if not feedurls:
            return []
        placeholders = ",".join("?" * len(feedurls))
        cur = self._conn.execute(
            f"""
            SELECT {_ARTICLE_COLS} FROM rss_item
            WHERE feedurl IN ({placeholders}) AND {_BASE_WHERE}
            ORDER BY pubDate DESC
            """,
            feedurls,
        )
        return [_row_to_article(row) for row in cur.fetchall()]

    # ------------------------------------------------------------------
    # Writes
    # ------------------------------------------------------------------

    def mark_read(self, item_id: int) -> None:
        self._conn.execute(
            "UPDATE rss_item SET unread = 0 WHERE id = ?", (item_id,)
        )
        self._conn.commit()
