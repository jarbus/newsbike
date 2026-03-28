"""
Article view page — renders article content using WebKit.WebView (WebKitGTK 6.0).
Falls back to plain text if WebKit is unavailable.
Marks the article as read when opened.
"""

from __future__ import annotations

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")

try:
    gi.require_version("WebKit", "6.0")
    from gi.repository import WebKit
    _WEBKIT_AVAILABLE = True
except (ValueError, ImportError):
    _WEBKIT_AVAILABLE = False

from gi.repository import Adw, Gio, Gtk

from db import Article, NewsboatDB


# ---------------------------------------------------------------------------
# HTML template
# ---------------------------------------------------------------------------

_HTML_TEMPLATE = """\
<!DOCTYPE html>
<html>
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<style>
  :root {{
    color-scheme: light dark;
    --bg: Canvas;
    --fg: CanvasText;
    --link: LinkText;
    --meta: GrayText;
    --border: ButtonBorder;
  }}
  * {{ box-sizing: border-box; margin: 0; padding: 0; }}
  body {{
    font-family: sans-serif;
    font-size: 16px;
    line-height: 1.6;
    color: var(--fg);
    background: var(--bg);
    padding: 16px;
    max-width: 100%;
    word-wrap: break-word;
    overflow-wrap: break-word;
  }}
  h1, h2, h3, h4, h5, h6 {{
    margin: 1.2em 0 0.4em;
    line-height: 1.3;
  }}
  h1 {{ font-size: 1.5em; }}
  h2 {{ font-size: 1.3em; }}
  h3 {{ font-size: 1.1em; }}
  p {{ margin: 0.8em 0; }}
  a {{ color: var(--link); }}
  img {{ max-width: 100%; height: auto; display: block; margin: 0.8em 0; border-radius: 4px; }}
  pre, code {{
    font-family: monospace;
    font-size: 0.9em;
    background: rgba(128,128,128,0.15);
    border-radius: 4px;
  }}
  pre {{ padding: 12px; overflow-x: auto; margin: 0.8em 0; }}
  code {{ padding: 1px 4px; }}
  pre code {{ padding: 0; background: none; }}
  blockquote {{
    border-left: 3px solid var(--border);
    margin: 0.8em 0;
    padding: 4px 12px;
    color: var(--meta);
  }}
  ul, ol {{ margin: 0.8em 0; padding-left: 1.6em; }}
  li {{ margin: 0.3em 0; }}
  hr {{ border: none; border-top: 1px solid var(--border); margin: 1.2em 0; }}
  table {{ border-collapse: collapse; width: 100%; margin: 0.8em 0; }}
  td, th {{ border: 1px solid var(--border); padding: 6px 8px; text-align: left; }}
  th {{ font-weight: bold; }}
  figure {{ margin: 0.8em 0; }}
  figcaption {{ font-size: 0.85em; color: var(--meta); margin-top: 4px; }}
  .meta {{
    font-size: 0.85em;
    color: var(--meta);
    margin-bottom: 1em;
    padding-bottom: 0.8em;
    border-bottom: 1px solid var(--border);
  }}
</style>
</head>
<body>
<div class="meta">{meta}</div>
{content}
</body>
</html>
"""


def _build_html(article: Article) -> str:
    meta_parts = []
    if article.author:
        meta_parts.append(article.author)
    meta_parts.append(article.pub_date_relative)
    meta = " &middot; ".join(meta_parts)

    content = article.content or "<p><em>No content stored — open in browser to read.</em></p>"

    # if content is plain text (not HTML), wrap it
    mime = article.content_mime_type or ""
    if mime == "text/plain" or (content and not content.strip().startswith("<")):
        import html as html_mod
        content = "<p>" + html_mod.escape(content).replace("\n\n", "</p><p>").replace("\n", "<br>") + "</p>"

    return _HTML_TEMPLATE.format(meta=meta, content=content)


# ---------------------------------------------------------------------------
# Fallback plain-text renderer (no WebKit)
# ---------------------------------------------------------------------------

def _strip_html_fallback(content: str) -> str:
    import html as html_mod
    import re
    from html.parser import HTMLParser

    class _Stripper(HTMLParser):
        BLOCK = {"p","div","br","li","h1","h2","h3","h4","h5","h6","blockquote","pre","tr","hr"}
        def __init__(self):
            super().__init__(convert_charrefs=True)
            self._parts: list[str] = []
            self._last_block = False
        def handle_starttag(self, tag, attrs):
            if tag in self.BLOCK:
                if not self._last_block:
                    self._parts.append("\n")
                self._last_block = True
        def handle_endtag(self, tag):
            if tag in self.BLOCK:
                if not self._last_block:
                    self._parts.append("\n")
                self._last_block = True
        def handle_data(self, data):
            if data.strip():
                self._parts.append(data)
                self._last_block = False
        def get_text(self):
            return re.sub(r"\n{3,}", "\n\n", "".join(self._parts)).strip()

    if not content:
        return ""
    try:
        s = _Stripper()
        s.feed(content)
        return s.get_text()
    except Exception:
        return html_mod.unescape(re.sub(r"<[^>]+>", " ", content)).strip()


