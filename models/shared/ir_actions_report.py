# -*- coding: utf-8 -*-

import copy
import io

import lxml.html

from odoo import _, models
from odoo.exceptions import UserError
from odoo.tools.pdf import OdooPdfFileReader, merge_pdf

# The centre's own documents: printed in the centre language (res.company.ems_lang) whoever prints
# them (issue #746). The public group schedule is not here: it is generated in that language, but
# its Print menu entry follows each user's.
CENTRE_LANG_REPORTS = {
    'ems.report_certificate',
    'ems.report_certificate_draft',
    'ems.report_convalidation_resolution',
    'ems.report_ex_officio_withdrawal',
    'ems.report_minute',
    'ems.report_student_card',
    'ems.report_student_walkout',
}

# Reports whose length follows the volume of data: one document (a header, a footer and one
# div.page) of any number of pages. wkhtmltopdf loads the header and the footer again for every page
# (about 5 MB and 2 open files each) and keeps them all until the end, so it crashes at about 450
# pages: Odoo caps its memory at 2.5 GB (limit_memory_hard) and the system its open files at 1024.
# Odoo only avoids that between documents, not within one. See _run_wkhtmltopdf.
LONG_REPORTS = {
    'ems.attendance_report_group',
    'ems.attendance_report_student',
    'ems.attendance_report_subject',
}
LONG_REPORT_BYTES = 400_000  # of HTML, about 100 pages: below it, a single run as always
LONG_REPORT_PAGE_BYTES = 4_000  # of HTML per page, measured: only used to share out the pages
LONG_REPORT_PAGES_PER_RUN = 150  # about 850 MB
LONG_REPORT_TABLE_ROWS = 500
LONG_REPORT_MAX_PAGES = 1_000  # about 60 s; Odoo cuts a request at 120 s (limit_time_real)


class IrActionsReport(models.Model):
    _inherit = 'ir.actions.report'

    def _ems_report_env(self, report_ref):
        if self._get_report(report_ref).report_name in CENTRE_LANG_REPORTS:
            return self.with_env(self.env['res.company']._ems_centre_env())
        return self

    def _render_qweb_pdf(self, report_ref, res_ids=None, data=None):
        return super(IrActionsReport, self._ems_report_env(report_ref))._render_qweb_pdf(
            report_ref, res_ids=res_ids, data=data)

    def _render_qweb_html(self, report_ref, docids, data=None):
        return super(IrActionsReport, self._ems_report_env(report_ref))._render_qweb_html(
            report_ref, docids, data=data)

    def _run_wkhtmltopdf(self, bodies, report_ref=False, header=None, footer=None, **kwargs):
        """A long report (LONG_REPORTS) is printed in several runs of a bounded number of pages, then
        put together, its pages numbered as a whole. The page count comes first, from a run without
        header or footer, which is fast and light whatever the length (issue #1077)."""
        if (not report_ref or len(bodies) != 1 or len(bodies[0]) <= LONG_REPORT_BYTES
                or self._get_report(report_ref).report_name not in LONG_REPORTS):
            return super()._run_wkhtmltopdf(bodies, report_ref=report_ref, header=header, footer=footer, **kwargs)

        parts = self._ems_split_long_body(bodies[0])
        total = self._ems_page_count(super()._run_wkhtmltopdf(parts, report_ref=report_ref, **kwargs))
        if total > LONG_REPORT_MAX_PAGES:
            raise UserError(_(
                "This report would have %(pages)s pages, and at most %(limit)s can be printed at once. "
                "Choose a shorter period, fewer groups or fewer detail statuses.",
                pages=total, limit=LONG_REPORT_MAX_PAGES))
        printed = []
        done = 0
        for part in parts:
            pdf = super()._run_wkhtmltopdf(
                [part], report_ref=report_ref, header=self._ems_number_from(header, done, total),
                footer=self._ems_number_from(footer, done, total), **kwargs)
            printed.append(pdf)
            done += self._ems_page_count(pdf)
        return merge_pdf(printed)

    def _ems_page_count(self, pdf):
        return OdooPdfFileReader(io.BytesIO(pdf), strict=False).getNumPages()

    def _ems_number_from(self, html, done, total):
        """The header or footer of a part: native subst() writes the page numbers of its own run."""
        if not html:
            return html
        # str.replace: the html is a Markup, whose own replace() escapes the text.
        return str.replace(html, '</head>', f"""<script>
            var emsNativeSubst = subst;
            subst = function () {{
                emsNativeSubst();
                var pages = document.getElementsByClassName('page');
                for (var i = 0; i < pages.length; ++i) pages[i].textContent = parseInt(pages[i].textContent, 10) + {done};
                var totals = document.getElementsByClassName('topage');
                for (var j = 0; j < totals.length; ++j) totals[j].textContent = '{total}';
            }};
        </script></head>""", 1)

    def _ems_split_long_body(self, body):
        """The body as several, each of about LONG_REPORT_PAGES_PER_RUN pages. Cut at the report's own
        page breaks (between its sections); only a section longer than two runs is cut elsewhere,
        always right after a table."""
        tree = lxml.html.document_fromstring(body)
        [page] = tree.xpath("//div[contains(concat(' ', normalize-space(@class), ' '), ' page ')]")[:1]
        blocks = [piece for child in page for piece in self._ems_split_long_table(child)]
        page[:] = []

        parts = []
        pages = 0
        for index, block in enumerate(blocks):
            is_break = 'page-break-after' in (block.get('style') or '')
            page.append(block)
            pages += len(lxml.html.tostring(block)) / LONG_REPORT_PAGE_BYTES
            is_last = index == len(blocks) - 1
            if (is_last or (is_break and pages >= LONG_REPORT_PAGES_PER_RUN)
                    or (block.tag == 'table' and pages >= 2 * LONG_REPORT_PAGES_PER_RUN)):
                parts.append(lxml.html.tostring(tree, encoding='unicode', doctype='<!DOCTYPE html>'))
                page[:] = []
                pages = 0
        return parts

    def _ems_split_long_table(self, element):
        """A table of many rows as several, each with its own titles (Odoo's _split_table drops them,
        and with them the width of the columns). Anything else, as is."""
        rows = element.xpath('./tbody/tr') if element.tag == 'table' else []
        if len(rows) <= LONG_REPORT_TABLE_ROWS:
            return [element]
        tail, element.tail = element.tail, None
        body = rows[0].getparent()
        body[:] = []
        tables = []
        for start in range(0, len(rows), LONG_REPORT_TABLE_ROWS):
            table = copy.deepcopy(element)
            table.xpath('./tbody')[0].extend(rows[start:start + LONG_REPORT_TABLE_ROWS])
            tables.append(table)
        tables[-1].tail = tail
        return tables
