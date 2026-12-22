from datetime import timedelta

from odoo import fields
from odoo.tests.common import HttpCase, TransactionCase, tagged
from odoo.tools.safe_eval import safe_eval

from .common import create_role_user, mock_outgoing_email
from .test_erasmus import create_erasmus_fixtures
from .test_erasmus_group_mobility import create_group_mobility_fixtures

CARD_ACTIONS = ('action_erasmus_call', 'action_erasmus_project', 'action_erasmus_mobility', 'action_erasmus_group_mobility')
MY_ACTIONS = ('action_erasmus_staff_calls', 'action_erasmus_my_applications', 'action_erasmus_my_mobilities',
              'action_erasmus_my_group_mobility', 'action_erasmus_my_interviews', 'action_erasmus_my_plan_ratings')


class ErasmusCardsMixin:
    """Issue #1056 - calls, projects, mobilities and "My participation" as cards."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        mock_outgoing_email(cls)
        create_erasmus_fixtures(cls)
        create_group_mobility_fixtures(cls)
        now = fields.Datetime.now()
        dates = {'date_open': now - timedelta(days=1), 'date_close': now + timedelta(days=10)}
        cls.call.write({'name': 'Cards tour call', **dates})
        cls.draft, cls.finished = (cls.call.copy({'name': name, **dates}) for name in ('Cards draft call', 'Cards old call'))
        cls.finished.action_publish()
        # A whole selection is not what is tested here: only where its card goes.
        cls.env.flush_all()
        cls.env.cr.execute("UPDATE ems_erasmus_call SET phase = 'finished', card_group = 'finished' WHERE id = %s",
                           (cls.finished.id,))
        cls.env.invalidate_all()
        cls.open_project, cls.closed_project = cls.env['ems.erasmus.project'].create([
            {'name': 'Cards tour project', 'kind': 'ka121_vet'}, {'name': 'Cards old project', 'kind': 'ka121_vet'}])
        cls.closed_project.write({'active': False, 'closed_date': fields.Date.today()})
        cls.technician = create_role_user(cls, 'erasmus', 'test_cards_technician', email='cards@example.com')

    def _open(self, user, xmlid):
        """What the screen reads when `user` opens it, on its cards."""
        env = self.env(user=user)
        action = env['ir.actions.act_window']._for_xml_id(f'ems.{xmlid}')
        self.assertEqual(action['view_mode'].split(',')[0], 'kanban', xmlid)
        Model = env[action['res_model']]
        view = Model.get_view(action['views'][0][0], 'kanban')
        names = [name for name in view['models'][action['res_model']] if name in Model._fields]
        domain = safe_eval(action['domain'] or '[]', {'uid': user.id})
        if 'default_group_by="card_group"' in view['arch']:
            Model.web_read_group(domain, [], ['card_group'])
        return Model.search(domain).read(names)


@tagged('post_install', '-at_install')
class TestErasmusCards(ErasmusCardsMixin, TransactionCase):

    def test_the_finished_ones_are_folded(self):
        self.assertEqual(self.closed_project.card_group, 'finished')
        self.assertEqual((self.call.card_group, self.draft.card_group, self.open_project.card_group), ('active',) * 3)
        self.mobility._ems_set_state('cancelled')
        self.assertEqual(self.mobility.card_group, 'finished')
        groups = self.env['ems.erasmus.group.mobility'].web_read_group([], [], ['card_group'])['groups']
        self.assertTrue({group['card_group']: group['__fold'] for group in groups}['finished'])
        order = [group['card_group'] for group in groups]
        self.assertEqual(order, sorted(order), "The ones under way first.")

    def test_a_call_with_something_left_is_not_finished(self):
        """Every place answered but the destination choice still to open: under way until it is."""
        self.env['ems.erasmus.resolution'].create({'call_id': self.call.id, 'kind': 'definitive'})
        self.env.flush_all()
        self.env.cr.execute("UPDATE ems_erasmus_call SET state = 'closed' WHERE id = %s", (self.call.id,))
        self.env.cr.execute("UPDATE ems_erasmus_resolution SET state = 'published' WHERE call_id = %s", (self.call.id,))
        self.env.invalidate_all()
        self.call._compute_phase()
        self.call._compute_card_group()
        self.assertEqual((self.call.phase, self.call.card_group), ('finished', 'active'))

    def test_every_role_opens_its_screens(self):
        for role in ('erasmus', 'director', 'head_of_studies', 'secretary', 'academic_admin', 'teacher'):
            user = create_role_user(self, role, f'test_cards_{role}')
            menus = self.env['ir.ui.menu'].with_user(user)._visible_menu_ids()
            for xmlid in CARD_ACTIONS + MY_ACTIONS:
                action = self.env.ref(f'ems.{xmlid}')
                if not self.env['ir.ui.menu'].sudo().browse(menus).filtered(lambda menu: menu.action == action):
                    continue
                with self.subTest(role=role, action=xmlid):
                    self._open(user, xmlid)

    def test_the_card_of_a_draft_call(self):
        # A published call's card against its form and row: test_erasmus_inici.
        draft = self.draft.with_user(self.technician)
        self.assertIn('o_ems_card_title', str(draft.steps_card_html))
        self.assertNotIn("<div class='o_ems_card_muted'></div>", str(draft.steps_card_html))

    def test_the_dates_stay_in_one_line(self):
        """A line may break after the dash, even before a no-break space: the word joiner forbids it."""
        dates = self.mobility._ems_date_range(fields.Date.to_date('2027-03-29'), fields.Date.to_date('2027-04-12'))
        self.assertIn('\N{NO-BREAK SPACE}–\N{WORD JOINER}\N{NO-BREAK SPACE}', dates)
        self.assertNotIn(' ', dates)

    def test_no_query_per_card(self):
        """Ten more groups do not add a query per card and path step."""
        Mobility = self.env['ems.erasmus.group.mobility']
        for index in range(2):
            self.mobility.copy({'name': f'Cards group {index}'})
        self.env.flush_all()

        def queries(records):
            self.env.invalidate_all()
            before = self.env.cr.sql_log_count
            records.with_user(self.technician).mapped('steps_card_html')
            return self.env.cr.sql_log_count - before
        few = Mobility.search([('name', '=like', 'Cards group%')])
        base = queries(few)
        for index in range(8):
            self.mobility.copy({'name': f'Cards group more {index}'})
        self.env.flush_all()
        many = Mobility.search([('name', '=like', 'Cards group%')])
        self.assertEqual(len(many), 10)
        self.assertLessEqual(queries(many), base + 8, "Not one more per card.")


@tagged('post_install', '-at_install')
class TestErasmusIniciTour(ErasmusCardsMixin, HttpCase):

    def _only_these_calls(self, calls):
        """Only the tour's calls under way, whatever the database has (rolled back)."""
        self.env.flush_all()
        self.env.cr.execute("UPDATE ems_erasmus_call SET phase = 'finished' WHERE id NOT IN %s",
                            (tuple(calls.ids) or (0,),))
        self.env.cr.execute("UPDATE ems_erasmus_mobility SET state = 'cancelled', phase = 'cancelled'")
        self.env.cr.execute("UPDATE ems_erasmus_group_mobility SET state = 'cancelled' WHERE id != %s",
                            (self.mobility.id,))
        self.env.invalidate_all()

    def test_inici_tour(self):
        self.call.name = 'Inici tour call'
        staff = self.env['ems.erasmus.call'].create({
            'name': 'Inici tour staff call', 'audience': 'staff',
            'staff_level_ids': [(6, 0, self.env.ref('ems.level_cfgm').ids)],
            'validator_ids': [(6, 0, self.technician.ids)],
            'date_open': fields.Datetime.now() - timedelta(days=1),
            'date_close': fields.Datetime.now() + timedelta(days=10)})
        staff.action_publish()
        staff.sudo().committee_asked = False  # the minute's reminder is the team's turn
        self._only_these_calls(self.call | staff)
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_inici', login=self.technician.login)

    def test_inici_with_no_call_tour(self):
        self._only_these_calls(self.env['ems.erasmus.call'])
        self.start_tour('/odoo/erasmus-pending', 'ems_erasmus_inici_empty', login=self.technician.login)

    def test_cards_tour(self):
        self.mobility.copy({'name': 'Cards old group'})._ems_set_state('cancelled')
        for kind, action in (('call', 'action_erasmus_call'), ('project', 'action_erasmus_project')):
            with self.subTest(kind=kind):
                self.start_tour(f'/odoo/action-ems.{action}', f'ems_erasmus_cards_{kind}', login=self.technician.login)
        self.start_tour('/odoo/action-ems.action_erasmus_group_mobility', 'ems_erasmus_cards_mobility',
                        login=self.technician.login)

    def test_empty_cards_tour(self):
        """A teacher with nothing yet, the least-privileged role of "My participation"."""
        teacher = create_role_user(self, 'teacher', 'test_cards_empty_teacher', email='empty@example.com')
        self.start_tour('/odoo/action-ems.action_erasmus_my_applications', 'ems_erasmus_cards_empty', login=teacher.login)
