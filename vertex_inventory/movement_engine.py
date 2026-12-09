# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Applies an Inventory Movement to its items, and undoes it.

Everything happens inside the submit (or cancel) transaction: each item row is locked with
SELECT … FOR UPDATE, its state is read after the lock, the movement's rule (movement_rules.RULES)
is checked against that state, and the change is saved with frappe.flags.inventory_movement set
only for the duration of that save. Each row keeps before_state / after_state; cancel puts
before_state back only while the item still matches after_state."""

import json
from contextlib import contextmanager

import frappe
from frappe import _
from frappe.utils import cint, cstr, get_datetime, getdate, now_datetime, today

from vertex_inventory import approval
from vertex_inventory.custody import FLAG, RECEIVE_FLAG, SYSTEM_FLAG
from vertex_inventory.movement_rules import (
	ASSET, BULK, BYOD, BYOD_ASSET_MOVEMENTS, CLEAR, LINE, LINE_DEAD, LINE_WITH_PHONE_RULE, LOST_SIM_RULE, OFFICE,
	REMOVE_SIM_RULE, REQUIRED, RULES, SIMS_REMOVED, SIMS_WITH_PHONE, STATE_FIELDS, STORE, TO, Rule,
)
from vertex_inventory.permissions import CLERK, MANAGER
from vertex_outreach.vertex_outreach.doctype.team.team import team_of_user

LATER = "A later movement changed this item. Cancel that one first."
DEAD_DEVICE = ("Lost or stolen", "Retired", "In repair")


class MovementError(frappe.ValidationError):
	pass


# ----------------------------------------------------------------------------------- helpers


@contextmanager
def movement_flag():
	frappe.flags[FLAG] = True
	try:
		yield
	finally:
		frappe.flags[FLAG] = False


def has_any_role(user: str, *roles: str) -> bool:
	return user == "Administrator" or not set(roles).isdisjoint(frappe.get_roles(user))


def is_staff(user: str | None = None) -> bool:
	"""May create and submit any movement."""
	return has_any_role(user or frappe.session.user, MANAGER, CLERK)


def fail(msg: str, exc=MovementError, title: str | None = None):
	frappe.throw(msg, exc, title=title or _("Movement refused"))


def label(row) -> str:
	return _("Row {0} ({1})").format(row.idx, row.item)


def json_value(fieldtype: str, value):
	if fieldtype == "Check":
		return cint(value)
	if value in (None, ""):
		return None
	if fieldtype == "Date":
		return str(getdate(value))
	if fieldtype == "Datetime":
		return str(get_datetime(value))
	if fieldtype == "Int":
		return cint(value)
	return cstr(value)


def snapshot(doctype: str, name: str, lock: bool = True) -> dict:
	"""The item's custody fields, read (and locked) from the database."""
	fields = STATE_FIELDS[doctype]
	row = frappe.db.get_value(doctype, name, list(fields), as_dict=True, for_update=lock)
	if not row:
		fail(_("{0} {1} does not exist.").format(_(doctype), name))
	meta = frappe.get_meta(doctype)
	return {f: json_value(meta.get_field(f).fieldtype, row.get(f)) for f in fields}


def stock_snapshot(item: str, locations, lock: bool = True) -> dict:
	"""Quantities of a bulk item at `locations`, with the item locked."""
	if lock and not frappe.db.sql("select name from `tabBulk Item` where name = %s for update", item):
		fail(_("Bulk Item {0} does not exist.").format(item))
	have = dict(frappe.db.sql(
		"""select location, sum(qty) from `tabBulk Item Stock`
		where parent = %s and parenttype = 'Bulk Item' group by location""", item))
	return {"qty": {loc: cint(have.get(loc)) for loc in sorted({loc for loc in locations if loc})}}


def save_record(doctype: str, name: str, values: dict):
	doc = frappe.get_doc(doctype, name)
	doc.update(values)
	with movement_flag():
		doc.save(ignore_permissions=True)


def save_stock(item: str, quantities: dict):
	doc = frappe.get_doc(BULK, item)
	for location, qty in quantities.items():
		rows = [r for r in doc.stock if r.location == location]
		if rows:
			rows[0].qty = qty
			for extra in rows[1:]:
				doc.remove(extra)
		else:
			doc.append("stock", {"location": location, "qty": qty})
	with movement_flag():
		doc.save(ignore_permissions=True)


