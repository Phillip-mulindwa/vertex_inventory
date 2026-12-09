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
KINDS = {
	"assets": {
		"label": "1. Assets",
		"columns": ["category", "make", "model", "serial_no", "imei_1", "imei_2", "ownership", "byod_owner_name",
			"condition", "location", "holder", "purchase_date", "purchase_price", "currency", "warranty_until", "notes"],
		"required": ["category"],
		"example": ["Phones", "Samsung", "A15", "", "356938035643809", "", "Company", "", "Good", "Kampala office",
			"someone@example.com", "2026-01-15", "650000", "UGX", "2027-01-15", ""],
		"help": "One row per device. Holder is the person's login email (leave empty if it is in the store). "
			"Ownership is Company or Personal (BYOD).",
	},
	"lines": {
		"label": "2. Phone lines",
		"columns": ["number", "network", "iccid", "registered_under", "plan", "purpose", "status", "blocked_on",
			"blocked_reason", "holder", "device", "slot", "notes"],
		"required": ["number", "network"],
		"example": ["0772123456", "MTN", "", "Vertex", "Prepaid", "Scraping", "Active", "", "",
			"someone@example.com", "VTX-PH-0001", "Slot 1", ""],
		"help": "Status is Active, Off, Blocked or Disconnected; a Blocked line needs blocked_on (YYYY-MM-DD) "
			"and blocked_reason. Device is the asset tag of the phone the SIM is in (with its slot: "
			"Slot 1, Slot 2 or eSIM); leave both empty for a loose SIM.",
	},
	"accounts": {
		"label": "3. Line accounts",
		"columns": ["line", "app", "profile_name", "running_on", "activated_using_person", "activated_using_device",
			"status", "pin_held_by_it", "recovery_email", "activated_on"],
		"required": ["line", "app", "activated_using_person"],
		"example": ["0772123456", "WhatsApp", "Vertex Recruit 1", "VTX-PH-0001", "Jane Doe", "VTX-PH-0001",
			"Running", "1", "", ""],
		"help": "Running on / activated using device: an asset tag, or for a personal phone its BYOD tag or the "
			"owner's name as recorded on that BYOD asset.",
	},
	"bulk": {
		"label": "4. Bulk stock",
		"columns": ["item_name", "category", "unit", "reorder_level", "location", "qty"],
		"required": ["item_name", "location", "qty"],
		"example": ["USB-C cable", "Cables", "pcs", "10", "Kampala office", "25"],
		"help": "One row per item per location. New items need a Bulk category.",
	},
}


class RowError(Exception):
	pass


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
	"""CSV text to row dicts keyed by column; rows starting with # and blank rows are skipped."""
	spec = _kind(kind)
	if isinstance(content, bytes):
		content = content.decode("utf-8-sig")
	table = read_csv_content(content)
	if not table:
		frappe.throw(_("The file is empty."))
	header = [frappe.scrub(str(h or "").strip()) for h in table[0]]
	unknown = [h for h in header if h and h not in spec["columns"]]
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


def _file_content(file_url: str):
	file = frappe.get_doc("File", {"file_url": file_url})
	file.check_permission("read")
	return file.get_content()


# ------------------------------------------------------------------------------ rows


def _need(row, *fields):
	if gaps := [f for f in fields if not row.get(f)]:
		raise RowError(_("Missing {0}.").format(", ".join(gaps)))


def _user(value: str) -> str | None:
	if not value:
		return None
	user = frappe.db.get_value("User", {"name": value, "enabled": 1}) or frappe.db.get_value(
		"User", {"email": value, "enabled": 1})
	if not user:
		raise RowError(_("No active user {0}.").format(value))
	return user


def _date(value):
	if not value:
		return None
	try:
		return getdate(value)
	except Exception:
		raise RowError(_("{0} is not a date (use YYYY-MM-DD).").format(value))


def _asset_ref(value: str) -> str | None:
	"""An asset tag (VTX-… / BYOD-…), or the owner name of exactly one BYOD asset."""
	if not value:
		return None
	if frappe.db.exists(ASSET, value.upper()):
		return value.upper()
	byod = frappe.get_all(ASSET, filters={"ownership": "Personal (BYOD)", "byod_owner_name": value}, pluck="name")
	if len(byod) == 1:
		return byod[0]
	raise RowError(_("No asset {0}.").format(value) if not byod else _("{0} matches several BYOD phones; use the tag.")
		.format(value))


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


