# Copyright (c) 2026, Vertex International Recruitment and contributors
# For license information, please see license.txt

"""Purchases, expenses, airtime batches, repair jobs, exchange rates and who sees money."""

import frappe
from frappe.utils import add_days, flt, today

from vertex_inventory import approval
from vertex_inventory.money import month_start
from vertex_inventory.movement_rules import ASSET, LINE
from vertex_inventory.tests.test_movements import HOLDER, MovementCase
from vertex_inventory.tests.utils import (
	APPROVER_USER, CLERK_USER, MANAGER_USER, approve_as, bulk_item, category, force, imei, laptops, location,
	make_asset, make_line, make_user, move, phones, state, stock,
)
from vertex_inventory.vertex_inventory.doctype.repair_job import repair_job as jobs

CLERK_2 = "inv.clerk2@example.com"
BIG = 10**12


def as_user(user, fn, *args, **kw):
	current = frappe.session.user
	frappe.set_user(user)
	try:
		return fn(*args, **kw)
	finally:
		frappe.set_user(current)


def settings(**values):
	for field, value in values.items():
		frappe.db.set_single_value("Inventory Settings", field, value)


def rate(currency, value, day=None):
	name = f"{currency}-{month_start(day or today())[:7]}"
	if frappe.db.exists("Inventory Exchange Rate", name):
		frappe.db.set_value("Inventory Exchange Rate", name, "rate_to_ugx", value)
	else:
		frappe.get_doc({"doctype": "Inventory Exchange Rate", "currency": currency, "month": day or today(),
			"rate_to_ugx": value}).insert()
	return name


def supplier():
	name = "_Test Inv Shop"
	if not frappe.db.exists("Inventory Supplier", name):
		frappe.get_doc({"doctype": "Inventory Supplier", "supplier_name": name, "supplier_type": "Shop"}).insert()
	return name


def purchase(lines, units=(), submit=True, **header):
	doc = frappe.get_doc({"doctype": "Equipment Purchase", "supplier": supplier(), "lines": list(lines),
		"units": list(units), "receipt": "/files/receipt.png", **header})
	doc.insert()
	if submit:
		doc.submit()
	return doc


def phones_line(qty=2, price=500000):
	return {"item_kind": "Asset", "category": phones(), "make": "Tecno", "model": "Spark", "qty": qty,
		"unit_price": price}


def phone_units(*seeds, line_no=1):
	return [{"line_no": line_no, "imei_1": imei(s)} for s in seeds]


def expense(expense_type="Accessory", submit=True, **kw):
	doc = frappe.get_doc({"doctype": "Equipment Expense", "expense_type": expense_type, "amount": 10000,
		"receipt": "/files/r.png", **kw})
	doc.insert()
	if submit:
		doc.submit()
	return doc


class FinanceCase(MovementCase):
	def setUp(self):
		super().setUp()
		settings(purchase_approval_threshold=BIG, expense_approval_threshold=BIG, receipt_required_above=BIG)
		make_user(CLERK_USER, "Inventory Clerk")
		make_user(CLERK_2, "Inventory Clerk")
		make_user(APPROVER_USER, "Inventory Approver")
		make_user(MANAGER_USER, "Inventory Manager")


