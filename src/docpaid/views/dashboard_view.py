import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw

from ..database import RechnungStatus
from .header import make_menu_button

class DashboardView(Gtk.Box):
    def __init__(self, db, menu_model=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        
        print("      [Dashboard] Initializing...")
        
        self.db = db
        
        # Header bar: the only bar at the top of this page
        header = Adw.HeaderBar()
        header.set_title_widget(Adw.WindowTitle(title="Übersicht"))
        if menu_model is not None:
            header.pack_end(make_menu_button(menu_model))
        self.append(header)
        
        # Create scrolled window
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        # Create content box
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        content_box.set_halign(Gtk.Align.FILL)  # Fill instead of CENTER for mobile
        content_box.set_margin_top(18)
        content_box.set_margin_bottom(18)
        content_box.set_margin_start(18)
        content_box.set_margin_end(18)
        
        print("      [Dashboard] Creating stats group...")
        
        # Statistics card
        self.stats_group = Adw.PreferencesGroup()
        self.stats_group.set_title("Statistiken")
        
        self.total_row = Adw.ActionRow()
        self.total_row.set_title("Gesamtbetrag")
        self.total_label = Gtk.Label()
        self.total_label.add_css_class("title-2")
        self.total_row.add_suffix(self.total_label)
        self.stats_group.add(self.total_row)
        
        self.erstattet_row = Adw.ActionRow()
        self.erstattet_row.set_title("Erstattet")
        self.erstattet_label = Gtk.Label()
        self.erstattet_label.add_css_class("title-2")
        self.erstattet_label.add_css_class("success")
        self.erstattet_row.add_suffix(self.erstattet_label)
        self.stats_group.add(self.erstattet_row)
        
        # What you paid yourself
        self.selbstbehalt_row = Adw.ActionRow()
        self.selbstbehalt_row.set_title("Auf Selbstbehalt angerechnet")
        self.selbstbehalt_row.set_subtitle("Alle Jahre; pro Jahr unter „Personen“")
        self.selbstbehalt_label = Gtk.Label()
        self.selbstbehalt_label.add_css_class("title-2")
        self.selbstbehalt_label.add_css_class("accent")
        self.selbstbehalt_row.add_suffix(self.selbstbehalt_label)
        self.stats_group.add(self.selbstbehalt_row)
        
        self.eigenanteil_row = Adw.ActionRow()
        self.eigenanteil_row.set_title("Nicht erstattet")
        self.eigenanteil_row.set_subtitle("Selbst getragen bei manuell abgeschlossenen Rechnungen")
        self.eigenanteil_label = Gtk.Label()
        self.eigenanteil_label.add_css_class("title-2")
        self.eigenanteil_row.add_suffix(self.eigenanteil_label)
        self.stats_group.add(self.eigenanteil_row)
        
        self.offen_row = Adw.ActionRow()
        self.offen_row.set_title("Noch offen")
        self.offen_label = Gtk.Label()
        self.offen_label.add_css_class("title-2")
        self.offen_label.add_css_class("warning")
        self.offen_row.add_suffix(self.offen_label)
        self.stats_group.add(self.offen_row)
        
        # Progress bar
        self.progress_row = Adw.ActionRow()
        self.progress_row.set_title("Erstattungsquote")
        self.progress_label = Gtk.Label()
        self.progress_label.add_css_class("title-3")
        self.progress_row.add_suffix(self.progress_label)
        
        self.progress_bar = Gtk.ProgressBar()
        self.progress_bar.set_hexpand(True)
        self.progress_bar.add_css_class("osd")
        progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
        progress_box.append(self.progress_row)
        progress_box.append(self.progress_bar)
        self.stats_group.add(progress_box)
        
        content_box.append(self.stats_group)
        
        print("      [Dashboard] Creating overdue group...")
        
        # Overdue invoices
        self.overdue_group = Adw.PreferencesGroup()
        self.overdue_group.set_title("Überfällige Rechnungen")
        self.overdue_group.set_visible(False)
        self.overdue_listbox = Gtk.ListBox()
        self.overdue_listbox.add_css_class("boxed-list")
        self.overdue_group.add(self.overdue_listbox)
        content_box.append(self.overdue_group)
        
        print("      [Dashboard] Creating quick actions...")
        
        # Quick actions
        quick_group = Adw.PreferencesGroup()
        quick_group.set_title("Schnellzugriff")
        
        person_row = Adw.ActionRow()
        person_row.set_title("Person hinzufügen")
        person_row.set_subtitle("Neues Familienmitglied anlegen")
        person_row.add_prefix(Gtk.Image.new_from_icon_name("list-add-symbolic"))
        person_row.set_activatable(True)
        person_row.connect('activated', self._on_add_person)
        quick_group.add(person_row)
        
        rechnung_row = Adw.ActionRow()
        rechnung_row.set_title("Rechnung hinzufügen")
        rechnung_row.set_subtitle("Neue Rechnung erfassen")
        rechnung_row.add_prefix(Gtk.Image.new_from_icon_name("document-new-symbolic"))
        rechnung_row.set_activatable(True)
        rechnung_row.connect('activated', self._on_add_rechnung)
        quick_group.add(rechnung_row)
        
        content_box.append(quick_group)
        
        scrolled.set_child(content_box)
        self.append(scrolled)
        
        print("      [Dashboard] Loading data...")
        
        # Load data
        try:
            self.refresh()
            print("      [Dashboard] ✓ Data loaded")
        except Exception as e:
            print(f"      [Dashboard] ✗ Failed to load data: {e}")
            import traceback
            traceback.print_exc()
        
        print("      [Dashboard] ✓ Initialization complete")

    def refresh(self):
        """Refresh dashboard data"""
        try:
            stats = self.db.get_overall_statistics()
            
            # Update statistics
            self.total_label.set_text(f"{stats['total']:.2f} €")
            self.erstattet_label.set_text(f"{stats['erstattet']:.2f} €")
            self.offen_label.set_text(f"{stats['offen']:.2f} €")
            self.selbstbehalt_label.set_text(f"{stats['selbstbehalt']:.2f} €")
            self.eigenanteil_label.set_text(f"{stats['eigenanteil']:.2f} €")
            
            # Update progress
            if stats['total'] > 0:
                percentage = (stats['erstattet'] / stats['total']) * 100
                self.progress_bar.set_fraction(stats['erstattet'] / stats['total'])
                self.progress_label.set_text(f"{percentage:.1f}%")
            else:
                self.progress_bar.set_fraction(0)
                self.progress_label.set_text("0%")
            
            # Update overdue invoices
            self._refresh_overdue()
        except Exception as e:
            print(f"Error refreshing dashboard: {e}")

    def _refresh_overdue(self):
        """Refresh overdue invoices list"""
        # Clear existing items
        while True:
            row = self.overdue_listbox.get_row_at_index(0)
            if row is None:
                break
            self.overdue_listbox.remove(row)
        
        overdue = self.db.get_overdue_rechnungen()
        
        if not overdue:
            self.overdue_group.set_visible(False)
            return
        
        self.overdue_group.set_visible(True)
        
        for rechnung in overdue:
            if rechnung.status != RechnungStatus.ABGESCHLOSSEN and rechnung.status != RechnungStatus.BEZAHLT:
                person = self.db.get_person(rechnung.person_id)
                
                row = Adw.ActionRow()
                row.set_title(f"{rechnung.arzt}")
                row.set_subtitle(f"{person.name if person else 'Unbekannt'} • {rechnung.betrag:.2f} € • Fällig: {rechnung.faelligkeit.strftime('%d.%m.%Y')}")
                
                icon = Gtk.Image.new_from_icon_name("dialog-warning-symbolic")
                icon.add_css_class("error")
                row.add_prefix(icon)
                
                self.overdue_listbox.append(row)

    def _on_add_person(self, row):
        """Open person dialog"""
        from ..dialogs.person_dialog import PersonDialog
        
        dialog = PersonDialog(self.get_root(), self.db)
        dialog.connect('person-saved', lambda d: self.refresh())
        dialog.present()

    def _on_add_rechnung(self, row):
        """Open rechnung dialog"""
        from ..dialogs.rechnung_dialog import RechnungDialog
        
        dialog = RechnungDialog(self.get_root(), self.db)
        dialog.connect('rechnung-saved', lambda d: self.refresh())
        dialog.present()
