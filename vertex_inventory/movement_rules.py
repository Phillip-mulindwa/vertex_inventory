# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Every inventory movement, defined once.

Each movement type has one Rule. The engine (movement_engine.py), the Inventory Movement
DocType's options, the form, permissions and the tests all read this table; nothing else lists
the types. A Rule says which items it moves, from which states, to which state, what happens to
custody and location, and which header fields it needs. Anything a table cannot express is a
named `check` or `effect` that the engine implements."""

from dataclasses import dataclass, field

ASSET = "Inventory Asset"
LINE = "Phone Line"
BULK = "Bulk Item"

# custody
TO = "to"  # to the header's Person or Team
STORE = "store"  # back to the store: no holder, no team
KEEP = "keep"

# asset location
OFFICE = "office"  # header to_location, else Inventory Settings' default office location
REQUIRED = "required"  # header to_location, which must be given
CLEAR = "clear"

LINE_DEAD = ("Lost", "Retired")

# A personal (BYOD) phone is never company stock: it is only recorded (Count in) and has company
# eSIMs installed on it or removed from it (line movements). Every asset movement is refused on it.
BYOD = "Personal (BYOD)"
BYOD_ASSET_MOVEMENTS = ("Count in",)


@dataclass(frozen=True)
class Rule:
	item_type: str | tuple[str, ...]  # a tuple only for Receive, which takes all three
	from_status: tuple[str, ...] | None = None  # allowed current statuses; None = any
	not_from: tuple[str, ...] = ()  # refused current statuses
	to_status: str | None = None  # new status; None = unchanged
	custody: str = KEEP
	location: str = KEEP  # assets only
	held: bool | None = None  # lines: True = must be held by a Person/Team, False = must be in the store
	needs: tuple[str, ...] = ()  # header fields that must be filled
	approval: bool = False  # an Inventory Approver must approve() the draft first
	self_service: bool = False  # a holder may create and submit it for items they hold
	notify: bool = False  # issued to a Person: notify them; they acknowledge()
	checks: tuple[str, ...] = ()  # extra named preconditions
	effects: tuple[str, ...] = ()  # extra named changes
	stock_from: bool = False  # bulk: take qty from the row's from_location
	stock_to: bool = False  # bulk: add qty at the row's to_location (else header to_location)
	person: bool = False  # bulk: the header to_user is the person issued to / returning
	purchase_only: bool = False  # made and undone only by an Equipment Purchase
	system_only: bool = False  # made only by the system (scheduler, airtime), never by hand
	description: str = ""
	extra: dict = field(default_factory=dict)


RULES: dict[str, Rule] = {
	# assets ---------------------------------------------------------------------------------
	"Issue": Rule(ASSET, from_status=("In store",), to_status="Issued", custody=TO, location=OFFICE,
		notify=True, effects=("condition",), description="Store to a person or team."),
	"Return": Rule(ASSET, from_status=("Issued",), to_status="In store", custody=STORE, location=REQUIRED,
		checks=("condition_given", "sims_decided"), effects=("return_status", "condition", "clear_out", "return_sims"),
		description="Back to the store; Damaged goes to Needs check."),
	"Transfer": Rule(ASSET, from_status=("Issued",), to_status="Issued", custody=TO, location=OFFICE,
		notify=True, checks=("not_out", "new_holder"), effects=("condition",),
		description="From one holder to another."),
	"Take out": Rule(ASSET, from_status=("Issued",), self_service=True, checks=("not_out",),
		effects=("take_out",), description="Taken home overnight."),
	"Check in": Rule(ASSET, from_status=("Issued",), checks=("is_out",), effects=("check_in",),
		description="Back from overnight."),
	"Report lost": Rule(ASSET, from_status=("Issued", "In store", "Needs check"), to_status="Lost or stolen",
		self_service=True, effects=("clear_out", "lose_sims"),
		description="Lost or stolen; SIMs inside it are marked Lost too."),
	"Found": Rule(ASSET, from_status=("Lost or stolen",), to_status="Needs check", custody=STORE,
		location=REQUIRED, description="Recovered; checked before reuse."),
	"Fault found": Rule(ASSET, from_status=("In store",), to_status="Needs check", effects=("condition",)),
	"Pass check": Rule(ASSET, from_status=("Needs check",), to_status="In store", effects=("condition",)),
	"Send to repair": Rule(ASSET, from_status=("Needs check",), to_status="In repair", custody=STORE,
		location=CLEAR, needs=("repairer", "fault"), checks=("no_sims_inside",)),
	"Back from repair": Rule(ASSET, from_status=("In repair",), to_status="In store", location=REQUIRED,
		effects=("condition",)),
	"Retire": Rule(ASSET, from_status=("Needs check", "In repair", "Lost or stolen"), to_status="Retired",
		custody=STORE, approval=True, checks=("data_wiped",)),
	# lines ----------------------------------------------------------------------------------
	"Issue line": Rule(LINE, not_from=LINE_DEAD, custody=TO, held=False, notify=True),
	"Return line": Rule(LINE, custody=STORE, held=True, checks=("loose",)),
	"Transfer line": Rule(LINE, not_from=LINE_DEAD, custody=TO, held=True, notify=True, checks=("new_holder",)),
	"Insert SIM": Rule(LINE, not_from=LINE_DEAD, checks=("loose", "slot_free"), effects=("insert_sim",)),
	"Remove SIM": Rule(LINE, checks=("in_phone",), effects=("remove_sim",)),
	"Mark active": Rule(LINE, not_from=LINE_DEAD, to_status="Active", effects=("checked_working", "unblock")),
	"Mark off": Rule(LINE, not_from=LINE_DEAD, to_status="Off"),
	"Mark blocked": Rule(LINE, not_from=LINE_DEAD, to_status="Blocked", needs=("reason",), effects=("block",),
		self_service=True, description="The holder may mark their own number blocked."),
	"Mark disconnected": Rule(LINE, not_from=LINE_DEAD, to_status="Disconnected", effects=("unblock",),
		description="The network has cut the line off."),
	"Report line lost": Rule(LINE, not_from=LINE_DEAD, to_status="Lost", self_service=True),
	"Retire line": Rule(LINE, not_from=("Retired",), to_status="Retired", custody=STORE, approval=True,
		checks=("loose",)),
	# bulk items -----------------------------------------------------------------------------
	"Add stock": Rule(BULK, stock_to=True),
	"Issue stock": Rule(BULK, stock_from=True, person=True),
	"Return stock": Rule(BULK, stock_to=True, person=True, checks=("outstanding",)),
	"Move stock": Rule(BULK, stock_from=True, stock_to=True, checks=("different_locations",)),
	"Write off stock": Rule(BULK, stock_from=True, approval=True),
	# system (scheduler / airtime) --------------------------------------------------------------
	"Mark at risk": Rule(LINE, from_status=("Active", "Off"), to_status="At risk", system_only=True,
		description="No top-up or working check within the inactivity window."),
	"Clear at risk": Rule(LINE, from_status=("At risk",), system_only=True, effects=("status_before_at_risk",),
		description="Topped up: back to the status it had before Mark at risk."),
	"Count in": Rule(ASSET, from_status=("In store",), custody=STORE, location=REQUIRED, system_only=True,
		checks=("never_moved",), description="Opening stock recorded on count day."),
	# purchases --------------------------------------------------------------------------------
	"Receive": Rule((ASSET, LINE, BULK), location=REQUIRED, stock_to=True, purchase_only=True,
		checks=("never_moved",), description="New items from a purchase into the store (created by the purchase)."),
}

MOVEMENT_TYPES = tuple(RULES)
APPROVAL_TYPES = tuple(t for t, r in RULES.items() if r.approval)
SELF_SERVICE_TYPES = tuple(t for t, r in RULES.items() if r.self_service)
NOTIFY_TYPES = tuple(t for t, r in RULES.items() if r.notify)

# the rule applied to the SIMs found inside a phone that is reported lost
LOST_SIM_RULE = "Report line lost"

# a returned phone's SIMs (Inventory Movement.sims_on_return)
SIMS_WITH_PHONE = "Go to the store with the phone"
SIMS_REMOVED = "Remove SIMs, holder keeps them"
REMOVE_SIM_RULE = "Remove SIM"
# a held line that goes back to the store inside its phone (auto-added to a Return; never by hand)
LINE_WITH_PHONE_RULE = Rule(LINE, custody=STORE)

# custody fields recorded in before_state / after_state, per item type
STATE_FIELDS = {
	ASSET: ("status", "holder_type", "holder", "team", "location", "out_overnight", "out_since", "condition"),
	LINE: ("status", "holder_type", "holder", "team", "location_kind", "in_device", "in_slot",
		"last_top_up", "last_checked_working", "blocked_on", "blocked_reason"),
}


def rule(movement_type: str) -> Rule:
	return RULES[movement_type]


def item_types(rule: Rule) -> tuple[str, ...]:
	return rule.item_type if isinstance(rule.item_type, tuple) else (rule.item_type,)
