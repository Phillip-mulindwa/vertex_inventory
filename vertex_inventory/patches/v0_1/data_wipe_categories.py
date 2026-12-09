# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Phones and Laptops need a data wipe before they are retired (only where not set yet)."""

from vertex_inventory.install import mark_data_wipe


def execute():
	mark_data_wipe()
