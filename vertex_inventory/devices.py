# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""The Devices home: people, their phones and the numbers on them, in plain words.

Everything here reads the same records the IT Desk uses and changes them only through Inventory
Movements (the movement engine), so every rule, permission and history entry still applies.

Words used on screen:
- a number is "used on" the phone its app (Line Account) runs on, else the phone its physical SIM is in;
- an eSIM "lives on" the phone it is installed on (else the phone that activated its account);
- a person's numbers are the lines they hold, or that run on a phone they hold or own.

Who sees what (enforced here, not in the browser): Inventory Manager / Clerk see and act on all;
Approver sees all, read-only; Team Lead sees their team, read-only; everyone else sees their own card
and may mark their own number blocked or lost."""

import hashlib
import re

import frappe
from frappe import _
from frappe.utils import cint, getdate, now_datetime

from vertex_inventory import weekly
from vertex_inventory.movement_engine import has_any_role, is_staff
from vertex_inventory.movement_rules import ASSET, BYOD, LINE
from vertex_inventory.permissions import APPROVER, MANAGER, lead_team

ASSET_GONE = ("Retired",)
LINE_GONE = ("Retired",)
COLOURS = 10  # palette size in the CSS (.vi-c0 … .vi-c9)
NOT_RECORDED = "__none__"
BLOCK_REASONS = ("WhatsApp banned", "Network blocked", "Lost", "Other")
TONE = {"Active": "green", "Blocked": "red", "Lost": "red", "Off": "amber", "At risk": "amber",
	"Disconnected": "grey", "Retired": "grey"}


# ------------------------------------------------------------------------------ who may see / act


def scope(user: str | None = None) -> frappe._dict:
	"""people: None = everyone, else the set of users this person may see. can_act: may change records."""
	user = user or frappe.session.user
	if user == "Administrator" or is_staff(user):
		return frappe._dict(user=user, people=None, can_act=True, read_all=True, team=None)
	if has_any_role(user, APPROVER):
		return frappe._dict(user=user, people=None, can_act=False, read_all=True, team=None)
	if team := lead_team(user):
		from vertex_outreach.vertex_outreach.doctype.team.team import members, pair

		return frappe._dict(user=user, people=set(members(team)) | set(pair(team)) | {user}, can_act=False,
			read_all=False, team=team)
	return frappe._dict(user=user, people={user}, can_act=False, read_all=False, team=None)


def _visible(sc, person) -> bool:
	return sc.people is None or person in sc.people


def _staff():
	if not is_staff(frappe.session.user):
		frappe.throw(_("Only an Inventory Clerk or Manager can change devices and numbers."), frappe.PermissionError)


# ------------------------------------------------------------------------------ words


def format_number(number: str | None) -> str:
	"""+447404991304 -> "+44 7404 991304"; +256772123456 -> "+256 772 123456"."""
	d = re.sub(r"\D", "", number or "")
	if not d:
		return number or ""
	if d.startswith("44") and len(d) == 12:
		return f"+44 {d[2:6]} {d[6:]}"
	if d.startswith("256") and len(d) == 12:
		return f"+256 {d[3:6]} {d[6:]}"
	rest = d[2:]
	return "+" + d[:2] + " " + " ".join(rest[i:i + 3] for i in range(0, len(rest), 3))


def colour(name: str | None) -> int:
	"""A stable colour (0-9) for a phone owner's name: the same in chips, filters, search and reports."""
	if not name:
		return -1
	return int(hashlib.md5(name.strip().lower().encode()).hexdigest()[:6], 16) % COLOURS


def first_name(full: str | None) -> str:
	return (full or "").split(" ")[0] or (full or "")


def day_words(value, now=None) -> str:
	"""today / yesterday / Monday (this week) / 9 Dec / 9 Dec 2025."""
	if not value:
		return ""
	now = (now or now_datetime()).date()
	day = getdate(value)
	diff = (now - day).days
	if diff == 0:
		return _("today")
	if diff == 1:
		return _("yesterday")
	if 1 < diff < 7:
		return _(day.strftime("%A"))
	return f"{day.day} {day.strftime('%b')}" + ("" if day.year == now.year else f" {day.year}")


def plural(n: int, one: str, many: str | None = None) -> str:
	return f"{n} {one if n == 1 else (many or one + 's')}"


# ------------------------------------------------------------------------------ the picture


