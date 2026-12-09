# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Count-day import: the first full record of what exists and who holds it, from four CSV files
done in order: assets, lines, line accounts, bulk stock.

Every file is checked with a dry run that really makes every record inside a savepoint (so
every rule, duplicate and link is checked exactly as the import would) and then rolls it all
back, listing every error per row. The import runs the same way and keeps the work only when
no row failed: one transaction per file, never partial. Manager only."""

import frappe
from frappe import _
from frappe.utils import cint, flt, getdate, now_datetime
from frappe.utils.csvutils import read_csv_content

from vertex_inventory import alerts
from vertex_inventory.custody import SYSTEM_FLAG
from vertex_inventory.movement_rules import ASSET, BULK, LINE
from vertex_inventory.permissions import MANAGER
from vertex_inventory.validators import items_text, normalise_number

MAX_ROWS = 3000
LINE_IMPORT_STATUSES = ("Active", "Off", "Blocked", "Disconnected")
BLOCKED_AT_COUNT = "Blocked at count day"
YES = ("1", "yes", "y", "true")
NO = ("", "0", "no", "n", "false")
# The prepared count-day files (the template's columns) plus the older template's columns, which still work.
KINDS = {
	"assets": {
		"label": "1. Assets",
		"columns": ["label", "category", "make", "model", "ownership", "byod_owner_name", "holder", "location",
			"condition", "purchase_price", "currency", "purchase_date", "supplier", "note"],
		"also": ["serial_no", "imei_1", "imei_2", "warranty_until", "notes"],
		"aliases": {"notes": "note"},
		"required": ["category"],
		"example": ["SCR-07", "Phones", "Samsung", "A15", "Company", "", "Jane Doe", "Kampala office", "Good",
			"650000", "UGX", "2026-01-15", "Kampala Phone Shop", ""],
		"help": "One row per device. Holder is the person's full name (exactly as on their login) or login email; "
			"empty means it is in the store. Ownership is Company or Personal (BYOD); a BYOD phone needs "
			"byod_owner_name and is never issued. Prices may be blank; currency defaults to UGX. A new supplier "
			"name is added as a supplier.",
	},
	"lines": {
		"label": "2. Phone lines",
		"columns": ["number", "holder", "sim_type", "network", "status", "registered_under", "purpose", "in_device",
			"slot", "note"],
		"also": ["iccid", "plan", "blocked_on", "blocked_reason", "device", "notes"],
		"aliases": {"device": "in_device", "notes": "note"},
		"required": ["number"],
		"example": ["07700 900123", "Jane Doe", "eSIM", "EE", "Active", "Vertex International", "Scraping",
			"SCR-07", "eSIM", ""],
		"help": "Numbers in any form: 07700 900123, +447700900123, 0772 123456. Status is Active, Off or Blocked "
			"(Disconnected also works); a Blocked line is recorded as blocked on the import day unless blocked_on "
			"is given. in_device is the label or tag of the phone the SIM/eSIM is in, with its slot (Slot 1, "
			"Slot 2 or eSIM); one phone can hold many eSIMs.",
	},
	"accounts": {
		"label": "3. Line accounts",
		"columns": ["number", "app", "running_on", "activated_using_person", "activated_using_device", "status",
			"pin_held_by_it", "note"],
		"also": ["line", "profile_name", "recovery_email", "activated_on", "notes"],
		"aliases": {"line": "number", "notes": "note"},
		"required": ["number", "app"],
		"example": ["07700 900123", "WhatsApp", "SCR-07", "Faven", "BYOD-0001", "Running", "Yes", ""],
		"help": "running_on and activated_using_device are a phone's label or tag (may be blank). "
			"activated_using_person is free text; write Unknown if nobody knows. pin_held_by_it is Yes or No.",
	},
	"bulk": {
		"label": "4. Bulk stock",
		"columns": ["item", "category", "location", "qty"],
		"also": ["item_name", "unit", "reorder_level"],
		"aliases": {"item_name": "item"},
		"required": ["item", "location", "qty"],
		"example": ["USB-C cable", "Cables", "Kampala office", "25"],
		"help": "One row per item per location. A new item needs a Bulk category.",
	},
}


class RowError(Exception):
	pass


class Problems:
	"""Every problem found in one row, reported together."""

	def __init__(self):
		self.items = []

	def add(self, message: str):
		self.items.append(message)

	def check(self):
		if self.items:
			raise RowError("; ".join(self.items))


def _manager():
	if frappe.session.user != "Administrator" and MANAGER not in frappe.get_roles():
		frappe.throw(_("Only an Inventory Manager can run the count-day import."), frappe.PermissionError)


def _kind(kind: str) -> dict:
	if kind not in KINDS:
		frappe.throw(_("Unknown file: {0}.").format(kind))
	return KINDS[kind]


# ------------------------------------------------------------------------------ CSV


@frappe.whitelist()
def templates():
	_manager()
	return [{"kind": k, "label": _(v["label"]), "columns": v["columns"], "required": v["required"],
		"help": _(v["help"])} for k, v in KINDS.items()]


@frappe.whitelist()
def download_template(kind: str):
	_manager()
	spec = _kind(kind)
	import csv
	import io

	out = io.StringIO()
	writer = csv.writer(out)
	writer.writerow(spec["columns"])
	writer.writerow(["# example (delete this row): " + spec["example"][0]] + spec["example"][1:])
	frappe.local.response.filename = f"count-day-{kind}.csv"
	frappe.local.response.filecontent = out.getvalue()
	frappe.local.response.type = "download"


def parse(kind: str, content) -> list[dict]:
	"""CSV text to row dicts keyed by column; rows starting with # and blank rows are skipped. Columns of
	the older template are accepted under their new names (notes -> note, device -> in_device...)."""
	spec = _kind(kind)
	if isinstance(content, bytes):
		content = content.decode("utf-8-sig")
	table = read_csv_content(content)
	if not table:
		frappe.throw(_("The file is empty."))
	header = [frappe.scrub(str(h or "").strip()) for h in table[0]]
	header = [spec["aliases"].get(h, h) for h in header]
	allowed = set(spec["columns"]) | {spec["aliases"].get(c, c) for c in spec["also"]}
	unknown = [h for h in header if h and h not in allowed]
	missing = [c for c in spec["required"] if c not in header]
	if unknown or missing:
		frappe.throw(_("Use the template's columns. Unknown: {0}. Missing: {1}.").format(
			", ".join(unknown) or "-", ", ".join(missing) or "-"), title=_("Wrong columns"))
	rows = []
	for line_no, values in enumerate(table[1:], start=2):
		values = [str(v if v is not None else "").strip() for v in values]
		if not any(values) or values[0].startswith("#"):
			continue
		row = {h: (values[i] if i < len(values) else "") for i, h in enumerate(header) if h}
		row["_line"] = line_no
		rows.append(row)
	if len(rows) > MAX_ROWS:
		frappe.throw(_("At most {0} rows per file.").format(MAX_ROWS))
	return rows


def repeats(rows: list[dict], key, what: str) -> dict[int, str]:
	"""{line: error} for every row whose key appears more than once in the file."""
	seen: dict[str, list[int]] = {}
	for row in rows:
		if value := key(row):
			seen.setdefault(value, []).append(row["_line"])
	out = {}
	for value, lines in seen.items():
		if len(lines) > 1:
			text = _(" and ").join(str(n) for n in lines) if len(lines) == 2 else ", ".join(str(n) for n in lines)
			for n in lines:
				out[n] = _("{0} {1} appears {2} times in this file, lines {3}.").format(
					what, value, len(lines) if len(lines) > 2 else _("twice"), text).replace("appears twice times",
					"appears twice")
	return out


def _file_content(file_url: str):
	file = frappe.get_doc("File", {"file_url": file_url})
	file.check_permission("read")
	return file.get_content()


# ------------------------------------------------------------------------------ values


def _user(value: str, problems: Problems | None = None) -> str | None:
	"""A login email, or a full name that matches exactly one enabled user."""
	if not value:
		return None
	user = frappe.db.get_value("User", {"name": value, "enabled": 1}) or frappe.db.get_value(
		"User", {"email": value, "enabled": 1})
	if not user:
		matches = frappe.get_all("User", filters={"full_name": value, "enabled": 1}, pluck="name")
		if len(matches) == 1:
			user = matches[0]
		else:
			message = (_("No active user called {0}.").format(value) if not matches else
				_("{0} matches {1} users ({2}); use their login email.").format(value, len(matches), ", ".join(matches)))
			if problems is None:
				raise RowError(message)
			problems.add(message)
	return user


def _date(value, problems: Problems | None = None, what: str = ""):
	if not value:
		return None
	try:
		return getdate(value)
	except Exception:
		message = _("{0} is not a date (use YYYY-MM-DD).").format(value)
		if problems is None:
			raise RowError(message)
		problems.add(message)


def _asset_ref(value: str, problems: Problems | None = None) -> str | None:
	"""A phone by its label, its tag (VTX-… / BYOD-…), or the owner name of exactly one BYOD asset."""
	if not value:
		return None
	found = None
	if frappe.db.exists(ASSET, value.upper()):
		found = value.upper()
	elif label := frappe.db.get_value(ASSET, {"label": value}):
		found = label
	else:
		byod = frappe.get_all(ASSET, filters={"ownership": "Personal (BYOD)", "byod_owner_name": value}, pluck="name")
		if len(byod) == 1:
			found = byod[0]
		else:
			message = (_("No phone with label or tag {0}.").format(value) if not byod
				else _("{0} matches several BYOD phones; use the label or tag.").format(value))
			if problems is None:
				raise RowError(message)
			problems.add(message)
	return found


def _choice(value: str, options, what: str, problems: Problems, default=None):
	if not value:
		return default
	for option in options:
		if option.lower() == value.lower():
			return option
	problems.add(_("{0} is not a {1} (use {2}).").format(value, what, ", ".join(options)))
	return None


def _options(doctype: str, fieldname: str) -> list[str]:
	return [o for o in (frappe.get_meta(doctype).get_field(fieldname).options or "").split("\n") if o]


def _location(value: str | None, problems: Problems) -> str | None:
	location = value or _office()
	if not location:
		problems.add(_("Give a location (no default office location is set)."))
	elif not frappe.db.exists("Inventory Location", location):
		problems.add(_("No location {0}.").format(location))
	return location


def _movement(movement_type: str, items: list[dict], system: bool = False, **header) -> str:
	from vertex_inventory.vertex_inventory.doctype.inventory_movement.inventory_movement import QUIET_FLAG

	frappe.flags[QUIET_FLAG] = True
	frappe.flags[SYSTEM_FLAG] = system
	try:
		doc = frappe.get_doc({"doctype": "Inventory Movement", "movement_type": movement_type,
			"reason": _("Count day import"), **header, "items": items})  # header may override reason / posting
		doc.insert()
		doc.submit()
	finally:
		frappe.flags[QUIET_FLAG] = False
		frappe.flags[SYSTEM_FLAG] = False
	if doc.to_holder_type == "Person" and doc.to_user:
		# the holder confirms on My Items; no 24-hour reminders to IT for count-day records
		alerts.claim(f"ack:{doc.name}", "Count day import", "Inventory Movement", doc.name)
	return doc.name


def _office() -> str | None:
	return frappe.db.get_single_value("Inventory Settings", "default_office_location")


# ------------------------------------------------------------------------------ rows


def import_asset(row, received: dict):
	p = Problems()
	category = row.get("category")
	if not category:
		p.add(_("Missing category."))
	elif not frappe.db.exists("Inventory Category", category):
		p.add(_("No category {0}.").format(category))
	elif frappe.db.get_value("Inventory Category", category, "tracking") != "Asset":
		p.add(_("{0} is a Bulk category; list it in the bulk file.").format(category))
	holder = _user(row.get("holder"), p)
	location = _location(row.get("location"), p)
	ownership = _choice(row.get("ownership"), ("Company", "Personal (BYOD)"), _("ownership"), p, "Company")
	if (row.get("ownership") or "").strip().lower() in ("byod", "personal"):
		ownership = "Personal (BYOD)"
		p.items = [i for i in p.items if "ownership" not in i]
	if ownership == "Personal (BYOD)" and not row.get("byod_owner_name"):
		p.add(_("A Personal (BYOD) phone needs byod_owner_name."))
	condition = _choice(row.get("condition"), _options(ASSET, "condition"), _("condition"), p, "Good")
	price = row.get("purchase_price")
	if price and flt(price.replace(",", "")) < 0:
		p.add(_("purchase_price cannot be negative."))
	currency = (row.get("currency") or "UGX").upper()
	if not frappe.db.exists("Currency", currency):
		p.add(_("No currency {0}.").format(currency))
	purchase_date = _date(row.get("purchase_date"), p)
	warranty = _date(row.get("warranty_until"), p)
	p.check()
	supplier = (row.get("supplier") or "").strip() or None
	if supplier and not frappe.db.exists("Inventory Supplier", supplier):
		frappe.get_doc({"doctype": "Inventory Supplier", "supplier_name": supplier}).insert()
	doc = frappe.get_doc({
		"doctype": ASSET, "category": category, "label": row.get("label"), "make": row.get("make"),
		"model": row.get("model"), "serial_no": row.get("serial_no"), "imei_1": row.get("imei_1"),
		"imei_2": row.get("imei_2"), "ownership": ownership, "byod_owner_name": row.get("byod_owner_name"),
		"byod_owner_user": holder if ownership != "Company" else None, "condition": condition,
		"purchase_date": purchase_date, "purchase_price": flt((price or "").replace(",", "")) or None,
		"currency": currency, "supplier": supplier, "warranty_until": warranty, "notes": row.get("note"),
	}).insert()
	_movement("Count in", [{"item_type": ASSET, "item": doc.name}], system=True, to_location=location)
	if holder and ownership != "Company":
		pass  # a personal phone is the owner's (byod_owner_user), never issued as company stock
	elif holder:
		_movement("Issue", [{"item_type": ASSET, "item": doc.name}], to_holder_type="Person", to_user=holder,
			to_location=row.get("location") or None)
		received.setdefault(holder, []).append(doc.name)
	return doc.name


def import_line(row, received: dict):
	p = Problems()
	if not row.get("number"):
		p.add(_("Missing number."))
	holder = _user(row.get("holder"), p)
	network = row.get("network") or None
	if network and not frappe.db.exists("Mobile Network", network):
		p.add(_("No network {0} (add it under Mobile Network).").format(network))
		network = None
	number = None
	if row.get("number"):
		try:
			number = normalise_number(row["number"], network)
		except frappe.ValidationError as e:
			frappe.clear_messages()
			p.add(frappe.utils.strip_html(str(e)))
	if number and frappe.db.exists(LINE, number):
		p.add(_("Line {0} already exists.").format(number))
	sim_type = _choice(row.get("sim_type"), ("Physical SIM", "eSIM"), _("SIM type"), p, "Physical SIM")
	if (row.get("sim_type") or "").strip().lower() in ("physical", "sim"):
		sim_type = "Physical SIM"
		p.items = [i for i in p.items if "SIM type" not in i]
	status = _choice(row.get("status"), LINE_IMPORT_STATUSES, _("status"), p, "Off")
	purpose = _choice(row.get("purpose"), _options(LINE, "purpose"), _("purpose"), p)
	blocked_on = _date(row.get("blocked_on"), p)
	if status == "Blocked":
		if blocked_on and blocked_on > getdate(now_datetime()):
			p.add(_("blocked_on cannot be in the future."))
	elif row.get("blocked_on") or row.get("blocked_reason"):
		p.add(_("blocked_on and blocked_reason are only for Blocked lines."))
	device = _asset_ref(row.get("in_device"), p)
	slot = _choice(row.get("slot"), ("Slot 1", "Slot 2", "eSIM"), _("slot"), p)
	if device and not slot:
		slot = "eSIM" if sim_type == "eSIM" else None
		if not slot:
			p.add(_("Give the slot the SIM is in (Slot 1 or Slot 2)."))
	if slot and not row.get("in_device"):
		p.add(_("A slot needs in_device (the phone's label)."))
	p.check()
	doc = frappe.get_doc({
		"doctype": LINE, "number": number, "network": network, "sim_type": sim_type, "iccid": row.get("iccid"),
		"registered_under": row.get("registered_under"), "plan": row.get("plan") or None, "purpose": purpose,
		"notes": row.get("note"),
	}).insert()
	if holder:
		_movement("Issue line", [{"item_type": LINE, "item": doc.name}], to_holder_type="Person", to_user=holder)
		received.setdefault(holder, []).append(doc.name)
	if device:
		if slot == "eSIM" and not frappe.db.get_value(ASSET, device, "has_esim"):
			frappe.db.set_value(ASSET, device, "has_esim", 1)  # the file shows it holds an eSIM
		_movement("Insert SIM", [{"item_type": LINE, "item": doc.name, "device": device, "slot": slot}])
	if status == "Active":
		_movement("Mark active", [{"item_type": LINE, "item": doc.name}])
	elif status == "Disconnected":
		_movement("Mark disconnected", [{"item_type": LINE, "item": doc.name}])
	elif status == "Blocked":
		# posted on the day it was blocked (the import day unless blocked_on is given)
		day = blocked_on or getdate(now_datetime())
		_movement("Mark blocked", [{"item_type": LINE, "item": doc.name}],
			reason=row.get("blocked_reason") or _(BLOCKED_AT_COUNT), posting_datetime=f"{day} 12:00:00")
	return doc.name


def existing_line(raw: str) -> str:
	"""The Phone Line a number in a file refers to (no network given: every country's form is tried)."""
	from vertex_inventory.validators import number_candidates

	found = number_candidates(raw)
	if not found:
		raise RowError(_("{0} is not a phone number.").format(raw))
	for number in found:
		if frappe.db.exists(LINE, number):
			return number
	raise RowError(_("No line {0} (import lines first).").format(found[0]))


def import_account(row, received: dict):
	p = Problems()
	line = None
	if not row.get("number"):
		p.add(_("Missing number."))
	else:
		try:
			line = existing_line(row["number"])
		except RowError as e:
			p.add(str(e))
	app = _choice(row.get("app"), _options("Line Account", "app"), _("app"), p)
	if not row.get("app"):
		p.add(_("Missing app."))
	status = _choice(row.get("status"), _options("Line Account", "status"), _("status"), p, "Running")
	running_on = _asset_ref(row.get("running_on"), p)
	device = _asset_ref(row.get("activated_using_device"), p)
	pin = (row.get("pin_held_by_it") or "").strip().lower()
	if pin not in YES + NO:
		p.add(_("pin_held_by_it is Yes or No."))
	activated_on = _date(row.get("activated_on"), p)
	p.check()
	doc = frappe.get_doc({
		"doctype": "Line Account", "line": line, "app": app, "profile_name": row.get("profile_name"),
		"running_on": running_on, "activated_using_person": row.get("activated_using_person") or _("Unknown"),
		"activated_using_device": device, "status": status, "pin_held_by_it": int(pin in YES),
		"recovery_email": row.get("recovery_email"), "activated_on": activated_on, "notes": row.get("note"),
	}).insert()
	return doc.name


def import_bulk(row, received: dict):
	p = Problems()
	item = row.get("item")
	if not item:
		p.add(_("Missing item."))
	qty = cint(row.get("qty"))
	if qty <= 0 or str(qty) != (row.get("qty") or "").strip():
		p.add(_("Qty must be a whole number above 0."))
	if not row.get("location"):
		p.add(_("Missing location."))
	elif not frappe.db.exists("Inventory Location", row["location"]):
		p.add(_("No location {0}.").format(row["location"]))
	new = item and not frappe.db.exists(BULK, item)
	if new:
		if not row.get("category"):
			p.add(_("{0} is a new item: give its category.").format(item))
		elif not frappe.db.exists("Inventory Category", row["category"]):
			p.add(_("No category {0}.").format(row["category"]))
	p.check()
	if new:
		frappe.get_doc({"doctype": BULK, "item_name": item, "category": row["category"], "unit": row.get("unit"),
			"reorder_level": cint(row.get("reorder_level"))}).insert()
	elif row.get("reorder_level"):
		frappe.db.set_value(BULK, item, "reorder_level", cint(row["reorder_level"]))
	_movement("Add stock", [{"item_type": BULK, "item": item, "qty": qty}], to_location=row["location"])
	return item


def file_repeats(kind: str, rows: list[dict]) -> dict[int, str]:
	"""Rows that clash with another row of the same file (numbers, labels, IMEIs, serials)."""
	from vertex_inventory.validators import number_candidates

	out: dict[int, str] = {}
	if kind == "lines":
		def number(row):
			found = number_candidates(row.get("number"))
			return found[0] if found else None
		out.update(repeats(rows, number, _("Number")))
	if kind == "assets":
		for field, what in (("label", _("Label")), ("imei_1", _("IMEI")), ("serial_no", _("Serial no"))):
			for line, error in repeats(rows, lambda r, f=field: (r.get(f) or "").strip() or None, what).items():
				out[line] = f"{out[line]}; {error}" if line in out else error
	return out


IMPORTERS = {"assets": import_asset, "lines": import_line, "accounts": import_account, "bulk": import_bulk}


def row_message(e: Exception) -> str:
	"""A clear sentence for a row error, never a raw database error."""
	if isinstance(e, frappe.DuplicateEntryError):
		value = e.args[1] if len(e.args) > 1 else ""
		return _("{0} already exists.").format(value) if value else _("This record already exists.")
	if isinstance(e, (RowError, frappe.ValidationError)):
		return frappe.utils.strip_html(str(e)) or e.__class__.__name__
	frappe.log_error(title="Count day row")
	return _("Unexpected error: {0}").format(e.__class__.__name__)


def run(kind: str, rows: list[dict], keep: bool) -> dict:
	"""Make every row; collect each row's error. Keep the work only if `keep` and nothing failed."""
	importer = IMPORTERS[kind]
	errors, done, received = [], [], {}
	clashes = file_repeats(kind, rows)
	frappe.db.savepoint("count_day")
	for row in rows:
		frappe.db.savepoint("count_day_row")
		try:
			if row["_line"] in clashes:
				raise RowError(clashes[row["_line"]])
			done.append({"line": row["_line"], "name": importer(row, received)})
		except Exception as e:
			frappe.db.rollback(save_point="count_day_row")
			errors.append({"line": row["_line"], "error": row_message(e)})
		finally:
			frappe.clear_messages()
	if errors or not keep:
		frappe.db.rollback(save_point="count_day")
		return {"ok": not errors, "kept": False, "rows": len(rows), "errors": errors,
			"preview": done[:20] if not errors else []}
	for holder, items in received.items():
		alerts.notify([holder], _("Count day: {0} recorded as yours. Please confirm them on My Items.")
			.format(items_text(len(items))))
	return {"ok": True, "kept": True, "rows": len(rows), "errors": [], "created": [d["name"] for d in done]}


@frappe.whitelist(methods=["POST"])
def dry_run(kind: str, file_url: str):
	_manager()
	return run(kind, parse(kind, _file_content(file_url)), keep=False)


@frappe.whitelist(methods=["POST"])
def import_file(kind: str, file_url: str):
	"""Import only a clean file: everything or nothing."""
	_manager()
	rows = parse(kind, _file_content(file_url))
	result = run(kind, rows, keep=True)
	if not result["ok"]:
		result["message"] = _("Nothing was imported: fix the errors and run the dry run again.")
	return result
