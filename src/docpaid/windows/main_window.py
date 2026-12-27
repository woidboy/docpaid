import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

import shutil
import tempfile
from datetime import date
from pathlib import Path

from gi.repository import Gtk, Adw, Gio, GLib

from .. import APP_ID, APP_NAME, WEBSITE
from ..database import Database
from ..views.dashboard_view import DashboardView
from ..views.person_list_view import PersonListView
from ..views.rechnung_list_view import RechnungListView


def anzahl(n, singular, plural):
    """'1 Rechnung', '3 Rechnungen'"""
    return f"{n} {singular if n == 1 else plural}"


class MainWindow(Adw.ApplicationWindow):
    def __init__(self, application, db):
        super().__init__(application=application)
        
        print("    [MainWindow] Initializing...")
        
        self.db = db
        self.set_title(APP_NAME)
        self.set_default_size(1000, 700)
        
        # Make window responsive - no minimum size
        self.set_size_request(-1, -1)
        
        # Main menu, shown in the header bar of every page
        data_section = Gio.Menu()
        data_section.append("Daten exportieren…", "win.export")
        data_section.append("Daten importieren…", "win.import")
        app_section = Gio.Menu()
        app_section.append("Über", "app.about")
        app_section.append("Beenden", "app.quit")
        self.main_menu = Gio.Menu()
        self.main_menu.append_section(None, data_section)
        self.main_menu.append_section(None, app_section)
        
        # Create views; each brings its own header bar
        self.dashboard_view = DashboardView(db, self.main_menu)
        self.person_view = PersonListView(db, self.main_menu)
        self.rechnung_view = RechnungListView(db, self.main_menu)
        
        # Create view stack
        self.stack = Adw.ViewStack()
        self.stack.set_vexpand(True)
        
        # Add pages to stack
        self.stack.add_titled_with_icon(
            self.dashboard_view,
            "dashboard",
            "Dashboard",
            "view-grid-symbolic"
        )
        self.stack.add_titled_with_icon(
            self.person_view,
            "persons",
            "Personen",
            "system-users-symbolic"
        )
        self.stack.add_titled_with_icon(
            self.rechnung_view,
            "rechnungen",
            "Rechnungen",
            "document-properties-symbolic"
        )
        
        print("    [MainWindow] Creating view switcher...")
        
        # Don't add ViewSwitcher to header on mobile
        # Instead we'll use the bottom bar only
        
        # Create a view switcher bar for bottom (mobile-first)
        self.view_switcher_bar = Adw.ViewSwitcherBar()
        self.view_switcher_bar.set_stack(self.stack)
        self.view_switcher_bar.set_reveal(True)
        
        # Create main box
        main_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL)
        main_box.append(self.stack)
        main_box.append(self.view_switcher_bar)  # Bottom navigation for mobile
        
        # Set content; toasts are shown above everything
        self.toast_overlay = Adw.ToastOverlay()
        self.toast_overlay.set_child(main_box)
        self.set_content(self.toast_overlay)
        
        print("    [MainWindow] Creating actions...")
        
        # Add actions
        self._create_actions()
        
        # Connect signals
        self.stack.connect('notify::visible-child', self._on_page_changed)
        
        print("    [MainWindow] ✓ Initialization complete")

    def _create_actions(self):
        """Create application actions"""
        # Export / import of all data
        for name, callback in (("export", self._on_export), ("import", self._on_import)):
            action = Gio.SimpleAction.new(name, None)
            action.connect("activate", callback)
            self.add_action(action)
        
        # About action
        about_action = Gio.SimpleAction.new("about", None)
        about_action.connect("activate", self._on_about)
        self.get_application().add_action(about_action)
        
        # Quit action
        quit_action = Gio.SimpleAction.new("quit", None)
        quit_action.connect("activate", lambda *_: self.get_application().quit())
        self.get_application().add_action(quit_action)
        self.get_application().set_accels_for_action("app.quit", ["<Ctrl>q"])

    # ========== EXPORT / IMPORT ==========

    @staticmethod
    def _db_file_filters():
        db_filter = Gtk.FileFilter()
        db_filter.set_name("Docpaid-Datenbank (*.db)")
        db_filter.add_suffix("db")
        all_filter = Gtk.FileFilter()
        all_filter.set_name("Alle Dateien")
        all_filter.add_pattern("*")
        filters = Gio.ListStore.new(Gtk.FileFilter)
        filters.append(db_filter)
        filters.append(all_filter)
        return filters, db_filter

    def _show_error(self, heading, body):
        dialog = Adw.AlertDialog(heading=heading, body=body)
        dialog.add_response("ok", "OK")
        dialog.present(self)

    def _on_export(self, action, param):
        filters, default = self._db_file_filters()
        dialog = Gtk.FileDialog(title="Daten exportieren",
                                initial_name=f"docpaid-{date.today():%Y-%m-%d}.db",
                                filters=filters, default_filter=default)
        dialog.save(self, None, self._on_export_file_chosen)

    def _on_export_file_chosen(self, dialog, result):
        try:
            file = dialog.save_finish(result)
        except GLib.Error:
            return  # cancelled
        tmp_dir = Path(tempfile.mkdtemp())
        try:
            # Write to a local file first, then copy through GIO: this also
            # works for locations handed over by the Flatpak file portal.
            tmp_path = tmp_dir / "export.db"
            self.db.export_to(tmp_path)
            file.replace_contents(tmp_path.read_bytes(), None, False,
                                  Gio.FileCreateFlags.REPLACE_DESTINATION, None)
            self.toast_overlay.add_toast(Adw.Toast(title=f"Daten exportiert nach „{file.get_basename()}“"))
        except Exception as e:
            self._show_error("Export fehlgeschlagen", str(e))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def _on_import(self, action, param):
        filters, default = self._db_file_filters()
        dialog = Gtk.FileDialog(title="Daten importieren", filters=filters, default_filter=default)
        dialog.open(self, None, self._on_import_file_chosen)

    def _on_import_file_chosen(self, dialog, result):
        try:
            file = dialog.open_finish(result)
        except GLib.Error:
            return  # cancelled
        tmp_dir = Path(tempfile.mkdtemp())
        tmp_path = tmp_dir / "import.db"
        try:
            _ok, contents, _etag = file.load_contents(None)
            tmp_path.write_bytes(contents)
            counts = Database.check_import_file(tmp_path)
        except (GLib.Error, ValueError) as e:
            shutil.rmtree(tmp_dir, ignore_errors=True)
            self._show_error("Import nicht möglich", str(e))
            return

        confirm = Adw.AlertDialog(
            heading="Daten ersetzen?",
            body=(f"„{file.get_basename()}“ enthält {anzahl(counts['person'], 'Person', 'Personen')}, "
                  f"{anzahl(counts['rechnung'], 'Rechnung', 'Rechnungen')} und "
                  f"{anzahl(counts['erstattung'], 'Erstattung', 'Erstattungen')}.\n\n"
                  "Alle aktuellen Daten werden durch diese Datei ersetzt. "
                  "Vorher wird automatisch eine Sicherungskopie der aktuellen Daten angelegt."))
        confirm.add_response("cancel", "Abbrechen")
        confirm.add_response("import", "Ersetzen")
        confirm.set_response_appearance("import", Adw.ResponseAppearance.DESTRUCTIVE)
        confirm.set_default_response("cancel")
        confirm.set_close_response("cancel")
        confirm.connect("response", self._on_import_confirmed, tmp_dir, tmp_path)
        confirm.present(self)

    def _on_import_confirmed(self, dialog, response, tmp_dir, tmp_path):
        try:
            if response != "import":
                return
            safety_copy = self.db.import_from(tmp_path)
            print(f"Imported database; previous data saved to {safety_copy}")
            # Leave any open detail page, its invoice may no longer exist
            while self.rechnung_view.nav_view.pop():
                pass
            self.refresh_all_views()
            self.toast_overlay.add_toast(Adw.Toast(title="Daten importiert"))
        except Exception as e:
            self._show_error("Import fehlgeschlagen", str(e))
        finally:
            shutil.rmtree(tmp_dir, ignore_errors=True)

    def _on_about(self, action, param):
        """Show about dialog"""
        about = Adw.AboutDialog(
            application_name=APP_NAME,
            application_icon=APP_ID,
            developer_name="woidboy",
            version=getattr(self.get_application(), 'version', 'dev'),
            developers=["woidboy https://github.com/woidboy"],
            copyright="© 2026 woidboy",
            website=WEBSITE,
            issue_url=WEBSITE + "/issues",
            license_type=Gtk.License.GPL_3_0,
            comments="Verwaltung von medizinischen Rechnungen und Erstattungen (Beihilfe und PKV)"
        )
        about.present(self)

    def _on_page_changed(self, stack, param):
        """Called when the visible page changes"""
        visible_child = stack.get_visible_child()
        
        # Refresh the current view
        if hasattr(visible_child, 'refresh'):
            visible_child.refresh()

    def refresh_all_views(self):
        """Refresh all views"""
        self.dashboard_view.refresh()
        self.person_view.refresh()
        self.rechnung_view.refresh()
