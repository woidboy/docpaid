# SPDX-License-Identifier: GPL-3.0-or-later

import sys
import traceback

import gi

gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')
from gi.repository import Adw, Gio  # noqa: E402

from . import APP_ID  # noqa: E402
from .database import Database  # noqa: E402
from .windows.main_window import MainWindow  # noqa: E402


class DocpaidApplication(Adw.Application):
    def __init__(self, version):
        super().__init__(application_id=APP_ID, flags=Gio.ApplicationFlags.DEFAULT_FLAGS)
        self.version = version
        self.db = None
        self.window = None

    def do_activate(self):
        """Called when the application is activated"""
        try:
            if self.db is None:
                self.db = Database()
            if not self.window:
                self.window = MainWindow(application=self, db=self.db)
            self.window.present()
        except Exception as e:
            print(f"Error during activation: {e}")
            traceback.print_exc()

    def do_shutdown(self):
        """Called when the application is shutting down"""
        try:
            if self.db:
                self.db.close()
        except Exception as e:
            print(f"Error during shutdown: {e}")
        Adw.Application.do_shutdown(self)


def main(version="dev"):
    """Main entry point"""
    app = DocpaidApplication(version)
    return app.run(sys.argv)
