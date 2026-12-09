# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Data and actions for the Desk pages: IT Desk, My Items, Team Kit, Inventory Overview, Approvals.

Every whitelisted method checks who is calling before doing anything. Actions never change
records directly: they make the same Inventory Movements (or Repair Jobs, approvals,
acknowledgements) a form would, so every engine rule and permission still applies."""

import frappe
from frappe import _
from frappe.utils import cint, flt, get_first_day, now_datetime

from vertex_inventory import approval, weekly
from vertex_inventory.movement_engine import has_any_role, is_staff
from vertex_inventory.movement_rules import (
	ASSET, BYOD, LINE, LINE_DEAD, NOTIFY_TYPES, REQUIRED, RULES, SELF_SERVICE_TYPES, TO,
)
from vertex_inventory.permissions import APPROVER, MANAGER, lead_team

ASSET_DEAD = weekly.ASSET_DEAD

# the movements the IT Desk offers, in the order shown, and what each dialog asks
DESK_ACTIONS = {
	ASSET: ("Issue", "Return", "Transfer", "Take out", "Check in", "Report lost", "Found", "Fault found", "Pass check",
		"Send to repair", "Retire"),
	LINE: ("Issue line", "Return line", "Transfer line", "Insert SIM", "Remove SIM", "Mark active", "Mark off",
		"Mark blocked", "Mark disconnected", "Report line lost", "Retire line"),
}
HEADER_FIELDS = ("to_holder_type", "to_user", "to_team", "to_location", "reason", "police_reference", "data_wiped",
	"repairer", "fault", "expected_return_date", "sims_on_return")
ROW_FIELDS = ("condition", "device", "slot")


# ----------------------------------------------------------------------------- helpers


def _need(check: bool, message: str):
	if not check:
		frappe.throw(message, frappe.PermissionError)


def _staff():
	_need(is_staff(), _("Only an Inventory Clerk or Manager can use the IT Desk."))


def _names(users) -> dict:
	users = [u for u in set(users) if u]
	return dict(frappe.get_all("User", filters={"name": ["in", users or [""]]}, fields=["name", "full_name"],
		as_list=True))


def team_label(team: str | None) -> str:
	"""The Team's display name if set, else "<IT partner's full name>'s team", else "<lead's full name>'s team"
	(read from the Team record; full names, never user ids)."""
	if not team:
		return ""
	t = frappe.db.get_value("Team", team, ["display_name", "team_lead", "it_partner"], as_dict=True)
	if not t:
		return team
	if (t.display_name or "").strip():
		return t.display_name.strip()
	person = t.it_partner or t.team_lead
	return _("{0}'s team").format(frappe.utils.get_fullname(person)) if person else team


def _rule_allows(rule, item_type: str, doc) -> bool:
	if rule.system_only or rule.purchase_only:
		return False
	if item_type == ASSET and doc.get("ownership") == BYOD:
		return False  # a personal phone moves nothing; eSIMs are installed from the line's card
	status = doc.get("status")
	if rule.from_status and status not in rule.from_status:
		return False
	if rule.not_from and status in rule.not_from:
		return False
	if rule.held is True and doc.get("holder_type") == "Store":
		return False
	if rule.held is False and doc.get("holder_type") != "Store":
		return False
	checks = set(rule.checks or ())
	if "not_out" in checks and doc.get("out_overnight"):
		return False
	if "is_out" in checks and not doc.get("out_overnight"):
		return False
	if "loose" in checks and item_type == LINE and doc.get("location_kind") != "Loose":
		return False
	if "in_phone" in checks and doc.get("location_kind") != "In phone":
		return False
	return True


def dialog_fields(movement_type: str, doc=None) -> list[dict]:
	"""What the IT Desk dialog asks for a movement (the engine still checks everything)."""
	from vertex_inventory.movement_rules import SIMS_REMOVED, SIMS_WITH_PHONE

	rule = RULES[movement_type]
	fields = []
	if movement_type == "Return" and doc is not None and (sims := frappe.get_all(LINE, filters={
			"in_device": doc.name, "location_kind": "In phone"}, pluck="name", order_by="name")):
		fields.append({"fieldname": "sims_on_return", "fieldtype": "Select", "reqd": 1,
			"label": _("SIMs inside: {0}").format(", ".join(sims)),
			"options": "\n".join(("", SIMS_WITH_PHONE, SIMS_REMOVED))})
	if rule.custody == TO:
		fields += [
			{"fieldname": "to_holder_type", "fieldtype": "Select", "label": _("To"), "options": "Person\nTeam",
				"default": "Person", "reqd": 1},
			{"fieldname": "to_user", "fieldtype": "Link", "only_select": 1, "options": "User", "label": _("Person"),
				"depends_on": "eval:doc.to_holder_type=='Person'", "mandatory_depends_on": "eval:doc.to_holder_type=='Person'"},
			{"fieldname": "to_team", "fieldtype": "Link", "only_select": 1, "options": "Team", "label": _("Team"),
				"depends_on": "eval:doc.to_holder_type=='Team'", "mandatory_depends_on": "eval:doc.to_holder_type=='Team'"},
		]
	if rule.location == REQUIRED or movement_type in ("Issue", "Return", "Transfer"):
		fields.append({"fieldname": "to_location", "fieldtype": "Link", "only_select": 1, "options": "Inventory Location",
			"label": _("Location"), "reqd": int(rule.location == REQUIRED)})
	if "condition" in (rule.effects or ()) or "condition_given" in (rule.checks or ()):
		fields.append({"fieldname": "condition", "fieldtype": "Select", "label": _("Condition"),
			"options": "\nNew\nGood\nFair\nDamaged", "reqd": int(movement_type in ("Return", "Pass check"))})
	if movement_type == "Insert SIM":
		esim = doc is not None and doc.get("sim_type") == "eSIM"
		fields += [{"fieldname": "device", "fieldtype": "Link", "only_select": 1, "options": ASSET, "label": _("Phone"), "reqd": 1},
			{"fieldname": "slot", "fieldtype": "Select", "label": _("Slot"), "reqd": 1,
				**({"options": "eSIM", "default": "eSIM", "read_only": 1} if esim else {"options": "\nSlot 1\nSlot 2"})}]
	if movement_type == "Send to repair":
		fields += [{"fieldname": "repairer", "fieldtype": "Link", "only_select": 1, "options": "Inventory Supplier", "label": _("Repairer"),
			"reqd": 1}, {"fieldname": "fault", "fieldtype": "Small Text", "label": _("Fault"), "reqd": 1},
			{"fieldname": "expected_return_date", "fieldtype": "Date", "label": _("Expected back")}]
	if "data_wiped" in (rule.checks or ()):
		fields.append({"fieldname": "data_wiped", "fieldtype": "Check", "label": _("Data wiped")})
	if movement_type in ("Report lost", "Report line lost"):
		fields.append({"fieldname": "police_reference", "fieldtype": "Data", "label": _("Police reference")})
	if movement_type not in ("Send to repair", "Check in"):  # checking back in needs no reason
		fields.append({"fieldname": "reason", "fieldtype": "Small Text", "label": _("Reason"),
			"reqd": int("reason" in (rule.needs or ()) or rule.approval)})
	return fields


def device_text(asset: str | None) -> str:
	"""A phone as people say it: "BYOD-0001 (Faven's phone)", "VTX-PH-0003 SCR-07 · Jane Doe"."""
	if not asset:
		return ""
	a = frappe.db.get_value(ASSET, asset, ["name", "label", "ownership", "byod_owner_name", "holder"], as_dict=True)
	if not a:
		return asset
	tag = " ".join(x for x in (a.name, a.label) if x)
	if a.ownership == BYOD:
		return _("{0} ({1}'s own phone)").format(tag, a.byod_owner_name or _("personal"))
	if a.holder:
		return f"{tag} · {_names([a.holder]).get(a.holder, a.holder)}"
	return _("{0} · in the store").format(tag)


def sim_where(line) -> str:
	"""Where the SIM/eSIM is right now."""
	kind = _("eSIM") if line.get("sim_type") == "eSIM" else _("SIM")
	if line.get("location_kind") == "In phone" and line.get("in_device"):
		return _("{0} in {1}, {2}").format(kind, device_text(line.in_device), _(line.in_slot or ""))
	if line.get("holder_type") == "Person" and line.get("holder"):
		return _("Loose {0}, with {1}").format(kind, _names([line.holder]).get(line.holder, line.holder))
	if line.get("holder_type") == "Team" and line.get("team"):
		return _("Loose {0}, with {1}").format(kind, team_label(line.team))
	return _("Loose {0}, in the store").format(kind)


def account_rows(filters: dict) -> list:
	accounts = frappe.get_all("Line Account", filters=filters, fields=["name", "line", "app", "status", "profile_name",
		"running_on", "activated_using_person", "activated_using_device"], order_by="line, app")
	for a in accounts:
		a["running_on_text"] = device_text(a.running_on)
		a["activated_using"] = " · ".join(x for x in (a.activated_using_person, a.activated_using_device) if x)
	return accounts


def line_summary(name: str) -> dict:
	"""One look at a number: who uses it, whose name it is registered in, whose phone activated it,
	and where the SIM/eSIM is now."""
	l = frappe.get_doc(LINE, name)
	holder = (_names([l.holder]).get(l.holder, l.holder) if l.holder_type == "Person" and l.holder
		else team_label(l.team) if l.holder_type == "Team" else _("Store"))
	accounts = account_rows({"line": name})
	return {"number": l.name, "status": l.status, "network": l.network, "sim_type": l.sim_type or "Physical SIM",
		"used_by": holder, "registered_under": l.registered_under or "", "sim_where": sim_where(l),
		"activated_using": sorted({a["activated_using"] for a in accounts if a["activated_using"]}),
		"accounts": accounts}


@frappe.whitelist()
def phone_line_summary(name: str) -> dict:
	"""The Phone Line form's header: anyone who can read the line."""
	frappe.get_doc(LINE, name).check_permission("read")
	return line_summary(name)


