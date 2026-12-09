# Vertex Inventory

A Frappe v15 app for Vertex International Recruitment. It tracks every device, phone line, app
account and box of accessories: who holds them, where they are, what they cost and whether they
were checked this week.

## What it does

- **Records**:
  - assets (phones and laptops, tagged `VTX-PH-0001`, plus personal `BYOD-0001`)
  - phone lines (`+256…`) and the WhatsApp/other accounts running on them
  - bulk stock per location
  - kit templates
- **Movements**: the only way custody changes. Issue, return, transfer, take out overnight, SIM in/out,
  lost, found, repair and retire. Each is checked against one rules table (`movement_rules.py`) and can be
  undone safely. Retire and write-off need an approver.
- **Money** (reporting currency UGX):
  - purchases create the items they buy
  - expenses, airtime batches and repair jobs, with monthly exchange rates, receipts and approval limits
  - cost of ownership per asset
- **Weekly accountability**:
  - every Friday each holder confirms what they hold (with a photo)
  - IT spot-scans a few items per team
  - team leads verify; missed checks escalate on Monday
- **Alerts**: unacknowledged handovers, overdue take-outs, overdue repairs, lines going inactive,
  low stock, and a weekly summary. Every alert is sent once.
- **Screens**:
  - IT Desk (scan or search, then act)
  - My Items (what I hold, my weekly check)
  - Team Kit (for leads)
  - Overview and Approvals (for managers)
  - Count Day (the first full import)
- **Labels**: QR stickers that open the asset when scanned.
- **Reports**: 13 script reports (holdings, history, lines, kit gaps, losses, costs, warranty,
  spend, repairs, airtime, suppliers, weekly accountability). Only Inventory Managers export.
- **Device agreements**: a warning (or, if switched on, a block) when handing devices to someone
  without a signed agreement.

## Requirements

- Frappe v15, and the `vertex_outreach` app (teams come from its Team DocType; read-only).
- System Settings time zone **Africa/Kampala**: every schedule runs in the site's time zone.
- An outgoing Email Account is optional; without one, alerts go to the Desk notifications only.

## Install

```bash
cd ~/frappe-bench
bench get-app https://github.com/Phillip-mulindwa/vertex_inventory.git --branch develop
bench --site your.site install-app vertex_inventory
bench --site your.site migrate
```

Install creates the four roles and enables UGX. It also creates the default office location, the
Phones/Laptops categories and the two starter kits, plus default settings. Each is created only
where it is missing, so edits made on a live site survive every migrate.

## Roles

| Role | Can |
| --- | --- |
| Inventory Manager | Everything, including cancelling movements, prices, exports and Count Day |
| Inventory Approver | See everything and approve retirements, write-offs and large purchases/expenses |
| Inventory Clerk | Run the IT Desk: issue, return, scan, count, record purchases and expenses |
| Inventory Team Lead | See their team's items, Team Kit, and verify their team's weekly checks |
| Everyone | See what they hold, acknowledge handovers, answer their weekly check, take out or report lost |

## Developing

- Tests: `bench --site vertex.localhost run-tests --app vertex_inventory`. Migrate first after DocType
  changes. Tests freeze time with `tests/utils.frozen()` and never use the real clock.
- `CLAUDE.md` has the rules for working on this app.
- `DECISIONS.md` lists the choices made where the brief left room.
- `RUNBOOK.md` is for IT clerks; `DEPLOY.md` is for going live.

MIT licensed.
