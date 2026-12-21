from datetime import datetime
from unittest.mock import patch

from odoo.tests.common import HttpCase, tagged

from .common import create_role_user
from .test_erasmus_quality import NEWS, ErasmusQualityCase


@tagged('post_install', '-at_install')
class TestErasmusQualityTour(HttpCase, ErasmusQualityCase):
    """Issue #1044 - the mobility technician (the least of the Erasmus+ team) reads the figures, adds a
    news item by its link and reviews the low scores. The page's reading is mocked: no real network."""

    browser_size = '1366x768'

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.env.company.current_course_id = cls.course
        create_role_user(cls, 'erasmus', 'test_quality_tour', lang='en_US')
        # The database's own records out of the test.
        cls.env['ems.erasmus.quality.history'].search([]).unlink()
        cls.env['ems.erasmus.quality.history'].create({
            'course_name': '2092-2093', 'student_applicants': 29, 'student_target': 537, 'satisfaction': 8.1,
            'satisfaction_count': 15, 'source': 'Test'})

    def test_quality_tour(self):
        gm = self.pupils['CFGM']
        self._apply(gm[:2])
        self._enrol(gm[1:3])
        self.env['ems.erasmus.satisfaction'].create([{
            'partner_id': gm[index].id, 'kind': 'group', 'participant_type': 'student_gm', 'course_id': self.course.id,
            'group_mobility_id': self.group_mobility.id, 'state': 'answered', 'score': score}
            for index, score in enumerate((10, 9, 5))])
        with patch('odoo.addons.ems.models.erasmus.quality.read_public_page',
                   return_value={'title': 'ErasmusDays at school', 'date': datetime(2093, 10, 15)}):
            self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_quality', login='test_quality_tour')
        news = self.env['ems.erasmus.diffusion'].search([('course_id', '=', self.course.id)])
        self.assertEqual((news.name, news.url, news.is_counted), ('ErasmusDays at school', NEWS, True))
