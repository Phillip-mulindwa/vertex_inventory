# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Fill the new finance settings (only where never set)."""

from vertex_inventory.install import settle_settings


def execute():
	settle_settings()