def action_label(movement_type: str, doc) -> str:
	"""What the button says: "Install eSIM" / "Remove eSIM" for an eSIM line."""
	if doc.get("sim_type") == "eSIM" and movement_type in ("Insert SIM", "Remove SIM"):
		return _("Install eSIM") if movement_type == "Insert SIM" else _("Remove eSIM")
	return _(movement_type)


def card(item_type: str, name: str, actions=DESK_ACTIONS) -> dict:
	doc = frappe.get_doc(item_type, name)
	out = {"item_type": item_type, "name": name, "status": doc.status, "holder_type": doc.holder_type,
		"holder": doc.holder, "team": doc.team, "team_label": team_label(doc.team)}
	if item_type == ASSET:
		out.update(title=" ".join(x for x in (doc.make, doc.model) if x) or doc.category, category=doc.category,
			location=doc.location, condition=doc.condition, out_overnight=doc.out_overnight, out_overdue=doc.out_overdue,
			serial_no=doc.serial_no, imei_1=doc.imei_1, label=doc.label, ownership=doc.ownership, byod=doc.ownership == BYOD,
			byod_owner=doc.byod_owner_name)
		inside = frappe.get_all(LINE, filters={"in_device": name, "location_kind": "In phone"},
			fields=["name", "in_slot", "status", "network", "sim_type", "holder", "holder_type", "team"],
			order_by="in_slot, name")
		people = _names([s.holder for s in inside])
		for s in inside:
			s["holder_name"] = people.get(s.holder, s.holder) if s.holder else (team_label(s.team) or _("Store"))
		out["sims"] = [s for s in inside if s.in_slot != "eSIM"]
		out["esims"] = [s for s in inside if s.in_slot == "eSIM"]
		out["accounts"] = account_rows({"running_on": name})
	else:
		out.update(title=f"{doc.network or ''} {doc.purpose or ''}".strip(), network=doc.network, purpose=doc.purpose,
			in_device=doc.in_device, in_slot=doc.in_slot, location_kind=doc.location_kind,
			last_top_up=doc.last_top_up, blocked_reason=doc.blocked_reason)
		out["sims"], out["esims"] = [], []
		out["sim_type"] = doc.sim_type or "Physical SIM"
		out["summary"] = line_summary(name)
		out["accounts"] = out["summary"]["accounts"]
	out["holder_name"] = _names([doc.holder]).get(doc.holder, doc.holder) if doc.holder else ""
	out["history"] = frappe.db.sql("""
		select m.name, m.movement_type, m.posting_datetime, m.owner, m.to_user, m.to_team
		from `tabInventory Movement` m join `tabInventory Movement Item` i
			on i.parent = m.name and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and i.item_type = %s and i.item = %s
		order by m.posting_datetime desc, m.creation desc limit 5""", (item_type, name), as_dict=True)
	out["actions"] = [{"type": t, "label": action_label(t, doc), "approval": RULES[t].approval,
		"description": RULES[t].description or "", "fields": dialog_fields(t, doc)}
		for t in actions.get(item_type, ()) if _rule_allows(RULES[t], item_type, doc)]
	return out