def lock_items(mov):
	"""Lock every item (and SIM target device) the movement touches, in a fixed order."""
	keys = {(row.item_type, row.item) for row in mov.items if row.item_type and row.item}
	keys |= {(ASSET, row.device) for row in mov.items if row.device}
	for doctype, name in sorted(keys):
		frappe.db.sql(f"select name from `tab{doctype}` where name = %s for update", name)


def outstanding(user: str, item: str | None = None, exclude: str | None = None) -> dict[str, int]:
	"""Bulk quantities `user` holds: submitted Issue stock minus Return stock, per item."""
	conditions, values = ["m.to_user = %(user)s"], {"user": user}
	if item:
		conditions.append("i.item = %(item)s")
		values["item"] = item
	if exclude:
		conditions.append("m.name != %(exclude)s")
		values["exclude"] = exclude
	rows = frappe.db.sql(f"""
		select i.item, sum(case when m.movement_type = 'Issue stock' then i.qty else -i.qty end)
		from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and m.movement_type in ('Issue stock', 'Return stock')
			and {' and '.join(conditions)}
		group by i.item""", values)
	return {name: cint(qty) for name, qty in rows if cint(qty) > 0}


# ------------------------------------------------------------------------------- the header


def check_header(mov, rule: Rule):
	for fieldname in rule.needs:
		if not mov.get(fieldname):
			fail(_("{0} needs {1}.").format(_(mov.movement_type), _(mov.meta.get_label(fieldname))))
	if rule.custody == TO:
		if mov.to_holder_type == "Person" and not mov.to_user:
			fail(_("Choose the person it goes to."))
		elif mov.to_holder_type == "Team" and not mov.to_team:
			fail(_("Choose the team it goes to."))
		elif mov.to_holder_type not in ("Person", "Team"):
			fail(_("{0} goes to a Person or a Team: set To holder type.").format(_(mov.movement_type)))
	if rule.location == REQUIRED and not mov.to_location:
		fail(_("{0} needs the location it goes to.").format(_(mov.movement_type)))
	if rule.purchase_only and not (mov.purchase and frappe.flags.get(RECEIVE_FLAG)):
		fail(_("{0} is made only by an Equipment Purchase.").format(_(mov.movement_type)))
	if rule.system_only and not frappe.flags.get(SYSTEM_FLAG):
		fail(_("{0} is made only by the system.").format(_(mov.movement_type)))
	if rule.person and not mov.to_user:
		fail(_("{0} needs the person (To user).").format(_(mov.movement_type)))
	if rule.approval:
		approval.check(mov)


def custody_to(mov) -> dict:
	if mov.to_holder_type == "Person":
		return {"holder_type": "Person", "holder": mov.to_user, "team": team_of_user(mov.to_user)}
	return {"holder_type": "Team", "holder": None, "team": mov.to_team}


def holder_text(state: dict) -> str:
	return state.get("holder") or state.get("team") or _("the store")


# ---------------------------------------------------------------------------- named checks


def _condition_given(ctx):
	if not ctx.row.condition:
		fail(_("{0}: give the condition it comes back in.").format(label(ctx.row)))


def _not_out(ctx):
	if ctx.before["out_overnight"]:
		fail(_("{0} is out overnight since {1}; check it in first.").format(label(ctx.row), ctx.before["out_since"]))


def _is_out(ctx):
	if not ctx.before["out_overnight"]:
		fail(_("{0} is not out overnight.").format(label(ctx.row)))


def _new_holder(ctx):
	target = custody_to(ctx.mov)
	same = (ctx.before["holder_type"] == target["holder_type"] and ctx.before["holder"] == target["holder"]
		and (target["holder_type"] == "Person" or ctx.before["team"] == target["team"]))
	if same:
		fail(_("{0} is already held by {1}.").format(label(ctx.row), holder_text(ctx.before)))


def _no_sims_inside(ctx):
	if sims := frappe.get_all(LINE, filters={"in_device": ctx.row.item}, pluck="name", order_by="name"):
		fail(_("{0} still has SIMs inside ({1}). Remove the SIMs first.").format(label(ctx.row), ", ".join(sims)))


def _data_wiped(ctx):
	if ctx.before["status"] == "Lost or stolen" or ctx.mov.data_wiped:
		return
	category = frappe.db.get_value(ASSET, ctx.row.item, "category")
	if frappe.db.get_value("Inventory Category", category, "requires_data_wipe"):
		fail(_("{0}: tick Data wiped before retiring a {1}.").format(label(ctx.row), category))


