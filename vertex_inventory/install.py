# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Roles, UGX and starting data. Everything is created only when missing and never overwritten,
so edits made on the live site survive every migrate (which is why none of this is a fixture)."""

import frappe

from vertex_inventory.permissions import ROLES

LOCATIONS = ("Kampala office", "IT store")

# (network, country); inactivity days are left empty (Settings' inactive_line_warning_days applies)
NETWORKS = (
	("EE", "UK"), ("O2", "UK"), ("Vodafone", "UK"), ("Three", "UK"), ("giffgaff", "UK"), ("Lebara", "UK"),
	("Lycamobile", "UK"), ("Voxi", "UK"), ("MTN", "Uganda"), ("Airtel", "Uganda"),
)

# (name, tracking, tag_prefix, default_sim_slots, expected_life_months, parent, is_group)
CATEGORIES = (
	("Phones", "Asset", "PH", 2, 24, None, 0),
	("Laptops", "Asset", "LT", 0, 36, None, 0),
	("Networking", "Asset", "RT", 0, 0, None, 0),
	("Printers", "Asset", "PR", 0, 0, None, 0),
	("Accessories", "Bulk", None, 0, 0, None, 1),
	("Mice", "Bulk", None, 0, 0, "Accessories", 0),
	("Power extensions", "Bulk", None, 0, 0, "Accessories", 0),
)

# (kit_name, applies_to, [(category, qty)])
KITS = (
	("Scraper kit", "Scraper", [("Phones", 4)]),
	("Team lead kit", "Team lead", [("Phones", 3)]),
)

SETTINGS_DEFAULTS = {
	"default_currency": "UGX",
	"purchase_approval_threshold": 0,
	"take_out_return_by": "10:00:00",
	"inactive_line_warning_days": 60,
	"default_country_code": "+44",
	"default_office_location": "Kampala office",
	"expense_approval_threshold": 0,
	"receipt_required_above": 0,
	"check_mode": "Both",
	"weekly_check_day": "Friday",
	"weekly_check_open": "15:00:00",
	"weekly_check_deadline": "18:00:00",
	"weekly_reminder_day": "Saturday",
	"weekly_reminder_time": "09:00:00",
	"weekly_escalate_day": "Monday",
	"weekly_escalate_time": "10:00:00",
	"spot_checks_per_team": 3,
	"ack_reminder_hours": 24,
	"alerts_to_role": "Inventory Manager",
	"member_kit": "Scraper kit",
	"lead_kit": "Team lead kit",
}
# Settings that name a record are only set while that record exists. They have NO default in the
# DocType JSON: Frappe's init_singles() validates single defaults at install, before after_install
# has created the records (that broke the first live install).
SETTINGS_LINKS = {"default_office_location": "Inventory Location", "member_kit": "Kit Template",
	"lead_kit": "Kit Template", "default_currency": "Currency", "alerts_to_role": "Role"}


def after_install():
	ensure_inventory_setup()


def ensure_inventory_setup():
	"""The one setup: roles, UGX, locations, categories, kits, networks, settings. Everything only when
	missing, so it is safe on a fresh site, a half-installed one (after_install never ran) and on every
	migrate. Used by after_install and by the patches initial_setup / ensure_inventory_setup."""
	make_roles()
	enable_ugx()
	make_locations()
	make_categories()
	mark_data_wipe()
	make_kits()
	make_networks()
	settle_settings()  # last: some settings name the locations and kits made above


def make_roles():
	for role in ROLES:
		if not frappe.db.exists("Role", role):
			frappe.get_doc({"doctype": "Role", "role_name": role, "desk_access": 1}).insert(ignore_permissions=True)


def enable_ugx():
	"""Turn on UGX (creating it on a site that has no currencies yet); no other field of it is touched."""
	if not frappe.db.exists("Currency", "UGX"):
		frappe.get_doc({"doctype": "Currency", "currency_name": "UGX", "enabled": 1, "symbol": "USh",
			"fraction_units": 100, "smallest_currency_fraction_value": 1, "number_format": "#,###"}).insert(
			ignore_permissions=True)
	elif not frappe.db.get_value("Currency", "UGX", "enabled"):
		frappe.db.set_value("Currency", "UGX", "enabled", 1, update_modified=False)


def settle_settings():
	"""Fill in only the settings that are empty (never set, or left blank by a failed install)."""
	for field, value in SETTINGS_DEFAULTS.items():
		current = frappe.db.sql("select value from `tabSingles` where doctype = 'Inventory Settings' and field = %s",
			field)
		if current and current[0][0] not in (None, ""):
			continue
		if field in SETTINGS_LINKS and not frappe.db.exists(SETTINGS_LINKS[field], value):
			continue  # renamed or removed on this site: leave it for the manager to choose
		frappe.db.set_single_value("Inventory Settings", field, value)


def make_networks():
	for name, country in NETWORKS:
		if not frappe.db.exists("Mobile Network", name):
			frappe.get_doc({"doctype": "Mobile Network", "network_name": name, "country": country}).insert(
				ignore_permissions=True)


def make_locations():
	for name in LOCATIONS:
		if not frappe.db.exists("Inventory Location", name):
			frappe.get_doc({"doctype": "Inventory Location", "location_name": name}).insert(ignore_permissions=True)


def make_categories():
	for name, tracking, prefix, slots, life, parent, is_group in CATEGORIES:
		if frappe.db.exists("Inventory Category", name):
			continue
		if prefix and frappe.db.exists("Inventory Category", {"tag_prefix": prefix}):
			continue  # the prefix was given to another category on this site: leave it be
		if parent and not frappe.db.exists("Inventory Category", parent):
			continue
		frappe.get_doc({
			"doctype": "Inventory Category",
			"category_name": name,
			"tracking": tracking,
			"tag_prefix": prefix,
			"default_sim_slots": slots,
			"expected_life_months": life,
			"parent_inventory_category": parent,
			"is_group": is_group,
		}).insert(ignore_permissions=True)


# categories whose assets are wiped before they are retired
DATA_WIPE_CATEGORIES = ("Phones", "Laptops")


def mark_data_wipe():
	"""Tick requires_data_wipe on Phones and Laptops, if they exist and it is not set."""
	for name in DATA_WIPE_CATEGORIES:
		if frappe.db.get_value("Inventory Category", name, "requires_data_wipe") == 0:
			frappe.db.set_value("Inventory Category", name, "requires_data_wipe", 1)


def make_kits():
	for name, applies_to, lines in KITS:
		if frappe.db.exists("Kit Template", name):
			continue
		if not all(frappe.db.exists("Inventory Category", category) for category, _qty in lines):
			continue
		frappe.get_doc({
			"doctype": "Kit Template",
			"kit_name": name,
			"applies_to": applies_to,
			"lines": [{"category": category, "qty": qty} for category, qty in lines],
		}).insert(ignore_permissions=True)
