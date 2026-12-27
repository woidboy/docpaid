import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GObject
from datetime import datetime

from ..database import Rechnung, RechnungStatus


class RechnungDialog(Adw.Window):
    # Define custom signal
    __gsignals__ = {
        'rechnung-saved': (GObject.SignalFlags.RUN_FIRST, None, ()),
    }
    
    def __init__(self, parent, db, rechnung=None):
        super().__init__()
        
        self.db = db
        self.rechnung = rechnung
        self.set_transient_for(parent)
        self.set_modal(True)
        # Responsive size
        self.set_default_size(500, 700)
        self.set_size_request(300, 500)  # Minimum for mobile
        
        if rechnung:
            self.set_title("Rechnung bearbeiten")
        else:
            self.set_title("Rechnung hinzufügen")
        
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
        
        # Basic information
        basic_group = Adw.PreferencesGroup()
        basic_group.set_title("Grunddaten")
        
        # Person dropdown
        persons = self.db.get_all_persons()
        if not persons:
            error_row = Adw.ActionRow()
            error_row.set_title("Keine Personen vorhanden")
            error_row.set_subtitle("Bitte fügen Sie zuerst eine Person hinzu")
            basic_group.add(error_row)
            
            form_box.append(basic_group)
            clamp.set_child(form_box)
            scrolled.set_child(clamp)
            content_box.append(scrolled)
            self.set_content(content_box)
            
            # Disable save button
            save_button.set_sensitive(False)
            return
        
        self.person_dropdown = Gtk.DropDown()
        string_list = Gtk.StringList()
        for person in persons:
            string_list.append(person.name)
        self.person_dropdown.set_model(string_list)
        
        if rechnung:
            # Find and select the person
            for i, person in enumerate(persons):
                if person.id == rechnung.person_id:
                    self.person_dropdown.set_selected(i)
                    break
        
        person_row = Adw.ActionRow()
        person_row.set_title("Person")
        person_row.add_suffix(self.person_dropdown)
        basic_group.add(person_row)
        
        # Doctor/Provider entry
        self.arzt_row = Adw.EntryRow()
        self.arzt_row.set_title("Arzt / Behandlung")
        if rechnung:
            self.arzt_row.set_text(rechnung.arzt)
        basic_group.add(self.arzt_row)
        
        # Amount entry
        self.betrag_row = Adw.EntryRow()
        self.betrag_row.set_title("Betrag (€)")
        if rechnung:
            self.betrag_row.set_text(f"{rechnung.betrag:.2f}")
        basic_group.add(self.betrag_row)
        
        # Category entry
        self.kategorie_row = Adw.EntryRow()
        self.kategorie_row.set_title("Kategorie (optional)")
        if rechnung and rechnung.kategorie:
            self.kategorie_row.set_text(rechnung.kategorie)
        basic_group.add(self.kategorie_row)
        
        form_box.append(basic_group)
        
        # Dates
        dates_group = Adw.PreferencesGroup()
        dates_group.set_title("Termine")
        
        # Invoice date
        self.datum_row = Adw.ActionRow()
        self.datum_row.set_title("Rechnungsdatum")
        
        self.datum_button = Gtk.Button()
        self.datum_button.set_valign(Gtk.Align.CENTER)
        self.datum_button.connect('clicked', lambda *_: self._on_select_date('datum'))
        
        self.datum = rechnung.datum if rechnung else datetime.now()
        self.datum_button.set_label(self.datum.strftime('%d.%m.%Y'))
        
        self.datum_row.add_suffix(self.datum_button)
        dates_group.add(self.datum_row)
        
        # Due date
        self.faelligkeit_row = Adw.ActionRow()
        self.faelligkeit_row.set_title("Fälligkeitsdatum (optional)")
        
        self.faelligkeit_button = Gtk.Button()
        self.faelligkeit_button.set_valign(Gtk.Align.CENTER)
        self.faelligkeit_button.connect('clicked', lambda *_: self._on_select_date('faelligkeit'))
        
        self.faelligkeit = rechnung.faelligkeit if rechnung else None
        self._update_faelligkeit_button()
        
        self.faelligkeit_row.add_suffix(self.faelligkeit_button)
        
        # Clear due date button
        clear_faelligkeit_button = Gtk.Button()
        clear_faelligkeit_button.set_icon_name("edit-clear-symbolic")
        clear_faelligkeit_button.set_valign(Gtk.Align.CENTER)
        clear_faelligkeit_button.set_tooltip_text("Fälligkeit entfernen")
        clear_faelligkeit_button.connect('clicked', lambda *_: self._clear_faelligkeit())
        self.faelligkeit_row.add_suffix(clear_faelligkeit_button)
        
        dates_group.add(self.faelligkeit_row)
        
        #form_box.append(dates_group)
        
        #clamp.set_child(form_box)
        #scrolled.set_child(clamp)

        # Transfer date
        self.zahlungsdatum_row = Adw.ActionRow()
        self.zahlungsdatum_row.set_title("Zahlungsdatum (optional)")
        
        self.zahlungsdatum_button = Gtk.Button()
        self.zahlungsdatum_button.set_valign(Gtk.Align.CENTER)
        self.zahlungsdatum_button.connect('clicked', lambda *_: self._on_select_date('zahlungsdatum'))
        
        self.zahlungsdatum = rechnung.zahlungsdatum if rechnung else None
        self._update_zahlungsdatum_button()
        
        self.zahlungsdatum_row.add_suffix(self.zahlungsdatum_button)
        
        # Clear transfer date button
        clear_zahlungsdatum_button = Gtk.Button()
        clear_zahlungsdatum_button.set_icon_name("edit-clear-symbolic")
        clear_zahlungsdatum_button.set_valign(Gtk.Align.CENTER)
        clear_zahlungsdatum_button.set_tooltip_text("Überweisung entfernen")
        clear_zahlungsdatum_button.connect('clicked', lambda *_: self._clear_zahlungsdatum())
        self.zahlungsdatum_row.add_suffix(clear_zahlungsdatum_button)
        
        dates_group.add(self.zahlungsdatum_row)
        
        form_box.append(dates_group)
        
        clamp.set_child(form_box)
        scrolled.set_child(clamp)
        
        # Set scrolled as content of toolbar view
        toolbar_view.set_content(scrolled)
        
        # Set toolbar view as window content
        self.set_content(toolbar_view)

    def _update_faelligkeit_button(self):
        """Update due date button text"""
        if self.faelligkeit:
            self.faelligkeit_button.set_label(self.faelligkeit.strftime('%d.%m.%Y'))
        else:
            self.faelligkeit_button.set_label("Auswählen...")

    def _clear_faelligkeit(self):
        """Clear due date"""
        self.faelligkeit = None
        self._update_faelligkeit_button()

    def _update_zahlungsdatum_button(self):
        """Update transfer date button text"""
        if self.zahlungsdatum:
            self.zahlungsdatum_button.set_label(self.zahlungsdatum.strftime('%d.%m.%Y'))
        else:
            self.zahlungsdatum_button.set_label("Auswählen...")

    def _clear_zahlungsdatum(self):
        """Clear transfer date"""
        self.zahlungsdatum = None
        self._update_zahlungsdatum_button()

    def _on_select_date(self, date_type):
        """Show date picker dialog"""
        dialog = Gtk.Dialog()
        dialog.set_transient_for(self)
        dialog.set_modal(True)
        dialog.set_title("Datum wählen")
        
        dialog.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        dialog.add_button("OK", Gtk.ResponseType.OK)
        
        # Create calendar
        calendar = Gtk.Calendar()
        
        if date_type == 'datum':
            current_date = self.datum
        elif date_type == 'faelligkeit':
            current_date = self.faelligkeit or datetime.now()
        else:
            current_date = self.zahlungsdatum or datetime.now()
        
        # GTK4 Calendar API
        from gi.repository import GLib
        gdate = GLib.DateTime.new_local(
            current_date.year,
            current_date.month,
            current_date.day,
            0, 0, 0
        )
        calendar.select_day(gdate)
        
        content_area = dialog.get_content_area()
        content_area.append(calendar)
        
        dialog.connect('response', lambda d, r: self._on_date_selected(d, r, calendar, date_type))
        dialog.present()

    def _on_date_selected(self, dialog, response, calendar, date_type):
        """Handle date selection"""
        if response == Gtk.ResponseType.OK:
            gdate = calendar.get_date()
            selected_date = datetime(
                gdate.get_year(),
                gdate.get_month(),
                gdate.get_day_of_month()
            )
            
            if date_type == 'datum':
                self.datum = selected_date
                self.datum_button.set_label(self.datum.strftime('%d.%m.%Y'))
            elif date_type == 'faelligkeit':
                self.faelligkeit = selected_date
                self._update_faelligkeit_button()
            else:
                self.zahlungsdatum = selected_date
                self._update_zahlungsdatum_button()
        
        dialog.close()

    def _on_save(self, button):
        """Save invoice"""
        arzt = self.arzt_row.get_text().strip()
        betrag_text = self.betrag_row.get_text().strip().replace(',', '.')
        
        if not arzt:
            print("Error: Arzt field is empty")
            return
        
        try:
            betrag = float(betrag_text)
            if betrag <= 0:
                print("Error: Betrag must be positive")
                return
        except ValueError:
            print("Error: Invalid Betrag format")
            return
        
        persons = self.db.get_all_persons()
        if not persons:
            print("Error: No persons available")
            return
            
        selected_index = self.person_dropdown.get_selected()
        person = persons[selected_index]
        
        kategorie = self.kategorie_row.get_text().strip()
        
        if self.rechnung:
            # Update existing invoice
            self.rechnung.person_id = person.id
            self.rechnung.datum = self.datum
            self.rechnung.arzt = arzt
            self.rechnung.betrag = betrag
            self.rechnung.faelligkeit = self.faelligkeit
            self.rechnung.zahlungsdatum = self.zahlungsdatum
            self.rechnung.kategorie = kategorie if kategorie else None
            self.db.update_rechnung(self.rechnung)
            # Update status (necessary for paid invoices if no reimbursement is done yet)
            self.db.update_rechnung_status(self.rechnung.id)
            
        else:
            # Create new invoice
            new_rechnung = Rechnung(
                person_id=person.id,
                datum=self.datum,
                arzt=arzt,
                betrag=betrag,
                faelligkeit=self.faelligkeit,
                zahlungsdatum=self.zahlungsdatum,
                kategorie=kategorie if kategorie else None
            )
            id = self.db.create_rechnung(new_rechnung)
            # Update status (necessary for paid invoices if no reimbursement is done yet)
            self.db.update_rechnung_status(id)
        
        # Emit the custom signal
        self.emit('rechnung-saved')
        self.close()