def find(code: str) -> tuple[str, str] | None:
	from vertex_inventory.vertex_inventory.doctype.stock_count.stock_count import find_item

	return find_item(code)


# ------------------------------------------------------------------------------ IT Desk


@frappe.whitelist()
def lookup(code: str):
	_staff()
	found = find(code)
	if not found:  # a normal answer, not an error: the page shows it
		return {"not_found": True, "message": _("Nothing matches {0}. Try the tag, label, IMEI, serial number or phone number.")
			.format((code or "").strip())}
	return card(*found)


@frappe.whitelist()
def search(text: str):
	"""Partial matches for the search box (tags, serials, IMEIs, numbers, models)."""
	_staff()
	text = (text or "").strip()
	if len(text) < 2:
		return []
	like = f"%{text}%"
	assets = frappe.get_all(ASSET, or_filters={"name": ["like", like], "label": ["like", like], "serial_no": ["like", like],
		"imei_1": ["like", like], "model": ["like", like]}, fields=["name", "label", "status", "model", "holder"], limit=8)
	lines = frappe.get_all(LINE, or_filters={"name": ["like", like], "number": ["like", like]},
		fields=["name", "status", "network", "holder"], limit=8)
	return [{"item_type": ASSET, "name": a.name, "label": " · ".join(x for x in (a.name, a.label, a.model, _(a.status)) if x)}
		for a in assets] + [
		{"item_type": LINE, "name": l.name, "label": f"{l.name} · {l.network or ''} · {_(l.status)}"} for l in lines]


