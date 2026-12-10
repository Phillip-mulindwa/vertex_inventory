# IT clerk runbook

Plain steps for everyday work. Almost everything starts on the **IT Desk**
(Inventory workspace → IT Desk).

**The one rule:** status, holder and location change only through a movement. You can't edit
them on the asset or line form. That's on purpose: every change is recorded and can be undone.

## Devices (start here)

Open **Devices** (it opens first for inventory roles).
- Type a number in any form (`+44 7404 991304`, `07404991304`, the last 6 digits), a name or a phone.
  A number answers in one sentence: who uses it, on which phone, where its eSIM lives, its status.
- Click a person to see their phones (each with its numbers), laptops and other items.
- Tap a status chip to mark a number Active or Blocked (pick the reason). After blocking, you can
  **Replace with a spare** straight away.
- Use **···** on a number to move it to another phone, change its eSIM phone, mark it lost or see
  its history. Use **···** on a phone to transfer it, take it out or check it in, send it for repair
  or report it lost.
- **+ Add number** records a number, gives it to the phone's person, installs the eSIM and records
  the app, all in one step.
- **eSIM homes** shows which phone each eSIM lives on. Personal phones are flagged: move their eSIMs
  before the person leaves.
- **Records** lists what is missing or unclear, each with a one-tap fix.
- **Start leaving checklist** (in a person's panel) lists what must be returned, moved or signed out.
  Complete works once everything is done.

## Find an item

Click into the big box and do one of these:
- scan the sticker with a USB scanner;
- press the camera button and point the phone at the QR;
- type the tag (`VTX-PH-0004`), the label (`SCR-07`), IMEI, serial number or phone number
  (`07700 900123`, `+44…` or `0772…` all work).

The card shows its status, who holds it, the SIMs inside, the eSIMs installed on it, the accounts
running on it and the last five movements. A line's card answers in one look: who uses it, whose
name it is registered under, where the SIM/eSIM is, and for each account what it runs on and which
person and phone activated it. Only the buttons that make sense for its current state are shown.

## Issue (give a device to someone)

1. Find the item → **Issue**.
2. Choose **Person** (or Team) and the person, and set the condition.
3. Confirm. They get a notification and must press **I have them** on My Items.

If they have no signed device agreement you'll see a warning. Get one signed and add it under
Device Agreements.

**Kits:** use **Issue a kit** (top of the IT Desk). Pick the person and the kit, then **Prepare**. It
shows anything missing. Then press **Issue now**.

## Return

1. Find the item → **Return**.
2. Set the condition. Damaged goes to *Needs check*; anything else goes back *In store*.

If the phone has SIMs inside, choose: **SIMs go to the store with the phone**, or **Remove SIMs,
holder keeps them**. A person's line is never left inside a store phone.

**Personal phones (BYOD)** are not company stock: they cannot be issued, returned, transferred, taken
out, retired or reported lost. The only thing you do with one is install or remove company eSIMs.

## Transfer (from one person to another)

1. Find the item → **Transfer**.
2. Choose the new person.

The new holder acknowledges on My Items.

## SIM in and out

- **Insert SIM:** find the *line* → **Insert SIM** → choose the phone and slot (Slot 1 or Slot 2).
- **eSIM:** find the line → **Install eSIM** → choose the phone. A phone can hold many eSIMs,
  including a personal (BYOD) phone. **Remove eSIM** takes it off. The report *eSIMs by Device*
  lists them and flags personal phones.
- **Remove SIM:** find the line → **Remove SIM**.
- Line status is separate from the SIM's location. Use **Mark active**, **Mark off** or **Mark blocked**
  (give the reason).

## Take out overnight and check in

- The holder can do **Take out overnight** themselves on My Items, or you can do it on the IT Desk.
- When it comes back: find it → **Check in**.
- If it isn't checked in by the return time the next morning (Inventory Settings), it shows as
  *overdue*. You, the manager and the other clerks get one alert, and it appears under
  *Overdue take-outs*.

## Lost or stolen

- Find it → **Report lost**, and give what happened and the police reference if there is one.
- You and the managers are told at once, and one IT to-do lists what to do: lock or wipe it (if MDM
  enrolled), block each SIM/eSIM with its network (UK: ask for a replacement SIM/eSIM; Uganda: police
  letter), sign out or move each WhatsApp/Telegram account that ran on it, and the manager's write-off
  or charge decision. Line Account statuses are not changed for you.
- SIMs inside a lost phone are marked Lost too. Holders can report their own items lost from My Items.
- If it turns up: find it → **Found**, and choose where it is now. It goes to *Needs check*.

## Faults and repair

1. Something wrong with a store item: **Fault found** sends it to *Needs check*.
2. Then either:
   - **Pass check** puts it back *In store*; or
   - **Send to repair**: choose the repairer, the fault and the expected date. This makes a Repair Job.
3. When it comes back, open the **Repair Job** and use **Mark returned** (Fixed / Not fixable, plus the cost).
4. A cost makes a draft Repair expense. Attach the receipt and submit it.

A *Not fixable* item stays *In repair* until it is retired.

Repairs past their expected date show under *Overdue repairs*.

## Retire

Find it → **Retire**. Give the reason, and tick *Data wiped* for phones and laptops. It's saved as
a draft and sent to an approver. Once approved, open the movement and **Submit** it.

## Weekly check (every week)

- At the check time (Friday 15:00 by default), everyone who holds something gets a check on **My Items**.
  For each item they answer *With me, working* / *With me, problem* / *Not with me*. For lines they also
  confirm the SIM is where we recorded it and WhatsApp is running. Then they add one photo and send.
- What comes to you:
  - *Not with me* becomes a **draft Report lost** for you to review and submit;
  - problems and line issues become **IT to-dos** (IT Desk → To do).
  The check itself never changes any record.
- Reminders go out Saturday morning. On Monday morning unanswered checks become *Missed* and the
  managers are told. Holders can still send a missed check (*Submitted late*) until the next one opens.
- Team leads open **Team Kit** and press **Verify** on their team's checks.

## Stock counts and spot checks

- Each week the system makes a **Weekly spot** count per team, with a few random issued items.
  Open it from IT Desk → To do → *Open counts*.
- Press **Scan** and scan each item. Anything scanned that wasn't on the list is added as *Unexpected*.
- For items not found, or with a problem, write a note, then **Submit**. Submit makes draft movements
  and to-dos for you. It never changes records by itself.
- For a full count: Stock Count → New → *Monthly team*, *Quarterly full* or *Line check*.
  The expected items fill in by themselves.

## Labels

- **Asset list:** tick the assets → *Actions* → **Print labels**.
- **After a purchase:** open it → **Print labels for this purchase**.

Print on A4 (3 stickers across) and stick them where they won't rub off.

## Count day (first full import, managers only)

Open **Count Day** and do the four files in order:

1. Assets
2. Phone lines
3. Line accounts
4. Bulk stock

For each file:
1. **Download template** and fill it in, or use your prepared file with the same columns. Holders
   are full names (exactly one enabled user) or login emails; blank = store. Phones are named by
   label. Delete the example row. A number twice in one file is reported with both lines.
2. **Upload file**.
3. **Dry run**. Fix every listed row and upload again.
4. **Import** once the dry run says every row is fine.

A file goes in completely or not at all.

## When something says no

The message tells you why. For example: "VTX-PH-0004 is Issued. Return needs it to be…", or
"needs an Inventory Approver to approve it first". Fix that and try again. If a movement was a
mistake, an Inventory Manager can cancel it. That only works while the item hasn't moved since.
