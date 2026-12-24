"""Preview and PDF: Frappe's print formats draw them, and no PDF engine is needed for the preview.

Run: bench --site <site> run-tests --module emc_planner.planner.test_share_print
"""

from io import BytesIO
from unittest.mock import patch

import frappe
from frappe.tests import IntegrationTestCase
from pypdf import PdfReader, PdfWriter

from emc_planner.planner import share
from emc_planner.planner.datasheets import create_datasheet
from emc_planner.planner.test_planner import make_project


def one_page_pdf():
	writer, out = PdfWriter(), BytesIO()
	writer.add_blank_page(100, 100)
	writer.write(out)
	return out.getvalue()


class TestSharePrint(IntegrationTestCase):
	@classmethod
	def setUpClass(cls):
		super().setUpClass()
		frappe.set_user("Administrator")
		cls.project = make_project("_Print Test").name
		cls.other = make_project("_Print Other").name
		cls.pages = [cls.page("Alpha <b>", "<p>First body</p>"), cls.page("Beta", "## Second heading")]
		sheet = create_datasheet(cls.project, "Kit list")
		cls.sheet = sheet if isinstance(sheet, str) else sheet["name"]
		view = {"doctype": "EMC Planner View", "title": "Print list", "layout": "List", "filters": "[]"}
		cls.view = frappe.get_doc({**view, "project": cls.project}).insert().name

	@classmethod
	def page(cls, title, content):
		doc = {"doctype": "EMC Planner Page", "title": title, "project": cls.project, "page_kind": "Notes", "content": content}
		return frappe.get_doc(doc).insert().name

	def pdf_records(self):
		return frappe.db.count("EMC Planner Share", {"project": self.project, "kind": "PDF"})

	def test_preview_holds_the_chosen_pages_in_one_document(self):
		html = share.print_preview(self.project, pages=frappe.as_json(self.pages), print_format="Planner Page")
		self.assertIn("First body", html)
		self.assertRegex(html, r"<h2[^>]*>Second heading</h2>")  # Markdown is rendered
		self.assertIn("Alpha &lt;b&gt;", html)
		self.assertEqual(html.count("</body>"), 1)
		self.assertEqual(html.count("break-before: page"), 1)

	def test_preview_leaves_out_pages_not_chosen(self):
		html = share.print_preview(self.project, pages=frappe.as_json(self.pages[:1]), print_format="Planner Page")
		self.assertNotIn("Second heading", html)

	def test_datasheet_and_view_print_their_columns(self):
		html = share.print_preview(self.project, source="Datasheet", source_name=self.sheet, print_format="Planner Datasheet")
		for label in [c["label"] for c in share._source_data(self.project, "Datasheet", self.sheet)["columns"]]:
			self.assertIn(f"<th>{label}</th>", html)
		html = share.print_preview(self.project, source="View", source_name=self.view, print_format="Planner View")
		self.assertIn("<th>Assignees</th>", html)

	def test_letterhead_shows_only_when_chosen(self):
		head = frappe.get_doc({"doctype": "Letter Head", "letter_head_name": "_Print Head", "source": "HTML", "content": "<b>Head mark</b>"}).insert()
		for name, args in (
			("Planner Page", {"pages": frappe.as_json(self.pages[:1])}),
			("Planner Datasheet", {"source": "Datasheet", "source_name": self.sheet}),
			("Planner View", {"source": "View", "source_name": self.view}),
		):
			self.assertIn("Head mark", share.print_preview(self.project, print_format=name, letterhead=head.name, **args))
			self.assertNotIn("Head mark", share.print_preview(self.project, print_format=name, letterhead="", **args))

	def test_other_projects_are_refused(self):
		with self.assertRaises(frappe.ValidationError):
			share.print_preview(self.other, source="Datasheet", source_name=self.sheet)
		with self.assertRaises(frappe.ValidationError):
			share.print_preview(self.other, pages=frappe.as_json(self.pages))

	def test_user_without_the_project_is_refused(self):
		frappe.set_user("Guest")
		self.addCleanup(frappe.set_user, "Administrator")
		for call in (share.print_preview, share.export_pdf):
			with self.assertRaises(frappe.PermissionError):
				call(self.project, pages=frappe.as_json(self.pages))

	def test_options_start_on_the_shipped_format(self):
		for source, name in (("Page", "Planner Page"), ("Datasheet", "Planner Datasheet"), ("View", "Planner View")):
			options = share.print_options(self.project, source)
			self.assertEqual(options["format"], name)
			self.assertIn(name, options["formats"])

	def test_shipped_formats_name_no_engine(self):
		for name in ("Planner Page", "Planner Datasheet", "Planner View"):
			with patch.object(share, "_merge_pdfs"), patch.object(frappe, "get_print", return_value=one_page_pdf()) as get_print:
				share.export_pdf(self.project, pages=frappe.as_json(self.pages[:1]), print_format=name)
			self.assertNotIn("pdf_generator", get_print.call_args.kwargs)

	def test_pdf_joins_the_pages_and_is_recorded(self):
		before = self.pdf_records()
		with patch.object(frappe, "get_print", side_effect=lambda *a, **k: one_page_pdf()):
			share.export_pdf(self.project, pages=frappe.as_json(self.pages))
		self.assertEqual(len(PdfReader(BytesIO(frappe.local.response.filecontent)).pages), 2)
		self.assertEqual(self.pdf_records(), before + 1)

	def test_site_without_a_pdf_engine_gets_a_clear_message(self):
		before = self.pdf_records()
		for error in (OSError("No wkhtmltopdf executable found"), TimeoutError("Chromium took too long to start."), ImportError("weasyprint")):
			with patch.object(frappe, "get_print", side_effect=error), self.assertRaisesRegex(frappe.ValidationError, "Save as PDF"):
				share.export_pdf(self.project, pages=frappe.as_json(self.pages))
		self.assertEqual(self.pdf_records(), before)