@frappe.whitelist()
def item_card(item_type: str, name: str):
	_staff()
	if item_type not in (ASSET, LINE):
		frappe.throw(_("Unknown item type."))
	return card(item_type, name)


@frappe.whitelist()
def act(movement_type: str, item_type: str, item: str, values=None):
	"""Make the movement the IT Desk dialog describes: submitted, or a draft sent for approval."""
	_staff()
	if movement_type not in DESK_ACTIONS.get(item_type, ()):
		frappe.throw(_("{0} is not offered on the IT Desk.").format(movement_type))
	values = frappe.parse_json(values) if isinstance(values, str) else (values or {})
	rule = RULES[movement_type]
	if movement_type == "Send to repair":
		from vertex_inventory.vertex_inventory.doctype.repair_job.repair_job import send

		job = frappe.get_doc({"doctype": "Repair Job", "asset": item, "repairer": values.get("repairer"),
			"fault": values.get("fault"), "expected_return": values.get("expected_return_date")}).insert()
		send(job.name)
		return {"movement": frappe.db.get_value("Repair Job", job.name, "send_movement"), "repair_job": job.name,
			"docstatus": 1}
	header = {k: values.get(k) for k in HEADER_FIELDS if values.get(k) not in (None, "")}
	row = {"item_type": item_type, "item": item, **{k: values.get(k) for k in ROW_FIELDS if values.get(k)}}
	doc = frappe.get_doc({"doctype": "Inventory Movement", "movement_type": movement_type, **header, "items": [row]})
	doc.insert()
	if rule.approval:
		approval.request_approval("Inventory Movement", doc.name)
		return {"movement": doc.name, "docstatus": 0, "message": _("Sent for approval.")}
	doc.submit()
	return {"movement": doc.name, "docstatus": 1}


@frappe.whitelist()
def kits():
	_staff()
	return frappe.get_all("Kit Template", fields=["name", "applies_to"], order_by="name")


@frappe.whitelist()
def submit_draft(movement: str | None = None, doctype: str = "Inventory Movement", name: str | None = None):
	"""Submit a draft made on the IT Desk (a kit issue) or an approved draft ("Approved, ready to submit")."""
	_staff()
	if doctype not in approval.APPROVABLE:
		frappe.throw(_("{0} cannot be submitted here.").format(doctype))
	doc = frappe.get_doc(doctype, name or movement)
	doc.check_permission("submit")
	if doc.docstatus != 0:
		frappe.throw(_("{0} is not a draft.").format(doc.name))
	doc.submit()
	return {"movement": doc.name, "docstatus": doc.docstatus}


def approval_details(doc) -> dict:
	"""What an approver needs to see: the items (tag, label, make/model, holder), the reason, who asked and when."""
	items = []
	if doc.doctype == "Inventory Movement":
		for r in doc.items:
			if r.item_type == ASSET:
				a = frappe.db.get_value(ASSET, r.item, ["label", "make", "model", "holder", "category"], as_dict=True) or {}
				items.append({"tag": r.item, "label": a.get("label") or "", "what": " ".join(
					x for x in (a.get("make"), a.get("model")) if x) or a.get("category") or "",
					"holder": _names([a.get("holder")]).get(a.get("holder"), a.get("holder") or "")})
			elif r.item_type == LINE:
				l = frappe.db.get_value(LINE, r.item, ["network", "holder"], as_dict=True) or {}
				items.append({"tag": r.item, "label": "", "what": l.get("network") or "",
					"holder": _names([l.get("holder")]).get(l.get("holder"), l.get("holder") or "")})
			else:
				items.append({"tag": r.item, "label": "", "what": _("{0} × {1}").format(r.qty, r.item), "holder": ""})
	reason = doc.get("reason") or doc.get("description") or doc.get("notes") or doc.get("remarks") or ""
	return {"items": items, "reason": frappe.utils.strip_html(reason or ""),
		"owner_name": frappe.utils.get_fullname(doc.owner), "created": doc.creation}


def waiting_approvals(user: str | None = None) -> list[dict]:
	"""Drafts that need approval and have none yet, across every approvable record."""
	user = user or frappe.session.user
	out = []
	for doctype in approval.APPROVABLE:
		filters = {"docstatus": 0, "approved_by": ["is", "not set"]}
		if doctype == "Inventory Movement":
			from vertex_inventory.movement_rules import APPROVAL_TYPES

			filters["movement_type"] = ["in", APPROVAL_TYPES]
		for name in frappe.get_all(doctype, filters=filters, pluck="name", order_by="creation", limit=100):
			doc = frappe.get_doc(doctype, name)
			if not doc.needs_approval():
				continue
			out.append({"doctype": doctype, "name": name, "label": doc.approval_label(), "owner": doc.owner,
				"created": doc.creation, "own": doc.owner == user, **approval_details(doc),
				"can_approve": approval.can_approve(user) and (doc.owner != user or has_any_role(user, MANAGER))})
	return out


