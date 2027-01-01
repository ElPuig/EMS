# -*- coding: utf-8 -*-

from odoo.tests.common import TransactionCase, tagged

from .common import create_role_user

# Model-level access rights (ir.model.access) per role: the operations each role may perform,
# as letters - r(ead), w(rite), c(reate), u(nlink). Every operation NOT listed must be refused.
# Only models whose access depends on the ACL alone belong here (no ir.rule for these roles):
# record-level rules ("a tutor only edits their own students") need a real record and stay in
# each model's own test file. Replaces the per-model test_<role>_can/cannot_<op> methods that
# used to repeat this check file by file (issue #567).
ACCESS_MATRIX = {
    # Every write goes through the guard duty board's own methods, which check the hierarchy and
    # write with sudo() (see models/attendance/absence_coverage.py).
    'ems.absence_cover': {'teacher': 'r', 'department_chief': 'r', 'head_of_studies': 'r'},
    # Issue #696: a teacher reads their own detected absences (rule_absence_pending_own); the
    # chiefs above them manage them (rule_absence_pending_hierarchy). Issue #707: only the
    # administrators delete one; everybody else discards it (Discard, for its reviewers).
    'ems.absence_pending': {
        'teacher': 'r', 'department_chief': 'rwc', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    # Issue #899: changed by the Secretary, the Director and the administrator only.
    'ems.summer_period': {
        'teacher': 'r', 'department_chief': 'r', 'head_of_studies': 'r', 'secretary': 'r', 'secretary_admin': 'r',
        'tac': 'r', 'asp_schedule_manager': 'rwcu', 'director': 'rwcu', 'academic_admin': 'rwcu'},
    # Issue #813: the walkout report, whose figures the Director reports to the Departament. Issue
    # #865: like the other reports under Absences > Reporting, for the Time Off officers (the Heads
    # of Studies and Direction).
    'ems.staff_walkout_report': {
        'teacher': '', 'department_chief': '', 'secretary': '', 'head_of_studies': 'rwc', 'director': 'rwc',
        'academic_admin': 'rwc'},
    'ems.staff_walkout_report.line': {
        'teacher': '', 'department_chief': '', 'secretary': '', 'head_of_studies': 'rc', 'director': 'rc',
        'academic_admin': 'rc'},
    # Issue #818: Discard asks why, for whoever reviews detected absences; the Heads of Studies
    # and the administrator maintain the reasons, which only the administrator deletes.
    'ems.absence_pending.discard_wizard': {
        'teacher': '', 'department_chief': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwc'},
    'ems.absence_pending.discard_reason': {
        'teacher': '', 'department_chief': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    # Issue #707: "Prepare justification" from the list, for whoever reviews detected absences; who
    # may review each entry is checked when it runs (ems.absence_pending._ems_review).
    'ems.absence_pending.leave_wizard': {
        'teacher': '', 'department_chief': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwc'},
    # Issues #731, #735: the form's review decisions on part of an entry, same reviewers.
    'ems.absence_pending.review_wizard': {
        'teacher': '', 'department_chief': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwc'},
    # Secretariat prints the attendance PDFs too, from the 'Reports' screen they see (issue #633).
    'ems.attendance_report_wizard': {'teacher': 'rwc', 'secretary': 'rwc'},
    # Issue #795: tutors pick a reason; the administrator and the Heads of Studies maintain them.
    'ems.attendance_justification_reason': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    'ems.attendance_status': {'teacher': 'r'},
    # Issue #463: the day's phone mark of a student. Teachers only read it; every write goes through
    # set_state(), which checks the class and the student and writes with sudo().
    'ems.student_phone_check': {
        'teacher': 'r', 'department_chief': 'r', 'secretary': 'r', 'head_of_studies': 'r', 'academic_admin': 'rwcu'},
    # Issue #1082: the management team manages the equipment, the TAC coordination administers it too
    # (categories, VPN ranges, deletion) and the secretariat reads it all.
    'ems.equipment': {'teacher': '', 'tac': '', 'secretary': 'r', 'head_of_studies': 'rwc', 'director': 'rwc',
                      'tac_admin': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.equipment.category': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'r', 'tac_admin': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.equipment.vpn_range': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'tac_admin': 'rwcu'},
    'ems.equipment.count': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'rwc', 'tac_admin': 'rwcu'},
    # Written by the count's own methods only; a label read by mistake may be removed.
    'ems.equipment.count.line': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'ru', 'tac_admin': 'ru'},
    # Issue #1083: everybody at the centre reads loans, their record rule narrows them to their own and
    # those of the students they tutor.
    'ems.equipment.loan': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'rwc', 'tac_admin': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.equipment.handover_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.assign_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.ansible_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.kea_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.ansible_wizard.line': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwcu'},
    'ems.equipment.assign_wizard.line': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwcu'},
    'ems.equipment.retire_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.report_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.configured_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.address_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.address_wizard.line': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwcu'},
    'ems.equipment.scan_wizard': {'teacher': '', 'secretary': 'rwc', 'head_of_studies': 'rwc'},
    'ems.equipment.delivery': {'teacher': '', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'tac_admin': 'rwcu'},
    'ems.equipment.delivery.line': {'teacher': '', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'tac_admin': 'rwcu'},
    'ems.equipment.delivery_wizard': {'teacher': '', 'secretary': 'rwc', 'head_of_studies': 'rwc'},
    'ems.equipment.claim_wizard': {'teacher': '', 'secretary': 'rwc', 'head_of_studies': 'rwc'},
    'ems.equipment.external': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'r', 'tac_admin': 'r'},
    'ems.equipment.external_state': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'rw', 'tac_admin': 'rw'},
    'ems.equipment.external_type': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'rw', 'tac_admin': 'rw'},
    'ems.equipment.warning': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'r', 'tac_admin': 'r'},
    'ems.equipment.import_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc'},
    'ems.equipment.import_wizard.column': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwcu'},
    # Nobody: it is only read through the loan, which writes down who asked.
    'ems.equipment.password': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'tac_admin': '', 'academic_admin': ''},
    'ems.equipment.password_view': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'tac_admin': 'r'},
    'ems.content': {'quality': 'r', 'teacher': 'r', 'secretary': 'r'},
    # Issue #878: the Head of Studies creates the evaluation sessions and changes their state.
    # Issue #984: the roles that keep the history; the deletion itself re-checks them and runs as sudo.
    'ems.history_record_delete_wizard': {
        'teacher': '', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    # Issue #964: the Head of Studies changes only what is common to the group (write() checks it).
    'ems.grade_evaluation': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'rw', 'academic_admin': 'rwcu'},
    'ems.grade_evaluation_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    'ems.grade_evaluation_wizard_line': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.grade_evaluation_state_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    # Issue #917: the archive of the evaluation analyses and their copy in the board minute are
    # written by EMS only; an administrator may delete one.
    'ems.grade_analysis_record': {'teacher': 'r', 'quality': 'r', 'secretary': '', 'head_of_studies': 'r', 'academic_admin': 'ru'},
    # Issue #924: created by EMS only; its texts are the department's chiefs'.
    'ems.grade_department_analysis': {'teacher': '', 'department_chief': 'rw', 'quality': 'r', 'secretary': '', 'head_of_studies': 'rw', 'academic_admin': 'rwu'},
    'ems.minute.board.analysis': {'teacher': 'r', 'secretary': 'r', 'quality': '', 'quality_admin': 'ru', 'academic_admin': 'ru'},
    # Issue #879: grade claims are read through record rules and answered by methods that check who
    # answers; nobody writes them directly but an administrator. The answer wizard is the teachers'.
    'ems.grade_claim': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'academic_admin': 'rwcu'},
    'ems.grade_claim.answer_wizard': {'teacher': 'rwc', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwc'},
    # Issue #1051: the same for the grade change requests; the boxes that file and deny them are the teachers'.
    'ems.grade_change_request': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'academic_admin': 'rwcu'},
    'ems.grade_change_request.line': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'academic_admin': 'rwcu'},
    'ems.grade_change_request.wizard': {'teacher': 'rwc', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwc'},
    'ems.grade_change_request.wizard_line': {'teacher': 'rwcu', 'secretary': '', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.grade_change_request.deny_wizard': {'teacher': 'rwc', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwc'},
    # Every internal user: the gate is the session's can_edit, re-checked by every action (issue #961).
    'ems.grade_spreadsheet_wizard': {'teacher': 'rwc', 'secretary': 'rwc', 'head_of_studies': 'rwc', 'academic_admin': 'rwc'},
    'ems.grade_claim.denial_reason': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    # Issue #708: departments are written by whoever manages employees only (a database installed
    # with an older 'hr' let every internal user write them).
    'hr.department': {
        'teacher': 'r', 'department_chief': 'r', 'secretary': 'rwcu', 'head_of_studies': 'rwcu',
        'academic_admin': 'rwcu'},
    # Issue #708: whoever manages employees (the Time Off officers and the secretariat included)
    # maintains the Google groups staff belong to.
    'ems.google_group': {'teacher': 'r', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    # Heads of Studies maintain the reasons they pick from, archiving instead of deleting (issue #654).
    'ems.convalidation.info_reason': {'teacher': '', 'tutor': '', 'secretary': 'r', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    'ems.convalidation.rejection_reason': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    # Issue #835: the administrator configures certificate types and their circuits; whoever
    # takes part in a circuit reads them. The wizard asks for a step's text; whether its user may
    # act is checked when it runs (ems.certificate._ems_check_can_act).
    'ems.certificate.type': {'teacher': 'r', 'vet_coordinator': 'r', 'secretary': 'r', 'director': 'r', 'academic_admin': 'rwcu'},
    'ems.certificate.type.step': {'teacher': 'r', 'vet_coordinator': 'r', 'secretary': 'r', 'director': 'r', 'academic_admin': 'rwcu'},
    'ems.certificate.type.document': {'teacher': 'r', 'vet_coordinator': 'r', 'secretary': 'r', 'director': 'r', 'academic_admin': 'rwcu'},
    'ems.certificate.type.field': {'teacher': 'r', 'vet_coordinator': 'r', 'secretary': 'r', 'director': 'r', 'academic_admin': 'rwcu'},
    # Lines created by the request itself: its details, written by whoever may write the request,
    # and its documents, by whoever may attach a file (can_upload).
    'ems.certificate.value': {'teacher': 'rw', 'vet_coordinator': 'rw', 'secretary': 'rw', 'director': 'rw', 'academic_admin': 'rwcu'},
    'ems.certificate.document': {'teacher': 'rwcu', 'vet_coordinator': 'rwcu', 'secretary': 'rwcu', 'director': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.certificate.wizard': {'teacher': 'rwc', 'vet_coordinator': 'rwc', 'secretary': 'rwc', 'academic_admin': 'rwcu'},
    'ems.db_backup': {},
    'ems.course': {'teacher': 'r', 'secretary': 'r', 'erasmus': 'r', 'quality': 'r'},
    # Issue #726: who decides a proposal dismisses it; whether they may is checked on confirming
    # (ems.ex_officio_withdrawal._ems_check_can_decide_proposal).
    'ems.ex_officio_withdrawal.dismiss_wizard': {
        'teacher': '', 'tutor': 'rwc', 'secretary': '', 'academic_admin': 'rwc'},
    # Issue #726: the roll-calls a case file reviews; only its own buttons change them (sudo).
    # Both administrators are on top: the Settings one too (developer, 2026-11-04).
    'ems.ex_officio_withdrawal.review': {
        'teacher': '', 'tutor': 'r', 'secretary': 'r', 'head_of_studies': 'r', 'academic_admin': 'rwcu',
        'settings_admin': 'rwcu'},
    'ems.ex_officio_withdrawal': {
        'teacher': '', 'tutor': 'rwc', 'secretary': 'rw', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu',
        'settings_admin': 'rwcu'},
    # Issue #644: only the daily summary reads and writes informative notices (sudo); the
    # administrator may look at them (base.group_system, via settings_admin).
    # Issue #800: student walkout calls come from the portal (sudo); staff only read them, within
    # the tutor scope (record rules, test_student_walkout.py).
    'ems.student_walkout': {
        'teacher': 'r', 'tutor': 'r', 'secretary': '', 'head_of_studies': 'r', 'academic_admin': 'rwcu',
        'settings_admin': 'rwcu'},
    'ems.student_walkout.line': {'teacher': 'r', 'head_of_studies': 'r', 'secretary': '', 'academic_admin': 'rwcu'},
    # The tutor aborts a call, the Head of Studies does not validate it: who may is checked in
    # ems.student_walkout._ems_check_reject.
    'ems.student_walkout.reject.wizard': {'teacher': 'rwcu', 'secretary': '', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.student_walkout.rejection_reason': {
        'teacher': 'r', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu', 'settings_admin': 'rwcu'},
    # Read from a database dump or the shell (issue #1027): the system administrator only reads it, the board writes it with sudo().
    'ems.guard_board_log': {'teacher': '', 'head_of_studies': '', 'secretary': ''},
    'ems.info_notice': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'settings_admin': 'r'},
    'ems.criteria': {'teacher': 'r', 'secretary': 'r'},
    # Issue #683: the applications have record rules and a write() guard, tested in test_erasmus.py.
    # The 2026-11-04 review: staff read their own staff call records in the backend (record rules,
    # test_erasmus_staff_backend.py); the applications themselves are not in this matrix.
    # Issue #697: the Secretary reads the calls and projects of the grant payments it makes.
    'ems.erasmus.call': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.call.document': {'teacher': 'r', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    # Issue #684: the modules frozen for the record average, written only by the call's closing.
    'ems.erasmus.application.grade': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'r'},
    'ems.erasmus.call.modality': {'teacher': 'r', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    # Issue #772: the places per project of a staff call, only the Erasmus team's.
    'ems.erasmus.call.project': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'erasmus': 'rwcu'},
    # Issue #685: frozen lines and offers are written only by the resolutions' and offers' actions.
    'ems.erasmus.resolution': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.resolution.line': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'r'},
    'ems.erasmus.offer': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'r'},
    'ems.erasmus.claim': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'rw', 'erasmus': 'rwcu'},
    # Issue #686: plan ratings have record rules (own ratings for panel members), tested in test_erasmus_staff.py.
    'ems.erasmus.call.panel': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.plan_rating': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'erasmus': 'rwcu'},
    'ems.erasmus.application.merit': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    # Issue #687: the Director writes only the decision on a staff proposal (write() guard, test_erasmus_mobility.py).
    'ems.erasmus.destination': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.call.question': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.call.task': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.mobility': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'rw', 'erasmus': 'rwcu'},
    # The issue-#682 review: a read-only SQL view, on the student form for whoever reads the academic history.
    'ems.erasmus.history': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'r', 'erasmus': 'r'},
    'ems.erasmus.project': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    # Erasmus+ quality: surveys are created by EMS and answered on the portal; the team reads them
    # (without the name, field groups tested in test_erasmus_satisfaction.py), the coordinator
    # writes the reason for closing one without an answer.
    'ems.erasmus.satisfaction': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'erasmus': 'r',
                                 'erasmus_coordinator': 'rw'},
    'ems.erasmus.quality.panel': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'erasmus': 'rwcu'},
    'ems.erasmus.quality.history': {'teacher': '', 'secretary': '', 'erasmus': 'r', 'erasmus_coordinator': 'rwcu'},
    'ems.erasmus.diffusion': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'erasmus': 'rwcu'},
    # Issue #701: a plain teacher reaches nothing; the leader and accompanying teachers (a hidden
    # group EMS manages) only their own mobilities, through record rules tested in
    # test_erasmus_group_mobility.py.
    'ems.erasmus.group.mobility': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.group.registration': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.group.participant': {'teacher': '', 'secretary': 'r', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.group.draw': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'r'},
    'ems.erasmus.group.draw.line': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'r'},
    'ems.erasmus.group.log': {'teacher': '', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    # Issue #697: payments are marked paid by the Secretary through a button (write() guard, test_erasmus_grant.py).
    # Issue #762: the Director reads the project's money, without changing it.
    'ems.erasmus.provision': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                              'erasmus': 'rwcu'},
    'ems.erasmus.invoice': {'teacher': '', 'secretary': 'rwc', 'head_of_studies': '', 'director': 'r',
                            'erasmus': 'rwcu'},
    'ems.erasmus.payment': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                            'erasmus': 'rwcu'},
    'ems.erasmus.expense': {'teacher': '', 'secretary': 'rwc', 'head_of_studies': '', 'director': 'r',
                            'erasmus': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.erasmus.project.amendment': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                                      'erasmus': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.erasmus.project.income': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                                   'erasmus': 'rwcu', 'academic_admin': 'rwcu'},
    # Issue #1048: the partners' part and payments, paid by the Secretary through the transfer wizard.
    'ems.erasmus.partner.share': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                                  'erasmus': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.erasmus.partner.payment': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                                    'erasmus': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.erasmus.support.rate': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                                 'erasmus': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.erasmus.expense.correct.wizard': {'teacher': '', 'secretary': '', 'erasmus': 'rwcu',
                                           'academic_admin': 'rwcu'},
    # Issue #1017: what was settled of an expense paid in excess is created by its wizard and never changed.
    'ems.erasmus.expense.reconciliation': {'teacher': '', 'secretary': 'r', 'head_of_studies': '', 'director': 'r',
                                           'erasmus': 'r', 'academic_admin': 'r'},
    'ems.erasmus.expense.reconcile.wizard': {'teacher': '', 'secretary': '', 'director': '', 'erasmus': 'rwcu',
                                             'academic_admin': 'rwcu'},
    'ems.erasmus.project.balance.wizard': {'teacher': '', 'secretary': '', 'director': '', 'erasmus': 'rwcu',
                                           'academic_admin': 'rwcu'},
    'ems.erasmus.project.reason.wizard': {'teacher': '', 'secretary': '', 'director': '', 'erasmus': 'rwcu',
                                          'academic_admin': 'rwcu'},
    # Issue #786: the team's dialogs to cancel a mobility and to set its agreed destination.
    'ems.erasmus.mobility.cancel.wizard': {'teacher': '', 'secretary': '', 'erasmus': 'rwcu',
                                           'academic_admin': 'rwcu'},
    'ems.erasmus.mobility.destination.wizard': {'teacher': '', 'secretary': '', 'erasmus': 'rwcu',
                                                'academic_admin': 'rwcu'},
    # Audit D-1: signatures are created by EMS and only ticked (write() guard, test_erasmus_decisions.py).
    'ems.erasmus.document.signature': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'erasmus': 'rw'},
    'ems.erasmus.undo.transfer.wizard': {'teacher': '', 'erasmus': '', 'secretary': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.erasmus.file.removal.wizard': {'teacher': '', 'secretary': '', 'erasmus': 'rwcu'},
    # The leader records a renouncement too; what each one may do is checked by the model (test_erasmus_group_mobility.py).
    'ems.erasmus.group.renounce.wizard': {'teacher': '', 'secretary': '', 'erasmus': 'rwcu'},
    'ems.erasmus.project.document': {'teacher': '', 'secretary': 'rwc', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    # Exports are a log: created (as oneself) and read, never changed nor deleted (test_erasmus_records.py).
    # Earlier commitment letters: created by EMS only, never changed (test_erasmus_integration.py).
    'ems.erasmus.commitment.version': {'teacher': '', 'secretary': '', 'head_of_studies': '', 'erasmus': 'r'},
    'ems.erasmus.export': {'teacher': '', 'secretary': 'rc', 'head_of_studies': '', 'erasmus': 'rc'},
    'ems.erasmus.mobility.task': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.self_assessment': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    'ems.erasmus.self_assessment.answer': {'teacher': 'r', 'secretary': '', 'head_of_studies': 'r', 'erasmus': 'rwcu'},
    # The administrator reads them too: they are above Direction (issue #853).
    'ems.group': {'teacher': 'r', 'secretary': 'r', 'department_chief': 'rwcu', 'head_of_studies': 'rwcu', 'settings_admin': 'r', 'quality': 'r'},
    'ems.level': {'teacher': 'r', 'secretary': 'r', 'erasmus': 'r', 'quality': 'r'},
    # The administrator configures them too: they are above Direction (issue #723).
    'ems.non_teaching_type': {'teacher': 'r', 'department_chief': 'rwcu', 'settings_admin': 'rwcu'},
    'ems.outcome': {'teacher': 'r', 'secretary': 'r', 'quality': 'r'},
    # Issue #720: whoever handles convalidation requests in the backend cancels them saying why.
    'ems.convalidation.info_wizard.line': {'teacher': '', 'tutor': '', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    # Issue #1080: only the secretariat verifies originals, and nobody writes the documents directly.
    'ems.convalidation.document': {'teacher': '', 'tutor': '', 'secretary': 'r', 'head_of_studies': 'r', 'director': 'r', 'academic_admin': 'r'},
    # Issue #1079: written only through the convalidate dialog.
    'ems.convalidation.line.outcome': {'teacher': '', 'tutor': '', 'secretary': 'r', 'head_of_studies': 'r', 'director': 'r', 'academic_admin': 'r'},
    'ems.convalidation.grant_wizard.outcome': {'teacher': '', 'tutor': '', 'secretary': '', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.convalidation.verification_wizard': {'teacher': '', 'tutor': '', 'secretary': 'rwcu', 'head_of_studies': '', 'director': '', 'academic_admin': 'rwcu'},
    'ems.convalidation.cancel_wizard': {'teacher': '', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.previous_curriculum_wizard': {'teacher': '', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.previous_curriculum_wizard.line': {'teacher': '', 'secretary': 'rwcu', 'head_of_studies': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.space': {'teacher': 'r', 'secretary': 'r'},
    'ems.space_type': {'teacher': 'r', 'secretary': 'r'},
    # Issue #475: a teacher's own are limited by the record rule, tested in test_space_reservation.
    'ems.space_reservation': {'teacher': 'rwcu', 'secretary': 'rwcu'},
    'ems.space_reservation_wizard': {'teacher': 'rwcu', 'secretary': 'rwcu', 'academic_admin': 'rwcu'},
    # Issue #672: read-only SQL view joining both histories in one list.
    'ems.student.history_line': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'r', 'academic_admin': 'r'},
    # Issue #672: read by the whole teaching staff, like the academic history; written only
    # through the import wizard (sudo) or corrected by the secretariat and the administration.
    'ems.student.previous_curriculum_record': {'teacher': 'r', 'secretary': 'rwc', 'head_of_studies': 'r', 'academic_admin': 'rwcu'},
    'ems.student.previous_curriculum_record.line': {'teacher': 'r', 'secretary': 'rwc', 'head_of_studies': 'r', 'academic_admin': 'rwcu'},
    'ems.study': {'teacher': 'r', 'secretary': 'r', 'quality': 'r', 'erasmus': 'r'},
    'ems.subject': {'teacher': 'r', 'secretary': 'r', 'quality': 'r'},
    'ems.teaching': {'teacher': 'r', 'secretary': 'r', 'head_of_studies': 'rwc'},
    'ems.teaching_reduction_type': {'teacher': 'r', 'department_chief': 'rwcu'},
    'ems.tracking': {'teacher': 'r', 'secretary': 'r'},
    # Issue #635: the roles that may edit the academic history.
    'ems.title_import_wizard': {'teacher': '', 'head_of_studies': '', 'secretary': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.title_register_wizard': {'teacher': '', 'head_of_studies': '', 'secretary': 'rwcu', 'academic_admin': 'rwcu'},
    'ems.workgroup': {'teacher': 'r', 'secretary': 'r', 'quality': 'r'},
    'ems.role': {'teacher': 'r', 'secretary': 'r', 'quality': 'r'},
    # The quality committee reads the documentary structure and works on the actions (issue #497);
    # minutes and actions also carry record rules, tested in test_quality_minute_rules.
    'ems.quality.process': {'teacher': '', 'quality': 'r'},
    'ems.quality.procedure': {'teacher': '', 'quality': 'r'},
    'ems.quality.document': {'teacher': 'r', 'quality': 'r'},
    'ems.quality.origin': {'teacher': 'r', 'secretary': 'r', 'quality': 'r', 'quality_admin': 'rwcu'},
    'ems.quality.followup': {'teacher': 'rwc', 'quality': 'rwc'},
    'ems.quality.document.link.import': {'teacher': '', 'quality': '', 'quality_admin': 'rwcu'},
    # Issue #889: only whoever manages the records opens them; the staff's reading is narrowed by rule.
    'ems.quality.issue': {'teacher': 'r', 'department_chief': 'r', 'head_of_studies': 'r', 'secretary': 'r',
                          'director': 'rwc', 'academic_admin': 'rwc', 'quality': 'rwc', 'quality_admin': 'rwcu'},
    # Issue #889: importing the registries is quality coordination's job alone.
    'ems.quality.issue.import': {'teacher': '', 'quality': '', 'quality_admin': 'rwcu'},
    # The minute's catalogue: read by whoever writes minutes, maintained by quality coordination and the Director.
    'ems.minute.section': {'teacher': 'r', 'secretary': 'r', 'quality': '', 'quality_admin': 'rwcu', 'director': 'rwcu'},
    'ems.minute.type': {'teacher': 'r', 'secretary': 'r', 'quality': '', 'quality_admin': 'rwcu', 'director': 'rwcu'},
    'ems.minute.type.section': {'teacher': 'r', 'secretary': 'r', 'quality': '', 'quality_admin': 'rwcu', 'director': 'rwcu'},
    # A minute's own lines carry no record rule of their own: the minute's rules decide who reaches them.
    'ems.minute.agenda': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': 'rwcu'},
    'ems.minute.agreement.review': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': 'rwcu'},
    'ems.minute.submit.wizard': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': ''},
    'ems.minute.guest': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': 'rwcu'},
    'ems.minute.intervention.wizard': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': ''},
    'ems.minute.intervention.wizard.line': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': ''},
    'ems.minute.member.line': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': 'rwcu'},
    # Issue #880: an evaluation board minute's lines, as the minute's other lines (rules narrow them to the minute).
    # Issue #881: the evaluation boards' settings dialog (the promotion rate), the Head of Studies'.
    'ems.board_settings_wizard': {'teacher': '', 'secretary': '', 'head_of_studies': 'rwc', 'academic_admin': 'rwcu'},
    # Issue #880: the default texts of the four areas (fixed): the Head of Studies edits them.
    'ems.minute.board.difficulty.default': {'teacher': '', 'secretary': '', 'head_of_studies': 'rw', 'academic_admin': 'rwcu'},
    'ems.minute.board.difficulty': {'teacher': 'rw', 'secretary': 'rw', 'quality': '', 'quality_admin': 'rwcu'},
    'ems.minute.board.student': {'teacher': 'rw', 'secretary': 'rw', 'quality': '', 'quality_admin': 'rwcu'},
    'ems.minute.objective.line': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': 'rwcu'},
    'ems.minute.pending.topic': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': 'rwcu'},
    'ems.minute.section.value': {'teacher': 'rwcu', 'secretary': 'rwcu', 'quality': '', 'quality_admin': 'rwcu'},
    'resource.calendar': {'teacher': 'r'},
    'resource.calendar.attendance': {'teacher': 'r'},
}

OPERATIONS = {'r': 'read', 'w': 'write', 'c': 'create', 'u': 'unlink'}


@tagged('post_install', '-at_install')
class TestAccessMatrix(TransactionCase):

    @classmethod
    def setUpClass(cls):
        super().setUpClass()
        roles = {role for rights in ACCESS_MATRIX.values() for role in rights}
        cls.users = {role: create_role_user(cls, role, f'test_access_matrix_{role}') for role in roles}

    def test_model_access_per_role(self):
        for model, rights in ACCESS_MATRIX.items():
            for role, allowed in rights.items():
                records = self.env[model].with_user(self.users[role])
                for letter, operation in OPERATIONS.items():
                    with self.subTest(model=model, role=role, operation=operation):
                        self.assertEqual(records.has_access(operation), letter in allowed)
