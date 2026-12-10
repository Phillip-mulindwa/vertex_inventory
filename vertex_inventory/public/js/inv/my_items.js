// Copyright (c) 2026, Vertex International Recruitment and contributors
// For license information, please see license.txt

// My Items (everyone): handovers to confirm, this week's check, and my phones (with their numbers),
// laptops and other things. I can report a problem, take something home, report it lost, and mark
// my own number blocked or lost.

(function () {
	const vi = vertex_inventory.vi;
	const esc = vi.esc;
	const ANSWERS = ["With me, working", "With me, problem", "Not with me"];
	const MOVE = "vertex_inventory.vertex_inventory.doctype.inventory_movement.inventory_movement.";
	const CHECK = "vertex_inventory.vertex_inventory.doctype.weekly_check.weekly_check.";
	const S = "vertex_inventory.screens.";

	vertex_inventory.pages.my_items = function (wrapper) {
		const shell = vi.shell(wrapper, "my-items", __("My Items"), __("What you hold, and what to confirm"));
		const $body = shell.$body;
		let mine = null;
		let me = null;
		let photo = null;
		const ctx = { can_act: false, refresh: () => load() };
		vi.wire($body, ctx);
		$body.html(vi.skeleton(3));

		function load() {
			return Promise.all([vi.call(S + "my_items"), vi.call("person", { user: frappe.session.user })]).then(([m, p]) => {
				mine = m;
				me = p;
				ctx.can_act = false; // even IT staff act on their own items here like everyone else
				ctx.block_reasons = p.block_reasons;
				render();
			}, () => $body.html(vi.empty(__("Your items could not be loaded."))));
		}

		function render() {
			shell.$actions.html(`<a class="vi-btn sm" href="${vi.slip_url({ user: frappe.session.user })}" target="_blank" rel="noopener">${vi.ICONS.print}${__("My handover slip")}</a>`);
			const acks = mine.acks.length ? `<div class="vi-card" style="border-left:4px solid var(--vi-brand)"><h3 style="margin-bottom:8px">${__("Please confirm you received these")}</h3>
				<ul class="vi-rows">${mine.acks.map((a, i) => `<li><span>${esc(mine_items_text(a))}<div class="vi-small vi-muted">${esc(frappe.datetime.prettyDate(a.posting_datetime))}</div></span>
					<button type="button" class="vi-btn pri sm" data-ack="${i}">${__("I have them")}</button></li>`).join("")}</ul></div>` : "";
			$body.html(`${acks}${check_html()}${vi.person_html({ ...me, can_act: false }, { self: true })}`);
		}
		const mine_items_text = (a) => {
			const names = a.items.map((it) => (mine.items.find((x) => x.name === it) || {}).label || it);
			return `${__(a.movement_type)}: ${names.join(", ")}`;
		};

		function check_html() {
			const c = mine.check;
			if (!c) return "";
			const label = (r) => (mine.items.find((x) => x.name === r.item) || {}).label || r.item;
			const rows = c.rows.map((r, i) => `<div style="padding:12px 0;border-top:1px solid var(--vi-line-2)">
				<b>${esc(label(r))}</b>
				<div class="vi-answers" role="radiogroup" aria-label="${esc(label(r))}">${ANSWERS.map((a) => `<label><input type="radio" name="a${i}" value="${esc(a)}"><span>${esc(__(a))}</span></label>`).join("")}</div>
				${r.item_type === "Phone Line" ? `<div class="vi-answers">
					<label><input type="checkbox" name="sim${i}" checked><span>${__("SIM is where IT recorded it")}</span></label>
					<label><input type="checkbox" name="wa${i}" checked><span>${__("WhatsApp is running")}</span></label></div>` : ""}
				<input class="vi-input" style="margin:6px 0 0" name="note${i}" placeholder="${__("Note (optional)")}" aria-label="${__("Note")}">
			</div>`).join("");
			return `<div class="vi-card" style="border-left:4px solid var(--vi-amber)"><h3>${__("This week's check")}</h3>
				<p class="vi-muted" style="margin:4px 0 6px">${__("Tell IT where each item is. Lost or broken things are fine to report: it helps us fix them fast.")}</p>
				${rows}
				${c.photo_required ? `<div class="vi-actions" style="margin-top:12px"><button type="button" class="vi-btn vi-photo">${__("Add a photo of everything together")}</button>
					<span class="vi-photo-name vi-muted"></span></div>` : ""}
				<div class="vi-dialog-actions"><button type="button" class="vi-btn pri vi-send">${__("Send my check")}</button></div></div>`;
		}

		const item_of = (asset) => mine.items.find((x) => x.name === asset) || { name: asset, item_type: "Inventory Asset", actions: [] };
		$body.on("click", "[data-self-more]", function (e) {
			e.stopPropagation();
			const it = item_of($(this).data("self-more"));
			const title = it.label || it.name;
			const items = [{ label: __("Report a problem"), run: () => problem(it, title) }];
			if ((it.actions || []).includes("Take out")) items.push({ label: __("Take home overnight"), run: () => self(it, "Take out", title) });
			const lost = (it.actions || []).find((t) => /lost/.test(t));
			if (lost) items.push({ label: __("Report lost"), danger: true, run: () => self(it, lost, title) });
			vi.pop(this, items, title);
		});
		function problem(it, title) {
			vi.modal({ title: __("Problem with {0}", [title]), label: __("Send"),
				html: `<label class="vi-field-label" for="vi-p">${__("What is wrong?")}</label><textarea id="vi-p" class="vi-input" name="note"></textarea>`,
				send: ($b) => vi.call(S + "report_problem", { item_type: it.item_type, item: it.name, note: $b.find("[name=note]").val() }),
				done: () => frappe.show_alert({ message: esc(__("IT has been told.")), indicator: "green" }) });
		}
		function self(it, type, title) {
			const lost = /lost/.test(type);
			vi.modal({ title: lost ? __("Report {0} lost", [title]) : __("Take {0} home overnight", [title]), label: lost ? __("Report lost") : __("Take home"),
				html: `<label class="vi-field-label" for="vi-r">${lost ? __("What happened?") : __("Why (optional)")}</label><textarea id="vi-r" class="vi-input" name="reason"></textarea>`,
				send: ($b) => vi.call(S + "self_service", { movement_type: type, item_type: it.item_type, item: it.name, reason: $b.find("[name=reason]").val() }),
				done: () => {
					frappe.show_alert({ message: esc(lost ? __("Reported. IT will follow up.") : __("Recorded. Please bring it back by the morning.")), indicator: "green" });
					load();
				} });
		}
		$body.on("click", "[data-ack]", function () {
			const a = mine.acks[$(this).data("ack")];
			const btn = this;
			btn.disabled = true;
			vi.call(MOVE + "acknowledge", { movement_name: a.name }).then(() => {
				frappe.show_alert({ message: esc(__("Thanks, confirmed.")), indicator: "green" });
				load();
			}, () => (btn.disabled = false));
		});
		$body.on("click", ".vi-photo", () => {
			new frappe.ui.FileUploader({ allow_multiple: false, restrictions: { allowed_file_types: ["image/*"] },
				on_success(file) { photo = file.file_url; $body.find(".vi-photo-name").text(file.file_name); } });
		});
		$body.on("click", ".vi-send", function () {
			const c = mine.check;
			const answers = [];
			for (const [i, r] of c.rows.entries()) {
				const answer = $body.find(`input[name=a${i}]:checked`).val();
				if (!answer) return frappe.msgprint(__("Please answer for {0}.", [r.item]));
				answers.push({ item: r.item, answer, note: $body.find(`input[name=note${i}]`).val(),
					sim_where_recorded: $body.find(`input[name=sim${i}]`).is(":checked") ? 1 : 0,
					whatsapp_running: $body.find(`input[name=wa${i}]`).is(":checked") ? 1 : 0 });
			}
			if (c.photo_required && !photo) return frappe.msgprint(__("Please add the photo first."));
			const btn = this;
			btn.disabled = true;
			vi.call(CHECK + "submit_check", { name: c.name, answers, photo }).then((r) => {
				frappe.show_alert({ message: esc(__("Check sent: {0}.", [__(r.status)])), indicator: "green" });
				photo = null;
				load();
			}, () => (btn.disabled = false));
		});
		load();
	};
})();
