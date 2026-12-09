# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""The first live install failed inside Frappe's init_singles() (a Link default on Inventory Settings
named a location after_install had not made yet), so after_install never ran. Run the setup now; it
creates only what is missing, so it is harmless on sites that installed cleanly."""

from vertex_inventory.install import ensure_inventory_setup


def execute():
	ensure_inventory_setup()
