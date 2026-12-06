# -*- coding: utf-8 -*-
# Issue #832: the job positions production created by hand. Before the data loads, so the catalog
# updates the existing "social integrator" position instead of creating a second one.

# The names it may have been typed with, accent-free and lowercase.
SOCIAL_INTEGRATOR_NAMES = (
    'integracio social', 'integracion social', 'integrador social', 'integradora social',
    'integrador/a social', 'social integrator', 'tecnic/a en integracio social', 'tis')


def migrate(cr, version):
    _link_social_integrator(cr)
    _type_teacher_jobs(cr)


def _link_social_integrator(cr):
    """Gives the hand-made position the catalog's XML ID, if there is one."""
    cr.execute("""
        INSERT INTO ir_model_data (module, name, model, res_id, noupdate)
        SELECT 'ems', 'job_social_integrator', 'hr.job', job.id, FALSE
          FROM hr_job job
         WHERE EXISTS (SELECT 1 FROM jsonb_each_text(job.name) translation
                        WHERE translate(lower(trim(translation.value)), 'àáèéíïòóúü', 'aaeeiioouu') IN %s)
           AND NOT EXISTS (SELECT 1 FROM ir_model_data
                            WHERE module = 'ems' AND name = 'job_social_integrator')
         ORDER BY job.active DESC,
                  (SELECT count(*) FROM hr_employee WHERE job_id = job.id AND active) DESC, job.id
         LIMIT 1
    """, [SOCIAL_INTEGRATOR_NAMES])


def _type_teacher_jobs(cr):
    """A position without an employee type is offered to nobody ("Professor/a (substitut/a)")."""
    cr.execute("""
        UPDATE hr_job job SET employee_type = 'teacher'
         WHERE job.employee_type IS NULL
           AND EXISTS (SELECT 1 FROM jsonb_each_text(job.name) translation
                        WHERE lower(translation.value) LIKE 'professor%%')
    """)