def approved_drafts(user: str | None = None) -> list[dict]:
	"""Approved drafts nobody has submitted yet: the IT Desk's "Approved, ready to submit"."""
	out = []
	for doctype in approval.APPROVABLE:
		for name in frappe.get_all(doctype, filters={"docstatus": 0, "approved_by": ["is", "set"]}, pluck="name",
				order_by="approved_at", limit=50):
			doc = frappe.get_doc(doctype, name)
			if not doc.has_permission("submit"):
				continue
			out.append({"doctype": doctype, "name": name, "label": doc.approval_label(),
				"approved_by": frappe.utils.get_fullname(doc.approved_by), "approved_at": doc.approved_at,
				**approval_details(doc)})
	return out


@frappe.whitelist()
def desk_panels():
	_staff()
	free = frappe.db.sql("""select category, count(*) as qty from `tabInventory Asset`
		where status = 'In store' and ownership != %s group by category order by category""", BYOD, as_dict=True)
	bulk = frappe.db.sql("""select b.name as category, coalesce(sum(s.qty), 0) as qty, b.unit, b.reorder_level
		from `tabBulk Item` b left join `tabBulk Item Stock` s on s.parent = b.name
		group by b.name order by b.name""", as_dict=True)
	from vertex_inventory.vertex_inventory.doctype.repair_job.repair_job import overdue_jobs

	todos = {
		"unacknowledged": frappe.get_all("Inventory Movement", filters={"docstatus": 1, "movement_type": ["in",
			NOTIFY_TYPES], "to_holder_type": "Person", "acknowledged_by": ["is", "not set"]},
			fields=["name", "movement_type", "to_user", "posting_datetime"], order_by="posting_datetime", limit=20),
		"overdue_takeouts": frappe.get_all(ASSET, filters={"out_overdue": 1}, fields=["name", "holder", "out_since"],
			limit=20),
		"overdue_repairs": [frappe.db.get_value("Repair Job", j, ["name", "asset", "repairer", "expected_return"],
			as_dict=True) for j in overdue_jobs()[:20]],
		"needs_check": frappe.get_all(ASSET, filters={"status": "Needs check"}, fields=["name", "category"], limit=20),
		"approvals": waiting_approvals()[:20],
		"approved": approved_drafts()[:20],
		"open_counts": frappe.get_all("Stock Count", filters={"docstatus": 0}, fields=["name", "count_type", "team"],
			limit=20),
		"it_todos": frappe.get_all("ToDo", filters={"role": weekly.CLERK_ROLE, "status": "Open"},
			fields=["name", "description", "reference_type", "reference_name"], order_by="creation desc", limit=20),
	}
	people = _names([m.to_user for m in todos["unacknowledged"]] + [a.holder for a in todos["overdue_takeouts"]])
	for m in todos["unacknowledged"]:
		m["to_user_name"] = people.get(m.to_user, m.to_user)
	for a in todos["overdue_takeouts"]:
		a["holder_name"] = people.get(a.holder, a.holder or "")
	return {"free": free, "bulk": bulk, "todos": todos}


# ------------------------------------------------------------------------------ My Items


@frappe.whitelist()
def my_items():
	user = frappe.session.user
	_need(user != "Guest", _("Please log in."))
	items = []
	for doctype, dead in ((ASSET, ASSET_DEAD), (LINE, LINE_DEAD)):
		for name in frappe.get_all(doctype, filters={"holder": user, "holder_type": "Person",
				"status": ["not in", dead]}, pluck="name", order_by="name"):
			c = card(doctype, name, actions={})
			doc = frappe.get_doc(doctype, name)
			c["actions"] = [t for t in SELF_SERVICE_TYPES if item_types_of(t) == doctype
				and _rule_allows(RULES[t], doctype, doc)]
			c.pop("history", None)
			items.append(c)
	acks = frappe.get_all("Inventory Movement", filters={"docstatus": 1, "movement_type": ["in", NOTIFY_TYPES],
		"to_user": user, "to_holder_type": "Person", "acknowledged_by": ["is", "not set"]},
		fields=["name", "movement_type", "posting_datetime", "owner"], order_by="posting_datetime")
	for a in acks:
		a["items"] = frappe.get_all("Inventory Movement Item", filters={"parent": a.name,
			"parenttype": "Inventory Movement"}, pluck="item", order_by="idx")
	check = None
	if name := frappe.db.get_value("Weekly Check", {"holder": user, "docstatus": 0}, "name", order_by="week_start desc"):
		doc = frappe.get_doc("Weekly Check", name)
		check = {"name": doc.name, "week_start": doc.week_start, "status": doc.status,
			"photo_required": weekly.settings().check_mode != "IT scan",
			"rows": [{"item_type": r.item_type, "item": r.item} for r in doc.rows]}
	return {"items": items, "acks": acks, "check": check}


def item_types_of(movement_type: str) -> str:
	from vertex_inventory.movement_rules import item_types

	return item_types(RULES[movement_type])[0]


