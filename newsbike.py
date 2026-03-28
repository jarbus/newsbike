#!/usr/bin/env python3
"""
Newsbike — a mobile-friendly GTK4/libadwaita RSS reader
that reads the newsboat database and urls config.
"""

from __future__ import annotations

import sys

import gi
gi.require_version("Gtk", "4.0")
gi.require_version("Adw", "1")
from gi.repository import Adw, Gio, Gtk

from db import NewsboatDB
from urls import parse_urls
from ui.article_list import ArticleListPage


class Newsbike(Adw.Application):
    def __init__(self):
        super().__init__(application_id="org.linmob.newsbike")
        self.connect("activate", self._on_activate)

    def _on_activate(self, app):
        # parse config and open database
        feeds = parse_urls()
        db = NewsboatDB()

        win = Adw.ApplicationWindow(application=app)
        win.set_default_size(360, 720)
        win.set_title("Newsbike")

        nav = Adw.NavigationView()
        win.set_content(nav)

        # launch directly into all-unread article list
        launch_page = ArticleListPage(db, feeds, feed=None)
        nav.push(launch_page)

        win.present()


def main():
    app = Newsbike()
    return app.run(sys.argv)


if __name__ == "__main__":
    sys.exit(main())