# ---------------------------------------------------------------------------
# Page
# ---------------------------------------------------------------------------

class ArticleViewPage(Adw.NavigationPage):
    def __init__(self, db: NewsboatDB, article: Article):
        super().__init__(title=article.title)
        self._db = db
        self._article = article

        toolbar_view = Adw.ToolbarView()
        self.set_child(toolbar_view)

        bottom_bar = Gtk.ActionBar()
        toolbar_view.add_bottom_bar(bottom_bar)

        btn_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        btn_box.set_homogeneous(True)

        back_btn = Gtk.Button()
        back_btn.set_icon_name("go-previous-symbolic")
        back_btn.connect("clicked", self._on_back_clicked)
        btn_box.append(back_btn)

        open_btn = Gtk.Button()
        open_btn.set_icon_name("web-browser-symbolic")
        open_btn.set_tooltip_text("Open in browser")
        open_btn.connect("clicked", self._on_open_browser)
        btn_box.append(open_btn)

        bottom_bar.set_center_widget(btn_box)

        if _WEBKIT_AVAILABLE:
            self._build_webkit_view(toolbar_view, article)
        else:
            self._build_plaintext_view(toolbar_view, article)

        if article.unread:
            db.mark_read(article.id)



    # ------------------------------------------------------------------

    def _build_webkit_view(self, toolbar_view: Adw.ToolbarView, article: Article):
        settings = WebKit.Settings.new()
        settings.set_enable_javascript(False)
        settings.set_enable_media(False)
        settings.set_enable_webaudio(False)
        settings.set_enable_webgl(False)
        settings.set_enable_webrtc(False)
        settings.set_enable_smooth_scrolling(True)

        webview = WebKit.WebView.new()
        webview.set_settings(settings)
        webview.set_vexpand(True)
        webview.set_hexpand(True)

        # intercept navigation — open all link clicks in the system browser
        webview.connect("decide-policy", self._on_decide_policy)

        html = _build_html(article)
        # load with a base URI of the article URL so relative links resolve
        webview.load_html(html, article.url or "about:blank")

        toolbar_view.set_content(webview)

    def _build_plaintext_view(self, toolbar_view: Adw.ToolbarView, article: Article):
        scroll = Gtk.ScrolledWindow()
        scroll.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        scroll.set_vexpand(True)

        box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        box.set_margin_top(16)
        box.set_margin_bottom(24)
        box.set_margin_start(16)
        box.set_margin_end(16)
        scroll.set_child(box)

        title_label = Gtk.Label(label=article.title)
        title_label.set_wrap(True)
        title_label.set_xalign(0)
        title_label.add_css_class("title-2")
        box.append(title_label)

        meta_parts = []
        if article.author:
            meta_parts.append(article.author)
        meta_parts.append(article.pub_date_relative)
        meta_label = Gtk.Label(label=" · ".join(meta_parts))
        meta_label.set_wrap(True)
        meta_label.set_xalign(0)
        meta_label.add_css_class("caption")
        meta_label.add_css_class("dim-label")
        meta_label.set_margin_top(4)
        meta_label.set_margin_bottom(16)
        box.append(meta_label)

        sep = Gtk.Separator(orientation=Gtk.Orientation.HORIZONTAL)
        sep.set_margin_bottom(16)
        box.append(sep)

        text = _strip_html_fallback(article.content)
        if not text:
            text = "(No content stored — open in browser to read.)"
        content_label = Gtk.Label(label=text)
        content_label.set_wrap(True)
        content_label.set_xalign(0)
        content_label.set_yalign(0)
        content_label.set_selectable(True)
        box.append(content_label)

        toolbar_view.set_content(scroll)

    # ------------------------------------------------------------------

    def _on_decide_policy(self, webview, decision, decision_type):
        if decision_type == WebKit.PolicyDecisionType.NAVIGATION_ACTION:
            action = decision.get_navigation_action()
            # allow the initial load (load_html); intercept all real navigations
            if action.get_navigation_type() == WebKit.NavigationType.LINK_CLICKED:
                uri = action.get_request().get_uri()
                if uri and not uri.startswith("about:"):
                    Gio.AppInfo.launch_default_for_uri(uri, None)
                decision.ignore()
                return True
        return False

    def _on_back_clicked(self, _btn):
        nav = self.get_ancestor(Adw.NavigationView)
        if nav:
            nav.pop()

    def _on_open_browser(self, _btn):
        url = self._article.url
        if url:
            Gio.AppInfo.launch_default_for_uri(url, None)