def import_asset(row, received: dict):
	_need(row, "category")
	holder = _user(row.get("holder"))
	location = row.get("location") or _office()
	if not location:
		raise RowError(_("Give a location (no default office location is set)."))
	if not frappe.db.exists("Inventory Location", location):
		raise RowError(_("No location {0}.").format(location))
	ownership = row.get("ownership") or "Company"
	doc = frappe.get_doc({
		"doctype": ASSET, "category": row["category"], "make": row.get("make"), "model": row.get("model"),
		"serial_no": row.get("serial_no"), "imei_1": row.get("imei_1"), "imei_2": row.get("imei_2"),
		"ownership": ownership, "byod_owner_name": row.get("byod_owner_name"),
		"byod_owner_user": holder if ownership != "Company" else None,
		"condition": row.get("condition") or "Good", "purchase_date": _date(row.get("purchase_date")),
		"purchase_price": flt(row.get("purchase_price")) or None, "currency": row.get("currency") or None,
		"warranty_until": _date(row.get("warranty_until")), "notes": row.get("notes"),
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
	_need(row, "number", "network")
	holder = _user(row.get("holder"))
	status = row.get("status") or "Off"
	if status not in LINE_IMPORT_STATUSES:
		raise RowError(_("Status is Active, Off, Blocked or Disconnected."))
	blocked_on = _date(row.get("blocked_on"))
	if status == "Blocked":
		_need(row, "blocked_on", "blocked_reason")
		if blocked_on > getdate(now_datetime()):
			raise RowError(_("blocked_on cannot be in the future."))
	elif row.get("blocked_on") or row.get("blocked_reason"):
		raise RowError(_("blocked_on and blocked_reason are only for Blocked lines."))
	device = _asset_ref(row.get("device"))
	if device and not row.get("slot"):
		raise RowError(_("Give the slot the SIM is in."))
	doc = frappe.get_doc({
		"doctype": LINE, "number": row["number"], "network": row["network"], "iccid": row.get("iccid"),
		"registered_under": row.get("registered_under"), "plan": row.get("plan") or None,
		"purpose": row.get("purpose") or None, "notes": row.get("notes"),
	}).insert()
	if holder:
		_movement("Issue line", [{"item_type": LINE, "item": doc.name}], to_holder_type="Person", to_user=holder)
		received.setdefault(holder, []).append(doc.name)
	if device:
		_movement("Insert SIM", [{"item_type": LINE, "item": doc.name, "device": device, "slot": row["slot"]}])
	if status == "Active":
		_movement("Mark active", [{"item_type": LINE, "item": doc.name}])
	elif status == "Disconnected":
		_movement("Mark disconnected", [{"item_type": LINE, "item": doc.name}])
	elif status == "Blocked":
		# posted on the day it was blocked, so blocked_on and the history both show that day
		_movement("Mark blocked", [{"item_type": LINE, "item": doc.name}], reason=row["blocked_reason"],
			posting_datetime=f"{blocked_on} 12:00:00")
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
	_need(row, "line", "app", "activated_using_person")
	line = existing_line(row["line"])
	doc = frappe.get_doc({
		"doctype": "Line Account", "line": line, "app": row["app"], "profile_name": row.get("profile_name"),
		"running_on": _asset_ref(row.get("running_on")), "activated_using_person": row["activated_using_person"],
		"activated_using_device": _asset_ref(row.get("activated_using_device")),
		"status": row.get("status") or "Running", "pin_held_by_it": cint(row.get("pin_held_by_it") in
			("1", "yes", "Yes", "true", "TRUE", "y", "Y")), "recovery_email": row.get("recovery_email"),
		"activated_on": _date(row.get("activated_on")),
	}).insert()
	return doc.name


def import_bulk(row, received: dict):
	_need(row, "item_name", "location", "qty")
	qty = cint(row["qty"])
	if qty <= 0 or str(qty) != row["qty"].strip():
		raise RowError(_("Qty must be a whole number above 0."))
	if not frappe.db.exists("Inventory Location", row["location"]):
		raise RowError(_("No location {0}.").format(row["location"]))
	item = row["item_name"]
	if not frappe.db.exists(BULK, item):
		_need(row, "category")
		frappe.get_doc({"doctype": BULK, "item_name": item, "category": row["category"], "unit": row.get("unit"),
			"reorder_level": cint(row.get("reorder_level"))}).insert()
	elif row.get("reorder_level"):
		frappe.db.set_value(BULK, item, "reorder_level", cint(row["reorder_level"]))
	_movement("Add stock", [{"item_type": BULK, "item": item, "qty": qty}], to_location=row["location"])
	return item


IMPORTERS = {"assets": import_asset, "lines": import_line, "accounts": import_account, "bulk": import_bulk}


def run(kind: str, rows: list[dict], keep: bool) -> dict:
	"""Make every row; collect each row's error. Keep the work only if `keep` and nothing failed."""
	importer = IMPORTERS[kind]
	errors, done, received = [], [], {}
	frappe.db.savepoint("count_day")
	for row in rows:
		frappe.db.savepoint("count_day_row")
		try:
			done.append({"line": row["_line"], "name": importer(row, received)})
		except Exception as e:
			frappe.db.rollback(save_point="count_day_row")
			message = str(e) if isinstance(e, (RowError, frappe.ValidationError)) else repr(e)
			errors.append({"line": row["_line"], "error": frappe.utils.strip_html(message) or e.__class__.__name__})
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