class Picture:
	"""Every live asset, line and account, read once, with the words the screens need."""

	def __init__(self):
		from vertex_inventory.screens import laptop_categories, phone_categories

		self.phone_cats, self.laptop_cats = phone_categories(), laptop_categories()
		self.assets = {a.name: a for a in frappe.get_all(ASSET, filters={"status": ["not in", ASSET_GONE]},
			fields=["name", "label", "make", "model", "category", "ownership", "byod_owner_name", "byod_owner_user",
				"status", "holder_type", "holder", "team", "condition", "out_overnight", "out_since", "out_overdue",
				"location"])}
		self.lines = {l.name: l for l in frappe.get_all(LINE, filters={"status": ["not in", LINE_GONE]},
			fields=["name", "sim_type", "status", "holder_type", "holder", "team", "location_kind", "in_device",
				"in_slot", "network", "registered_under", "blocked_reason", "blocked_on", "notes"])}
		self.accounts: dict[str, list] = {}
		for acc in frappe.get_all("Line Account", fields=["name", "line", "app", "status", "running_on",
				"activated_using_person", "activated_using_user", "activated_using_device"], order_by="creation"):
			self.accounts.setdefault(acc.line, []).append(acc)
		users = {a.holder for a in self.assets.values()} | {a.byod_owner_user for a in self.assets.values()} | {
			l.holder for l in self.lines.values()}
		self.users = {u.name: u for u in frappe.get_all("User", filters={"name": ["in", [u for u in users if u] or [""]]},
			fields=["name", "full_name", "first_name", "enabled"])}

	# people and phones ------------------------------------------------------------------
	def name(self, user) -> str:
		u = self.users.get(user)
		return (u.full_name or user) if u else (user or "")

	def first(self, user) -> str:
		u = self.users.get(user)
		return (u.first_name or first_name(u.full_name)) if u else first_name(user)

	def is_phone(self, a) -> bool:
		return a.category in self.phone_cats or a.ownership == BYOD

	def owner(self, a) -> str | None:
		"""The person a phone belongs with (its holder, or a personal phone's owner)."""
		if a.ownership == BYOD:
			return a.byod_owner_user
		return a.holder if a.holder_type == "Person" else None

	def owner_name(self, a) -> str:
		if a.ownership == BYOD:
			return a.byod_owner_name or self.name(a.byod_owner_user) or _("Someone")
		if a.holder_type == "Person" and a.holder:
			return self.name(a.holder)
		return _("Office")

	def base(self, a) -> str:
		return a.label or " ".join(x for x in (a.make, a.model) if x) or a.category or a.name

	def phone_name(self, asset: str | None, own: bool = False) -> str:
		""""Phone B" in its holder's own card, "Brivia's Phone B" elsewhere, "Mercy's phone" if personal."""
		a = self.assets.get(asset or "")
		if not a:
			return asset or ""
		if a.ownership == BYOD:
			if own:
				return _("Personal phone") + (f" · {a.label}" if a.label else "")
			return _("{0}'s phone").format(first_name(self.owner_name(a)))
		if own or not (a.holder_type == "Person" and a.holder):
			return self.base(a) + ("" if own or a.holder_type == "Person" else f" ({_('office')})")
		return _("{0}'s {1}").format(self.first(a.holder), self.base(a))

	def phone_chip(self, asset: str | None) -> dict | None:
		a = self.assets.get(asset or "")
		if not a:
			return None
		owner = self.owner_name(a)
		return {"asset": a.name, "name": self.phone_name(a.name), "owner": owner, "colour": colour(owner),
			"personal": a.ownership == BYOD}

	# numbers ------------------------------------------------------------------------------
	def running(self, line) -> list:
		return [a for a in self.accounts.get(line, []) if a.status == "Running"]

	def used_on(self, l) -> str | None:
		for acc in self.running(l.name):
			if acc.running_on and acc.running_on in self.assets:
				return acc.running_on
		if l.sim_type != "eSIM" and l.location_kind == "In phone" and l.in_device in self.assets:
			return l.in_device
		return None

	def home(self, l) -> str | None:
		if l.sim_type != "eSIM":
			return None
		if l.location_kind == "In phone" and l.in_device in self.assets:
			return l.in_device
		for acc in self.accounts.get(l.name, []):
			if acc.activated_using_device in self.assets:
				return acc.activated_using_device
		return None

	def person(self, l) -> str | None:
		if l.holder_type == "Person" and l.holder:
			return l.holder
		if (on := self.used_on(l)) and (owner := self.owner(self.assets[on])):
			return owner
		return None

	def row(self, number: str, own_person: str | None = None) -> dict:
		l = self.lines[number]
		person, on, home = self.person(l), self.used_on(l), self.home(l)
		apps = [a.app for a in self.running(number)] or [a.app for a in self.accounts.get(number, [])][-1:]
		own_phone = bool(on and own_person and self.owner(self.assets[on]) == own_person)
		return {
			"number": number, "display": format_number(number), "status": l.status, "tone": TONE.get(l.status, "grey"),
			"sim_type": l.sim_type or "Physical SIM", "esim": l.sim_type == "eSIM", "apps": apps,
			"person": person, "person_name": self.name(person) if person else "", "person_first": self.first(person) if person else "",
			"used_on": on, "used_on_name": self.phone_name(on, own=own_phone) if on else "",
			"home": self.phone_chip(home), "home_recorded": bool(home), "network": l.network or "",
			"registered_under": l.registered_under or "", "blocked_reason": l.blocked_reason or "",
			"in_slot": l.in_slot if l.location_kind == "In phone" else "",
		}

	def sentence(self, r: dict) -> str:
		""""+44 7404 991304 is used by Brivia on Phone B · eSIM lives on Dorothy's phone · Active"."""
		who = _("is used by {0}").format(r["person_first"]) if r["person"] else _("is not given to anyone")
		where = _(" on {0}").format(r["used_on_name"]) if r["used_on"] else ""
		home = ""
		if r["esim"]:
			home = _("eSIM lives on {0}").format(r["home"]["name"]) if r["home"] else _("eSIM home not recorded")
		return " · ".join(x for x in (f"{r['display']} {who}{where}", home, _(r["status"])) if x)


def _ctx() -> Picture:
	"""A fresh picture (a few hundred records; read again after every change so nothing is stale)."""
	return Picture()


_fresh = _ctx


# ------------------------------------------------------------------------------ people grid


