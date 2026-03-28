"""
Feed list page — shows all non-hidden feeds (query + real) in urls-file order
with unread counts. Tapping a feed pushes an ArticleListPage.
"""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from db import NewsboatDB
from urls import Feed, feeds_for_tag


class FeedListPage(Adw.NavigationPage):
    def __init__(self, db: NewsboatDB, all_feeds: list[Feed]):
        super().__init__(title="Feeds")
        self._db = db
        self._all_feeds = all_feeds

        toolbar_view = Adw.ToolbarView()
        self.set_child(toolbar_view)

        bottom_bar = Gtk.ActionBar()
        toolbar_view.add_bottom_bar(bottom_bar)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        back_btn = Gtk.Button()
        back_btn.set_icon_name("go-previous-symbolic")
        back_btn.connect("clicked", self._on_back_clicked)
        btn_box.append(back_btn)

        title_label = Gtk.Label(label="Feeds")
        title_label.add_css_class("heading")
        btn_box.append(title_label)

        bottom_bar.set_center_widget(btn_box)

        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)
        toolbar_view.set_content(scroll)

        self._list_box = Gtk.ListBox()
        self._list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self._list_box.add_css_class("boxed-list")
        self._list_box.set_margin_top(12)
        self._list_box.set_margin_bottom(12)
        self._list_box.set_margin_start(12)
        self._list_box.set_margin_end(12)
        scroll.set_child(self._list_box)

        self._populate()
        self._list_box.connect("row-activated", self._on_row_activated)



    def _populate(self):
        visible_feeds = [f for f in self._all_feeds if not f.is_hidden]

        # batch unread counts for real feeds
        real_urls = [f.url for f in visible_feeds if not f.is_query and not f.is_exec and not f.is_filter]
        counts = self._db.get_feeds_unread_counts(real_urls)

        for feed in visible_feeds:
            if feed.is_exec or feed.is_filter:
                continue

            if feed.is_query:
                unread = self._query_unread_count(feed)
            else:
                unread = counts.get(feed.url, 0)

            # resolve display name: prefer urls-file name, fall back to DB
            name = feed.display_name
            if not name and not feed.is_query:
                name = self._db.get_feed_title(feed.url)
            if not name:
                name = feed.url

            row = Adw.ActionRow()
            row.set_title(name)
            if feed.tags:
                row.set_subtitle(", ".join(sorted(feed.tags)))
            row.set_activatable(True)

            if unread > 0:
                badge = Gtk.Label(label=str(unread))
                badge.add_css_class("badge")
                badge.add_css_class("accent")
                badge.set_valign(Gtk.Align.CENTER)
                row.add_suffix(badge)

            # stash feed reference on row for activation handler
            row._feed = feed
            self._list_box.append(row)

    def _query_unread_count(self, feed: Feed) -> int:
        expr = feed.query_expr or ""
        if expr.strip() == 'unread = "yes"':
            return len(self._db.get_unread_articles())
        # tags # "tag"
        tag = _extract_tag_from_expr(expr)
        if tag:
            urls = feeds_for_tag(tag, self._all_feeds)
            counts = self._db.get_feeds_unread_counts(urls)
            return sum(counts.values())
        return 0

    def _on_back_clicked(self, _btn):
        nav = self.get_ancestor(Adw.NavigationView)
        if nav:
            nav.pop()

    def _on_row_activated(self, list_box, row):
        feed: Feed = row._feed
        nav = self.get_ancestor(Adw.NavigationView)
        if nav is None:
            return

        # import here to avoid circular imports at module level
        from ui.article_list import ArticleListPage

        page = ArticleListPage(self._db, self._all_feeds, feed=feed)
        nav.push(page)


def _extract_tag_from_expr(expr: str) -> str | None:
    """
    Parse a simple 'tags # "tagname"' filter expression and return the tag.
    Returns None if the expression is not of that form.
    """
    import re
    m = re.match(r'tags\s*#\s*["\']([^"\']+)["\']', expr.strip())
    return m.group(1) if m else None