class TestPurchase(FinanceCase):
	def test_purchase_creates_assets_lines_stock_and_receive(self):
		item = bulk_item()
		doc = purchase(
			[phones_line(2, 500000), {"item_kind": "Phone Line", "qty": 1, "unit_price": 10000},
				{"item_kind": "Bulk Item", "bulk_item": item, "qty": 5, "unit_price": 2000}],
			phone_units(101, 102) + [{"line_no": 2, "number": "0772300001", "network": "MTN", "iccid": "8925600000000000101"}],
			to_location=self.store, invoice_no="INV-9")
		self.assertEqual((doc.total, doc.total_ugx, doc.exchange_rate), (1020000, 1020000, 1))
		assets = frappe.get_all(ASSET, filters={"purchase": doc.name}, fields=["*"], order_by="name")
		self.assertEqual(len(assets), 2)
		for a in assets:
			self.assertEqual((a.status, a.holder_type, a.location, a.purchase_price, a.currency, a.supplier,
				a.opening_stock, a.total_cost_ugx, a.make), ("In store", "Store", self.store, 500000, "UGX",
				supplier(), 0, 500000, "Tecno"))
		self.assertEqual({a.imei_1 for a in assets}, {imei(101), imei(102)})
		line = frappe.get_doc(LINE, "+256772300001")
		self.assertEqual((line.status, line.holder_type, line.purchase, line.purchase_price, line.total_cost_ugx),
			("Off", "Store", doc.name, 10000, 10000))
		self.assertEqual(stock(item, self.store), 5)
		receive = frappe.get_doc("Inventory Movement", doc.receive_movement)
		self.assertEqual((receive.movement_type, receive.docstatus, receive.purchase, len(receive.items)),
			("Receive", 1, doc.name, 4))

	def test_to_location_defaults_to_office(self):
		doc = purchase([phones_line(1)], phone_units(111), submit=False)
		self.assertEqual(doc.to_location, self.office)

	def test_unit_count_must_match(self):
		self.assertRefused(purchase, [phones_line(2)], phone_units(121), contains="has 1 unit rows")
		self.assertRefused(purchase, [{"item_kind": "Phone Line", "qty": 1, "unit_price": 1}], [],
			contains="has 0 unit rows")
		self.assertRefused(purchase, [{"item_kind": "Bulk Item", "bulk_item": bulk_item(), "qty": 1, "unit_price": 1}],
			[{"line_no": 1, "serial_no": "X"}], contains="not an Asset or Phone Line line")

	def test_duplicates_and_bad_values_refused(self):
		self.assertRefused(purchase, [phones_line(2)], [{"line_no": 1, "imei_1": imei(131)},
			{"line_no": 1, "imei_2": imei(131)}], contains="also on unit 1")
		make_asset(imei_1=imei(132), serial_no="SN-P-1")
		self.assertRefused(purchase, [phones_line(1)], phone_units(132), contains="already on")
		self.assertRefused(purchase, [phones_line(1)], [{"line_no": 1, "serial_no": "SN-P-1"}], contains="already on")
		self.assertRefused(purchase, [phones_line(1)], [{"line_no": 1, "imei_1": "123"}], contains="15 digits")
		make_line("0772300002")
		line = {"item_kind": "Phone Line", "qty": 2, "unit_price": 1}
		self.assertRefused(purchase, [line], [{"line_no": 1, "number": "0772300003", "network": "MTN"},
			{"line_no": 1, "number": "+256772300003", "network": "MTN"}], contains="also on unit 1")
		self.assertRefused(purchase, [dict(line, qty=1)], [{"line_no": 1, "number": "0772300002", "network": "MTN"}],
			contains="already exists")
		self.assertRefused(purchase, [dict(line, qty=1)], [{"line_no": 1, "number": "12", "network": "MTN"}],
			contains="not a phone number")

	def test_cancel_deletes_untouched_items(self):
		item = bulk_item()
		doc = purchase([phones_line(1), {"item_kind": "Phone Line", "qty": 1, "unit_price": 5},
			{"item_kind": "Bulk Item", "bulk_item": item, "qty": 3, "unit_price": 1}],
			phone_units(141) + [{"line_no": 2, "number": "0772300011", "network": "Airtel"}], to_location=self.store)
		tag = frappe.get_all(ASSET, filters={"purchase": doc.name}, pluck="name")[0]
		as_user(MANAGER_USER, doc.cancel)
		self.assertFalse(frappe.db.exists(ASSET, tag))
		self.assertFalse(frappe.db.exists(LINE, "+256772300011"))
		self.assertEqual(stock(item, self.store), 0)
		self.assertEqual(frappe.db.get_value("Inventory Movement", doc.receive_movement, "docstatus"), 2)
		self.assertGreater(make_asset(category=phones()).name, tag)  # its number is not handed out again

	def test_cancel_refused_once_items_are_used(self):
		doc = purchase([phones_line(2), {"item_kind": "Phone Line", "qty": 1, "unit_price": 5}],
			phone_units(151, 152) + [{"line_no": 2, "number": "0772300021", "network": "MTN"}])
		first, second = frappe.get_all(ASSET, filters={"purchase": doc.name}, pluck="name", order_by="name")
		move("Issue", [first], to_holder_type="Person", to_user=HOLDER)
		frappe.get_doc({"doctype": "Repair Job", "asset": second, "repairer": "_Test Inv Repairer", "fault": "x"}).insert()
		frappe.get_doc({"doctype": "Line Account", "line": "+256772300021", "app": "WhatsApp",
			"activated_using_person": "A Person"}).insert()
		draft = move("Remove SIM", ["+256772300021"], submit=False)
		err = self.assertRefused(as_user, MANAGER_USER, doc.cancel, contains="cannot be cancelled")
		for text in (first, "repair job", "line account", draft.name, "(draft)"):
			self.assertIn(text, str(err))
		self.assertTrue(frappe.db.exists(ASSET, first))

	def test_only_manager_cancels_and_receive_is_purchase_only(self):
		doc = purchase([phones_line(1)], phone_units(161))
		self.assertRefused(as_user, CLERK_USER, doc.cancel)
		receive = frappe.get_doc("Inventory Movement", doc.receive_movement)
		self.assertRefused(as_user, MANAGER_USER, receive.cancel, contains="Cancel the purchase")
		self.assertRefused(move, "Receive", [make_asset().name], to_location=self.store,
			contains="made only by an Equipment Purchase")

	def test_approval_above_threshold(self):
		settings(purchase_approval_threshold=100000)
		doc = as_user(CLERK_USER, purchase, [phones_line(1, 500000)], phone_units(171), submit=False)
		self.assertTrue(doc.needs_approval())
		self.assertRefused(as_user, CLERK_USER, doc.submit, contains="needs an Inventory Approver")
		doc.reload()
		self.assertRefused(as_user, CLERK_USER, approval.approve, doc.doctype, doc.name, contains="Only an Inventory")
		as_user(APPROVER_USER, approval.approve, doc.doctype, doc.name)
		doc.reload()
		doc.lines[0].unit_price = 550000  # an edit after approval clears it
		as_user(CLERK_USER, doc.save)
		self.assertIsNone(frappe.db.get_value("Equipment Purchase", doc.name, "approved_by"))
		as_user(APPROVER_USER, approval.approve, doc.doctype, doc.name)
		doc.reload()
		as_user(CLERK_USER, doc.submit)
		small = as_user(CLERK_USER, purchase, [phones_line(1, 50000)], phone_units(172), submit=False)
		self.assertRefused(as_user, APPROVER_USER, approval.approve, small.doctype, small.name,
			contains="does not need approval")
		as_user(CLERK_USER, small.submit)

	def test_typed_approval_refused(self):
		settings(purchase_approval_threshold=0)
		doc = as_user(CLERK_USER, purchase, [phones_line(1)], phone_units(175), submit=False)
		self.assertRefused(as_user, CLERK_USER, frappe.client.set_value, "Equipment Purchase", doc.name,
			"approved_by", APPROVER_USER, contains="Approve action")

	def test_receipt_required_above_limit(self):
		settings(receipt_required_above=100)
		self.assertRefused(purchase, [phones_line(1, 500)], phone_units(181), receipt=None, contains="receipt")
		purchase([phones_line(1, 50)], phone_units(182), receipt=None)

	def test_foreign_currency_converts_and_freezes(self):
		rate("USD", 3700)
		draft = purchase([phones_line(1, 100)], phone_units(191), currency="USD", submit=False)
		self.assertEqual((draft.exchange_rate, draft.total_ugx), (3700, 370000))
		rate("USD", 3750)  # drafts follow the rate...
		draft.save()
		self.assertEqual(draft.total_ugx, 375000)
		draft.submit()
		asset = frappe.get_all(ASSET, filters={"purchase": draft.name}, fields=["purchase_price", "currency"])[0]
		self.assertEqual((asset.purchase_price, asset.currency), (375000, "UGX"))
		rate("USD", 4000)  # ...submitted ones keep theirs
		self.assertEqual(frappe.db.get_value("Equipment Purchase", draft.name, "total_ugx"), 375000)
		self.assertRefused(purchase, [phones_line(1, 100)], phone_units(192), currency="EUR",
			contains="no EUR to UGX rate")

	def test_opening_stock_is_automatic(self):
		hand = make_asset()
		self.assertEqual(hand.opening_stock, 1)
		byod = make_asset(ownership="Personal (BYOD)", byod_owner_name="Jane")
		self.assertEqual(byod.opening_stock, 0)
		frappe.client.set_value(ASSET, hand.name, "opening_stock", 0)
		self.assertEqual(frappe.db.get_value(ASSET, hand.name, "opening_stock"), 1)
		doc = purchase([phones_line(1)], phone_units(195))
		self.assertEqual(frappe.db.get_value(ASSET, {"purchase": doc.name}, "opening_stock"), 0)
		self.assertRefused(frappe.client.set_value, ASSET, hand.name, "purchase", doc.name, contains="set only by its purchase")
		self.assertIsNone(make_asset(purchase=doc.name).purchase)