def people_cards(p: Picture, sc) -> list[dict]:
	from vertex_inventory.screens import missing_now, team_label
	from vertex_outreach.vertex_outreach.doctype.team.team import team_of_user

	people: dict[str, dict] = {}

	def card(user):
		if user not in people:
			people[user] = {"user": user, "phones": 0, "laptops": 0, "other": 0, "numbers": 0, "blocked": 0,
				"at_risk": 0, "homes": {}, "missing": 0}
		return people[user]

	for a in p.assets.values():
		owner = p.owner(a)
		if not owner:
			continue
		if a.ownership == BYOD:
			continue  # counted below only if company numbers use it
		c = card(owner)
		key = "phones" if a.category in p.phone_cats else "laptops" if a.category in p.laptop_cats else "other"
		c[key] += 1
	for number, l in p.lines.items():
		person = p.person(l)
		if not person:
			continue
		c = card(person)
		c["numbers"] += 1
		c["blocked"] += l.status == "Blocked"
		c["at_risk"] += l.status == "At risk"
		if l.sim_type == "eSIM":
			chip = p.phone_chip(p.home(l))
			key = chip["asset"] if chip else NOT_RECORDED
			h = c["homes"].setdefault(key, chip or {"asset": NOT_RECORDED, "name": _("Not recorded"), "colour": -1,
				"owner": "", "personal": False})
			h["count"] = h.get("count", 0) + 1
	for a in p.assets.values():  # personal phones that company numbers run on
		if a.ownership == BYOD and a.byod_owner_user and any(p.used_on(l) == a.name for l in p.lines.values()):
			card(a.byod_owner_user)["phones"] += 1
	for m in missing_now():
		if m.get("holder") in people:
			people[m["holder"]]["missing"] += 1
	out = []
	for user, c in people.items():
		if not _visible(sc, user):
			continue
		u = p.users.get(user) or frappe._dict(full_name=frappe.utils.get_fullname(user), enabled=1)
		if not u.enabled:
			continue
		team = team_of_user(user)
		c.update(name=u.full_name or user, team=team or "", team_label=team_label(team) if team else "",
			homes=sorted(c["homes"].values(), key=lambda h: (-h["count"], h["name"])))
		c["summary"] = " · ".join(x for x in (plural(c["phones"], _("phone")), plural(c["numbers"], _("number")),
			(plural(c["blocked"], _("blocked"), _("blocked")) if c["blocked"] else "")) if x)
		out.append(c)
	out.sort(key=lambda c: (-c["missing"], -c["blocked"], c["name"].lower()))
	return out


def _filters(cards: list[dict]) -> list[dict]:
	teams = {}
	for c in cards:
		if c["team"]:
			teams[c["team"]] = c["team_label"]
	out = [{"key": "all", "label": _("All")}]
	out += [{"key": f"team:{t}", "label": label} for t, label in sorted(teams.items(), key=lambda x: x[1].lower())]
	out += [{"key": "noteam", "label": _("No team")}, {"key": "blocked", "label": _("Has blocked numbers")},
		{"key": "missing", "label": _("Missing items")}]
	return out


@frappe.whitelist()
def home():
	"""The Devices page: people cards, filter chips, the colour legend and the data-quality meter."""
	sc = scope()
	if not sc.read_all and sc.team is None:
		frappe.throw(_("Devices is for IT, approvers and team leads. Your own items are on My Items."),
			frappe.PermissionError)
	p = _ctx()
	cards = people_cards(p, sc)
	legend = {}
	for c in cards:
		for h in c["homes"]:
			if h["asset"] != NOT_RECORDED:
				legend[h["owner"]] = h["colour"]
	from vertex_inventory import insights

	return {"people": cards, "filters": _filters(cards), "can_act": sc.can_act,
		"legend": [{"owner": k, "colour": v} for k, v in sorted(legend.items())],
		"quality": insights.data_quality(p) if sc.read_all else None, "block_reasons": BLOCK_REASONS,
		"me": frappe.session.user}


# ------------------------------------------------------------------------------ one person


@frappe.whitelist()
def person(user: str):
	"""One person's phones (each with its numbers), laptops, other items and numbers not on a phone."""
	sc = scope()
	if not _visible(sc, user):
		frappe.throw(_("You can only see your own items."), frappe.PermissionError)
	return person_view(_ctx(), user, sc)


def person_view(p: Picture, user: str, sc) -> dict:
	from vertex_inventory.screens import missing_now, team_label
	from vertex_outreach.vertex_outreach.doctype.team.team import team_of_user

	missing = {m["name"]: m["why"] for m in missing_now() if m.get("holder") == user}
	mine = [n for n, l in p.lines.items() if p.person(l) == user]
	rows = {n: p.row(n, own_person=user) for n in mine}

	def item(a):
		out = {"asset": a.name, "title": p.base(a), "model": " ".join(x for x in (a.make, a.model) if x),
			"tag": a.name, "status": a.status, "condition": a.condition or "", "personal": a.ownership == BYOD,
			"category": a.category, "missing": missing.get(a.name, ""),
			"out": bool(a.out_overnight), "out_overdue": bool(a.out_overdue),
			"out_since": day_words(a.out_since) if a.out_overnight else ""}
		if a.ownership == BYOD:
			out["title"] = _("Personal phone") + (f" · {a.label}" if a.label else "")
			out["hosts"] = sum(1 for l in p.lines.values() if p.home(l) == a.name)
		return out

	phones, laptops, other = [], [], []
	for a in sorted(p.assets.values(), key=lambda a: (a.ownership == BYOD, p.base(a))):
		if p.owner(a) != user:
			continue
		if p.is_phone(a):
			card = item(a)
			card["numbers"] = sorted((r for r in rows.values() if r["used_on"] == a.name), key=lambda r: r["display"])
			if a.ownership == BYOD and not card["numbers"] and not card["hosts"]:
				continue
			phones.append(card)
		elif a.category in p.laptop_cats:
			laptops.append(item(a))
		else:
			other.append(item(a))
	on_phone = {r["number"] for c in phones for r in c["numbers"]}
	loose = sorted((r for n, r in rows.items() if n not in on_phone), key=lambda r: r["display"])
	team = team_of_user(user)
	own = user == frappe.session.user
	return {"user": user, "name": p.name(user) or frappe.utils.get_fullname(user), "team_label": team_label(team) if team else "",
		"phones": phones, "laptops": laptops, "other": other, "loose": loose, "can_act": sc.can_act,
		"own": own, "missing": list(missing.values()), "block_reasons": BLOCK_REASONS,
		"esims_on_personal": [p.row(n) for n, l in p.lines.items() if l.sim_type == "eSIM" and (h := p.home(l))
			and p.assets[h].ownership == BYOD and p.assets[h].byod_owner_user == user]}


