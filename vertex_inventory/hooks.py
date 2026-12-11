app_name = "vertex_inventory"
app_title = "Vertex Inventory"
app_publisher = "Phillip"
app_description = "Inventory Management"
app_email = "supportvertexintern@gmail.com"
app_license = "mit"

# Apps
# ------------------

required_apps = ["Phillip-mulindwa/vertex_outreach"]

# Each item in the list will be shown as an app in the apps page
# add_to_apps_screen = [
# 	{
# 		"name": "vertex_inventory",
# 		"logo": "/assets/vertex_inventory/logo.png",
# 		"title": "Vertex Inventory",
# 		"route": "/vertex_inventory",
# 		"has_permission": "vertex_inventory.api.permission.has_app_permission"
# 	}
# ]

# Includes in <head>
# ------------------

# include js, css files in header of desk.html
app_include_css = "inventory.bundle.css"
app_include_js = "inventory.bundle.js"

# include js, css files in header of web template
# web_include_css = "/assets/vertex_inventory/css/vertex_inventory.css"
# web_include_js = "/assets/vertex_inventory/js/vertex_inventory.js"

# include custom scss in every website theme (without file extension ".scss")
# website_theme_scss = "vertex_inventory/public/scss/website"

# include js, css files in header of web form
# webform_include_js = {"doctype": "public/js/doctype.js"}
# webform_include_css = {"doctype": "public/css/doctype.css"}

# include js in page
# page_js = {"page" : "public/js/file.js"}

# include js in doctype views
# doctype_js = {"doctype" : "public/js/doctype.js"}
# doctype_list_js = {"doctype" : "public/js/doctype_list.js"}
# doctype_tree_js = {"doctype" : "public/js/doctype_tree.js"}
# doctype_calendar_js = {"doctype" : "public/js/doctype_calendar.js"}

# Svg Icons
# ------------------
# include app icons in desk
# app_include_icons = "vertex_inventory/public/icons.svg"

# Home Pages
# ----------

# application home page (will override Website Settings)
# home_page = "login"

# website user home page (by Role)
# Every inventory role lands on Devices (Operations' own login landing, set by vertex_outreach for its
# roles at login, still wins for those people).
role_home_page = {
	"Inventory Manager": "devices",
	"Inventory Clerk": "devices",
	"Inventory Approver": "devices",
	"Inventory Team Lead": "devices",
}

# Generators
# ----------

# automatically create page for each record of this doctype
# website_generators = ["Web Page"]

# Jinja
# ----------

# add methods and filters to jinja environment
jinja = {
	"methods": ["vertex_inventory.labels.asset_qr"],
}
# jinja = {
# 	"methods": "vertex_inventory.utils.jinja_methods",
# 	"filters": "vertex_inventory.utils.jinja_filters"
# }

# Installation
# ------------

# before_install = "vertex_inventory.install.before_install"
after_install = "vertex_inventory.install.after_install"

# Uninstallation
# ------------

# before_uninstall = "vertex_inventory.uninstall.before_uninstall"
# after_uninstall = "vertex_inventory.uninstall.after_uninstall"

# Integration Setup
# ------------------
# To set up dependencies/integrations with other apps
# Name of the app being installed is passed as an argument

# before_app_install = "vertex_inventory.utils.before_app_install"
# after_app_install = "vertex_inventory.utils.after_app_install"

# Integration Cleanup
# -------------------
# To clean up dependencies/integrations with other apps
# Name of the app being uninstalled is passed as an argument

# before_app_uninstall = "vertex_inventory.utils.before_app_uninstall"
# after_app_uninstall = "vertex_inventory.utils.after_app_uninstall"

# Desk Notifications
# ------------------
# See frappe.core.notifications.get_notification_config

# notification_config = "vertex_inventory.notifications.get_notification_config"

# Permissions
# -----------
# Permissions evaluated in scripted ways