class TestExchangeRate(FinanceCase):
	def test_one_rate_per_month_and_currency(self):
		name = rate("USD", 3700, "2026-11-17")
		self.assertEqual(frappe.db.get_value("Inventory Exchange Rate", name, "month").isoformat(), "2026-11-01")
		self.assertRefused(frappe.get_doc({"doctype": "Inventory Exchange Rate", "currency": "USD",
			"month": "2026-11-03", "rate_to_ugx": 1}).insert)
		self.assertRefused(frappe.get_doc({"doctype": "Inventory Exchange Rate", "currency": "UGX",
			"month": "2026-11-03", "rate_to_ugx": 1}).insert, contains="reporting currency")
		rate("USD", 3600, "2026-12-01")  # another month is fine


class TestExpense(FinanceCase):
	def test_airtime_sets_last_top_up_and_cancel_recomputes(self):
		line = make_line("0772300101").name
		early = expense("Airtime", line=line, expense_date=add_days(today(), -5))
		late = expense("Airtime", line=line, expense_date=today())
		self.assertEqual(str(state(LINE, line)["last_top_up"]), today())
		as_user(MANAGER_USER, late.cancel)
		self.assertEqual(state(LINE, line)["last_top_up"], add_days(today(), -5))
		as_user(MANAGER_USER, early.cancel)
		self.assertIsNone(state(LINE, line)["last_top_up"])

	def test_type_rules_and_retired_items(self):
		self.assertRefused(expense, "Airtime", contains="needs the line")
		self.assertRefused(expense, "Data bundle", contains="needs the line")
		self.assertRefused(expense, "Repair", contains="needs the asset")
		asset = make_asset().name
		force(ASSET, asset, status="Retired")
		self.assertRefused(expense, "Accessory", asset=asset, contains="Retired")
		line = make_line("0772300102").name
		force(LINE, line, status="Retired")
		self.assertRefused(expense, "Airtime", line=line, contains="Retired")
		expense("Other", asset=asset)

	def test_no_airtime_or_data_for_lost_lines(self):
		line = make_line("0772300104").name
		force(LINE, line, status="Lost")
		for expense_type in ("Airtime", "Data bundle"):
			with self.subTest(expense_type=expense_type):
				self.assertRefused(expense, expense_type, line=line, contains="is Lost")
		for expense_type in ("SIM replacement", "Other"):  # other types stay allowed on Lost items
			self.assertEqual(expense(expense_type, line=line).docstatus, 1)
		asset = make_asset().name
		force(ASSET, asset, status="Lost or stolen")
		self.assertEqual(expense("Accessory", asset=asset).docstatus, 1)

	def test_total_cost_follows_expenses(self):
		asset = make_asset(purchase_price=100000).name
		self.assertEqual(frappe.db.get_value(ASSET, asset, "total_cost_ugx"), 100000)
		e = expense("Accessory", asset=asset, amount=20000)
		self.assertEqual(frappe.db.get_value(ASSET, asset, "total_cost_ugx"), 120000)
		as_user(MANAGER_USER, e.cancel)
		self.assertEqual(frappe.db.get_value(ASSET, asset, "total_cost_ugx"), 100000)
		line = make_line("0772300103").name
		e = expense("Data bundle", line=line, amount=5000)
		self.assertEqual(frappe.db.get_value(LINE, line, "total_cost_ugx"), 5000)
		as_user(MANAGER_USER, e.cancel)
		self.assertEqual(frappe.db.get_value(LINE, line, "total_cost_ugx"), 0)

	def test_foreign_expense_frozen(self):
		rate("USD", 3700)
		e = expense("Accessory", currency="USD", amount=10)
		self.assertEqual(e.amount_ugx, 37000)
		rate("USD", 5000)
		e.reload()
		self.assertEqual(e.amount_ugx, 37000)

	def test_approval_and_receipt(self):
		settings(expense_approval_threshold=50000, receipt_required_above=1000)
		self.assertRefused(expense, "Accessory", amount=5000, receipt=None, contains="receipt")
		small = as_user(CLERK_USER, expense, "Accessory", amount=5000)
		self.assertEqual(small.docstatus, 1)
		big = as_user(CLERK_USER, expense, "Accessory", amount=60000, submit=False)
		self.assertRefused(as_user, CLERK_USER, big.submit, contains="needs an Inventory Approver")
		big.reload()
		as_user(APPROVER_USER, approval.approve, big.doctype, big.name)
		big.reload()
		big.amount = 70000
		as_user(CLERK_USER, big.save)
		self.assertIsNone(frappe.db.get_value("Equipment Expense", big.name, "approved_by"))