# ------------------------------------------------------------------------------ eSIM homes


@frappe.whitelist()
def esim_homes():
	"""One card per phone that eSIMs live on, numbers grouped by the person using them."""
	sc = scope()
	p = _ctx()
	homes: dict[str, dict] = {}
	for number, l in p.lines.items():
		if l.sim_type != "eSIM":
			continue
		r = p.row(number)
		if not _visible(sc, r["person"]) and sc.people is not None:
			continue
		key = r["home"]["asset"] if r["home"] else NOT_RECORDED
		h = homes.setdefault(key, dict(r["home"] or {"asset": NOT_RECORDED, "name": _("Not recorded"), "colour": -1,
			"owner": "", "personal": False}, groups={}, count=0))
		h["count"] += 1
		h["groups"].setdefault(r["person_name"] or _("Not given to anyone"), []).append(r)
	out = []
	for key, h in homes.items():
		h["title"] = _("{0} · {1}").format(h["name"], plural(h["count"], "eSIM"))
		h["groups"] = [{"person": k, "numbers": sorted(v, key=lambda r: r["display"])}
			for k, v in sorted(h["groups"].items())]
		h["warning"] = _("Company numbers on a personal phone: move before this person leaves.") if h["personal"] else ""
		out.append(h)
	out.sort(key=lambda h: (h["asset"] == NOT_RECORDED, -h["count"], h["name"]))
	return {"homes": out, "can_act": sc.can_act}


# ------------------------------------------------------------------------------ search


def number_matches(q: str) -> list[str]:
	"""Lines matching a typed number in any form: +44 7404 991304, 447404991304, 07404991304, 991304."""
	digits = re.sub(r"\D", "", q or "")
	if digits.startswith("00"):
		digits = digits[2:]
	elif digits.startswith("0"):
		digits = digits[1:]
	if len(digits) < 6:
		return []
	return frappe.db.sql_list("""select name from `tabPhone Line` where status != 'Retired'
		and replace(name, '+', '') like %s order by name limit 20""", f"%{digits}")


@frappe.whitelist()
def search(q: str):
	"""Numbers (as one sentence), people and phones matching what was typed."""
	sc = scope()
	q = (q or "").strip()
	if len(q) < 2:
		return {"numbers": [], "people": [], "phones": []}
	p = _ctx()
	numbers = []
	for n in number_matches(q):
		if n not in p.lines:
			continue
		r = p.row(n)
		if sc.people is not None and r["person"] not in sc.people:
			continue
		r["sentence"] = p.sentence(r)
		r["can_block"] = sc.can_act or r["person"] == sc.user
		numbers.append(r)
	like = f"%{q.lower()}%"
	people = []
	if not re.fullmatch(r"[\d\s+()-]+", q):
		for u in frappe.get_all("User", filters={"enabled": 1, "user_type": "System User"},
				or_filters={"full_name": ["like", like], "name": ["like", like]}, fields=["name", "full_name"], limit=30):
			if _visible(sc, u.name) and (u.name in p.users or any(p.person(l) == u.name for l in p.lines.values())):
				people.append({"user": u.name, "name": u.full_name or u.name})
	phones = []
	for a in p.assets.values():
		if not p.is_phone(a):
			continue
		hay = " ".join(str(x or "") for x in (a.name, a.label, a.make, a.model, a.byod_owner_name)).lower()
		if q.lower() in hay and (owner := p.owner(a)) and _visible(sc, owner):
			phones.append({"asset": a.name, "name": p.phone_name(a.name), "model": " ".join(x for x in (a.make, a.model) if x),
				"user": owner})
	return {"numbers": numbers, "people": people[:8], "phones": phones[:8]}


# ------------------------------------------------------------------------------ history


VERBS = {
	"Issue": "given to {to}", "Issue line": "given to {to}", "Transfer": "moved to {to}", "Transfer line": "moved to {to}",
	"Return": "returned to the store", "Return line": "returned to the store", "Return with phone": "went to the store with its phone",
	"Mark active": "marked active", "Mark off": "switched off", "Mark blocked": "blocked", "Mark disconnected": "cut off by the network",
	"Report lost": "reported lost", "Report line lost": "reported lost", "Found": "found", "Take out": "taken home overnight",
	"Check in": "checked back in", "Mark at risk": "marked at risk (no top-up)", "Clear at risk": "topped up, no longer at risk",
	"Receive": "received from a purchase", "Count in": "added at count day", "Send to repair": "sent for repair",
	"Back from repair": "back from repair", "Retire": "retired", "Retire line": "retired", "Fault found": "found faulty",
	"Pass check": "passed its check",
}


