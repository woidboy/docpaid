import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GObject, GLib
from datetime import datetime

from ..database import Erstattung, to_cents, from_cents


class ErstattungDialog(Adw.Window):
    # Define custom signal
    __gsignals__ = {
        'erstattung-saved': (GObject.SignalFlags.RUN_FIRST, None, ()),
    }
    
    def __init__(self, parent, db, rechnung, erstattung=None):
        super().__init__()
        
        self.db = db
        self.rechnung = rechnung
        self.erstattung = erstattung
        self.set_transient_for(parent)
        self.set_modal(True)
        # Responsive size
        self.set_default_size(500, 650)
        self.set_size_request(300, 500)  # Minimum for mobile
        
        if erstattung:
            self.set_title("Erstattung bearbeiten")
        else:
            self.set_title("Erstattung hinzufügen")
        
        # Create toolbar view to properly integrate the headerbar
        toolbar_view = Adw.ToolbarView()
        
        # Create header bar
        header = Adw.HeaderBar()
        # Don't show back button - this is a modal dialog
        header.set_show_back_button(False)
        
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
        # Note: No extra content_box needed, we add directly to toolbar_view
        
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
        
        # Rechnung info (read-only) with expected amounts
        info_group = Adw.PreferencesGroup()
        info_group.set_title("Rechnung")
        
        rechnung_row = Adw.ActionRow()
        rechnung_row.set_title(self.rechnung.arzt)
        rechnung_row.set_subtitle(f"{self.rechnung.betrag:.2f} € • {self.rechnung.datum.strftime('%d.%m.%Y')}")
        rechnung_row.add_prefix(Gtk.Image.new_from_icon_name("document-properties-symbolic"))
        info_group.add(rechnung_row)
        
        # Show expected amounts based on person's percentages
        person = self.db.get_person(self.rechnung.person_id)
        if person:
            beihilfe_erwartet = from_cents(to_cents(self.rechnung.betrag * person.anteil_beihilfe))
            pkv_erwartet = from_cents(to_cents(self.rechnung.betrag * person.anteil_pkv))
            
            expected_row = Adw.ActionRow()
            expected_row.set_title("Erwartete Erstattungen")
            expected_row.set_subtitle(f"Beihilfe: {beihilfe_erwartet:.2f} € ({person.anteil_beihilfe*100:.0f}%) • PKV: {pkv_erwartet:.2f} € ({person.anteil_pkv*100:.0f}%)")
            info_group.add(expected_row)
            
            # Store for validation
            self.beihilfe_erwartet = beihilfe_erwartet
            self.pkv_erwartet = pkv_erwartet
        else:
            self.beihilfe_erwartet = 0
            self.pkv_erwartet = 0
        
        form_box.append(info_group)
        
        # Erstattung details
        details_group = Adw.PreferencesGroup()
        details_group.set_title("Erstattungsdetails")
        
        # Einreicher dropdown (PKV / Beihilfe)
        einreicher_row = Adw.ComboRow()
        einreicher_row.set_title("Einreicher")
        
        einreicher_model = Gtk.StringList()
        einreicher_model.append("Beihilfe")
        einreicher_model.append("PKV")
        einreicher_row.set_model(einreicher_model)
        
        if erstattung:
            if erstattung.einreicher == "Beihilfe":
                einreicher_row.set_selected(0)
            else:
                einreicher_row.set_selected(1)
        else:
            einreicher_row.set_selected(0)  # Default: Beihilfe
        
        self.einreicher_row = einreicher_row
        # Connect signal to update expected amount display
        einreicher_row.connect('notify::selected', self._on_einreicher_changed)
        details_group.add(einreicher_row)
        
        # Amount entry with expected amount hint
        self.betrag_row = Adw.EntryRow()
        self.betrag_row.set_title("Erstattungsbetrag (€)")
        self.betrag_row.set_input_purpose(Gtk.InputPurpose.NUMBER)
        if erstattung:
            if erstattung.erstattungsbetrag > 0:
                self.betrag_row.set_text(f"{erstattung.erstattungsbetrag:.2f}")
        
        details_group.add(self.betrag_row)
        
        # Expected amount hint (will be updated dynamically)
        self.expected_label = Gtk.Label()
        self.expected_label.set_xalign(0)
        self.expected_label.set_margin_start(12)
        self.expected_label.set_margin_top(4)
        self.expected_label.add_css_class("dim-label")
        self.expected_label.add_css_class("caption")
        self._update_expected_label()
        
        # Add label to details_group via a container
        label_box = Gtk.Box()
        label_box.append(self.expected_label)
        details_group.add(label_box)
        
        # Amount counted against the Selbstbehalt instead of being paid out (PKV only)
        self.selbstbehalt_row = Adw.EntryRow()
        self.selbstbehalt_row.set_title("Auf Selbstbehalt angerechnet (€)")
        self.selbstbehalt_row.set_input_purpose(Gtk.InputPurpose.NUMBER)
        if erstattung and erstattung.selbstbehalt_betrag > 0:
            self.selbstbehalt_row.set_text(f"{erstattung.selbstbehalt_betrag:.2f}")
        details_group.add(self.selbstbehalt_row)
        self._update_selbstbehalt_visibility()
        
        form_box.append(details_group)
        
        # Dates
        dates_group = Adw.PreferencesGroup()
        dates_group.set_title("Termine")
        
        # Einreichungsdatum
        self.einreichung_row = Adw.ActionRow()
        self.einreichung_row.set_title("Einreichungsdatum")
        self.einreichung_row.set_subtitle("Wann wurde die Rechnung eingereicht?")
        
        self.einreichung_button = Gtk.Button()
        self.einreichung_button.set_valign(Gtk.Align.CENTER)
        self.einreichung_button.connect('clicked', lambda *_: self._on_select_date('einreichung'))
        
        self.einreichungsdatum = erstattung.einreichungsdatum if erstattung else None
        self._update_einreichung_button()
        
        self.einreichung_row.add_suffix(self.einreichung_button)
        
        # Clear button
        clear_einreichung = Gtk.Button()
        clear_einreichung.set_icon_name("edit-clear-symbolic")
        clear_einreichung.set_valign(Gtk.Align.CENTER)
        clear_einreichung.set_tooltip_text("Datum entfernen")
        clear_einreichung.connect('clicked', lambda *_: self._clear_einreichung())
        self.einreichung_row.add_suffix(clear_einreichung)
        
        dates_group.add(self.einreichung_row)
        
        # Erstattungsdatum
        self.erstattung_row = Adw.ActionRow()
        self.erstattung_row.set_title("Erstattungsdatum")
        self.erstattung_row.set_subtitle("Wann wurde das Geld erstattet?")
        
        self.erstattung_button = Gtk.Button()
        self.erstattung_button.set_valign(Gtk.Align.CENTER)
        self.erstattung_button.connect('clicked', lambda *_: self._on_select_date('erstattung'))
        
        self.erstattungsdatum = erstattung.erstattungsdatum if erstattung else None
        self._update_erstattung_button()
        
        self.erstattung_row.add_suffix(self.erstattung_button)
        
        # Clear button
        clear_erstattung = Gtk.Button()
        clear_erstattung.set_icon_name("edit-clear-symbolic")
        clear_erstattung.set_valign(Gtk.Align.CENTER)
        clear_erstattung.set_tooltip_text("Datum entfernen")
        clear_erstattung.connect('clicked', lambda *_: self._clear_erstattung())
        self.erstattung_row.add_suffix(clear_erstattung)
        
        dates_group.add(self.erstattung_row)
        
        form_box.append(dates_group)
        
        clamp.set_child(form_box)
        scrolled.set_child(clamp)
        
        # Set scrolled as content of toolbar view
        toolbar_view.set_content(scrolled)
        
        # Set toolbar view as window content
        self.set_content(toolbar_view)

    def _update_einreichung_button(self):
        """Update Einreichungsdatum button text"""
        if self.einreichungsdatum:
            self.einreichung_button.set_label(self.einreichungsdatum.strftime('%d.%m.%Y'))
        else:
            self.einreichung_button.set_label("Auswählen...")

    def _update_erstattung_button(self):
        """Update Erstattungsdatum button text"""
        if self.erstattungsdatum:
            self.erstattung_button.set_label(self.erstattungsdatum.strftime('%d.%m.%Y'))
        else:
            self.erstattung_button.set_label("Auswählen...")

    def _clear_einreichung(self):
        """Clear Einreichungsdatum"""
        self.einreichungsdatum = None
        self._update_einreichung_button()

    def _clear_erstattung(self):
        """Clear Erstattungsdatum"""
        self.erstattungsdatum = None
        self._update_erstattung_button()

    def _on_select_date(self, date_type):
        """Show date picker dialog"""
        dialog = Gtk.Dialog()
        dialog.set_transient_for(self)
        dialog.set_modal(True)
        
        if date_type == 'einreichung':
            dialog.set_title("Einreichungsdatum wählen")
            current_date = self.einreichungsdatum or datetime.now()
        else:
            dialog.set_title("Erstattungsdatum wählen")
            current_date = self.erstattungsdatum or datetime.now()
        
        dialog.add_button("Abbrechen", Gtk.ResponseType.CANCEL)
        dialog.add_button("OK", Gtk.ResponseType.OK)
        
        # Create calendar
        calendar = Gtk.Calendar()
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
            
            if date_type == 'einreichung':
                self.einreichungsdatum = selected_date
                self._update_einreichung_button()
            else:
                self.erstattungsdatum = selected_date
                self._update_erstattung_button()
        
        dialog.close()

    def _on_einreicher_changed(self, combo_row, param):
        """Update expected amount when einreicher changes"""
        self._update_expected_label()
        self._update_selbstbehalt_visibility()
    
    def _update_selbstbehalt_visibility(self):
        """The Selbstbehalt only exists for the PKV"""
        if hasattr(self, 'selbstbehalt_row'):
            self.selbstbehalt_row.set_visible(self.einreicher_row.get_selected() == 1)
    
    @staticmethod
    def _parse_amount(text):
        """Parse an optional, non-negative Euro amount. Returns None if invalid."""
        text = text.strip().replace(',', '.')
        if not text:
            return 0.0
        try:
            value = float(text)
        except ValueError:
            return None
        return from_cents(to_cents(value)) if value >= 0 else None
    
    def _update_expected_label(self):
        """Update the expected amount label"""
        selected_index = self.einreicher_row.get_selected()
        einreicher = "Beihilfe" if selected_index == 0 else "PKV"
        
        if einreicher == "Beihilfe" and self.beihilfe_erwartet > 0:
            self.expected_label.set_text(f"Erwarteter Betrag: {self.beihilfe_erwartet:.2f} €")
        elif einreicher == "PKV" and self.pkv_erwartet > 0:
            self.expected_label.set_text(f"Erwarteter Betrag: {self.pkv_erwartet:.2f} €")
        else:
            self.expected_label.set_text("Kann später ergänzt werden")

    def _on_save(self, button):
        """Save Erstattung"""
        # Get einreicher
        selected_index = self.einreicher_row.get_selected()
        einreicher = "Beihilfe" if selected_index == 0 else "PKV"
        
        # Betrag is optional - can be 0 if only recording submission
        betrag = self._parse_amount(self.betrag_row.get_text())
        if betrag is None:
            print("Error: Invalid Betrag")
            return
        
        selbstbehalt = 0.0
        if einreicher == "PKV":
            selbstbehalt = self._parse_amount(self.selbstbehalt_row.get_text())
            if selbstbehalt is None:
                print("Error: Invalid Selbstbehalt")
                return
        
        # At least one date or amount must be provided
        if not self.einreichungsdatum and not self.erstattungsdatum and betrag == 0 and selbstbehalt == 0:
            print("Error: Please provide at least an Einreichungsdatum, Erstattungsdatum, or Betrag")
            # TODO: Show a toast or error message to user
            return
        
        # Validate against expected amount if betrag is provided
        if betrag > 0:
            expected = self.beihilfe_erwartet if einreicher == "Beihilfe" else self.pkv_erwartet
            if expected > 0 and betrag > expected * 1.1:  # Allow 10% tolerance
                print(f"Warning: Betrag ({betrag:.2f} €) is significantly higher than expected ({expected:.2f} €)")
                # Could show a warning dialog here
        
        if self.erstattung:
            # Update existing Erstattung
            self.erstattung.einreicher = einreicher
            self.erstattung.erstattungsbetrag = betrag
            self.erstattung.selbstbehalt_betrag = selbstbehalt
            self.erstattung.einreichungsdatum = self.einreichungsdatum
            self.erstattung.erstattungsdatum = self.erstattungsdatum
            self.db.update_erstattung(self.erstattung)
        else:
            # Create new Erstattung
            new_erstattung = Erstattung(
                rechnung_id=self.rechnung.id,
                einreicher=einreicher,
                erstattungsbetrag=betrag,
                selbstbehalt_betrag=selbstbehalt,
                einreichungsdatum=self.einreichungsdatum,
                erstattungsdatum=self.erstattungsdatum
            )
            self.db.create_erstattung(new_erstattung)
        
        # Emit signal
        self.emit('erstattung-saved')
        self.close()