class TestAirtimeBatch(FinanceCase):
	def batch(self, rows, submit=True, **kw):
		doc = frappe.get_doc({"doctype": "Airtime Batch", "month": today(), "top_up_date": today(),
			"receipt": "/files/r.png", "rows": rows, **kw})
		doc.insert()
		if submit:
			doc.submit()
		return doc

	def test_one_expense_per_row_and_cancel_all(self):
		settings(expense_approval_threshold=10000)
		a, b = make_line("0772300201").name, make_line("0772300202").name
		doc = as_user(CLERK_USER, self.batch, [{"line": a, "amount": 8000}, {"line": b, "amount": 7000}], submit=False)
		self.assertRefused(as_user, CLERK_USER, doc.submit, contains="needs an Inventory Approver")
		doc.reload()
		as_user(APPROVER_USER, approval.approve, doc.doctype, doc.name)
		doc.reload()
		as_user(CLERK_USER, doc.submit)
		expenses = frappe.get_all("Equipment Expense", filters={"airtime_batch": doc.name},
			fields=["name", "line", "amount_ugx", "docstatus", "approved_by", "expense_type"], order_by="line")
		self.assertEqual([(e.line, e.amount_ugx, e.docstatus, e.approved_by, e.expense_type) for e in expenses],
			[(a, 8000, 1, APPROVER_USER, "Airtime"), (b, 7000, 1, APPROVER_USER, "Airtime")])
		self.assertEqual(str(state(LINE, a)["last_top_up"]), today())
		self.assertEqual(doc.total_ugx, 15000)
		single = frappe.get_doc("Equipment Expense", expenses[0].name)
		self.assertRefused(as_user, MANAGER_USER, single.cancel, contains="cancel the batch")
		doc.reload()
		as_user(MANAGER_USER, doc.cancel)
		self.assertEqual(set(frappe.get_all("Equipment Expense", filters={"airtime_batch": doc.name}, pluck="docstatus")),
			{2})
		self.assertIsNone(state(LINE, a)["last_top_up"])

	def test_row_rules(self):
		a, lost = make_line("0772300211").name, make_line("0772300212").name
		force(LINE, lost, status="Lost")
		self.assertRefused(self.batch, [{"line": a, "amount": 1}, {"line": a, "amount": 2}], contains="already in this batch")
		self.assertRefused(self.batch, [{"line": lost, "amount": 1}], contains="is Lost")
		self.assertRefused(self.batch, [{"line": a, "amount": 1}], top_up_date=add_days(month_start(today()), -1),
			contains="in the batch's month")


