import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw
from datetime import date

from ..database import Person, to_cents, from_cents
from .header import make_menu_button
from ..dialogs.person_dialog import PersonDialog


class PersonListView(Gtk.Box):
    def __init__(self, db, menu_model=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        
        self.db = db

        # Header bar: the only bar at the top of this page
        toolbar = Adw.HeaderBar()
        title = Adw.WindowTitle(title="Personen")
        toolbar.set_title_widget(title)
        if menu_model is not None:
            toolbar.pack_end(make_menu_button(menu_model))

        # Add button
        add_button = Gtk.Button()
        add_button.set_icon_name("list-add-symbolic")
        add_button.set_tooltip_text("Person hinzufügen")
        add_button.connect('clicked', self._on_add_person)
        toolbar.pack_end(add_button)
        
        self.append(toolbar)
        
        # Create stack for switching between list and empty state
        self.stack = Gtk.Stack()
        self.stack.set_vexpand(True)
        
        # Create scrolled window with list
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        # Create list box
        self.listbox = Gtk.ListBox()
        self.listbox.set_selection_mode(Gtk.SelectionMode.NONE)
        self.listbox.add_css_class("boxed-list")
        self.listbox.set_margin_top(12)  # Reduced for mobile
        self.listbox.set_margin_bottom(12)
        self.listbox.set_margin_start(12)
        self.listbox.set_margin_end(12)
        
        # Create clamp (responsive)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(800)
        clamp.set_tightening_threshold(300)  # Start compressing at 300px
        clamp.set_child(self.listbox)
        
        scrolled.set_child(clamp)
        
        # Add scrolled to stack
        self.stack.add_named(scrolled, "list")
        
        # Create status page for empty state
        status_page = Adw.StatusPage()
        status_page.set_icon_name("system-users-symbolic")
        status_page.set_title("Keine Personen vorhanden")
        status_page.set_description("Fügen Sie die erste Person hinzu")
        
        # Add status page to stack
        self.stack.add_named(status_page, "empty")
        
        self.append(self.stack)
        
        # Load initial data
        self.refresh()

    def refresh(self):
        """Refresh the person list"""
        # Clear existing items
        while True:
            row = self.listbox.get_row_at_index(0)
            if row is None:
                break
            self.listbox.remove(row)
        
        persons = self.db.get_all_persons()
        
        if not persons:
            # Show empty state
            self.stack.set_visible_child_name("empty")
            return
        
        # Show list
        self.stack.set_visible_child_name("list")
        
        for person in persons:
            row = self._create_person_row(person)
            self.listbox.append(row)

    def _create_person_row(self, person: Person):
        """Create a row for a person"""
        # Main row
        expander = Adw.ExpanderRow()
        expander.set_title(person.name)
        
        subtitle_parts = []
        if person.geburtsdatum:
            subtitle_parts.append(f"Geb.: {person.geburtsdatum.strftime('%d.%m.%Y')}")
        subtitle_parts.append(f"Beihilfe: {person.anteil_beihilfe*100:.0f}%")
        subtitle_parts.append(f"PKV: {person.anteil_pkv*100:.0f}%")
        if person.selbstbehalt > 0:
            subtitle_parts.append(f"Selbstbehalt: {person.selbstbehalt:.2f} €")
        expander.set_subtitle(" • ".join(subtitle_parts))
        
        # Add avatar
        avatar = Gtk.Label()
        avatar.set_text(person.name[0].upper())
        avatar.set_size_request(40, 40)
        avatar.add_css_class("avatar")
        expander.add_prefix(avatar)
        
        # Statistics row
        stats = self.db.get_person_statistics(person.id)
        stats_row = Adw.ActionRow()
        stats_row.set_title("Statistiken")
        
        stats_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=12)
        
        total_label = Gtk.Label()
        total_label.set_markup(f"<b>{stats['total']:.2f} €</b>\n<small>Gesamt</small>")
        total_label.set_justify(Gtk.Justification.CENTER)
        stats_box.append(total_label)
        
        erstattet_label = Gtk.Label()
        erstattet_label.set_markup(f"<b>{stats['erstattet']:.2f} €</b>\n<small>Erstattet</small>")
        erstattet_label.set_justify(Gtk.Justification.CENTER)
        erstattet_label.add_css_class("success")
        stats_box.append(erstattet_label)
        
        offen_label = Gtk.Label()
        offen_label.set_markup(f"<b>{stats['offen']:.2f} €</b>\n<small>Offen</small>")
        offen_label.set_justify(Gtk.Justification.CENTER)
        offen_label.add_css_class("warning")
        stats_box.append(offen_label)
        
        stats_row.add_suffix(stats_box)
        expander.add_row(stats_row)
        
        # Selbstbehalt per calendar year
        for row in self._create_selbstbehalt_rows(person):
            expander.add_row(row)
        
        # Action buttons row
        actions_row = Adw.ActionRow()
        
        edit_button = Gtk.Button()
        edit_button.set_icon_name("document-edit-symbolic")
        edit_button.set_tooltip_text("Bearbeiten")
        edit_button.set_valign(Gtk.Align.CENTER)
        edit_button.connect('clicked', lambda *_: self._on_edit_person(person))
        actions_row.add_suffix(edit_button)
        
        delete_button = Gtk.Button()
        delete_button.set_icon_name("user-trash-symbolic")
        delete_button.set_tooltip_text("Löschen")
        delete_button.set_valign(Gtk.Align.CENTER)
        delete_button.add_css_class("destructive-action")
        delete_button.connect('clicked', lambda *_: self._on_delete_person(person))
        actions_row.add_suffix(delete_button)
        
        expander.add_row(actions_row)
        
        return expander

    def _create_selbstbehalt_rows(self, person: Person):
        """Rows showing how much of the yearly Selbstbehalt has been used"""
        used_by_year = self.db.get_selbstbehalt_by_year(person.id)
        limit = to_cents(person.selbstbehalt)
        
        years = set(used_by_year)
        if limit > 0:
            years.add(date.today().year)
        
        rows = []
        for year in sorted(years, reverse=True):
            used = used_by_year.get(year, 0)
            
            row = Adw.ActionRow()
            row.set_title(f"Selbstbehalt {year}")
            
            label = Gtk.Label()
            label.add_css_class("caption")
            if limit > 0:
                rest = limit - used
                if rest > 0:
                    row.set_subtitle(f"Noch {from_cents(rest):.2f} € bis zum Erreichen des Selbstbehalts")
                elif rest == 0:
                    row.set_subtitle("Selbstbehalt vollständig ausgeschöpft")
                else:
                    row.set_subtitle(f"{from_cents(-rest):.2f} € mehr angerechnet als vereinbart – bitte prüfen")
                label.set_text(f"{from_cents(used):.2f} € / {from_cents(limit):.2f} €")
                label.add_css_class("success" if rest <= 0 else "warning" if used > 0 else "dim-label")
                
                level = Gtk.LevelBar()
                level.set_min_value(0)
                level.set_max_value(1)
                level.set_value(min(used / limit, 1))
                level.set_size_request(80, -1)
                level.set_valign(Gtk.Align.CENTER)
                row.add_suffix(level)
            else:
                row.set_subtitle("Angerechnet (kein jährlicher Selbstbehalt hinterlegt)")
                label.set_text(f"{from_cents(used):.2f} €")
            row.add_suffix(label)
            rows.append(row)
        return rows

    def _on_add_person(self, button):
        """Handle add person button click"""
        dialog = PersonDialog(self.get_root(), self.db)
        dialog.connect('person-saved', lambda d: self._on_person_saved())
        dialog.present()

    def _on_edit_person(self, person: Person):
        """Handle edit person button click"""
        dialog = PersonDialog(self.get_root(), self.db, person)
        dialog.connect('person-saved', lambda d: self._on_person_saved())
        dialog.present()
    
    def _on_person_saved(self):
        """Handle person saved"""
        self.refresh()

    def _on_delete_person(self, person: Person):
        """Handle delete person button click"""
        dialog = Adw.MessageDialog.new(
            self.get_root(),
            "Person löschen?",
            f"Möchten Sie {person.name} wirklich löschen? Alle zugehörigen Rechnungen werden ebenfalls gelöscht."
        )
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("delete", "Löschen")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        
        dialog.connect('response', lambda d, response: self._on_delete_confirmed(d, response, person))
        dialog.present()

    def _on_delete_confirmed(self, dialog, response, person):
        """Handle delete confirmation"""
        if response == "delete":
            self.db.delete_person(person.id)
            self.refresh()
