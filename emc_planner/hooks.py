app_name = "emc_planner"
app_title = "EMC Planner"
app_publisher = "Tamirat Ayalew ( Bini )"
app_description = "Sales and project planning in one app: commercial plans and technical project planning, for Eternal Media"
app_email = "binitechnology@gmail.com"
app_license = "mit"

required_apps = ["erpnext", "crm"]

# Not on the apps screen: a plan opens from its Quotation, Sales Order or Project (Planner menu),
# which is what gives the planner its data.

# Installation / Uninstallation. Lists: the Project Planner and the Commercial parts each add their own step.
before_install = ["emc_planner.commercial.install.before_install"]
before_migrate = ["emc_planner.commercial.install.before_migrate", "emc_planner.planner.access.ensure_roles"]

# the technical planner's API needs a technical role (see planner/access.py)
before_request = ["emc_planner.planner.access.gate_technical_api"]
after_install = ["emc_planner.planner.access.ensure_roles", "emc_planner.install.after_install", "emc_planner.commercial.install.after_install"]
after_migrate = ["emc_planner.install.after_migrate", "emc_planner.commercial.install.after_migrate"]
before_uninstall = "emc_planner.install.before_uninstall"

# Global script: the commercial planner launcher (Planner menu on Quotation, Sales Order and Project)
app_include_js = [
    # window.planner_overlay: opens a planner over the desk. Raise v when the file changes: browsers keep the old one
    "/assets/emc_planner/js/planner_overlay.js?v=2",
    "/assets/emc_planner/commercial/js/cp_launcher_v2.js",
]

# Custom JS on desk doctypes: Project Planner buttons and Commercial Planner buttons
doctype_js = {
    "Project": ["public/js/project_button.js", "public/commercial/js/project.js"],
    "Task": ["public/js/task_list.js", "public/js/task_planner.js"],
    "Quotation": "public/commercial/js/quotation.js",
    "Sales Order": "public/commercial/js/sales_order.js",
}
doctype_list_js = {"Project": "public/commercial/js/project_list.js"}

# Routes: the planner SPA (/project-planner/<project>/...) and the commercial planner (/commercial-planning/<plan>/...)
# One page (www/emc_planner.html) serves the merged app: the dashboard, both planners and their URLs.
website_route_rules = [
    # the schedule alone, read-only: for people with access, and by a public link
    {"from_route": "/schedule-view/<schedule_project>", "to_route": "emc_planner"},
    {"from_route": "/shared-schedule/<schedule_token>", "to_route": "emc_planner"},
    {"from_route": "/emc-planner", "to_route": "emc_planner"},
    {"from_route": "/project-planner", "to_route": "emc_planner"},
    {"from_route": "/project-planner/<path:app_path>", "to_route": "emc_planner"},
    {"from_route": "/commercial-planning", "to_route": "emc_planner"},
    {"from_route": "/commercial-planning/<path:app_path>", "to_route": "emc_planner"},
]

# functions the shipped print formats call
jinja = {"methods": ["emc_planner.planner.schedule_print.planner_schedule"]}