class TestRepairJob(FinanceCase):
	def job(self, asset, **kw):
		return frappe.get_doc({"doctype": "Repair Job", "asset": asset, "repairer": "_Test Inv Repairer",
			"fault": "Charging port", "expected_return": add_days(today(), 3), **kw}).insert()

	def test_fixed_with_cost(self):
		asset = make_asset(sim_slots=1).name
		move("Fault found", [asset])
		job = self.job(asset)
		self.assertEqual(job.status, "Open")
		jobs.send(job.name)
		job.reload()
		self.assertEqual((state(ASSET, asset)["status"], job.sent_on.isoformat()), ("In repair", today()))
		self.assertRefused(jobs.send, job.name, contains="already sent")
		jobs.mark_returned(job.name, "Fixed", 45000)
		job.reload()
		self.assertEqual((job.status, job.outcome, job.cost), ("Returned", "Fixed", 45000))
		self.assertEqual((state(ASSET, asset)["status"], state(ASSET, asset)["location"]), ("In store", self.office))
		exp = frappe.get_doc("Equipment Expense", job.expense)
		self.assertEqual((exp.docstatus, exp.expense_type, exp.asset, exp.repair_job, exp.amount),
			(0, "Repair", asset, job.name, 45000))
		exp.receipt = "/files/r.png"
		exp.save()
		exp.submit()
		self.assertEqual(frappe.db.get_value("Repair Job", job.name, "status"), "Closed")
		self.assertEqual(frappe.db.get_value(ASSET, asset, "total_cost_ugx"), 45000)
		as_user(MANAGER_USER, exp.cancel)
		self.assertEqual(frappe.db.get_value("Repair Job", job.name, "status"), "Returned")

	def test_not_fixable_then_retire(self):
		asset = make_asset(category=category("Networking", "Asset", "RT")).name
		move("Fault found", [asset])
		job = self.job(asset)
		jobs.send(job.name)
		jobs.mark_returned(job.name, "Not fixable", 0)
		job.reload()
		self.assertEqual((job.status, job.expense, job.return_movement), ("Closed", None, None))
		self.assertEqual(state(ASSET, asset)["status"], "In repair")
		doc = move("Retire", [asset], submit=False)
		approve_as(doc.name)
		doc.reload()
		doc.submit()
		self.assertEqual(state(ASSET, asset)["status"], "Retired")

	def test_send_needs_check_and_no_sims(self):
		asset = make_asset(sim_slots=1).name
		job = self.job(asset)
		self.assertRefused(jobs.send, job.name, contains="needs it to be Needs check")
		move("Fault found", [asset])
		line = make_line("0772300301").name
		move("Insert SIM", [{"item": line, "device": asset, "slot": "Slot 1"}])
		self.assertRefused(jobs.send, job.name, contains="Remove the SIMs first")
		self.assertRefused(jobs.mark_returned, job.name, "Fixed", 0, contains="Send the job first")

	def test_system_fields_and_overdue(self):
		asset = make_asset().name
		move("Fault found", [asset])
		job = self.job(asset, expected_return=add_days(today(), -2), status="Closed", cost=5)
		self.assertEqual((job.status, job.cost), ("Open", None))
		self.assertRefused(frappe.client.set_value, "Repair Job", job.name, "status", "Closed", contains="set by Send")
		self.assertNotIn(job.name, jobs.overdue_jobs())  # not sent yet
		jobs.send(job.name)
		self.assertIn(job.name, jobs.overdue_jobs())
		self.assertTrue(frappe.get_doc("Repair Job", job.name).is_overdue)