def _loose(ctx):
	if ctx.before["location_kind"] == "In phone":
		fail(_("{0} is still in {1}; remove the SIM first.").format(label(ctx.row), ctx.before["in_device"]))


def _in_phone(ctx):
	if ctx.before["location_kind"] != "In phone":
		fail(_("{0} is not in a phone.").format(label(ctx.row)))


def _slot_free(ctx):
	row = ctx.row
	if not (row.device and row.slot):
		fail(_("{0}: choose the device and the slot.").format(label(row)))
	device = frappe.db.get_value(ASSET, row.device, ["status", "sim_slots", "has_esim", "ownership", "byod_owner_name"],
		as_dict=True, for_update=True)
	if not device:
		fail(_("Device {0} does not exist.").format(row.device))
	if device.ownership == BYOD and row.slot != "eSIM":
		fail(_("{0}: {1} is {2}'s own phone (BYOD); only an eSIM can be installed on it.").format(
			label(row), row.device, device.byod_owner_name or _("a person")))
	if device.status in DEAD_DEVICE:
		fail(_("{0}: {1} is {2}; a SIM cannot go into it.").format(label(row), row.device, device.status))
	esim = frappe.db.get_value(LINE, row.item, "sim_type") == "eSIM"
	if esim and row.slot != "eSIM":
		fail(_("{0} is an eSIM: install it in the eSIM slot.").format(label(row)))
	if not esim and row.slot == "eSIM":
		fail(_("{0} is a physical SIM: put it in Slot 1 or Slot 2.").format(label(row)))
	exists = {"Slot 1": cint(device.sim_slots) >= 1, "Slot 2": cint(device.sim_slots) >= 2, "eSIM": cint(device.has_esim)}
	if not exists.get(row.slot):
		fail(_("{0}: {1} has no {2}.").format(label(row), row.device, row.slot))
	# Slot 1 and Slot 2 hold one SIM each; a phone can hold any number of eSIMs
	if row.slot != "eSIM" and (taken := frappe.db.get_value(LINE, {"in_device": row.device, "in_slot": row.slot,
			"name": ["!=", row.item]})):
		fail(_("{0}: {1} of {2} already holds {3}.").format(label(row), row.slot, row.device, taken))


def held_sims(device: str) -> list:
	"""Live lines inside `device` that a person or team holds."""
	return frappe.get_all(LINE, filters={"in_device": device, "location_kind": "In phone",
		"holder_type": ["in", ("Person", "Team")], "status": ["not in", LINE_DEAD]},
		fields=["name", "holder", "team", "holder_type"], order_by="name")


def _sims_decided(ctx):
	"""A returned phone may not take a person's line into the store unless that was chosen."""
	if ctx.mov.sims_on_return:
		return
	if held := held_sims(ctx.row.item):
		fail(_("{0} still has {1} inside, held by {2}. Choose whether the SIMs go to the store with the phone "
			"or are removed and stay with their holder.").format(label(ctx.row), ", ".join(h.name for h in held),
			", ".join(sorted({frappe.utils.get_fullname(h.holder) if h.holder else h.team for h in held}))),
			title=_("SIMs inside"))


def _never_moved(ctx):
	moved = frappe.db.sql("""
		select m.name from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and i.item_type = %s and i.item = %s and m.name != %s limit 1""",
		(ctx.row.item_type, ctx.row.item, ctx.mov.name))
	if moved:
		fail(_("{0} has already moved ({1}); only new items are received.").format(label(ctx.row), moved[0][0]))


CHECKS = {
	"condition_given": _condition_given, "not_out": _not_out, "is_out": _is_out, "new_holder": _new_holder,
	"no_sims_inside": _no_sims_inside, "data_wiped": _data_wiped, "loose": _loose, "in_phone": _in_phone,
	"slot_free": _slot_free, "never_moved": _never_moved, "sims_decided": _sims_decided,
}

# --------------------------------------------------------------------------- named effects


def _condition(ctx):
	if ctx.row.condition:
		ctx.changes["condition"] = ctx.row.condition


def _return_status(ctx):
	if ctx.row.condition == "Damaged":
		ctx.changes["status"] = "Needs check"


def _clear_out(ctx):
	ctx.changes.update(out_overnight=0, out_since=None, out_overdue=0)


def _take_out(ctx):
	ctx.changes.update(out_overnight=1, out_since=now_datetime(), out_overdue=0)


def _insert_sim(ctx):
	ctx.changes.update(location_kind="In phone", in_device=ctx.row.device, in_slot=ctx.row.slot)


