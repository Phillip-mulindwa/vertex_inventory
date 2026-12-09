# Deploying to Frappe Cloud

Do these in order. Nothing here touches the other apps on the site.

## 1. Back up first

- Frappe Cloud → your site → **Backups** → **Schedule a backup now**, with files.
- Wait until it finishes and download the database backup somewhere safe.

## 2. Add the app

1. Frappe Cloud → your **bench group** → **Apps** → **Add app** → *From GitHub*.
2. Pick `Phillip-mulindwa/vertex_inventory` on the branch you deploy from (merge `develop` there first).
3. `vertex_outreach` must already be in the bench group: inventory depends on it (`required_apps`).
   Its **main** branch is enough. Inventory only uses the Team doctype (fields active, team_lead,
   it_partner, display_name) and `team_of_user` / `members` / `pair` from `team.py`, which are all on main.
4. Deploy the bench group, choosing only **vertex_inventory** as the changed app.
5. Site → **Apps** → **Install app** → *vertex_inventory*. Installing runs the migration.

What install creates, only where missing (so later live edits survive):
- the roles Inventory Manager / Approver / Clerk / Team Lead;
- UGX enabled;
- the "Kampala office" location;
- the Phones/Laptops categories and the two starter kits;
- the mobile networks: EE, O2, Vodafone, Three, giffgaff, Lebara, Lycamobile, Voxi (UK) and MTN, Airtel (Uganda);
- default settings.

It does not change the site's default currency or country.

## 3. Site settings

1. **Time zone: leave System Settings as it is.** Changing it would shift existing outreach data.
   The schedule times in Inventory Settings are always **Kampala times**. If the site's zone is not
   Africa/Kampala, the jobs convert, so they still fire at the Kampala times. The Settings form shows
   each time in Kampala and in site time.
2. **Currency UGX** is enabled by install. If it isn't, open Currency → UGX → tick Enabled.
3. **Outgoing Email Account**: set one up and tick *Default Outgoing*. Without it, alerts still
   appear as Desk notifications; nothing fails.
4. **Scheduler on**: Frappe Cloud → site → enable the scheduler if it is off. Jobs run every 15 minutes.

## 4. Inventory Settings

Open **Inventory Settings** and check:
- the office location;
- the take-out return time;
- inactive line days, and the default country code (+44) for numbers typed with a leading 0;
- Mobile Network: set *Inactivity warning days* on any network that cuts lines sooner (empty uses
  the setting above);
- the approval limits (purchase / expense) and the receipt limit;
- the weekly check day and times (default Friday 15:00–18:00, reminder Saturday 09:00,
  escalation and summary Monday 10:00);
- the check mode (Both);
- spot checks per team;
- *Weekly summary to*;
- the member and lead kits;
- device agreements (warning only until you switch on *Require a device agreement*).

Add the month's **Inventory Exchange Rate** for every non-UGX currency you buy in (GBP). The
Overview warns when a month has spending in a currency with no rate.

## 5. Roles

User → Roles. Give only these:

| Person | Role |
| --- | --- |
| Phillip | Inventory Manager |
| Mercy, Galila | Inventory Approver (add Inventory Manager too if they should manage) |
| The two IT clerks | Inventory Clerk |
| The four team leads | Inventory Team Lead |

Everyone else needs no inventory role: they see what they hold on **My Items**.

## 6. Check the teams

Open every **Team** (vertex_outreach). Each active team needs a **Team lead** and an **IT partner**:
- team leads see their team through these fields;
- weekly checks are verified by the team lead;
- team-held items appear on the lead's weekly check.

Labels show "<IT partner>'s team". Never rename teams for inventory: nothing in the app depends on
team names.

## 7. Count day

1. Collect every device, SIM and box in one place, or visit each team.
2. Print labels as you go, or after the asset import.
3. Open **Count Day** (Inventory Managers only). Do the files in order:
   1. Assets
   2. Phone lines
   3. Line accounts
   4. Bulk stock
4. For each: download the template (or use your prepared file with the same columns), upload, **Dry
   run**, fix every listed row, then **Import**. Holders can be full names (they must match exactly one
   enabled user) or login emails; blank means the store. Phones are referred to by their label.
   Numbers can be UK (+44 / 07…) or Ugandan. A phone can hold several eSIMs.

Each file imports completely or not at all. Keep files to a few hundred rows; split bigger ones by
team so a single upload never times out.

5. Holders get one notification and confirm their items on **My Items**.
6. Spot-check a few: IT Desk → scan → the holder and SIMs should match.

## 8. Rollback

- **A bad import**: an Inventory Manager can cancel the movements it made, newest first.
  Records with no movements can be deleted. For a whole bad file, restoring the backup from step 1 is quicker.
- **Remove the app**: Site → Apps → *vertex_inventory* → Uninstall. This drops the inventory tables
  only. Then remove it from the bench group and deploy.
- **Undo everything**: Site → **Restore** the backup from step 1 (database and files).
