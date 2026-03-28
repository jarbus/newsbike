"""
Article list page — shows unread articles for a feed or query feed,
or all unread articles when no feed is specified (launch view).

Articles are loaded lazily: PAGE_SIZE rows at a time, with more
appended automatically as the user scrolls to the bottom.
"""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gtk

from db import Article, NewsboatDB
from urls import Feed, feeds_for_tag

PAGE_SIZE = 30


class ArticleListPage(Adw.NavigationPage):
    """
    feed=None  → show all unread articles (launch view)
    feed=Feed  → show articles for that feed / query feed
    """

    def __init__(
        self,
        db: NewsboatDB,
        all_feeds: list[Feed],
        feed: Feed | None = None,
    ):
        title = feed.display_name if feed and feed.display_name else (feed.url if feed else "All Unread")
        super().__init__(title=title)
        self._db = db
        self._all_feeds = all_feeds
        self._feed = feed
        self._offset = 0
        self._loading = False
        self._feed_titles: dict[str, str] = {}

        toolbar_view = Adw.ToolbarView()
        self.set_child(toolbar_view)

        # bottom navigation bar — no top header at all
        bottom_bar = Gtk.ActionBar()
        toolbar_view.add_bottom_bar(bottom_bar)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)

        if feed is not None:
            back_btn = Gtk.Button()
            back_btn.set_icon_name("go-previous-symbolic")
            back_btn.connect("clicked", self._on_back_clicked)
            btn_box.append(back_btn)

        title_label = Gtk.Label(label=title)
        title_label.add_css_class("heading")
        title_label.set_ellipsize(3)  # PANGO_ELLIPSIZE_END
        btn_box.append(title_label)

        if feed is None:
            feeds_btn = Gtk.Button()
            feeds_btn.set_icon_name("view-list-symbolic")
            feeds_btn.set_tooltip_text("Feeds")
            feeds_btn.connect("clicked", self._on_feeds_clicked)
            btn_box.append(feeds_btn)

        bottom_bar.set_center_widget(btn_box)

        self._scroll = Gtk.ScrolledWindow()
        self._scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        self._scroll.set_vexpand(True)
        toolbar_view.set_content(self._scroll)

        self._list_box = Gtk.ListBox()
        self._list_box.set_selection_mode(Gtk.SelectionMode.NONE)
        self._list_box.add_css_class("boxed-list")
        self._list_box.set_margin_top(12)
        self._list_box.set_margin_bottom(12)
        self._list_box.set_margin_start(12)
        self._list_box.set_margin_end(12)
        self._list_box.set_can_focus(False)
        self._scroll.set_child(self._list_box)

        self._articles: list[Article] = self._load_articles()

        if not self._articles:
            row = Adw.ActionRow()
            row.set_title("No unread articles")
            row.set_sensitive(False)
            self._list_box.append(row)
        else:
            self._append_page()
            # watch scroll position to load more
            vadj = self._scroll.get_vadjustment()
            vadj.connect("value-changed", self._on_scroll_changed)

        self._list_box.connect("row-activated", self._on_row_activated)

    # ------------------------------------------------------------------
    # Data loading
    # ------------------------------------------------------------------

    def _load_articles(self) -> list[Article]:
        if self._feed is None:
            return self._db.get_unread_articles()

        feed = self._feed
        if not feed.is_query:
            return self._db.get_articles_for_feed(feed.url)

        expr = feed.query_expr or ""
        if expr.strip() == 'unread = "yes"':
            return self._db.get_unread_articles()

        from ui.feed_list import _extract_tag_from_expr
        tag = _extract_tag_from_expr(expr)
        if tag:
            urls = feeds_for_tag(tag, self._all_feeds)
            return self._db.get_articles_for_feeds(urls)

        return []

    # ------------------------------------------------------------------
    # Lazy rendering
    # ------------------------------------------------------------------

    def _append_page(self):
        if self._loading:
            return
        self._loading = True

        batch = self._articles[self._offset:self._offset + PAGE_SIZE]
        for article in batch:
            furl = article.feedurl
            if furl not in self._feed_titles:
                self._feed_titles[furl] = self._db.get_feed_title(furl)

            row = Adw.ActionRow()
            row.set_title(article.title)
            row.set_subtitle(f"{self._feed_titles[furl]} · {article.pub_date_relative}")
            row.set_activatable(True)
            row.set_title_lines(2)
            row.set_subtitle_lines(1)
            row.set_can_focus(False)
            row._article = article
            self._list_box.append(row)

        self._offset += len(batch)
        self._loading = False

    def _on_scroll_changed(self, vadj):
        # load next page when within 200px of the bottom
        if vadj.get_value() >= vadj.get_upper() - vadj.get_page_size() - 200:
            if self._offset < len(self._articles):
                self._append_page()

    # ------------------------------------------------------------------
    # Callbacks
    # ------------------------------------------------------------------

    def _on_row_activated(self, list_box, row):
        article: Article = row._article
        nav = self.get_ancestor(Adw.NavigationView)
        if nav is None:
            return

        from ui.article_view import ArticleViewPage
        page = ArticleViewPage(self._db, article)
        nav.push(page)

    def _on_back_clicked(self, _btn):
        nav = self.get_ancestor(Adw.NavigationView)
        if nav:
            nav.pop()

    def _on_feeds_clicked(self, _btn):
        nav = self.get_ancestor(Adw.NavigationView)
        if nav is None:
            return

        from ui.feed_list import FeedListPage
        page = FeedListPage(self._db, self._all_feeds)
        nav.push(page)