# everyone sees what they hold; an Inventory Team Lead also sees their team's
permission_query_conditions = {
	"Inventory Asset": "vertex_inventory.permissions.asset_conditions",
	"Phone Line": "vertex_inventory.permissions.line_conditions",
	"Inventory Movement": "vertex_inventory.permissions.movement_conditions",
	"Weekly Check": "vertex_inventory.permissions.weekly_check_conditions",
}
#
has_permission = {
	"Inventory Asset": "vertex_inventory.permissions.asset_permission",
	"Phone Line": "vertex_inventory.permissions.line_permission",
	"Inventory Movement": "vertex_inventory.permissions.movement_permission",
	"Weekly Check": "vertex_inventory.permissions.weekly_check_permission",
}

# DocType Class
# ---------------
# Override standard doctype classes

# override_doctype_class = {
# 	"ToDo": "custom_app.overrides.CustomToDo"
# }

# Document Events
# ---------------
# Hook on document methods and events

# no one is disabled while still holding inventory
doc_events = {
	"User": {
		"validate": "vertex_inventory.user_guard.block_disable_while_holding",
	},
}

# doc_events = {
# 	"*": {
# 		"on_update": "method",
# 		"on_cancel": "method",
# 		"on_trash": "method"
# 	}
# }

# Scheduled Tasks
# ---------------

# every job decides itself whether it is due (Kampala time) and never double-notifies
scheduler_events = {
	"cron": {
		"*/15 * * * *": ["vertex_inventory.schedulers.run"],
	},
}

# scheduler_events = {
# 	"all": [
# 		"vertex_inventory.tasks.all"
# 	],
# 	"daily": [
# 		"vertex_inventory.tasks.daily"
# 	],
# 	"hourly": [
# 		"vertex_inventory.tasks.hourly"
# 	],
# 	"weekly": [
# 		"vertex_inventory.tasks.weekly"
# 	],
# 	"monthly": [
# 		"vertex_inventory.tasks.monthly"
# 	],
# }

# Testing
# -------

# before_tests = "vertex_inventory.install.before_tests"

# Overriding Methods
# ------------------------------
#
# override_whitelisted_methods = {
# 	"frappe.desk.doctype.event.event.get_events": "vertex_inventory.event.get_events"
# }
#
# each overriding function accepts a `data` argument;
# generated from the base implementation of the doctype dashboard,
# along with any modifications made in other Frappe apps
# override_doctype_dashboards = {
# 	"Task": "vertex_inventory.task.get_dashboard_data"
# }

# exempt linked doctypes from being automatically cancelled
#
# auto_cancel_exempted_doctypes = ["Auto Repeat"]

# Ignore links to specified DocTypes when deleting documents
# -----------------------------------------------------------

# ignore_links_on_delete = ["Communication", "ToDo"]

# Request Events
# ----------------
# before_request = ["vertex_inventory.utils.before_request"]
# after_request = ["vertex_inventory.utils.after_request"]

# Job Events
# ----------
# before_job = ["vertex_inventory.utils.before_job"]
# after_job = ["vertex_inventory.utils.after_job"]

# User Data Protection
# --------------------

# user_data_fields = [
# 	{
# 		"doctype": "{doctype_1}",
# 		"filter_by": "{filter_by}",
# 		"redact_fields": ["{field_1}", "{field_2}"],
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_2}",
# 		"filter_by": "{filter_by}",
# 		"partial": 1,
# 	},
# 	{
# 		"doctype": "{doctype_3}",
# 		"strict": False,
# 	},
# 	{
# 		"doctype": "{doctype_4}"
# 	}
# ]

# Authentication and authorization
# --------------------------------

# auth_hooks = [
# 	"vertex_inventory.auth.validate"
# ]

# Automatically update python controller files with type annotations for this app.
# export_python_type_annotations = True

# default_log_clearing_doctypes = {
# 	"Logging DocType Name": 30  # days to retain logs
# }

