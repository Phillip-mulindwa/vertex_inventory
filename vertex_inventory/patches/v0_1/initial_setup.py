# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""The app was installed before its after_install existed: run it once (roles, UGX, starting
data; all only when missing)."""

from vertex_inventory.install import ensure_inventory_setup


def execute():
	ensure_inventory_setup()
