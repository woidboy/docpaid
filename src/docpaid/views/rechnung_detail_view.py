import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw, GObject

from ..database import Rechnung, Erstattung, RechnungStatus, from_cents
from ..dialogs.erstattung_dialog import ErstattungDialog


class RechnungDetailView(Adw.NavigationPage):
    def __init__(self, db, rechnung):
        super().__init__()
        
        self.db = db
        self.rechnung = rechnung
        
        # Set title
        self.set_title("Rechnungsdetails")
        
        # Create toolbar view
        toolbar_view = Adw.ToolbarView()
        
        # Create header bar
        header = Adw.HeaderBar()
        
        # Edit button
        edit_button = Gtk.Button()
        edit_button.set_icon_name("document-edit-symbolic")
        edit_button.set_tooltip_text("Rechnung bearbeiten")
        edit_button.connect('clicked', self._on_edit_rechnung)
        header.pack_end(edit_button)
        
        toolbar_view.add_top_bar(header)
        
        # Create scrolled window
        scrolled = Gtk.ScrolledWindow()
        scrolled.set_policy(Gtk.PolicyType.NEVER, Gtk.PolicyType.AUTOMATIC)
        
        # Create content box
        content_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=24)
        content_box.set_margin_top(12)  # Reduced for mobile
        content_box.set_margin_bottom(12)
        content_box.set_margin_start(12)
        content_box.set_margin_end(12)
        
        # Create clamp (responsive)
        clamp = Adw.Clamp()
        clamp.set_maximum_size(800)
        clamp.set_tightening_threshold(300)  # Start compressing at 300px
        
        # Rechnung info group
        self.info_group = Adw.PreferencesGroup()
        self.info_group.set_title("Rechnungsinformationen")
        content_box.append(self.info_group)
        
        # Financial overview group
        self.finance_group = Adw.PreferencesGroup()
        self.finance_group.set_title("Finanzübersicht")
        content_box.append(self.finance_group)
        
        # Erstattungen group
        self.erstattungen_group = Adw.PreferencesGroup()
        self.erstattungen_group.set_title("Erstattungen")
        
        # Add button for new Erstattung
        add_erstattung_button = Gtk.Button()
        add_erstattung_button.set_label("Erstattung hinzufügen")
        add_erstattung_button.set_icon_name("list-add-symbolic")
        add_erstattung_button.add_css_class("pill")
        add_erstattung_button.connect('clicked', self._on_add_erstattung)
        self.erstattungen_group.set_header_suffix(add_erstattung_button)
        
        content_box.append(self.erstattungen_group)
        
        clamp.set_child(content_box)
        scrolled.set_child(clamp)
        toolbar_view.set_content(scrolled)
        
        self.set_child(toolbar_view)
        
        # Load data
        self.refresh()

    def refresh(self):
        """Refresh the view with current data"""
        # Reload rechnung from database to get latest data
        self.rechnung = self.db.get_rechnung(self.rechnung.id)
        
        # Clear existing rows by removing the group and creating a new one
        # This is simpler than trying to remove individual rows
        
        # Remove old groups
        content_box = self.info_group.get_parent()
        if content_box:
            content_box.remove(self.info_group)
            content_box.remove(self.finance_group)
            content_box.remove(self.erstattungen_group)
        
        # Recreate info group
        self.info_group = Adw.PreferencesGroup()
        self.info_group.set_title("Rechnungsinformationen")
        
        # Person info
        person = self.db.get_person(self.rechnung.person_id)
        person_row = Adw.ActionRow()
        person_row.set_title("Person")
        person_row.set_subtitle(person.name if person else "Unbekannt")
        person_row.add_prefix(Gtk.Image.new_from_icon_name("avatar-default-symbolic"))
        self.info_group.add(person_row)
        
        # Doctor/Provider
        arzt_row = Adw.ActionRow()
        arzt_row.set_title("Arzt / Behandlung")
        arzt_row.set_subtitle(self.rechnung.arzt)
        arzt_row.add_prefix(Gtk.Image.new_from_icon_name("medical-symbolic"))
        self.info_group.add(arzt_row)
        
        # Date
        datum_row = Adw.ActionRow()
        datum_row.set_title("Rechnungsdatum")
        datum_row.set_subtitle(self.rechnung.datum.strftime('%d.%m.%Y'))
        datum_row.add_prefix(Gtk.Image.new_from_icon_name("calendar-symbolic"))
        self.info_group.add(datum_row)
        
        # Due date
        if self.rechnung.faelligkeit:
            faelligkeit_row = Adw.ActionRow()
            faelligkeit_row.set_title("Fälligkeitsdatum")
            faelligkeit_row.set_subtitle(self.rechnung.faelligkeit.strftime('%d.%m.%Y'))
            faelligkeit_row.add_prefix(Gtk.Image.new_from_icon_name("alarm-symbolic"))
            if self.rechnung.is_overdue:
                faelligkeit_row.add_css_class("error")
            self.info_group.add(faelligkeit_row)

        # Transfer date
        if self.rechnung.zahlungsdatum:
            zahlungsdatum_row = Adw.ActionRow()
            zahlungsdatum_row.set_title("Zahlungsdatum")
            zahlungsdatum_row.set_subtitle(self.rechnung.zahlungsdatum.strftime('%d.%m.%Y'))
            zahlungsdatum_row.add_prefix(Gtk.Image.new_from_icon_name("calendar-symbolic"))
            self.info_group.add(zahlungsdatum_row)
        
        # Category
        if self.rechnung.kategorie:
            kategorie_row = Adw.ActionRow()
            kategorie_row.set_title("Kategorie")
            kategorie_row.set_subtitle(self.rechnung.kategorie)
            kategorie_row.add_prefix(Gtk.Image.new_from_icon_name("folder-symbolic"))
            self.info_group.add(kategorie_row)
        
        # Status
        status_row = Adw.ActionRow()
        status_row.set_title("Status")
        status_row.set_subtitle(self._get_status_text())
        
        status_icon = Gtk.Image.new_from_icon_name("emblem-default-symbolic")
        if self.rechnung.status == RechnungStatus.ABGESCHLOSSEN:
            status_icon.add_css_class("success")
        elif self.rechnung.status == RechnungStatus.ERSTATTET or self.rechnung.status == RechnungStatus.BEZAHLT:
            status_icon.add_css_class("warning")
        elif self.rechnung.is_overdue:
            status_icon.add_css_class("error")
        
        status_row.add_prefix(status_icon)
        self.info_group.add(status_row)
        
        # Recreate finance group
        self.finance_group = Adw.PreferencesGroup()
        self.finance_group.set_title("Finanzübersicht")
        self._update_finance_overview()
        
        # Recreate erstattungen group
        self.erstattungen_group = Adw.PreferencesGroup()
        self.erstattungen_group.set_title("Erstattungen")
        
        # Add button for new Erstattung
        add_erstattung_button = Gtk.Button()
        add_erstattung_button.set_label("Erstattung hinzufügen")
        add_erstattung_button.set_icon_name("list-add-symbolic")
        add_erstattung_button.add_css_class("pill")
        add_erstattung_button.connect('clicked', self._on_add_erstattung)
        self.erstattungen_group.set_header_suffix(add_erstattung_button)
        
        self._update_erstattungen_list()
        
        # Add groups back to content
        if content_box:
            content_box.append(self.info_group)
            content_box.append(self.finance_group)
            content_box.append(self.erstattungen_group)

    def _get_status_text(self):
        """Get status text"""
        if self.rechnung.is_overdue and self.rechnung.status != RechnungStatus.BEZAHLT and self.rechnung.status != RechnungStatus.ABGESCHLOSSEN:
            return "Überfällig"
        elif self.rechnung.status == RechnungStatus.ABGESCHLOSSEN:
            return "Abgeschlossen"
        elif self.rechnung.status == RechnungStatus.ERSTATTET:
            return "Erstattet"
        elif self.rechnung.status == RechnungStatus.EINGEREICHT:
            return "Eingereicht"
        elif self.rechnung.status == RechnungStatus.BEZAHLT:
            return "Bezahlt"
        else:
            return "Offen"

    def _update_finance_overview(self):
        """Update financial overview"""
        a = self.db.get_abrechnung(self.rechnung)
        person = self.db.get_person(self.rechnung.person_id)
        
        def amount_row(title, cents, css_class=None):
            row = Adw.ActionRow()
            row.set_title(title)
            label = Gtk.Label()
            label.set_text(f"{from_cents(cents):.2f} €")
            label.add_css_class("title-2")
            if css_class:
                label.add_css_class(css_class)
            row.add_suffix(label)
            self.finance_group.add(row)
        
        amount_row("Gesamtbetrag", a['betrag'])
        amount_row("Bereits erstattet", a['erstattet'], "success")
        if a['selbstbehalt'] > 0:
            amount_row("Auf Selbstbehalt angerechnet", a['selbstbehalt'], "accent")
        if a['eigenanteil'] > 0:
            amount_row("Selbst getragen", a['eigenanteil'])
        amount_row("Noch offen", a['offen'], "warning" if a['offen'] > 0 else "success")
        
        # Detailed breakdown by Einreicher
        if person and (a['beihilfe_erwartet'] > 0 or a['pkv_erwartet'] > 0):
            for name, anteil, erstattet, erwartet in (
                ("Beihilfe", person.anteil_beihilfe, a['beihilfe_erstattet'], a['beihilfe_erwartet']),
                ("PKV", person.anteil_pkv, a['pkv_erstattet'], a['pkv_erwartet']),
            ):
                row = Adw.ActionRow()
                row.set_title(f"{name} ({anteil*100:.0f}%)")
                label = Gtk.Label()
                label.set_text(f"{from_cents(erstattet):.2f} € / {from_cents(erwartet):.2f} €")
                label.add_css_class("caption")
                if erstattet >= erwartet or a['vollstaendig']:
                    label.add_css_class("success")
                elif erstattet > 0:
                    label.add_css_class("warning")
                row.add_suffix(label)
                self.finance_group.add(row)
        
        # Progress bar (paid out + counted against the Selbstbehalt)
        if a['betrag'] > 0:
            fraction = 1.0 if a['vollstaendig'] or a['manuell_abgeschlossen'] else min(a['gedeckt'] / a['betrag'], 1.0)
            
            progress_row = Adw.ActionRow()
            progress_row.set_title("Erstattungsfortschritt")
            progress_label = Gtk.Label()
            progress_label.set_text(f"{fraction * 100:.1f}%")
            progress_label.add_css_class("title-3")
            progress_row.add_suffix(progress_label)
            
            progress_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=6)
            progress_box.append(progress_row)
            
            progress_bar = Gtk.ProgressBar()
            progress_bar.set_fraction(fraction)
            progress_bar.set_hexpand(True)
            progress_bar.add_css_class("osd")
            progress_box.append(progress_bar)
            
            self.finance_group.add(progress_box)
        
        self._add_abschluss_row(a)

    def _add_abschluss_row(self, a):
        """Close the invoice by hand when the rest will not be reimbursed"""
        if a['manuell_abgeschlossen']:
            row = Adw.ActionRow()
            row.set_title("Manuell abgeschlossen")
            if a['eigenanteil'] > 0:
                row.set_subtitle(f"{from_cents(a['eigenanteil']):.2f} € wurden nicht erstattet und selbst getragen")
            button = Gtk.Button(label="Wieder öffnen")
            button.connect('clicked', self._on_reopen)
        elif a['offen'] > 0:
            row = Adw.ActionRow()
            row.set_title("Erstattung abschließen")
            row.set_subtitle(f"Wenn die restlichen {from_cents(a['offen']):.2f} € nicht mehr erstattet werden")
            button = Gtk.Button(label="Abschließen")
            button.connect('clicked', self._on_close_manually, a['offen'])
        else:
            return
        button.set_valign(Gtk.Align.CENTER)
        row.add_suffix(button)
        self.finance_group.add(row)

    def _on_close_manually(self, button, offen_cents):
        dialog = Adw.AlertDialog(
            heading="Rechnung abschließen?",
            body=(f"Die restlichen {from_cents(offen_cents):.2f} € werden als selbst getragen verbucht "
                  "und nicht mehr als offen angezeigt. Die Rechnung erhält den Status „Abgeschlossen“.\n\n"
                  "Das lässt sich jederzeit mit „Wieder öffnen“ rückgängig machen."))
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("close", "Abschließen")
        dialog.set_response_appearance("close", Adw.ResponseAppearance.SUGGESTED)
        dialog.set_default_response("close")
        dialog.set_close_response("cancel")
        dialog.connect("response", self._on_close_response)
        dialog.present(self)

    def _on_close_response(self, dialog, response):
        if response == "close":
            self.db.set_manuell_abgeschlossen(self.rechnung.id, True)
            self.refresh()

    def _on_reopen(self, button):
        self.db.set_manuell_abgeschlossen(self.rechnung.id, False)
        self.refresh()

    def _update_erstattungen_list(self):
        """Update Erstattungen list"""
        erstattungen = self.db.get_erstattungen_by_rechnung(self.rechnung.id)
        
        if not erstattungen:
            # Show empty state
            empty_row = Adw.ActionRow()
            empty_row.set_title("Noch keine Erstattungen erfasst")
            empty_row.set_subtitle("Fügen Sie die erste Erstattung hinzu")
            empty_row.add_prefix(Gtk.Image.new_from_icon_name("info-symbolic"))
            self.erstattungen_group.add(empty_row)
            return
        
        # Sort by date (newest first)
        erstattungen.sort(key=lambda e: e.einreichungsdatum or e.erstattungsdatum or self.rechnung.datum, reverse=True)
        
        for erstattung in erstattungen:
            row = self._create_erstattung_row(erstattung)
            self.erstattungen_group.add(row)

    def _create_erstattung_row(self, erstattung: Erstattung):
        """Create a row for an Erstattung"""
        expander = Adw.ExpanderRow()
        
        # Title: Einreicher + Status/Betrag
        if erstattung.erstattungsbetrag > 0:
            title = f"{erstattung.einreicher} – {erstattung.erstattungsbetrag:.2f} €"
        elif erstattung.selbstbehalt_betrag > 0:
            title = f"{erstattung.einreicher} – {erstattung.selbstbehalt_betrag:.2f} € auf Selbstbehalt"
        else:
            title = f"{erstattung.einreicher} – Eingereicht"
        expander.set_title(title)
        
        # Subtitle: Dates
        subtitle_parts = []
        if erstattung.einreichungsdatum:
            subtitle_parts.append(f"Eingereicht: {erstattung.einreichungsdatum.strftime('%d.%m.%Y')}")
        if erstattung.erstattungsdatum:
            subtitle_parts.append(f"Erstattet: {erstattung.erstattungsdatum.strftime('%d.%m.%Y')}")
        
        if subtitle_parts:
            expander.set_subtitle(" • ".join(subtitle_parts))
        else:
            expander.set_subtitle("Noch keine Daten erfasst")
        
        # Icon with status indicator
        icon_name = "credit-card-symbolic" if erstattung.einreicher == "PKV" else "building-symbolic"
        icon = Gtk.Image.new_from_icon_name(icon_name)
        
        # Add visual indicator for status
        if (erstattung.erstattungsbetrag > 0 or erstattung.selbstbehalt_betrag > 0) and erstattung.erstattungsdatum:
            icon.add_css_class("success")  # Completed
        elif erstattung.einreichungsdatum:
            icon.add_css_class("warning")  # Submitted, waiting
        
        expander.add_prefix(icon)
        
        # Details in expanded view
        if erstattung.einreichungsdatum:
            einreichung_row = Adw.ActionRow()
            einreichung_row.set_title("Einreichungsdatum")
            einreichung_row.set_subtitle(erstattung.einreichungsdatum.strftime('%d.%m.%Y'))
            expander.add_row(einreichung_row)
        
        if erstattung.erstattungsdatum:
            erstattung_row = Adw.ActionRow()
            erstattung_row.set_title("Erstattungsdatum")
            erstattung_row.set_subtitle(erstattung.erstattungsdatum.strftime('%d.%m.%Y'))
            expander.add_row(erstattung_row)
        
        betrag_row = Adw.ActionRow()
        betrag_row.set_title("Erstattungsbetrag")
        if erstattung.erstattungsbetrag > 0:
            betrag_row.set_subtitle(f"{erstattung.erstattungsbetrag:.2f} €")
        elif erstattung.selbstbehalt_betrag > 0:
            betrag_row.set_subtitle("Keine Auszahlung")
        else:
            betrag_row.set_subtitle("Noch nicht erstattet")
        expander.add_row(betrag_row)
        
        if erstattung.selbstbehalt_betrag > 0:
            sb_row = Adw.ActionRow()
            sb_row.set_title("Auf Selbstbehalt angerechnet")
            sb_row.set_subtitle(f"{erstattung.selbstbehalt_betrag:.2f} €")
            expander.add_row(sb_row)
        
        # Action buttons
        actions_row = Adw.ActionRow()
        
        edit_button = Gtk.Button()
        edit_button.set_icon_name("document-edit-symbolic")
        edit_button.set_tooltip_text("Bearbeiten")
        edit_button.set_valign(Gtk.Align.CENTER)
        edit_button.connect('clicked', lambda *_: self._on_edit_erstattung(erstattung))
        actions_row.add_suffix(edit_button)
        
        delete_button = Gtk.Button()
        delete_button.set_icon_name("user-trash-symbolic")
        delete_button.set_tooltip_text("Löschen")
        delete_button.set_valign(Gtk.Align.CENTER)
        delete_button.add_css_class("destructive-action")
        delete_button.connect('clicked', lambda *_: self._on_delete_erstattung(erstattung))
        actions_row.add_suffix(delete_button)
        
        expander.add_row(actions_row)
        
        return expander

    def _on_add_erstattung(self, button):
        """Add new Erstattung"""
        dialog = ErstattungDialog(self.get_root(), self.db, self.rechnung)
        dialog.connect('erstattung-saved', lambda d: self.refresh())
        dialog.present()

    def _on_edit_erstattung(self, erstattung: Erstattung):
        """Edit Erstattung"""
        dialog = ErstattungDialog(self.get_root(), self.db, self.rechnung, erstattung)
        dialog.connect('erstattung-saved', lambda d: self.refresh())
        dialog.present()

    def _on_delete_erstattung(self, erstattung: Erstattung):
        """Delete Erstattung"""
        dialog = Adw.MessageDialog.new(
            self.get_root(),
            "Erstattung löschen?",
            f"Möchten Sie die Erstattung von {erstattung.einreicher} ({erstattung.erstattungsbetrag:.2f} €) wirklich löschen?"
        )
        dialog.add_response("cancel", "Abbrechen")
        dialog.add_response("delete", "Löschen")
        dialog.set_response_appearance("delete", Adw.ResponseAppearance.DESTRUCTIVE)
        dialog.set_default_response("cancel")
        dialog.set_close_response("cancel")
        
        dialog.connect('response', lambda d, response: self._on_delete_erstattung_confirmed(d, response, erstattung))
        dialog.present()

    def _on_delete_erstattung_confirmed(self, dialog, response, erstattung):
        """Handle delete confirmation"""
        if response == "delete":
            self.db.delete_erstattung(erstattung.id, erstattung.rechnung_id)
            self.refresh()

    def _on_edit_rechnung(self, button):
        """Edit the Rechnung"""
        from ..dialogs.rechnung_dialog import RechnungDialog
        
        dialog = RechnungDialog(self.get_root(), self.db, self.rechnung)
        dialog.connect('rechnung-saved', lambda d: self.refresh())
        dialog.present()