# SPDX-License-Identifier: GPL-3.0-or-later

from gi.repository import Gtk
def make_menu_button(menu_model):
    """The main menu, shown at the end of every page's header bar"""
    button = Gtk.MenuButton()
    button.set_icon_name("open-menu-symbolic")
    button.set_tooltip_text("Hauptmenü")
    button.set_primary(True)  # opens with F10
    button.set_menu_model(menu_model)
    return button