@frappe.whitelist()
def history(item_type: str, item: str):
	"""A plain timeline: "9 Dec · added at count day by Phillip"."""
	if item_type not in (ASSET, LINE):
		frappe.throw(_("Unknown item."))
	sc = scope()
	p = _ctx()
	if not sc.read_all:
		owner = p.person(p.lines[item]) if item_type == LINE and item in p.lines else (
			p.owner(p.assets[item]) if item in p.assets else None)
		if not _visible(sc, owner):
			frappe.throw(_("You can only see your own items."), frappe.PermissionError)
	rows = frappe.db.sql("""select m.name, m.movement_type, m.posting_datetime, m.owner, m.to_user, m.reason,
		i.device, i.before_state, i.auto_added from `tabInventory Movement Item` i
		join `tabInventory Movement` m on m.name = i.parent and i.parenttype = 'Inventory Movement'
		where i.item = %s and m.docstatus = 1 order by m.posting_datetime desc, m.creation desc limit 60""", item, as_dict=True)
	users = frappe._dict({u.name: u.full_name for u in frappe.get_all("User", filters={"name": ["in",
		[r.owner for r in rows] + [r.to_user for r in rows if r.to_user] or [""]]}, fields=["name", "full_name"])})
	out = []
	for r in rows:
		verb = VERBS.get(r.movement_type, r.movement_type.lower())
		if r.movement_type in ("Insert SIM", "Remove SIM"):
			device = r.device or (frappe.parse_json(r.before_state or "{}") or {}).get("in_device")
			esim = frappe.db.get_value(LINE, item, "sim_type") == "eSIM" if item_type == LINE else False
			name = p.phone_name(device) if device else _("a phone")
			verb = (_("eSIM installed on {0}") if esim else _("put in {0}")).format(name) if r.movement_type == "Insert SIM" \
				else (_("eSIM removed from {0}") if esim else _("taken out of {0}")).format(name)
		elif r.reason == "Count day import" and r.movement_type in ("Count in", "Issue", "Issue line"):
			verb = _("added at count day") + (_(", with {0}").format(first_name(users.get(r.to_user))) if r.to_user else "")
		else:
			verb = _(verb).replace("{to}", first_name(users.get(r.to_user) or r.to_user or _("the store")))
			if r.movement_type == "Mark blocked" and r.reason:
				verb += f" ({r.reason})"
		out.append({"when": r.posting_datetime, "day": day_words(r.posting_datetime),
			"text": _("{0} by {1}").format(verb, first_name(users.get(r.owner) or r.owner))})
	for c in frappe.get_all("Comment", filters={"reference_doctype": item_type, "reference_name": item,
			"comment_type": "Info"}, fields=["content", "creation", "owner"], order_by="creation desc", limit=30):
		out.append({"when": c.creation, "day": day_words(c.creation),
			"text": frappe.utils.strip_html(c.content or "") + _(" by {0}").format(first_name(frappe.utils.get_fullname(c.owner)))})
	out.sort(key=lambda e: str(e["when"]), reverse=True)
	for e in out:
		e.pop("when")
	title = format_number(item) if item_type == LINE else p.phone_name(item) if item in p.assets else item
	return {"title": title, "events": out}


# ------------------------------------------------------------------------------ quick actions


def _move(movement_type: str, items: list[dict], **header) -> str:
	doc = frappe.get_doc({"doctype": "Inventory Movement", "movement_type": movement_type, "items": items, **header})
	doc.insert()
	doc.submit()
	return doc.name


def _note(item_type: str, item: str, text: str):
	frappe.get_doc({"doctype": "Comment", "comment_type": "Info", "reference_doctype": item_type,
		"reference_name": item, "content": text}).insert(ignore_permissions=True)


def _line_row(number: str) -> dict:
	p = _fresh()
	r = p.row(number)
	r["sentence"] = p.sentence(r)
	return r


def _atomic(fn):
	"""Run fn() all or nothing (a savepoint inside the request's transaction)."""
	sp = "vxi_" + frappe.generate_hash(length=8)
	frappe.db.savepoint(sp)
	try:
		return fn()
	except Exception:
		frappe.db.rollback(save_point=sp)
		raise


@frappe.whitelist()
def set_status(line: str, status: str, reason: str | None = None):
	"""The status chip: Active / Blocked (with a reason) / Off. Holders may block their own number."""
	types = {"Active": "Mark active", "Blocked": "Mark blocked", "Off": "Mark off"}
	if status not in types:
		frappe.throw(_("Choose Active, Blocked or Off."))
	user = frappe.session.user
	if not is_staff(user):
		if status != "Blocked" or frappe.db.get_value(LINE, line, "holder") != user:
			frappe.throw(_("You can only mark your own number blocked."), frappe.PermissionError)
	if status == "Blocked" and not (reason or "").strip():
		frappe.throw(_("Say why it is blocked."), title=_("Reason needed"))
	current = frappe.db.get_value(LINE, line, "status")
	if current == status:
		return {"line": _line_row(line), "offer_replace": False}
	_move(types[status], [{"item_type": LINE, "item": line}], reason=reason or None)
	return {"line": _line_row(line), "offer_replace": status == "Blocked" and is_staff(user)}


@frappe.whitelist()
def mark_lost(line: str, reason: str | None = None):
	user = frappe.session.user
	if not is_staff(user) and frappe.db.get_value(LINE, line, "holder") != user:
		frappe.throw(_("You can only report your own number lost."), frappe.PermissionError)
	_move("Report line lost", [{"item_type": LINE, "item": line}], reason=reason or _("Reported lost on Devices"))
	return {"line": _line_row(line)}


def _give(line: str, person: str | None):
	"""The line's custody follows the person who uses it."""
	l = frappe.db.get_value(LINE, line, ["holder_type", "holder"], as_dict=True)
	if not person or (l.holder_type == "Person" and l.holder == person):
		return
	kind = "Issue line" if l.holder_type == "Store" else "Transfer line"
	_move(kind, [{"item_type": LINE, "item": line}], to_holder_type="Person", to_user=person)