def _remove_sim(ctx):
	ctx.changes.update(location_kind="Loose", in_device=None, in_slot=None)


def _checked_working(ctx):
	ctx.changes["last_checked_working"] = today()


def _unblock(ctx):
	ctx.changes.update(blocked_on=None, blocked_reason=None)


def _block(ctx):
	# the day it was blocked = the movement's posting date (today unless back-dated, e.g. on count day)
	ctx.changes.update(blocked_on=getdate(ctx.mov.posting_datetime) if ctx.mov.posting_datetime else today(),
		blocked_reason=ctx.mov.reason)


def _lose_sims(ctx):
	"""After the phone is saved: every live SIM inside it is lost too, as rows of this movement."""
	def lose():
		for line in frappe.get_all(LINE, filters={"in_device": ctx.row.item, "status": ["not in", LINE_DEAD]},
				pluck="name", order_by="name"):
			row = ctx.mov.append("items", {"item_type": LINE, "item": line, "auto_added": 1})
			row.db_insert()
			submit_record(ctx.mov, RULES[LOST_SIM_RULE], row, LOST_SIM_RULE, holder_check=False)

	ctx.after.append(lose)


def _return_sims(ctx):
	"""After the phone is saved: its SIMs go to the store inside it, or come out and stay with their holder."""
	choice = ctx.mov.sims_on_return

	def apply():
		if choice == SIMS_REMOVED:
			lines = frappe.get_all(LINE, filters={"in_device": ctx.row.item, "location_kind": "In phone"},
				pluck="name", order_by="name")
			rule, movement_type = RULES[REMOVE_SIM_RULE], REMOVE_SIM_RULE
		elif choice == SIMS_WITH_PHONE:
			lines = [h.name for h in held_sims(ctx.row.item)]
			rule, movement_type = LINE_WITH_PHONE_RULE, _("Return with phone")
		else:
			return
		for line in lines:
			if any(r.item == line for r in ctx.mov.items):
				continue
			row = ctx.mov.append("items", {"item_type": LINE, "item": line, "auto_added": 1})
			row.db_insert()
			submit_record(ctx.mov, rule, row, movement_type, holder_check=False)

	ctx.after.append(apply)


def _status_before_at_risk(ctx):
	"""The status the line had before its latest Mark at risk."""
	row = frappe.db.sql("""
		select i.before_state from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where m.docstatus = 1 and m.movement_type = 'Mark at risk' and i.item_type = %s and i.item = %s
		order by m.posting_datetime desc, m.creation desc limit 1""", (LINE, ctx.row.item))
	ctx.changes["status"] = (json.loads(row[0][0]).get("status") if row and row[0][0] else None) or "Active"


EFFECTS = {
	"condition": _condition, "return_status": _return_status, "clear_out": _clear_out, "take_out": _take_out,
	"check_in": _clear_out, "insert_sim": _insert_sim, "remove_sim": _remove_sim,
	"checked_working": _checked_working, "unblock": _unblock, "block": _block, "lose_sims": _lose_sims,
	"status_before_at_risk": _status_before_at_risk, "return_sims": _return_sims,
}

# ---------------------------------------------------------------------------------- submit


def submit(mov):
	rule = RULES[mov.movement_type]
	check_header(mov, rule)
	lock_items(mov)
	holder_check = not is_staff()
	returned: dict[str, int] = {}
	for row in list(mov.items):
		if row.item_type == BULK:
			submit_stock(mov, rule, row, returned)
		else:
			submit_record(mov, rule, row, mov.movement_type, holder_check)


def check_byod(row, movement_type: str):
	if row.item_type != ASSET or movement_type in BYOD_ASSET_MOVEMENTS:
		return
	owner = frappe.db.get_value(ASSET, row.item, ["ownership", "byod_owner_name"], as_dict=True)
	if owner and owner.ownership == BYOD:
		fail(_("{0} is {1}'s own phone (BYOD), not company stock, so {2} is not possible. "
			"Only company eSIMs can be installed on it or removed from it.").format(
			row.item, owner.byod_owner_name or _("a person"), _(movement_type)), title=_("Personal phone"))


