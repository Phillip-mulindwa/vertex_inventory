# vertex_inventory

Inventory for Vertex International Recruitment: assets, phone lines, line accounts, bulk items, kits.
## Stack
- Frappe v15, test site `vertex.localhost`. App lives in `apps/vertex_inventory`, branch `develop`.
- Depends on `vertex_outreach` (`required_apps`). ERPNext is on the bench but NOT installed on this
  site; it may be later, so keep the `Inventory*` names. Never create DocTypes named Asset, Location or Supplier.
- Never start Redis or bench yourself. If Redis is down, stop and tell the user to run `bench start`.

## Hard rules
- Never modify any other app (vertex_outreach, frappe, erpnext, hrms...). Reading them is fine.
- No Playwright, browsers or new system packages.
- Commits: small, plain English ("Add phone line records"). No `feat:`-style prefixes, no
  Co-Authored-By or Claude attribution. Never push; the user pushes.
- If a brief is unclear or conflicts with the code, stop and ask before guessing.
- Never hardcode team names ("Team 1", "Gilbert"); live names differ from the test site.
- Starting data (roles, locations, categories, kits, UGX) is created in `install.py` only when
  missing. No fixtures, so live edits survive migrate.

## DocTypes (module "Vertex Inventory")
Inventory Settings (single), Inventory Category (tree; Asset/Bulk, tag_prefix), Inventory Location,
Inventory Supplier, Inventory Asset (VTX-{tag_prefix}-#### / BYOD-####, named in the controller so
numbers are never reused), Phone Line (named by number, +256...), Line Account, Bulk Item (stock rows),
Kit Template, Inventory Movement, Inventory Exchange Rate, Equipment Purchase, Equipment Expense,
Airtime Batch, Repair Job, Inventory Alert Log, Stock Count, Weekly Check, Device Agreement (plus child tables).

## Custody protection (`custody.py`)
- Status/custody fields on Inventory Asset and Phone Line, and Bulk Item stock rows, change ONLY
  while `frappe.flags.inventory_movement` is True. Otherwise validate() throws
  "This can only be changed through an inventory movement." This covers form, REST and set_value.
- New asset: In store / Store / no holder. New line: Off / Store / no holder / Loose. Always.
- Set the flag only around the movement's own saves, in try/finally.

## Movements
- Inventory Movement (submittable) is the only way custody changes. Every type is defined once in
  `movement_rules.py` (RULES); `movement_engine.py` applies it in on_submit after SELECT … FOR UPDATE
  and undoes it on cancel only if the item still matches after_state. Add a type there, nowhere else.
- Retire / Retire line / Write off stock need `approve()` by an Approver (not the creator unless Manager).

## Finance (reporting currency UGX)
- `money.py`: currency + exchange_rate (that month's Inventory Exchange Rate, required unless UGX);
  the UGX amount follows the draft and is frozen at submit. Receipts required above the settings limit.
- `approval.py` is the ONE approval helper (movements, purchases, expenses, airtime batches); docs
  define needs_approval / approval_key / approval_label. Never copy it.
- A purchase creates the assets/lines and one "Receive" movement; cancel only while items are untouched.
- `costs.py`: total_cost_ugx = purchase price + submitted expenses. Clerks see only their own money records.

## Teams and permissions (`permissions.py`)
- A user's team = `vertex_outreach.vertex_outreach.doctype.team.team.team_of_user(user)`. Call it
  read-only; never copy or change it, never modify the Team DocType.
- Manager/Approver/Clerk see all records; Inventory Team Lead sees their team's; everyone sees
  what they hold. Only Inventory Manager exports. Prices (permlevel 1): Manager edits, Approver reads.

## Checks and schedulers (`schedulers.py`, `weekly.py`, `alerts.py`)
- One cron entry (every 15 min) runs `schedulers.run()`; each job decides from
  `frappe.utils.now_datetime()` (System Settings time zone = Kampala on live) whether it is due.
  Never hardcode a time zone. Every alert claims a unique Inventory Alert Log key first (no double sends).
- Weekly Checks and Stock Counts never change records: they raise DRAFT movements (with source_name) and
  IT to-dos (ToDo role Inventory Clerk). Mark/Clear at risk are system-only movements (SYSTEM_FLAG).
- Tests freeze time with `tests.utils.frozen()` (freezegun is not installed); never use the real clock.

## Screens, imports, reports
- Desk pages (`vertex_inventory/page/`): IT Desk, My Items, Team Kit, Inventory Overview, Approvals,
  Count Day. Their server side is `screens.py` / `count_day.py`; every whitelisted method checks the
  caller itself and makes the same movements a form would. Shared CSS/JS: `public/` (scoped `.vxi`).
- Count day: dry run = real import in a savepoint, rolled back; import keeps a file only if every row passes.
- Labels: `labels.py` (QR = asset URL). 13 script reports in `report/`; export follows ref_doctype
  (Manager only); money reports call `report_utils.money_only()`.

## Tests (frappe test framework, `vertex_inventory/tests/`)
- Migrate first after DocType changes. Whole app: `bench --site vertex.localhost run-tests --app vertex_inventory`
- One module: `bench --site vertex.localhost run-tests --module vertex_inventory.tests.test_protection`

## Reporting
Report back briefly (the brief sets the line limit). Track parts in PROGRESS.md, choices in DECISIONS.md.