def _free_slot(device: str) -> str:
	slots = cint(frappe.db.get_value(ASSET, device, "sim_slots"))
	taken = set(frappe.get_all(LINE, filters={"in_device": device, "location_kind": "In phone"}, pluck="in_slot"))
	for slot in ("Slot 1", "Slot 2")[:slots]:
		if slot not in taken:
			return slot
	frappe.throw(_("{0} has no free SIM slot.").format(_ctx().phone_name(device)), title=_("No free slot"))


def _install(line: str, device: str | None, slot: str | None = None):
	"""Put the SIM / eSIM in `device` (taking it out of wherever it was first)."""
	l = frappe.db.get_value(LINE, line, ["location_kind", "in_device", "sim_type"], as_dict=True)
	if l.location_kind == "In phone":
		if l.in_device == device:
			return
		_move("Remove SIM", [{"item_type": LINE, "item": line}])
	if not device:
		return
	if l.sim_type == "eSIM":
		if not frappe.db.get_value(ASSET, device, "has_esim"):
			frappe.db.set_value(ASSET, device, "has_esim", 1)  # it holds an eSIM, so it takes them
		slot = "eSIM"
	else:
		slot = slot or _free_slot(device)
	_move("Insert SIM", [{"item_type": LINE, "item": line, "device": device, "slot": slot}])


def _phone_person(asset: str | None) -> str | None:
	if not asset:
		return None
	a = frappe.db.get_value(ASSET, asset, ["ownership", "byod_owner_user", "holder_type", "holder"], as_dict=True)
	if not a:
		frappe.throw(_("No phone {0}.").format(asset))
	return a.byod_owner_user if a.ownership == BYOD else (a.holder if a.holder_type == "Person" else None)


def _owner_name(asset: str | None) -> str | None:
	if not asset:
		return None
	p = _ctx()
	return p.owner_name(p.assets[asset]) if asset in p.assets else None


@frappe.whitelist()
def move_number(line: str, phone: str):
	"""Use the number on another phone: its app moves there and the line goes to that phone's person."""
	_staff()

	def run():
		person = _phone_person(phone)
		_give(line, person)
		if frappe.db.get_value(LINE, line, "sim_type") != "eSIM":
			_install(line, phone)
		accounts = frappe.get_all("Line Account", filters={"line": line, "status": "Running"}, pluck="name")
		if not accounts:
			frappe.get_doc({"doctype": "Line Account", "line": line, "app": "Other", "status": "Running",
				"running_on": phone, "activated_using_person": _("Unknown")}).insert()
		for name in accounts:
			acc = frappe.get_doc("Line Account", name)
			acc.running_on = phone
			acc.save()
		_note(LINE, line, _("Now used on {0}").format(_fresh().phone_name(phone)))

	_atomic(run)
	return {"line": _line_row(line)}


@frappe.whitelist()
def change_home(line: str, phone: str | None = None):
	"""Change the phone an eSIM lives on (empty = not recorded)."""
	_staff()
	if frappe.db.get_value(LINE, line, "sim_type") != "eSIM":
		frappe.throw(_("{0} is a physical SIM; use Move instead.").format(format_number(line)))
	phone = None if phone in (None, "", NOT_RECORDED) else phone

	def run():
		_install(line, phone)
		owner, owner_user = _owner_name(phone), _phone_person(phone)
		for name in frappe.get_all("Line Account", filters={"line": line}, pluck="name"):
			acc = frappe.get_doc("Line Account", name)
			acc.activated_using_device = phone
			if phone:
				acc.activated_using_person = owner or acc.activated_using_person
				acc.activated_using_user = owner_user
			acc.save()

	_atomic(run)
	return {"line": _line_row(line)}


def _duplicate(number: str):
	if frappe.db.exists(LINE, number):
		r = _ctx().row(number) if number in _ctx().lines else {"person_first": "", "used_on_name": "", "display": format_number(number)}
		who = _(" It is used by {0}").format(r["person_first"]) + (_(" on {0}").format(r["used_on_name"]) if r.get("used_on_name") else "") \
			if r.get("person_first") else ""
		frappe.throw(_("{0} is already recorded.{1}.").format(format_number(number), who).replace("..", "."),
			frappe.DuplicateEntryError, title=_("Already recorded"))


@frappe.whitelist()
def add_number(number: str, phone: str | None = None, sim_type: str = "eSIM", home: str | None = None,
		app: str | None = None, status: str = "Active", reason: str | None = None, network: str | None = None):
	"""ONE step: create the line, give it to the phone's person, install the eSIM where it lives and
	record the app running on the phone. All or nothing; a duplicate says who already has it."""
	_staff()
	from vertex_inventory.validators import normalise_number

	number = normalise_number(number, network or None)
	_duplicate(number)
	home = None if home in (None, "", NOT_RECORDED) else home
	if status not in ("Active", "Blocked", "Off"):
		frappe.throw(_("Choose Active, Blocked or Off."))
	if status == "Blocked" and not (reason or "").strip():
		frappe.throw(_("Say why it is blocked."), title=_("Reason needed"))
	sim_type = "eSIM" if sim_type != "Physical SIM" else "Physical SIM"

	def run():
		frappe.get_doc({"doctype": LINE, "number": number, "sim_type": sim_type, "network": network or None}).insert()
		_give(number, _phone_person(phone))
		if sim_type == "eSIM":
			_install(number, home)
		elif phone:
			_install(number, phone)
		if app:
			device = home if sim_type == "eSIM" else phone
			frappe.get_doc({"doctype": "Line Account", "line": number, "app": app, "status": "Running", "running_on": phone,
				"activated_using_device": device, "activated_using_user": _phone_person(device),
				"activated_using_person": _owner_name(device) or _("Unknown")}).insert()
		if status == "Active":
			_move("Mark active", [{"item_type": LINE, "item": number}])
		elif status == "Blocked":
			_move("Mark blocked", [{"item_type": LINE, "item": number}], reason=reason)

	_atomic(run)
	return {"line": _line_row(number)}