def _held_by_me(item_type: str, item: str):
	if item_type not in (ASSET, LINE) or frappe.db.get_value(item_type, item, "holder") != frappe.session.user:
		frappe.throw(_("{0} is not held by you.").format(item), frappe.PermissionError)


@frappe.whitelist()
def self_service(movement_type: str, item_type: str, item: str, reason: str | None = None):
	"""Take out / Report lost / Report line lost by the holder, with their own permissions."""
	_held_by_me(item_type, item)
	if movement_type not in SELF_SERVICE_TYPES or item_types_of(movement_type) != item_type:
		frappe.throw(_("You can only take out or report lost your own items."), frappe.PermissionError)
	doc = frappe.get_doc({"doctype": "Inventory Movement", "movement_type": movement_type, "reason": reason,
		"items": [{"item_type": item_type, "item": item}]})
	doc.insert()
	doc.submit()
	return {"movement": doc.name}


@frappe.whitelist()
def report_problem(item_type: str, item: str, note: str):
	_held_by_me(item_type, item)
	if not (note or "").strip():
		frappe.throw(_("Say what the problem is."))
	weekly.it_todo(_("{0} reports a problem with {1}: {2}").format(frappe.session.user, item, note.strip()),
		item_type, item)
	return {"ok": True}


# ------------------------------------------------------------------------------ Team Kit


def _kit_lines(kit: str | None) -> dict:
	if not kit or not frappe.db.exists("Kit Template", kit):
		return {}
	return {l.category: cint(l.qty) for l in frappe.get_doc("Kit Template", kit).lines}


@frappe.whitelist()
def team_kit(team: str | None = None):
	user = frappe.session.user
	mine = lead_team(user)
	if is_staff(user) or has_any_role(user, APPROVER):
		team = team or mine
	else:
		_need(bool(mine) and (not team or team == mine), _("Only a team lead sees their team's kit."))
		team = mine
	if not team:
		return {"team": None, "teams": frappe.get_all("Team", filters={"active": 1}, pluck="name", order_by="name")}
	rows = kit_rows(team)
	names = {r["user"]: r["name"] for r in rows}
	week = weekly.check_week(now_datetime())
	checks = frappe.get_all("Weekly Check", filters={"team": team, "week_start": week},
		fields=["name", "holder", "status", "docstatus", "lead_verified_by", "submitted_at"], order_by="holder")
	can_verify = frappe.db.get_value("Team", team, "team_lead") == user
	for c in checks:
		c["holder_name"] = names.get(c.holder) or _names([c.holder]).get(c.holder, c.holder)
		c["can_verify"] = can_verify and c.docstatus == 1 and not c.lead_verified_by and c.holder != user
	check_day = weekly.at(week, weekly.settings().weekly_check_day or "Friday", "00:00:00").date()
	return {"team": team, "label": team_label(team), "week_start": week, "check_day": check_day, "members": rows,
		"checks": checks}


def kit_rows(team: str) -> list[dict]:
	"""Each member of `team` (and its lead and IT partner): their kit, what they hold, the gaps."""
	from vertex_outreach.vertex_outreach.doctype.team.team import members, pair

	s = weekly.settings()
	leads = set(pair(team))
	people = members(team)
	for lead in leads:
		if lead not in people:
			people.append(lead)
	names = _names(people)
	rows = []
	for person in people:
		kit = s.get("lead_kit") if person in leads else s.get("member_kit")
		want = _kit_lines(kit)
		held = dict(frappe.db.sql("""select category, count(*) from `tabInventory Asset`
			where holder = %s and holder_type = 'Person' and status not in %s and ownership != %s group by category""",
			(person, ASSET_DEAD, BYOD)))
		lines = frappe.db.count(LINE, {"holder": person, "holder_type": "Person", "status": ["not in", LINE_DEAD]})
		gaps = {c: q - cint(held.get(c)) for c, q in want.items() if cint(held.get(c)) < q}
		rows.append({"user": person, "name": names.get(person, person), "kit": kit, "want": want,
			"held": {k: cint(v) for k, v in held.items()}, "lines": lines, "gaps": gaps})
	return rows


# ------------------------------------------------------------------------------ Overview


def missing_rates() -> list[dict]:
	"""Months with an expense or purchase in a foreign currency (GBP…) but no exchange rate for it."""
	rows = frappe.db.sql("""
		select currency, date_format(day, '%%Y-%%m-01') as month, count(*) as records from (
			select currency, expense_date as day from `tabEquipment Expense` where docstatus < 2
			union all select currency, purchase_date as day from `tabEquipment Purchase` where docstatus < 2
		) x where currency is not null and currency != 'UGX' and day is not null
		group by currency, month order by month, currency""", as_dict=True)
	return [r for r in rows if not frappe.db.exists("Inventory Exchange Rate", {"currency": r.currency,
		"month": r.month})]


def _what(a) -> str:
	return " · ".join(x for x in (a.get("label"), " ".join(y for y in (a.get("make"), a.get("model")) if y)) if x)


