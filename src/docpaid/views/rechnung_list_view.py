import gi
gi.require_version('Gtk', '4.0')
gi.require_version('Adw', '1')

from gi.repository import Gtk, Adw

from ..database import Rechnung, RechnungStatus
from .header import make_menu_button
from ..dialogs.rechnung_dialog import RechnungDialog
from ..views.rechnung_detail_view import RechnungDetailView


class RechnungListView(Gtk.Box):
    def __init__(self, db, menu_model=None):
        super().__init__(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        
        print("      [Rechnung] Initializing...")
        
        self.db = db
        self.filter_person_id = None
        
        # Create navigation view for detail pages
        self.nav_view = Adw.NavigationView()
        
        # Create main list page
        list_page = Adw.NavigationPage()
        list_page.set_title("Rechnungen")
        
        list_box = Gtk.Box(orientation=Gtk.Orientation.VERTICAL, spacing=0)
        
        # Header bar: the only bar at the top of this page
        toolbar = Adw.HeaderBar()
        if menu_model is not None:
            toolbar.pack_end(make_menu_button(menu_model))
        
        print("      [Rechnung] Creating filter dropdown...")
        
        # Filter dropdown
        self.person_dropdown = Gtk.DropDown()
        self.person_dropdown.set_tooltip_text("Nach Person filtern")
        # The filter is the page title ("Alle Personen" / a name), so it
        # needs no extra space on narrow screens
        self.person_dropdown.add_css_class("flat")
        toolbar.set_title_widget(self.person_dropdown)
        
        # Add button
        add_button = Gtk.Button()
        add_button.set_icon_name("list-add-symbolic")
        add_button.set_tooltip_text("Rechnung hinzufügen")
        add_button.connect('clicked', self._on_add_rechnung)
        toolbar.pack_end(add_button)
        
        list_box.append(toolbar)
        
        print("      [Rechnung] Creating stack...")
        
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
        status_page.set_icon_name("document-properties-symbolic")
        status_page.set_title("Keine Rechnungen vorhanden")
        status_page.set_description("Fügen Sie die erste Rechnung hinzu")
        
        # Add status page to stack
        self.stack.add_named(status_page, "empty")
        
        list_box.append(self.stack)
        
        # Set list_box as child of list_page
        list_page.set_child(list_box)
        
        # Add list page to navigation view
        self.nav_view.add(list_page)
        
        # Reload the list whenever a detail page is left, no matter whether
        # the user used the header bar back button, a swipe gesture or Escape
        self.nav_view.connect('popped', self._on_page_popped)
        
        # Add navigation view to main container
        self.append(self.nav_view)
        
        print("      [Rechnung] Loading initial data...")
        
        # Load initial data - but connect the signal AFTER loading
        try:
            self._update_person_filter()
            print("      [Rechnung] Filter updated")
            
            # Now connect the signal AFTER initial setup
            self._filter_handler_id = self.person_dropdown.connect('notify::selected', self._on_filter_changed)
            print("      [Rechnung] Signal connected")
            
            self._load_rechnungen()
            print("      [Rechnung] ✓ Data loaded")
        except Exception as e:
            print(f"      [Rechnung] ✗ Failed to load data: {e}")
            import traceback
            traceback.print_exc()
        
        print("      [Rechnung] ✓ Initialization complete")

    def _load_rechnungen(self):
        """Load invoices without triggering signals"""
        # Clear existing items
        while True:
            row = self.listbox.get_row_at_index(0)
            if row is None:
                break
            self.listbox.remove(row)
        
        # Get invoices
        if self.filter_person_id:
            rechnungen = self.db.get_rechnungen_by_person(self.filter_person_id)
        else:
            rechnungen = self.db.get_all_rechnungen()
        
        if not rechnungen:
            # Show empty state
            self.stack.set_visible_child_name("empty")
            return
        
        # Show list
        self.stack.set_visible_child_name("list")
        
        for rechnung in rechnungen:
            row = self._create_rechnung_row(rechnung)
            self.listbox.append(row)

    def refresh(self):
        """Refresh the invoice list"""
        # Update person filter dropdown
        self._update_person_filter()
        
        # Load rechnungen
        self._load_rechnungen()

    def _update_person_filter(self):
        """Update person filter dropdown, keeping the current selection"""
        persons = self.db.get_all_persons()
        self._filter_persons = persons
        
        string_list = Gtk.StringList()
        string_list.append("Alle Personen")
        for p in persons:
            string_list.append(p.name)
        
        # Keep the selected person if it still exists, otherwise show all
        selected = 0
        for i, p in enumerate(persons):
            if p.id == self.filter_person_id:
                selected = i + 1
                break
        if selected == 0:
            self.filter_person_id = None
        
        # Replacing the model must not trigger a reload via the signal
        handler_id = getattr(self, '_filter_handler_id', None)
        if handler_id is not None:
            self.person_dropdown.handler_block(handler_id)
        try:
            self.person_dropdown.set_model(string_list)
            self.person_dropdown.set_selected(selected)
        finally:
            if handler_id is not None:
                self.person_dropdown.handler_unblock(handler_id)

    def _on_filter_changed(self, dropdown, param):
        """Handle filter change"""
        print(f"        [Rechnung._on_filter_changed] Called with selected={dropdown.get_selected()}")
        
        selected = dropdown.get_selected()
        
        persons = getattr(self, '_filter_persons', None) or self.db.get_all_persons()
        if selected == 0 or selected - 1 >= len(persons):
            self.filter_person_id = None
        else:
            self.filter_person_id = persons[selected - 1].id
        
        print(f"        [Rechnung._on_filter_changed] Refreshing with filter={self.filter_person_id}")
        self._load_rechnungen()
        print("        [Rechnung._on_filter_changed] ✓ Done")

    def _create_rechnung_row(self, rechnung: Rechnung):
        """Create a row for an invoice"""
        person = self.db.get_person(rechnung.person_id)
        
        row = Adw.ActionRow()
        row.set_title(rechnung.arzt)
        row.set_activatable(True)  # Make it clickable
        row.connect('activated', lambda *_: self._show_detail_view(rechnung))
        
        subtitle_parts = []
        if person:
            subtitle_parts.append(person.name)
        subtitle_parts.append(rechnung.datum.strftime('%d.%m.%Y'))
        if rechnung.kategorie:
            subtitle_parts.append(rechnung.kategorie)
        row.set_subtitle(" • ".join(subtitle_parts))
        
        # Status indicator
        status_box = Gtk.Box(orientation=Gtk.Orientation.HORIZONTAL, spacing=6)
        
        status_indicator = Gtk.Label()
        status_indicator.set_text("●")
        status_indicator.set_size_request(20, 20)
        
        if rechnung.status == RechnungStatus.ABGESCHLOSSEN:
            status_indicator.add_css_class("success")
        elif rechnung.status == RechnungStatus.ERSTATTET or rechnung.status == RechnungStatus.BEZAHLT:
            status_indicator.add_css_class("warning")
        elif rechnung.is_overdue:
            status_indicator.add_css_class("error")
        else:
            status_indicator.add_css_class("dim-label")
        
        status_box.append(status_indicator)
        row.add_prefix(status_box)
        
        # Amount
        amount_label = Gtk.Label()
        amount_label.set_text(f"{rechnung.betrag:.2f} €")
        amount_label.add_css_class("title-3")
        row.add_suffix(amount_label)
        
        # Status label
        status_label = Gtk.Label()
        status_text = self._get_status_text(rechnung)
        status_label.set_text(status_text)
        status_label.add_css_class("caption")
        
        if rechnung.is_overdue and rechnung.status != RechnungStatus.ABGESCHLOSSEN and rechnung.status != RechnungStatus.BEZAHLT:
            status_label.add_css_class("error")
        
        row.add_suffix(status_label)
        
        # Arrow to indicate clickable
        arrow = Gtk.Image.new_from_icon_name("go-next-symbolic")
        row.add_suffix(arrow)
        
        return row

    def _show_detail_view(self, rechnung: Rechnung):
        """Show detail view for a Rechnung"""
        detail_view = RechnungDetailView(self.db, rechnung)
        self.nav_view.push(detail_view)
    
    def _on_page_popped(self, nav_view, page):
        """A detail page was left: show the changes made there"""
        self.refresh()

    def _get_status_text(self, rechnung: Rechnung) -> str:
        """Get status text for an invoice"""
        if rechnung.is_overdue and rechnung.status != RechnungStatus.ABGESCHLOSSEN  and rechnung.status != RechnungStatus.BEZAHLT:
            return "Überfällig"
        elif rechnung.status == RechnungStatus.ABGESCHLOSSEN:
            return "Abgeschlossen"
        elif rechnung.status == RechnungStatus.ERSTATTET:
            return "Erstattet"
        elif rechnung.status == RechnungStatus.BEZAHLT:
            return "Bezahlt"
        elif rechnung.status == RechnungStatus.EINGEREICHT:
            return "Eingereicht"
        else:
            return "Offen"

    def _on_add_rechnung(self, button):
        """Handle add invoice button click"""
        dialog = RechnungDialog(self.get_root(), self.db)
        dialog.connect('rechnung-saved', lambda d: self._on_rechnung_saved())
        dialog.present()
    
    def _on_rechnung_saved(self):
        """Handle rechnung saved"""
        self.refresh()