@frappe.whitelist()
def spare_lines():
	"""Active lines in the store, loose: ready to replace a blocked one."""
	_staff()
	return [{"number": n, "display": format_number(n), "sim_type": s} for n, s in frappe.get_all(LINE,
		filters={"status": "Active", "holder_type": "Store", "location_kind": "Loose"}, fields=["name", "sim_type"],
		order_by="name", as_list=True)]


@frappe.whitelist()
def replace_blocked(line: str, spare: str | None = None, number: str | None = None):
	"""Replace a blocked number with a spare (or a new number): same person, same phone, its apps move
	across and the old accounts are closed. One transaction; both lines record it in their history."""
	_staff()
	old = frappe.db.get_value(LINE, line, ["status", "sim_type", "blocked_reason", "location_kind", "in_device",
		"in_slot"], as_dict=True)
	if not old or old.status != "Blocked":
		frappe.throw(_("Only a blocked number can be replaced."))
	if not spare and not number:
		frappe.throw(_("Pick a spare or type a new number."))
	p = _ctx()
	r = p.row(line)
	from vertex_inventory.validators import normalise_number

	def run():
		if spare:
			s = frappe.db.get_value(LINE, spare, ["status", "holder_type", "location_kind"], as_dict=True)
			if not s or s.status != "Active" or s.holder_type != "Store" or s.location_kind != "Loose":
				frappe.throw(_("{0} is not a free spare (it must be Active, in the store and in no phone).").format(
					format_number(spare)))
			new = spare
		else:
			new = normalise_number(number)
			_duplicate(new)
			frappe.get_doc({"doctype": LINE, "number": new, "sim_type": old.sim_type or "eSIM"}).insert()
			_move("Mark active", [{"item_type": LINE, "item": new}])
		_give(new, r["person"])
		new_esim = frappe.db.get_value(LINE, new, "sim_type") == "eSIM"
		if new_esim:
			_install(new, r["home"]["asset"] if r["home"] else (old.in_device if old.location_kind == "In phone" else None))
		elif old.location_kind == "In phone" and old.sim_type != "eSIM":
			slot = old.in_slot
			_move("Remove SIM", [{"item_type": LINE, "item": line}])
			_install(new, old.in_device, slot)
		elif r["used_on"]:
			_install(new, r["used_on"])
		closed = "Banned" if "whatsapp" in (old.blocked_reason or "").lower() and "ban" in (old.blocked_reason or "").lower() \
			else "Logged out"
		for name in frappe.get_all("Line Account", filters={"line": line, "status": "Running"}, pluck="name"):
			acc = frappe.get_doc("Line Account", name)
			copy = frappe.copy_doc(acc)
			copy.line = new
			copy.status = "Running"
			copy.notes = _("Moved from {0}").format(format_number(line))
			acc.status = closed
			acc.save()
			copy.insert()
		when = day_words(now_datetime())
		text = _("replaced {0} with {1} on {2}").format(format_number(line), format_number(new),
			frappe.format(now_datetime().date(), "Date")) + (f" ({old.blocked_reason})" if old.blocked_reason else "")
		_note(LINE, line, text[:1].upper() + text[1:])
		_note(LINE, new, text[:1].upper() + text[1:])
		return new, when

	new, _when = _atomic(run)
	return {"old": _line_row(line), "line": _line_row(new)}


# ------------------------------------------------------------------------------ pickers


@frappe.whitelist()
def pickers():
	"""Names for the dialogs: people with phones, every phone by owner name, eSIM homes, apps."""
	sc = scope()
	p = _ctx()
	phones = []
	for a in p.assets.values():
		if p.is_phone(a) and a.status not in ("Lost or stolen",):
			owner = p.owner(a)
			phones.append({"asset": a.name, "name": p.phone_name(a.name), "owner": p.owner_name(a), "user": owner or "",
				"colour": colour(p.owner_name(a)), "personal": a.ownership == BYOD,
				"model": " ".join(x for x in (a.make, a.model) if x)})
	phones.sort(key=lambda x: (x["owner"].lower(), x["name"].lower()))
	people = sorted({(ph["user"], p.name(ph["user"])) for ph in phones if ph["user"]}, key=lambda x: x[1].lower())
	from vertex_inventory.count_day import _options

	return {"phones": phones, "people": [{"user": u, "name": n} for u, n in people], "can_act": sc.can_act,
		"apps": _options("Line Account", "app"), "block_reasons": BLOCK_REASONS}


# ------------------------------------------------------------------------------ someone is leaving


def leaving_state(user: str) -> dict:
	p = _ctx()
	devices = [{"asset": a.name, "name": p.base(a), "tag": a.name} for a in p.assets.values()
		if a.ownership != BYOD and a.holder_type == "Person" and a.holder == user and a.status != "Lost or stolen"]
	numbers = [p.row(n) for n, l in p.lines.items() if l.holder_type == "Person" and l.holder == user
		and l.status not in ("Lost",)]
	own_phones = {a.name for a in p.assets.values() if a.ownership == BYOD and a.byod_owner_user == user}
	esims = [p.row(n) for n, l in p.lines.items() if l.sim_type == "eSIM" and l.location_kind == "In phone"
		and l.in_device in own_phones and l.status not in ("Lost",)]
	accounts = []
	for n, accs in p.accounts.items():
		for acc in accs:
			if acc.status == "Running" and acc.running_on in own_phones:
				accounts.append({"account": acc.name, "app": acc.app, "number": format_number(n),
					"phone": p.phone_name(acc.running_on)})
	done = not (devices or numbers or esims or accounts)
	todo = frappe.db.get_value("ToDo", {"reference_type": "User", "reference_name": user, "status": "Open",
		"description": ["like", "Leaving checklist%"]})
	return {"user": user, "name": p.name(user) or frappe.utils.get_fullname(user), "devices": devices,
		"numbers": numbers, "esims": esims, "accounts": accounts, "done": done, "started": bool(todo),
		"can_disable": has_any_role(frappe.session.user, MANAGER, "System Manager")}