def missing_now() -> list[dict]:
	"""What cannot be accounted for right now: lost or stolen, "Not with me" (or not answered in a missed
	check) in each holder's latest weekly check, and take-outs that were not brought back."""
	out, seen = [], set()

	def add(item_type, name, why, holder=None, what=""):
		if (item_type, name) not in seen:
			seen.add((item_type, name))
			out.append({"item_type": item_type, "name": name, "why": why, "holder": holder, "what": what})

	for a in frappe.get_all(ASSET, filters={"status": "Lost or stolen"},
			fields=["name", "label", "make", "model", "holder"], order_by="modified desc"):
		add(ASSET, a.name, _("Lost or stolen"), a.holder, _what(a))
	for l in frappe.get_all(LINE, filters={"status": "Lost"}, fields=["name", "holder", "network"],
			order_by="modified desc"):
		add(LINE, l.name, _("Line lost"), l.holder, l.network or "")
	latest = frappe.db.sql("""select c.name, c.holder, c.status, c.week_start from `tabWeekly Check` c
		join (select holder, max(week_start) as week_start from `tabWeekly Check` group by holder) x
		on x.holder = c.holder and x.week_start = c.week_start""", as_dict=True)
	for c in latest:
		rows = frappe.get_all("Weekly Check Row", filters={"parent": c.name, "parenttype": "Weekly Check"},
			fields=["item_type", "item", "answer"])
		for r in rows:
			if r.answer == "Not with me":
				why = _("Not with the holder in the weekly check of {0}").format(frappe.format(c.week_start, "Date"))
			elif c.status == "Missed" and not r.answer:
				why = _("Unverified: weekly check of {0} missed").format(frappe.format(c.week_start, "Date"))
			else:
				continue
			if frappe.db.get_value(r.item_type, r.item, "holder") == c.holder:  # still recorded with them
				add(r.item_type, r.item, why, c.holder)
	for a in frappe.get_all(ASSET, filters={"out_overdue": 1}, fields=["name", "label", "make", "model", "holder",
			"out_since"]):
		add(ASSET, a.name, _("Take-out overdue (out since {0})").format(frappe.format(a.out_since, "Datetime")),
			a.holder, _what(a))
	people = _names([o["holder"] for o in out])
	for o in out:
		o["holder_name"] = people.get(o["holder"], o["holder"]) if o["holder"] else _("Store")
	return out


def phone_categories() -> set[str]:
	"""Categories whose devices take SIMs (default_sim_slots set), so no category name is assumed."""
	return set(frappe.get_all("Inventory Category", filters={"default_sim_slots": [">", 0]}, pluck="name"))


def laptop_categories() -> set[str]:
	return set(frappe.get_all("Inventory Category", or_filters={"name": ["like", "%laptop%"],
		"parent_inventory_category": ["like", "%laptop%"]}, pluck="name"))


def people_rows(missing: list[dict] | None = None) -> list[dict]:
	"""One row per person holding something (or in an active team): phones against their kit, laptops,
	other items, lines held / blocked / at risk, lost or written off, last weekly check, what is missing."""
	from vertex_outreach.vertex_outreach.doctype.team.team import pair, team_of_user

	phones_c, laptops_c = phone_categories(), laptop_categories()
	s = weekly.settings()
	assets = frappe.get_all(ASSET, filters={"holder_type": "Person", "holder": ["is", "set"],
		"status": ["not in", ASSET_DEAD], "ownership": ["!=", BYOD]}, fields=["holder", "category"])
	lines = frappe.get_all(LINE, filters={"holder_type": "Person", "holder": ["is", "set"],
		"status": ["not in", ("Retired",)]}, fields=["holder", "status"])
	people = {a.holder for a in assets} | {l.holder for l in lines}
	for team in frappe.get_all("Team", filters={"active": 1}, pluck="name"):
		from vertex_outreach.vertex_outreach.doctype.team.team import members

		people |= set(members(team)) | set(p for p in pair(team) if p)
	people = {p for p in people if frappe.db.get_value("User", p, "enabled")}
	lost = dict(frappe.db.sql("""select json_unquote(json_extract(i.before_state, '$.holder')) as holder,
		count(distinct i.item) from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and m.movement_type in ('Report lost', 'Report line lost') group by holder"""))
	missing = missing if missing is not None else missing_now()
	names = _names(people)
	rows = []
	for person in people:
		team = team_of_user(person)
		kit = (s.get("lead_kit") if team and person in pair(team) else s.get("member_kit")) if team else None
		want = _kit_lines(kit)
		mine = [a for a in assets if a.holder == person]
		my_lines = [l for l in lines if l.holder == person]
		phones = sum(a.category in phones_c for a in mine)
		check = frappe.db.get_value("Weekly Check", {"holder": person}, ["status", "week_start"], as_dict=True,
			order_by="week_start desc")
		rows.append({
			"user": person, "name": names.get(person, person), "team": team_label(team),
			"phones": phones, "phones_kit": sum(q for c, q in want.items() if c in phones_c),
			"laptops": sum(a.category in laptops_c for a in mine),
			"other": sum(a.category not in phones_c | laptops_c for a in mine),
			"lines": sum(l.status not in LINE_DEAD for l in my_lines),
			"blocked": sum(l.status == "Blocked" for l in my_lines),
			"at_risk": sum(l.status == "At risk" for l in my_lines),
			"lost": cint(lost.get(person)),
			"check": check.status if check else "", "check_week": check.week_start if check else None,
			"missing": [m["name"] for m in missing if m["holder"] == person],
		})
	rows.sort(key=lambda r: (not r["missing"], (r["team"] or "~").lower(), r["name"].lower()))
	return rows