class TestFinancePermissions(FinanceCase):
	def test_clerks_see_only_their_own_money_records(self):
		mine = as_user(CLERK_USER, purchase, [phones_line(1)], phone_units(401), submit=False)
		theirs = as_user(CLERK_2, purchase, [phones_line(1)], phone_units(402), submit=False)
		listed = set(as_user(CLERK_USER, frappe.get_list, "Equipment Purchase", pluck="name"))
		self.assertIn(mine.name, listed)
		self.assertNotIn(theirs.name, listed)
		self.assertFalse(frappe.has_permission("Equipment Purchase", doc=theirs.name, user=CLERK_USER))
		self.assertTrue(frappe.has_permission("Equipment Purchase", doc=theirs.name, user=APPROVER_USER))
		self.assertFalse(frappe.has_permission("Equipment Purchase", "write", doc=theirs.name, user=APPROVER_USER))
		as_user(CLERK_USER, mine.submit)  # a clerk submits their own purchase
		e = as_user(CLERK_2, expense, "Accessory")
		self.assertFalse(frappe.has_permission("Equipment Expense", doc=e.name, user=CLERK_USER))

	def test_clerk_cannot_read_prices_and_others_see_no_money(self):
		doc = purchase([phones_line(1, 800000)], phone_units(411))
		asset = frappe.db.get_value(ASSET, {"purchase": doc.name})
		seen = as_user(CLERK_USER, frappe.client.get, ASSET, asset)
		self.assertFalse(seen.get("purchase_price"))
		self.assertFalse(seen.get("total_cost_ugx"))
		self.assertEqual(as_user(APPROVER_USER, frappe.client.get, ASSET, asset).total_cost_ugx, 800000)
		lead = make_user("inv.lead@example.com", "Inventory Team Lead")
		for doctype in ("Equipment Purchase", "Equipment Expense", "Airtime Batch", "Repair Job"):
			for user in (lead, HOLDER):
				self.assertFalse(frappe.has_permission(doctype, "read", user=user), (doctype, user))
			self.assertTrue(frappe.has_permission(doctype, "export", user=MANAGER_USER), doctype)
			for user in (CLERK_USER, APPROVER_USER):
				self.assertFalse(frappe.has_permission(doctype, "export", user=user), (doctype, user))
				self.assertFalse(frappe.has_permission(doctype, "cancel", user=user), (doctype, user))