def submit_record(mov, rule: Rule, row, movement_type: str, holder_check: bool):
	check_byod(row, movement_type)
	before = snapshot(row.item_type, row.item)
	if holder_check and before["holder"] != frappe.session.user:
		fail(_("{0} is not held by you.").format(label(row)), frappe.PermissionError)
	status = before["status"]
	if rule.from_status and status not in rule.from_status:
		fail(_("{0} is {1}. {2} needs it to be {3}.").format(
			label(row), status, _(movement_type), _(" or ").join(rule.from_status)))
	if status in rule.not_from:
		fail(_("{0} is {1}; {2} is not possible.").format(label(row), status, _(movement_type)))
	if rule.held is True and before["holder_type"] not in ("Person", "Team"):
		fail(_("{0} is in the store; issue it first.").format(label(row)))
	if rule.held is False and before["holder_type"] != "Store":
		fail(_("{0} is held by {1}; return or transfer it instead.").format(label(row), holder_text(before)))

	ctx = frappe._dict(mov=mov, rule=rule, row=row, before=before, changes={}, after=[])
	for name in rule.checks:
		CHECKS[name](ctx)
	if rule.to_status:
		ctx.changes["status"] = rule.to_status
	if rule.custody == TO:
		ctx.changes.update(custody_to(mov))
	elif rule.custody == STORE:
		ctx.changes.update(holder_type="Store", holder=None, team=None)
	if row.item_type != ASSET:
		pass  # only assets have a location
	elif rule.location == OFFICE:
		ctx.changes["location"] = mov.to_location or frappe.db.get_single_value(
			"Inventory Settings", "default_office_location")
	elif rule.location == REQUIRED:
		ctx.changes["location"] = mov.to_location
	elif rule.location == CLEAR:
		ctx.changes["location"] = None
	for name in rule.effects:
		EFFECTS[name](ctx)

	save_record(row.item_type, row.item, ctx.changes)
	row.before_state = json.dumps(before, sort_keys=True)
	row.after_state = json.dumps(snapshot(row.item_type, row.item, lock=False), sort_keys=True)
	row.db_update()
	for step in ctx.after:
		step()


def submit_stock(mov, rule: Rule, row, returned: dict):
	qty = cint(row.qty)
	if qty <= 0:
		fail(_("{0}: the quantity must be more than 0.").format(label(row)))
	source = row.from_location if rule.stock_from else None
	target = (row.to_location or mov.to_location) if rule.stock_to else None
	if rule.stock_from and not source:
		fail(_("{0}: choose the location it comes from.").format(label(row)))
	if rule.stock_to and not target:
		fail(_("{0}: choose the location it goes to.").format(label(row)))
	if "different_locations" in rule.checks and source == target:
		fail(_("{0}: the two locations are the same.").format(label(row)))

	before = stock_snapshot(row.item, [source, target])
	quantities = dict(before["qty"])
	if source:
		quantities[source] -= qty
		if quantities[source] < 0:
			fail(_("{0}: only {1} at {2}, {3} needed. Stock cannot go below zero.").format(
				label(row), before["qty"][source], source, qty), title=_("Not enough stock"))
	if target:
		quantities[target] += qty
	if "outstanding" in rule.checks:
		held = outstanding(mov.to_user, row.item, exclude=mov.name).get(row.item, 0) - returned.get(row.item, 0)
		if qty > held:
			fail(_("{0}: {1} holds only {2} of {3}.").format(label(row), mov.to_user, max(held, 0), row.item))
		returned[row.item] = returned.get(row.item, 0) + qty

	save_stock(row.item, quantities)
	row.before_state = json.dumps(before, sort_keys=True)
	row.after_state = json.dumps(stock_snapshot(row.item, quantities, lock=False), sort_keys=True)
	row.db_update()


# ---------------------------------------------------------------------------------- cancel


def cancel(mov):
	if not has_any_role(frappe.session.user, MANAGER):
		fail(_("Only an Inventory Manager can cancel a movement."), frappe.PermissionError)
	if RULES[mov.movement_type].purchase_only and not frappe.flags.get(RECEIVE_FLAG):
		fail(_("Cancel the purchase {0} instead; it undoes this {1}.").format(mov.purchase, _(mov.movement_type)))
	lock_items(mov)
	for row in reversed(mov.items):
		if not row.after_state:
			continue
		before, after = json.loads(row.before_state), json.loads(row.after_state)
		if row.item_type == BULK:
			if stock_snapshot(row.item, after["qty"]) != after:
				fail(_("{0}: {1}").format(label(row), _(LATER)), title=_("Cannot cancel"))
			save_stock(row.item, before["qty"])
		else:
			if snapshot(row.item_type, row.item) != after:
				fail(_("{0}: {1}").format(label(row), _(LATER)), title=_("Cannot cancel"))
			save_record(row.item_type, row.item, before)
