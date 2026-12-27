import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GObject
from datetime import datetime

from ..database import Person


class PersonDialog(Adw.Window):
    # Define custom signal
    __gsignals__ = {
        'person-saved': (GObject.SignalFlags.RUN_FIRST, None, ()),
    }
    
    def __init__(self, parent, db, person=None):
        super().__init__()
        
        self.db = db
        self.person = person
        self.set_transient_for(parent)
        self.set_modal(True)
        # Responsive size - adapt to screen
        self.set_default_size(500, 600)
        self.set_size_request(300, 400)  # Minimum size for mobile
        
        if person:
            self.set_title("Person bearbeiten")
        else:
            self.set_title("Person hinzufügen")
        
        # Create toolbar view
        toolbar_view = Adw.ToolbarView()
        
        # Create header bar
        header = Adw.HeaderBar()
        header.set_show_back_button(False)  # Modal dialog, no back button
        
        cancel_button = Gtk.Button(label="Abbrechen")
        cancel_button.connect('clicked', lambda *_: self.close())
        header.pack_start(cancel_button)
        
        save_button = Gtk.Button(label="Speichern")
        save_button.add_css_class("suggested-action")
        save_button.connect('clicked', self._on_save)
        header.pack_end(save_button)
        
        # Add header to toolbar view
        toolbar_view.add_top_bar(header)
        
        # Create content
        
        # Create scrolled window
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_vexpand(True)
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        # Create clamp
        clamp = Adw.Clamp()
        clamp.set_maximum_size(600)
        clamp.set_tightening_threshold(300)  # Responsive
        
        # Create form
        form_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        form_box.set_margin_top(12)  # Reduced for mobile
        form_box.set_margin_bottom(12)
        form_box.set_margin_start(12)
        form_box.set_margin_end(12)
        
        # Name entry
        name_group = Adw.PreferencesGroup()
        name_group.set_title("Persönliche Daten")
        
        self.name_row = Adw.EntryRow()
        self.name_row.set_title("Name")
        if person:
            self.name_row.set_text(person.name)
        name_group.add(self.name_row)
        
        # Birthdate button
        self.birthdate_row = Adw.ActionRow()
        self.birthdate_row.set_title("Geburtsdatum")
        
        self.birthdate_button = Gtk.Button()
        self.birthdate_button.set_valign(Gtk.Align.CENTER)
        self.birthdate_button.connect('clicked', self._on_select_date)
        
        self.birthdate = person.geburtsdatum if person else None
        self._update_birthdate_button()
        
        self.birthdate_row.add_suffix(self.birthdate_button)
        name_group.add(self.birthdate_row)
        
        form_box.append(name_group)
        
        # Insurance shares
        insurance_group = Adw.PreferencesGroup()
        insurance_group.set_title("Versicherungsanteile")
        insurance_group.set_description("Anteile in Prozent (0-100)")
        
        self.beihilfe_row = Adw.SpinRow.new_with_range(0, 100, 5)
        self.beihilfe_row.set_title("Beihilfe Anteil")
        self.beihilfe_row.set_digits(0)
        if person:
            self.beihilfe_row.set_value(person.anteil_beihilfe * 100)
        else:
            self.beihilfe_row.set_value(80)
        insurance_group.add(self.beihilfe_row)
        
        self.pkv_row = Adw.SpinRow.new_with_range(0, 100, 5)
        self.pkv_row.set_title("PKV Anteil")
        self.pkv_row.set_digits(0)
        if person:
            self.pkv_row.set_value(person.anteil_pkv * 100)
        else:
            self.pkv_row.set_value(20)
        insurance_group.add(self.pkv_row)
        
        form_box.append(insurance_group)
        
        # Yearly PKV deductible
        pkv_group = Adw.PreferencesGroup()
        pkv_group.set_title("Private Krankenversicherung")
        pkv_group.set_description("Jährlicher Selbstbehalt laut PKV-Vertrag (0 = kein Selbstbehalt)")
        
        self.selbstbehalt_row = Adw.SpinRow.new_with_range(0, 100000, 50)
        self.selbstbehalt_row.set_title("Selbstbehalt pro Jahr (€)")
        self.selbstbehalt_row.set_digits(2)
        self.selbstbehalt_row.set_value(person.selbstbehalt if person else 0)
        pkv_group.add(self.selbstbehalt_row)
        
        form_box.append(pkv_group)
        
        clamp.set_child(form_box)
        scrolled.set_child(clamp)
        
        # Set scrolled as content of toolbar view
        toolbar_view.set_content(scrolled)
        
        # Set toolbar view as window content
        self.set_content(toolbar_view)

    def _update_birthdate_button(self):
        """Update birthdate button text"""
        if self.birthdate:
            self.birthdate_button.set_label(self.birthdate.strftime('%d.%m.%Y'))
        else:
            self.birthdate_button.set_label("Auswählen...")

    def _on_select_date(self, button):
        """Show date picker dialog"""
        # Create a simple dialog for date selection
        dialog = Gtk.Dialog()
        dialog.set_transient_for(self)
        dialog.set_modal(True)
        dialog.set_title("Geburtsdatum wählen")
        
        dialog.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        dialog.add_button("OK", Gtk.ResponseType.OK)
        
        # Create calendar
        calendar = Gtk.Calendar()
        if self.birthdate:
            date = self.birthdate
            # GTK4 Calendar API: select_day takes GDateTime
            from gi.repository import GLib
            gdate = GLib.DateTime.new_local(date.year, date.month, date.day, 0, 0, 0)
            calendar.select_day(gdate)
        
        content_area = dialog.get_content_area()
        content_area.append(calendar)
        
        dialog.connect('response', lambda d, r: self._on_date_selected(d, r, calendar))
        dialog.present()

    def _on_date_selected(self, dialog, response, calendar):
        """Handle date selection"""
        if response == Gtk.ResponseType.OK:
            gdate = calendar.get_date()
            self.birthdate = datetime(
                gdate.get_year(),
                gdate.get_month(),
                gdate.get_day_of_month()
            )
            self._update_birthdate_button()
        dialog.close()

    def _on_save(self, button):
        """Save person"""
        name = self.name_row.get_text().strip()
        
        if not name:
            # Show error - could use Adw.Toast here
            return
        
        beihilfe = self.beihilfe_row.get_value() / 100
        pkv = self.pkv_row.get_value() / 100
        selbstbehalt = round(self.selbstbehalt_row.get_value(), 2)
        
        if self.person:
            # Update existing person
            self.person.name = name
            self.person.geburtsdatum = self.birthdate
            self.person.anteil_beihilfe = beihilfe
            self.person.anteil_pkv = pkv
            self.person.selbstbehalt = selbstbehalt
            self.db.update_person(self.person)
        else:
            # Create new person
            new_person = Person(
                name=name,
                geburtsdatum=self.birthdate,
                anteil_beihilfe=beihilfe,
                anteil_pkv=pkv,
                selbstbehalt=selbstbehalt
            )
            self.db.create_person(new_person)
        
        # Emit signal
        self.emit('person-saved')
        self.close()