@frappe.whitelist()
def person_items(user: str):
	"""Everything `user` holds, for the Overview's People table."""
	me = frappe.session.user
	_need(me == "Administrator" or has_any_role(me, MANAGER, APPROVER),
		_("Only an Inventory Manager or Approver sees the overview."))
	out = []
	for doctype, fields in ((ASSET, ["name", "label", "make", "model", "category", "status"]),
			(LINE, ["name", "network", "sim_type", "status", "in_device"])):
		for d in frappe.get_all(doctype, filters={"holder": user, "holder_type": "Person"}, fields=fields,
				order_by="name"):
			what = _what(d) or d.get("category") if doctype == ASSET else " · ".join(
				x for x in (d.network, d.sim_type, d.in_device and _("in {0}").format(d.in_device)) if x)
			out.append({"item_type": doctype, "name": d.name, "what": what or "", "status": d.status})
	missing = {m["name"]: m["why"] for m in missing_now() if m["holder"] == user}
	for o in out:
		o["missing"] = missing.get(o["name"], "")
	return {"user": user, "name": frappe.utils.get_fullname(user), "items": out}


@frappe.whitelist()
def overview():
	user = frappe.session.user
	_need(user == "Administrator" or has_any_role(user, MANAGER, APPROVER),
		_("Only an Inventory Manager or Approver sees the overview."))
	month = get_first_day(now_datetime().date())
	assets = dict(frappe.db.sql("select status, count(*) from `tabInventory Asset` where ownership != %s group by status",
		BYOD))
	lines = dict(frappe.db.sql("select status, count(*) from `tabPhone Line` group by status"))
	by_category = frappe.db.sql("""select category, count(*) as total,
		sum(status = 'In store') as in_store, sum(status = 'Issued') as issued
		from `tabInventory Asset` where status not in %s and ownership != %s group by category order by category""",
		(ASSET_DEAD, BYOD), as_dict=True)
	value = flt(frappe.db.sql("select sum(total_cost_ugx) from `tabInventory Asset` where status not in %s "
		"and ownership != %s", (ASSET_DEAD, BYOD))[0][0])

	def moved(types):
		return cint(frappe.db.sql("""select count(*) from `tabInventory Movement Item` i
			join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
			where m.docstatus = 1 and m.movement_type in %s and m.posting_datetime >= %s""", (types, month))[0][0])

	written_off = cint(frappe.db.sql("""select sum(i.qty) from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and m.movement_type = 'Write off stock' and m.posting_datetime >= %s""", month)[0][0])
	teams = []
	week = weekly.check_week(now_datetime())
	for team in frappe.get_all("Team", filters={"active": 1}, pluck="name", order_by="name"):
		checks = frappe.get_all("Weekly Check", filters={"team": team, "week_start": week}, pluck="status")
		teams.append({"team": team, "label": team_label(team),
			"assets": frappe.db.count(ASSET, {"team": team, "status": ["not in", ASSET_DEAD], "ownership": ["!=", BYOD]}),
			"lines": frappe.db.count(LINE, {"team": team, "status": ["not in", LINE_DEAD]}),
			"blocked": frappe.db.count(LINE, {"team": team, "status": ["in", ("Blocked", "At risk")]}),
			"checks_done": sum(s in ("Confirmed", "Has issues", "Submitted late") for s in checks),
			"checks_missed": checks.count("Missed"), "checks_total": len(checks)})
	return {"assets": assets, "lines": lines, "by_category": by_category, "active_value_ugx": value,
		"lost_this_month": moved(("Report lost", "Report line lost")),
		"retired_this_month": moved(("Retire", "Retire line")), "written_off_this_month": written_off,
		"lines_blocked": cint(lines.get("Blocked")), "lines_at_risk": cint(lines.get("At risk")),
		"teams": teams, "approvals": waiting_approvals(user), "month": month, "missing_rates": missing_rates(),
		"missing": (missing := missing_now()), "people": people_rows(missing)}


@frappe.whitelist()
def approvals():
	user = frappe.session.user
	_need(user == "Administrator" or approval.can_approve(user), _("Only an Inventory Approver or Manager approves."))
	return waiting_approvals(user)