@frappe.whitelist()
def leaving(user: str, start: int = 0):
	"""What someone who is leaving still has: devices to return, numbers, company eSIMs on their own
	phone (to move) and accounts on it to sign out. start=1 records the checklist as an IT to-do."""
	_staff()
	if cint(start) and not frappe.db.exists("ToDo", {"reference_type": "User", "reference_name": user,
			"status": "Open", "description": ["like", "Leaving checklist%"]}):
		weekly.it_todo(_("Leaving checklist: {0}").format(frappe.utils.get_fullname(user)), "User", user)
	return leaving_state(user)


@frappe.whitelist()
def sign_out(account: str):
	_staff()
	acc = frappe.get_doc("Line Account", account)
	acc.status = "Logged out"
	acc.save()
	_note(LINE, acc.line, _("{0} signed out (leaving checklist)").format(acc.app))
	return {"ok": True}


@frappe.whitelist()
def complete_leaving(user: str):
	"""Refused until nothing is left; then the to-do closes and the user may be disabled."""
	_staff()
	state = leaving_state(user)
	if not state["done"]:
		left = []
		for key, word in (("devices", _("device")), ("numbers", _("number")), ("esims", "eSIM"), ("accounts", _("account"))):
			if state[key]:
				left.append(plural(len(state[key]), word))
		frappe.throw(_("Not finished: {0} still to sort out.").format(", ".join(left)), title=_("Leaving checklist"))
	for name in frappe.get_all("ToDo", filters={"reference_type": "User", "reference_name": user, "status": "Open",
			"description": ["like", "Leaving checklist%"]}, pluck="name"):
		frappe.db.set_value("ToDo", name, "status", "Closed")
	return state


@frappe.whitelist()
def disable_user(user: str):
	if not has_any_role(frappe.session.user, MANAGER, "System Manager"):
		frappe.throw(_("Only an Inventory Manager can disable a user."), frappe.PermissionError)
	if not leaving_state(user)["done"]:
		frappe.throw(_("Finish the leaving checklist first."))
	# allowed above for an Inventory Manager; Frappe's own disable also saves the user's notification
	# settings, which only an administrator may write, so the save runs as Administrator
	me = frappe.session.user
	frappe.set_user("Administrator")
	try:
		doc = frappe.get_doc("User", user)
		doc.enabled = 0
		doc.save()
	finally:
		frappe.set_user(me)
	return {"ok": True}


@frappe.whitelist()
def save_note(doctype: str, name: str, note: str | None = None):
	"""The data-quality fix for notes that say "check": rewrite or clear the note."""
	_staff()
	if doctype not in (ASSET, LINE, "Line Account"):
		frappe.throw(_("Unknown record."))
	frappe.db.set_value(doctype, name, "notes", (note or "").strip() or None)
	return {"ok": True}


# ------------------------------------------------------------------------------ phone actions


@frappe.whitelist()
def phone_action(asset: str, action: str, to_user: str | None = None, reason: str | None = None,
		repairer: str | None = None, fault: str | None = None):
	"""The phone ··· menu: Transfer to…, Take out / Check in, Report lost, Send for repair.
	Each is the same movement the IT Desk makes (screens.act)."""
	_staff()
	from vertex_inventory.movement_rules import SIMS_REMOVED
	from vertex_inventory.screens import act

	status = frappe.db.get_value(ASSET, asset, "status")
	if action == "Transfer":
		if not to_user:
			frappe.throw(_("Choose who gets it."))
		kind = "Issue" if status == "In store" else "Transfer"
		r = act(kind, ASSET, asset, {"to_holder_type": "Person", "to_user": to_user})
		r["slip"] = r.get("movement")
		return r
	if action in ("Take out", "Check in"):
		return act(action, ASSET, asset, {"reason": reason})
	if action == "Report lost":
		if not (reason or "").strip():
			frappe.throw(_("Say what happened."))
		return act("Report lost", ASSET, asset, {"reason": reason})
	if action == "Send for repair":
		if not (repairer and fault):
			frappe.throw(_("Choose the repairer and say what is wrong."))

		def run():
			if status == "Issued":
				act("Return", ASSET, asset, {"condition": "Damaged", "sims_on_return": SIMS_REMOVED,
					"to_location": frappe.db.get_single_value("Inventory Settings", "default_office_location"),
					"reason": fault})
			elif status == "In store":
				act("Fault found", ASSET, asset, {"condition": "Damaged", "reason": fault})
			return act("Send to repair", ASSET, asset, {"repairer": repairer, "fault": fault})

		return _atomic(run)
	frappe.throw(_("Unknown action."))


@frappe.whitelist()
def team_choices():
	"""Teams for the Team Kit picker (IT and approvers pick any; a team lead gets their own)."""
	sc = scope()
	from vertex_inventory.screens import team_label

	if sc.read_all:
		teams = frappe.get_all("Team", filters={"active": 1}, pluck="name")
	else:
		teams = [sc.team] if sc.team else []
	return sorted(({"team": t, "label": team_label(t)} for t in teams), key=lambda t: t["label"].lower())
