# -*- coding: utf-8 -*-

from unittest.mock import patch

from odoo.tests.common import TransactionCase

from .common import create_role_user, make_synchronous_run_in_thread


class TestLimesurveyRecipientDelete(TransactionCase):
    """The trash button of a survey's recipient (ems.limesurvey_recipient.action_delete, issue #191)
    works for every role that may delete it, and only leaves out the ones nobody else created. No
    LimeSurvey call is involved: a recipient that was never uploaded has no external_id."""

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        cls.header = cls.env['ems.limesurvey_header'].create({
            'name': 'delete_test_header', 'title': 'T', 'description': 'D',
            'target': 'students', 'tsv_raw_text': "col\\n{'TITLE'}", 'state': 'computed',
        })

    def _recipient(self, creator):
        return self.env['ems.limesurvey_recipient'].with_user(creator).create({
            'limesurvey_header_id': self.header.id, 'name': 'Delete Test Recipient', 'state': 'pending',
        })

    def _click_delete(self, recipient, user):
        """The button, as `user`, with the background thread run synchronously in the test's own
        transaction (store() and callback() included, which is where the failure was)."""
        recipient = recipient.with_user(user)
        with patch.object(type(recipient), 'run_in_thread',
                          side_effect=make_synchronous_run_in_thread(recipient), autospec=True):
            recipient.action_delete()

    def test_each_role_deletes_a_recipient_they_created(self):
        """Includes the callback's write on the record store() just deleted: a record rule (the
        committee's 'own' one) is evaluated on write, so it raised MissingError and undid the
        delete for the Quality coordinator."""
        for role in ('academic_admin', 'quality_admin', 'quality'):
            with self.subTest(role=role):
                user = create_role_user(self, role, f'test_ls_delete_{role}')
                recipient = self._recipient(user)
                self._click_delete(recipient, user)
                self.assertFalse(recipient.exists())

    def test_a_committee_member_does_not_delete_somebody_elses_recipient(self):
        member = create_role_user(self, 'quality', 'test_ls_delete_member')
        recipient = self._recipient(create_role_user(self, 'quality_admin', 'test_ls_delete_owner'))
        self._click_delete(recipient, member)
        self.assertTrue(recipient.exists())
