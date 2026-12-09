// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// My Items (everyone): handovers to acknowledge, this week's check (answers + photo), and what
// I hold, each with Report a problem / Report lost / Take out.

frappe.pages["my-items"].on_page_load = function (wrapper) {
	const ui = vertex_inventory.ui;
	const esc = ui.esc;
	const { $root } = ui.page(wrapper, __("My Items"));
	const ANSWERS = ["With me, working", "With me, problem", "Not with me"];
	const MOVE = "vertex_inventory.vertex_inventory.doctype.inventory_movement.inventory_movement.";
	const CHECK = "vertex_inventory.vertex_inventory.doctype.weekly_check.weekly_check.";
	let data = null;
	let photo = null;

	const load = () => ui.call("my_items").then((d) => {
		data = d;
		render();
	});

	function render() {
		const acks = data.acks.length ? `<div class="vxi-card"><h3>${__("Please confirm you received these")}</h3>
			${ui.list(data.acks, (a, i) => `<li><span>${esc(__(a.movement_type))}: ${a.items.map(esc).join(", ")}
				<span class="vxi-muted">${esc(ui.when(a.posting_datetime))}</span></span>
				<button class="vxi-btn primary" data-ack="${i}">${__("I have them")}</button></li>`)}</div>` : "";
		$root.html(`${acks}${check_html()}
			<div class="vxi-card"><h3>${__("What I hold")}</h3>
				${ui.list(data.items, (it, i) => `<li style="display:block">
					<div style="display:flex;justify-content:space-between;gap:8px;flex-wrap:wrap">
						<span><b>${esc(it.name)}</b>${it.label ? ` <span class="vxi-label">${esc(it.label)}</span>` : ""} <span class="vxi-muted">${esc(it.title || "")}</span></span>${ui.pill(it.status)}
					</div>
					${it.sims.length ? `<div class="vxi-muted">${__("SIMs")}: ${it.sims.map((s) => esc(s.name)).join(", ")}</div>` : ""}
					${it.out_overnight ? `<div class="vxi-muted">${it.out_overdue ? __("Taken out, overdue: please bring it back to IT.") : __("Taken out overnight.")}</div>` : ""}
					<div class="vxi-actions">
						<button class="vxi-btn" data-problem="${i}">${__("Report a problem")}</button>
						${it.actions.includes("Take out") ? `<button class="vxi-btn" data-self="${i}" data-type="Take out">${__("Take out overnight")}</button>` : ""}
						${it.actions.filter((t) => /lost/.test(t)).map((t) => `<button class="vxi-btn danger" data-self="${i}" data-type="${esc(t)}">${__("Report lost")}</button>`).join("")}
					</div></li>`, __("You don't hold anything."))}
			</div>`);
	}

	function check_html() {
		const c = data.check;
		if (!c) return "";
		const rows = c.rows.map((r, i) => `<div class="vxi-check-row" data-row="${i}" style="padding:10px 0;border-top:1px solid var(--vxi-line)">
			<b>${esc(r.item)}</b>
			<div class="vxi-answer">${ANSWERS.map((a) => `<label><input type="radio" name="a${i}" value="${esc(a)}"><span>${esc(__(a))}</span></label>`).join("")}</div>
			${r.item_type === "Phone Line" ? `<div class="vxi-answer">
				<label><input type="checkbox" name="sim${i}" checked><span>${__("SIM is where IT recorded it")}</span></label>
				<label><input type="checkbox" name="wa${i}" checked><span>${__("WhatsApp is running")}</span></label></div>` : ""}
			<input class="form-control" name="note${i}" placeholder="${__("Note (optional)")}">
		</div>`).join("");
		return `<div class="vxi-card vxi-weekly"><h3>${__("Weekly check")} · ${__("week of {0}", [frappe.datetime.str_to_user(c.week_start)])} ${ui.pill(c.status)}</h3>
			<p class="vxi-muted">${__("Tell IT where each item is. Lost or broken things are fine to report: it helps us fix them fast.")}</p>
			${rows}
			${c.photo_required ? `<div class="vxi-actions"><button class="vxi-btn vxi-photo">${__("Add a photo of everything together")}</button>
				<span class="vxi-photo-name vxi-muted"></span></div>` : ""}
			<div class="vxi-actions"><button class="vxi-btn big primary vxi-send">${__("Send my check")}</button></div></div>`;
	}

	$root.on("click", "[data-ack]", function () {
		const a = data.acks[$(this).data("ack")];
		const btn = this;
		btn.disabled = true;
		ui.call(MOVE + "acknowledge", { movement_name: a.name }).then(() => {
			ui.toast(__("Thanks, confirmed."));
			load();
		}, () => (btn.disabled = false));
	});
	$root.on("click", "[data-problem]", function () {
		const it = data.items[$(this).data("problem")];
		ui.dialog({ title: __("Problem with {0}", [it.label || it.name]), label: __("Send"),
			fields: [{ fieldname: "note", fieldtype: "Small Text", label: __("What is wrong?"), reqd: 1 }],
			send: (v) => ui.call("report_problem", { item_type: it.item_type, item: it.name, note: v.note }),
			done: () => ui.toast(__("IT has been told.")) });
	});
	$root.on("click", "[data-self]", function () {
		const it = data.items[$(this).data("self")];
		const type = $(this).data("type");
		const lost = /lost/.test(type);
		ui.dialog({ title: lost ? __("Report {0} lost", [it.label || it.name]) : __("Take {0} out overnight", [it.label || it.name]),
			fields: [{ fieldname: "reason", fieldtype: "Small Text", label: lost ? __("What happened?") : __("Why (optional)"), reqd: lost ? 1 : 0 }],
			send: (v) => ui.call("self_service", { movement_type: type, item_type: it.item_type, item: it.name, reason: v.reason }),
			done: () => {
				ui.toast(lost ? __("Reported. IT will follow up.") : __("Recorded. Please bring it back by the morning."));
				load();
			} });
	});
	$root.on("click", ".vxi-photo", () => {
		new frappe.ui.FileUploader({
			allow_multiple: false,
			restrictions: { allowed_file_types: ["image/*"] },
			on_success(file) {
				photo = file.file_url;
				$root.find(".vxi-photo-name").text(file.file_name);
			},
		});
	});
	$root.on("click", ".vxi-send", () => {
		const c = data.check;
		const answers = [];
		for (const [i, r] of c.rows.entries()) {
			const answer = $root.find(`input[name=a${i}]:checked`).val();
			if (!answer) return frappe.msgprint(__("Please answer for {0}.", [r.item]));
			answers.push({ item: r.item, answer, note: $root.find(`input[name=note${i}]`).val(),
				sim_where_recorded: $root.find(`input[name=sim${i}]`).is(":checked") ? 1 : 0,
				whatsapp_running: $root.find(`input[name=wa${i}]`).is(":checked") ? 1 : 0 });
		}
		if (c.photo_required && !photo) return frappe.msgprint(__("Please add the photo first."));
		const $send = $root.find(".vxi-send").prop("disabled", true);
		ui.call(CHECK + "submit_check", { name: c.name, answers, photo }).then((r) => {
			ui.toast(__("Check sent: {0}.", [__(r.status)]));
			photo = null;
			load();
		}, () => $send.prop("disabled", false));
	});
	load();
};
