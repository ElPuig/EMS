# -*- coding: utf-8 -*-

from odoo import _, http
from odoo.exceptions import AccessError
from odoo.http import content_disposition, request


class EmsDepartmentAnalysisController(http.Controller):

    @http.route('/ems/department_analysis/spreadsheet', type='http', auth='user', methods=['GET'])
    def download_spreadsheet(self, analysis_ids=''):
        """Issue #924 - department analyses as an .xlsx, built on the fly and never stored, for
        whoever can read them."""
        ids = [int(analysis_id) for analysis_id in analysis_ids.split(',') if analysis_id.isdigit()]
        analyses = request.env['ems.grade_department_analysis'].browse(ids).exists()
        try:
            content = analyses and analyses._ems_spreadsheet()
        except AccessError:
            content = None
        if not content:
            raise request.not_found()
        return request.make_response(content, headers=[
            ('Content-Type', 'application/vnd.openxmlformats-officedocument.spreadsheetml.sheet'),
            ('Content-Disposition', content_disposition(
                f"{_('Department analyses')} {' '.join(sorted(set(analyses.study_id.mapped(lambda study: study.acronym or ''))))}.xlsx")),
        ])