doc_events = {
    # project planner: Task and Project follow the planner's data
    "Task": {
        "before_validate": [
            "emc_planner.planner.work_items.before_validate_task",
            "emc_planner.planner.department_categories.before_validate_task",
        ],
        "before_insert": "emc_planner.planner.work_items.before_insert_task",
        "after_insert": ["emc_planner.planner.live.notify_change", "emc_planner.planner.department_tasks.on_task_insert"],
        "on_update": [
            "emc_planner.planner.live.notify_change",
            "emc_planner.planner.department_tasks.on_task_update",
            "emc_planner.commercial.events.task_changed",
        ],
        "on_trash": "emc_planner.planner.live.notify_change",
    },
    # Project: the planner's validation and the commercial plan follow the project
    "Project": {
        "validate": ["emc_planner.planner.work_items.validate_project", "emc_planner.commercial.services.closing.keep_stage"],
        "after_insert": "emc_planner.commercial.events.project_created",
        "after_delete": "emc_planner.commercial.events.project_deleted",
        "on_update": [
            "emc_planner.planner.notify.on_project_update",
            "emc_planner.commercial.services.job.project_changed",
        ],
    },
    # live project data: every page, view and list row change reaches the others' screens
    "EMC Action Category": {"validate": "emc_planner.planner.department_categories.validate_category"},
    "EMC Planner Page": {"after_insert": "emc_planner.planner.live.notify_change", "on_update": "emc_planner.planner.live.notify_change", "on_trash": "emc_planner.planner.live.notify_change"},
    "EMC Planner View": {"after_insert": "emc_planner.planner.live.notify_change", "on_update": "emc_planner.planner.live.notify_change", "on_trash": "emc_planner.planner.live.notify_change"},
    "EMC Planner List Line": {"after_insert": "emc_planner.planner.live.notify_line_change", "on_update": "emc_planner.planner.live.notify_line_change", "on_trash": "emc_planner.planner.live.notify_line_change"},
    # the rental app's warehouse request (only on a site with rental_management)
    "Item Request": {"on_update": "emc_planner.planner.requests.on_request_update"},
    # commercial: the plan follows these documents' workflow
    "Quotation": {
        "after_insert": "emc_planner.commercial.events.quotation_created",
        "validate": "emc_planner.commercial.services.quote_templates.clear_foreign_plan",
        "on_update": "emc_planner.commercial.events.document_changed",
        "on_submit": "emc_planner.commercial.events.quotation_submitted",
    },
    "Sales Order": {
        "before_insert": "emc_planner.commercial.events.sales_order_from_quotation",
        "after_insert": "emc_planner.commercial.events.sales_order_created",
        "on_update": "emc_planner.commercial.events.document_changed",
        "on_submit": "emc_planner.commercial.events.sales_order_submitted",
        "after_delete": "emc_planner.commercial.events.line_document_deleted",
    },
    # one job from the CRM Deal to closing: see services/job.py
    "CRM Deal": {"on_update": "emc_planner.commercial.events.deal_changed"},
    "Commercial Planner": {"on_update": "emc_planner.commercial.services.job.plan_changed"},
    "Document Template": {"after_insert": "emc_planner.commercial.services.quote_templates.saved"},
    "Supplier Quotation": {
        "validate": "emc_planner.commercial.events.supplier_quotation_validate",
        "before_update_after_submit": "emc_planner.commercial.events.supplier_quotation_validate",
        "after_delete": "emc_planner.commercial.events.line_document_deleted",
    },
    "Request for Quotation": {"after_delete": "emc_planner.commercial.events.line_document_deleted"},
    "Sales Invoice": {"validate": "emc_planner.commercial.services.billing_terms.refuse_double_billing"},
    # actual / committed cost of plans follows these documents
    "Purchase Order": {"on_submit": "emc_planner.commercial.events.cost_document_changed", "on_cancel": "emc_planner.commercial.events.cost_document_changed", "after_delete": "emc_planner.commercial.events.line_document_deleted"},
    "Purchase Invoice": {"on_submit": "emc_planner.commercial.events.cost_document_changed", "on_cancel": "emc_planner.commercial.events.cost_document_changed"},
    "Journal Entry": {"on_submit": "emc_planner.commercial.events.cost_document_changed", "on_cancel": "emc_planner.commercial.events.cost_document_changed", "after_delete": "emc_planner.commercial.events.expense_entry_deleted"},
    "Timesheet": {"on_submit": "emc_planner.commercial.events.cost_document_changed", "on_cancel": "emc_planner.commercial.events.cost_document_changed"},
}

has_permission = {
    "Project": "emc_planner.planner.job_access.has_project_permission",
    "Task": "emc_planner.planner.job_access.has_task_permission",
    "EMC Planner Page": "emc_planner.planner.job_access.has_linked_permission",
    "EMC Planner Datasheet": "emc_planner.planner.job_access.has_linked_permission",
    "EMC Planner Share": "emc_planner.planner.job_access.has_share_permission",
    "EMC Planner View": "emc_planner.emc_planner.doctype.emc_planner_view.emc_planner_view.has_permission",
    "EMC Planner List Line": "emc_planner.emc_planner.doctype.emc_planner_list_line.emc_planner_list_line.has_permission",
    "Commercial Planner Actual": "emc_planner.commercial.services.permissions.has_plan_child_permission",
    "Commercial Planner Expense": "emc_planner.commercial.services.permissions.has_plan_child_permission",
    "Commercial Vendor Quote": "emc_planner.commercial.services.permissions.has_plan_child_permission",
}

permission_query_conditions = {
    "Project": "emc_planner.planner.job_access.project_conditions",
    "Task": "emc_planner.planner.job_access.task_conditions",
    "EMC Planner Page": "emc_planner.planner.job_access.linked_conditions",
    "EMC Planner Datasheet": "emc_planner.planner.job_access.linked_conditions",
    "EMC Planner Share": "emc_planner.planner.job_access.linked_conditions",
    "EMC Planner List Line": "emc_planner.planner.job_access.list_line_conditions",
    "EMC Planner View": "emc_planner.emc_planner.doctype.emc_planner_view.emc_planner_view.get_permission_query_conditions",
    "Commercial Planner Actual": "emc_planner.commercial.services.permissions.plan_child_conditions",
    "Commercial Planner Expense": "emc_planner.commercial.services.permissions.plan_child_conditions",
    "Commercial Vendor Quote": "emc_planner.commercial.services.permissions.plan_child_conditions",
}

# These belong to a plan: it checks them before it goes and takes them along. They never hold another document, and
# Desk's Delete All does not list them, so it cannot delete a version or a cost on its own.
# (a project's own activity types go with it: see commercial.events.project_deleted)
ignore_links_on_delete = ["EMC Event Activity", "Commercial Planner Version", "Commercial Planner Actual", "Commercial Vendor Quote", "Commercial Planner Expense"]

# Actual cost providers: dotted paths to callables (plan) -> iterable of ledger dicts.
commercial_planner_actual_providers = []

# Payment terms: invoice the terms that fall due (see commercial/services/billing_terms.py).
# Past program rows, crew calls and trips are completed (see planner/lists.py), before the closing count.
# Closing: refresh the count shown in the Project list (see commercial/services/closing.py).
scheduler_events = {
    "daily": [
        "emc_planner.commercial.services.billing_terms.invoice_due_all",
        "emc_planner.planner.lists.complete_past_rows",
        "emc_planner.commercial.services.closing.refresh_all",
    ]
}

# Fixtures: export print formats with the app
fixtures = []
