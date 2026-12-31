# -*- coding: utf-8 -*-
"""Shared test utilities - see docs/en/developers/shared/testing.md for the rationale
(extracted after the DTON rollout found the same fixture/mock boilerplate hand-written
identically across dozens of test files)."""

import base64
import html
import io
import itertools
import json
import os
import time
from datetime import timedelta
from unittest.mock import patch

import werkzeug.urls
from lxml import etree

from odoo import fields
from odoo.tests.common import ChromeBrowser


_test_student_id_sequence = itertools.count(1)


# Looks of the invented student drawn by draw_invented_student_photo(): the photo on file (a
# year ago: short hair, blue backdrop) and the new one (longer hair, light backdrop).
INVENTED_STUDENT_LOOKS = {
    'on_file': {'backdrop': (120, 160, 205), 'hair_length': 0.0, 'shirt': (45, 70, 120)},
    'new': {'backdrop': (225, 228, 232), 'hair_length': 0.45, 'shirt': (170, 55, 60)},
}


def draw_invented_student_photo(look='new', full_length=False):
    """PNG bytes of an illustrated (not photographic) portrait of an invented student, for the
    manuals' screenshots: never a real person's face (CLAUDE.md, "Screenshots must never expose
    real personal data"). `look` is a key of INVENTED_STUDENT_LOOKS; full_length draws the whole
    body in a park, with the face small at the top, the kind of photo a family frames on the face
    before sending it. Drawn at twice the size and scaled down, for smooth edges."""
    from PIL import Image, ImageDraw

    colors = INVENTED_STUDENT_LOOKS[look]
    skin, skin_shade, hair = (236, 196, 160), (214, 168, 132), (70, 45, 30)
    width, height = (900, 1600) if full_length else (600, 800)
    image = Image.new('RGB', (width * 2, height * 2), colors['backdrop'])
    draw = ImageDraw.Draw(image)
    if full_length:
        draw.rectangle([0, 0, width * 2, height * 2 * 0.62], fill=(170, 205, 235))
        draw.rectangle([0, height * 2 * 0.62, width * 2, height * 2], fill=(120, 170, 95))
        head, cx, top = 300, width, 740
    else:
        head, cx, top = 470, width, 400

    def box(x0, y0, x1, y1):
        return [cx + x0 * head, top + y0 * head, cx + x1 * head, top + y1 * head]

    # Body: trousers and shoes for the full-length photo, then shirt, neck and shoulders.
    if full_length:
        draw.rectangle(box(-0.55, 2.9, -0.05, 6.4), fill=(50, 55, 75))
        draw.rectangle(box(0.05, 2.9, 0.55, 6.4), fill=(50, 55, 75))
        draw.ellipse(box(-0.75, 6.25, -0.02, 6.6), fill=(35, 35, 35))
        draw.ellipse(box(0.02, 6.25, 0.75, 6.6), fill=(35, 35, 35))
        draw.rounded_rectangle(box(-0.95, 1.05, -0.62, 2.9), radius=head * 0.15, fill=colors['shirt'])
        draw.rounded_rectangle(box(0.62, 1.05, 0.95, 2.9), radius=head * 0.15, fill=colors['shirt'])
        draw.ellipse(box(-0.95, 2.75, -0.62, 3.05), fill=skin)
        draw.ellipse(box(0.62, 2.75, 0.95, 3.05), fill=skin)
        draw.rounded_rectangle(box(-0.7, 0.95, 0.7, 3.0), radius=head * 0.25, fill=colors['shirt'])
    else:
        draw.ellipse(box(-1.05, 1.0, 1.05, 2.6), fill=colors['shirt'])
    draw.rectangle(box(-0.17, 0.55, 0.17, 1.02), fill=skin_shade)
    draw.pieslice(box(-0.2, 0.8, 0.2, 1.2), 0, 180, fill=skin_shade)
    # Hair behind the head (down to the jaw on the sides when it is long), ears, face.
    draw.ellipse(box(-0.53, -0.62, 0.53, 0.3), fill=hair)
    if colors['hair_length']:
        for side in (-1, 1):
            left, right = sorted((side * 0.37, side * 0.55))
            draw.rounded_rectangle(box(left, -0.2, right, colors['hair_length']), radius=head * 0.08, fill=hair)
    draw.ellipse(box(-0.55, -0.05, -0.38, 0.25), fill=skin_shade)
    draw.ellipse(box(0.38, -0.05, 0.55, 0.25), fill=skin_shade)
    draw.ellipse(box(-0.45, -0.5, 0.45, 0.72), fill=skin)
    # Fringe.
    draw.chord(box(-0.5, -0.62, 0.5, 0.05), 180, 360, fill=hair)
    draw.polygon([tuple(box(-0.46, -0.3, 0, 0)[:2]), tuple(box(0.1, -0.3, 0, 0)[:2]),
                  tuple(box(-0.46, -0.05, 0, 0)[:2])], fill=hair)
    # Eyebrows, eyes, nose, mouth.
    for side in (-1, 1):
        x = side * 0.19
        draw.line(box(x - 0.1, -0.02, x + 0.1, -0.05)[:4], fill=hair, width=int(head * 0.035))
        draw.ellipse(box(x - 0.08, 0.05, x + 0.08, 0.14), fill=(250, 250, 250))
        draw.ellipse(box(x - 0.045, 0.05, x + 0.045, 0.14), fill=(80, 55, 40))
        draw.ellipse(box(x - 0.02, 0.075, x + 0.02, 0.115), fill=(20, 20, 20))
    draw.line(box(0.0, 0.15, 0.03, 0.33)[:4], fill=skin_shade, width=int(head * 0.025))
    draw.line(box(0.03, 0.33, -0.04, 0.34)[:4], fill=skin_shade, width=int(head * 0.025))
    draw.arc(box(-0.16, 0.34, 0.16, 0.52), 20, 160, fill=(170, 80, 80), width=int(head * 0.03))

    image = image.resize((width, height), Image.LANCZOS)
    stream = io.BytesIO()
    image.save(stream, format='PNG')
    return stream.getvalue()


def draw_invented_centre_stamp(centre='Institut Puig Castellar', town='Santa Coloma de Gramenet'):
    """PNG bytes of a simulated round rubber stamp of the centre, for the student card's tests,
    previews and the manuals' screenshots (issue #524). Ink blue on a transparent background, the
    centre around the top, the town around the bottom and "MOSTRA" across the middle, so it never
    passes for the real one. Drawn at four times the size and scaled down, for smooth edges."""
    import math
    from PIL import Image, ImageDraw, ImageFont

    def font(size):
        try:
            return ImageFont.truetype('DejaVuSans-Bold.ttf', size)
        except OSError:
            return ImageFont.load_default(size=size)

    scale, size = 4, 300
    side = size * scale
    ink = (31, 64, 150, 235)
    image = Image.new('RGBA', (side, side), (0, 0, 0, 0))
    draw = ImageDraw.Draw(image)
    centre_xy = side / 2
    for radius, width in ((side * 0.48, 7 * scale), (side * 0.34, 3 * scale)):
        draw.ellipse([centre_xy - radius, centre_xy - radius, centre_xy + radius, centre_xy + radius],
                     outline=ink, width=width)

    def arc_text(text, radius, middle_angle, clockwise):
        letter_font = font(17 * scale)
        widths = [draw.textlength(letter, font=letter_font) for letter in text]
        total = sum(widths) / radius
        angle = middle_angle - total / 2 if clockwise else middle_angle + total / 2
        for letter, letter_width in zip(text, widths):
            step = letter_width / radius
            angle += step / 2 if clockwise else -step / 2
            tile = Image.new('RGBA', (60 * scale, 60 * scale), (0, 0, 0, 0))
            ImageDraw.Draw(tile).text((30 * scale, 30 * scale), letter, font=letter_font, fill=ink, anchor='mm')
            rotation = -math.degrees(angle) - 90 if clockwise else -math.degrees(angle) + 90
            tile = tile.rotate(rotation, resample=Image.BICUBIC)
            x = centre_xy + radius * math.cos(angle) - tile.width / 2
            y = centre_xy + radius * math.sin(angle) - tile.height / 2
            image.alpha_composite(tile, (int(x), int(y)))
            angle += step / 2 if clockwise else -step / 2

    ring = side * 0.41
    arc_text(centre.upper(), ring, -math.pi / 2, clockwise=True)
    arc_text(town.upper(), ring, math.pi / 2, clockwise=False)
    for x_offset in (-ring, ring):
        draw.text((centre_xy + x_offset, centre_xy), '★', font=font(16 * scale), fill=ink, anchor='mm')
    for text, offset, text_size in (('★', -0.17, 20), ('MOSTRA', 0.0, 30), ('★', 0.17, 20)):
        draw.text((centre_xy, centre_xy + side * offset), text, font=font(text_size * scale), fill=ink, anchor='mm')

    stream = io.BytesIO()
    image.resize((size, size), Image.LANCZOS).save(stream, format='PNG')
    return stream.getvalue()


def next_student_id():
    """A fresh Student ID (IDALU) for a test fixture student (issue #460).

    Every student-lifecycle contact needs one to be created, and it must be unique across the
    whole database, archived contacts included. The 'TEST' prefix can never match a real IDALU
    (digits only), so a fixture never collides with the development data test shards clone."""
    return f"TEST{next(_test_student_id_sequence):06d}"


def build_academic_record_pdf(student_identifier, study_token, courses, student_name='Inventat , Alumne',
                              printed=False):
    """An invented Esfera academic record ("Expedient acadèmic") PDF, laid out in columns like the
    real one so pdftotext reads it the same way (issue #585). Never use a real certificate in a
    test: it carries a real student's name, document number and signatures.

    courses: list of (centre_code, centre_name, 'YYYY/YYYY', rows), each row a tuple
    (code, name, type, qualification[, hours]) - type 'MP', 'RA', 'EM' or 'MP_' (an optional
    module of the issuing centre).

    printed: Esfera's record screen printed to PDF instead (issue #705): no study token in the
    heading, blank lines in the centre block, the course as 'YYYY-YYYY  1er', and outcome rows with
    no level, their code in the middle of their name wrapped over three lines. Give the
    qualifications as that screen shows them ('A8', 'PQ', 'PDT'...)."""
    if printed:
        return _build_printed_academic_record_pdf(student_identifier, courses, student_name)
    lines = [
        f"Expedient acadèmic{' ' * 40}CFPM    {study_token}",
        "Dades de l'alumne/a",
        f"{'Cognoms i nom':<36}{'Identificador de l' + chr(39) + 'alumne/a':<32}Tipus i número de document",
        f"{student_name:<36}{student_identifier:<32}X0000000X",
    ]
    for centre_code, centre_name, course, rows in courses:
        lines += [
            "Centre que avalua",
            f"{'Codi':<30}Nom",
            f"{centre_code:<30}{centre_name}",
            f"{'Curs acadèmic':<30}{'Nivell':<33}Ensenyament",
            f"{course:<30}{'1':<33}Estudi Inventat",
            "Resultats de l'avaluació",
            " Nivell   Codi                   Nom                             Tipus  Qualificació",
        ]
        for code, name, kind, qualification, *hours in rows:
            indent = '   ' if kind in ('RA', 'EM') else ''
            wrapped = qualification == 'Pendent de qualificar'
            shown = 'Pendent de' if wrapped else qualification
            hours_column = f"{hours[0]:>8}" if hours else ''
            lines.append(f"   1      {indent}{code:<{23 - len(indent)}}{name:<32}{kind:<7}{shown:<14}1{hours_column}")
            if wrapped:
                lines.append(f"{'':<72}qualificar")
        lines += ["Observacions", "Accedeix al curs següent"]
    return _academic_record_lines_to_pdf(lines)


def _build_printed_academic_record_pdf(student_identifier, courses, student_name):
    lines = [
        f"Expedient acadèmic{' ' * 60}Formació professional",
        "Dades de l'alumne/a",
        f"{'Cognoms i nom':<36}{'Identificador de l' + chr(39) + 'alumne/a':<32}Tipus i número de document",
        f"{student_name:<36}{student_identifier:<32}DNI: X0000000X",
    ]
    for centre_code, centre_name, course, rows in courses:
        lines += [
            "Centre que avalua",
            "",
            f"{'Codi':<30}Nom",
            f"{centre_code:<30}{centre_name}",
            "",
            f"{'Curs acadèmic':<30}{'Nivell':<33}Ensenyament",
            f"{course.replace('/', '-'):<30}{'1er':<33}Estudi Inventat (Nova FP)",
            "",
            "Resultats de l'avaluació",
            " Nivell   Codi                 Nom                                 Tipus (MP/RA/EM)   Qualificació   Convocatòria   Hores",
        ]
        for code, name, kind, qualification, *hours in rows:
            hours_column = f"{hours[0]:>8}" if hours else ''
            if kind in ('RA', 'EM'):
                lines += [f"{'':<30}{name} begins here and",
                          f"{'':<10}{code:<20}carries on next to its code{'':<14}{kind:<9}{qualification:<14}{hours_column}",
                          f"{'':<30}and ends on a third line.", ""]
            else:
                lines += [f"   1      {code:<20}{name:<44}{kind:<9}{qualification:<14}1{hours_column}", ""]
        lines += ["Qualificació final", "Observacions"]
    return _academic_record_lines_to_pdf(lines)


def build_previous_curriculum_pdf(student_identifier, modules, student_name='Inventat, Alumne',
                                  centre=('08000777', 'Institut Inventat'),
                                  curriculum=('CFPS ICX0', 'CFPS Cicle Inventat (LOE)'),
                                  years='De 2080 a 2082'):
    """An invented academic history ("Historial acadèmic") of a previous curriculum, as SAGA laid it
    out (issue #672): the module and its units side by side, names wrapped over several lines. Never
    use a real one in a test: it carries a real student's name, document number and signatures.

    modules: list of (code, name, hours, grade, sitting, units), each unit (code, name, hours,
    grade, sitting), laid out by _previous_curriculum_table."""
    lines = [
        "Historial acadèmic de l'alumne                       Formació professional inicial",
        "Dades del centre",
        f"{'Codi':<20}{'Nom':<44}Municipi",
        f"{centre[0]:<20}{centre[1]:<44}Santa Coloma de Gramenet",
        "Dades de l'alumne",
        f"{'Cognoms i nom':<64}Identificador de l'alumne/a",
        f"{student_name:<64}{student_identifier}",
        "Dades acadèmiques",
        f"{'Codi':<20}{'Nom del cicle formatiu':<58}Grau",
        f"{curriculum[0]:<20}{curriculum[1]:<58}Superior",
        "Matriculacions en el cicle formatiu",
        f"{'Codi del centre':<20}{'Nom del centre':<36}Anys acadèmics",
        f"{centre[0]:<20}{centre[1]:<36}{years}",
        "Historial acadèmic",
        "Resultats de l'avaluació dels mòduls i unitats formatives",
        "Qualificacions",
        *_previous_curriculum_table(modules, 'Unitat Formativa'),
        "Observacions", "Diligència de validesa de l'historial acadèmic",
        "Signatura del secretari del centre",
    ]
    return _academic_record_lines_to_pdf(lines)


def build_previous_curriculum_certificate_pdf(document_id, modules, student_name='Alumna Inventada',
                                              centre=('08000888', 'Institut Inventat Dos'),
                                              curriculum=('CFPS AGX0', 'CFPS Cicle Certificat (LOE)'),
                                              page_break=None):
    """An invented grades certificate ("Certificat de qualificacions de mòduls i unitats
    formatives") of a previous curriculum (issue #732): the student named by their DNI/NIE, with no
    IDALU and no years, and the grades table of the academic history. Never use a real one in a
    test.

    modules: as build_previous_curriculum_pdf. page_break: how many modules go on the first page;
    the rest follow the page's footer and the second page's own header, as the real one prints."""
    student = "Nom i cognoms de l'alumna"
    lines = [
        "Certificat de qualificacions de mòduls i unitats formatives        Formació professional inicial",
        "Dades del centre",
        f"{'Codi':<20}Nom",
        "",
        f"{centre[0]:<20}{centre[1]}",
        f"{'Adreça':<64}Municipi",
        f"{'c. Inventat, 1':<64}Barcelona",
        "Nom i cognoms del secretari del centre",
        "SECRETARI INVENTAT",
        "Certifico",
        f"{student:<64}{'DNI':<18}Número",
        # The number is printed right of the DNI column's start, not under it.
        f"{student_name:<64}{'':<14}{document_id}",
        f"{'Matriculat al cicle formatiu':<64}Reial decret que regula el cicle",
        f"{'Codi':<20}{'Nom':<44}{'Número':<12}Data",
        f"{curriculum[0]:<20}{curriculum[1]}",
        "Requisit d'accés al·legat per l'alumna",
        "Batxillerat o equivalent",
        "Mòduls i/o unitats formatives",
    ]
    first = modules[:page_break] if page_break else modules
    lines += _previous_curriculum_table(first, 'Unitat formativa')
    if page_break:
        lines += [
            "Y508-002/06-10", "1 de 2",
            "Generalitat de Catalunya", "Departament d'Educació",
            "Certificat de qualificacions de mòduls i unitats formatives        Formació professional inicial",
            "Dades de l'alumna",
            f"{'Nom i cognoms':<64}{'DNI':<18}Número",
            f"{student_name:<64}{'':<14}{document_id}",
            "Mòduls i/o unitats formatives",
            *_previous_curriculum_table(modules[page_break:], 'Unitat formativa'),
        ]
    lines += ["I, perquè consti, signo aquest certificat, amb el vistiplau del director o directora del centre.",
              "Signatura del secretari del centre", "Y508-002/06-10", "2 de 2"]
    return _academic_record_lines_to_pdf(lines)


def _previous_curriculum_table(modules, units_title):
    """The grades table of a previous curriculum's documents: the header and, side by side, each
    module and its units. A '|' in a name wraps it onto the next line; hours 0 leaves the module's
    hours, grade and sitting blank, as SAGA does until every unit is graded."""
    lines = [f"{'Mòdul':<34}Hores Qualif. Conv. {units_title}{' ' * 16}Hores Qualif. Conv."]

    def cells(code, name, hours, grade, sitting, width):
        parts = name.split('|')
        first = f"{code} {parts[0]}"
        values = f"{hours:>5}{grade:>7}{sitting:>6}" if hours else ''
        return [f"{first:<{width}}{values}", *parts[1:]]

    for code, name, hours, grade, sitting, units in modules:
        left = cells(code, name, hours, grade, sitting, 34)
        right = [line for unit in units for line in cells(*unit, width=40)]
        for index in range(max(len(left), len(right))):
            module_part = left[index] if index < len(left) else ''
            unit_part = right[index] if index < len(right) else ''
            # The unit code a few characters right of the "Unitat Formativa" title, as SAGA prints it.
            lines.append(f"{module_part:<59}{unit_part}".rstrip())
    return lines


def _academic_record_lines_to_pdf(lines):
    from reportlab.pdfgen import canvas

    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer)
    pdf.setFont('Courier', 7)
    top = 800
    for index, line in enumerate(lines):
        pdf.drawString(20, top - 10 * index, line)
    pdf.save()
    return buffer.getvalue()


def create_level_study(cls, prefix, **overrides):
    """Creates a level+study pair with `prefix`-derived unique codes.
    overrides: optional 'level'/'study' sub-dicts to override any field."""
    level = cls.env['ems.level'].create({
        'acronym': prefix, 'name': f'Test {prefix} Level', **overrides.get('level', {}),
    })
    study = cls.env['ems.study'].create({
        'code': f'{prefix}-01', 'acronym': prefix, 'name': f'Test {prefix} Study',
        'date': '2026-01-01', 'deprecated': False, 'level_id': level.id,
        **overrides.get('study', {}),
    })
    return level, study


def create_level_study_group(cls, prefix, **overrides):
    """Creates a level+study+group triple with `prefix`-derived unique codes.
    overrides: optional 'level'/'study'/'group' sub-dicts to override any field."""
    level, study = create_level_study(cls, prefix, level=overrides.get('level', {}), study=overrides.get('study', {}))
    group = cls.env['ems.group'].create({
        'course': 1, 'acronym': 'A', 'level_id': level.id, 'study_id': study.id,
        **overrides.get('group', {}),
    })
    return level, study, group


def set_yearly_period(env, prefix, start, end):
    """A yearly period of res.company (the convalidation request one, the pre-enrollment one), as
    (day, month, time) tuples for its opening and its closing."""
    (start_day, start_month, start_time), (end_day, end_month, end_time) = start, end
    env.company.write({
        f'{prefix}_start_day': start_day, f'{prefix}_start_month': str(start_month),
        f'{prefix}_start_time': start_time,
        f'{prefix}_end_day': end_day, f'{prefix}_end_month': str(end_month),
        f'{prefix}_end_time': end_time,
    })


def open_yearly_period(env, prefix):
    """The whole year, so the period is open whenever the suite runs."""
    set_yearly_period(env, prefix, (1, 1, 0.0), (31, 12, 23 + 59 / 60))


def close_yearly_period(env, prefix):
    """Two days six months away from today, so the period is closed whenever the suite runs."""
    month = (fields.Date.today().month + 5) % 12 + 1
    set_yearly_period(env, prefix, (1, month, 0.0), (2, month, 0.0))


def allow_every_absence_change(env):
    """Switches on every timetable change the guard duty board may propose (issue #679), for
    every level that exists by now (issue #718: coming in later and leaving earlier only apply to
    the levels listed). Call it after creating the fixture's levels."""
    env.company.write({
        'ems_absence_change_late_entry': True, 'ems_absence_change_early_leave': True,
        'ems_absence_change_long_break': True,
        'ems_absence_change_level_ids': [(6, 0, env['ems.level'].search([]).ids)],
    })


def _remove_public_holidays_on(env, day):
    holidays = env['resource.calendar.leaves']
    while holiday := holidays._ems_public_holiday_on(day):
        holiday.sudo().unlink()


def course_monday(env):
    """A Monday inside the current course's window. Inside the window because the absence form's
    own health-allowance computation filters on it (see hr.leave._compute_ems_health_allowance).
    Any public holiday this database has on it is removed for the test."""
    from datetime import timedelta
    day = env.company.current_course_id.date_range()[0] + timedelta(days=30)
    while day.weekday() != 0:
        day += timedelta(days=1)
    _remove_public_holidays_on(env, day)
    return day


def create_absence(env, employee, day, hour_from=None, hour_to=None, approve=True):
    """An absence request of `employee` for `day`: the whole day, or `hour_from`-`hour_to`.
    Approved unless `approve` is False, which leaves it requested."""
    vals = {
        'employee_id': employee.id,
        'holiday_status_id': env.ref('ems.leave_type_justified').id,
        'request_date_from': day,
        'request_date_to': day,
        # What the "Send request" button does - a request that was never sent cannot be saved at
        # all (see hr.leave._check_ems_submitted).
        'ems_submitted': True,
        'ems_responsible_declaration': True,
    }
    if hour_from is None:
        # 'leave_type_justified' does not seed 'Whole day?' on its own (its ems_full_day_default
        # is False), and a request that is neither a whole day nor a span of hours is worth zero -
        # which hr_holidays itself refuses to approve.
        vals['ems_full_day'] = True
    else:
        vals.update({'ems_full_day': False, 'request_hour_from': hour_from, 'request_hour_to': hour_to})
    leave = env['hr.leave'].create(vals)
    if approve:
        leave.action_approve()
    return leave


def mock_outgoing_email(cls):
    """Neutralizes real SMTP delivery for the duration of the test class - see CLAUDE.md's
    'Email safety in tests'. Call once from setUpClass. Returns the mock (e.g. to later assert
    on call count with cls.mail_transport.assert_not_called() / .reset_mock())."""
    patcher = patch(
        'odoo.addons.base.models.ir_mail_server.IrMailServer.send_email',
        return_value='test-message-id',
    )
    mock = patcher.start()
    cls.addClassCleanup(patcher.stop)
    # A development machine cancels OdooBot's emails before they reach the transport (issue #752),
    # so a test of an automatic notice would see nothing sent there and pass or fail depending on
    # the machine it runs on. Written inside the class's transaction, rolled back with it.
    cls.env['ir.config_parameter'].sudo().set_param('ems.dev_mail_odoobot', 'True')
    return mock


def capture_template_emails(case):
    """Patch mail.template.send_mail for the test and return a function listing what was sent,
    as (template xmlid, res_id, recipients) tuples; recipients is the gw_recipients context the
    Google Workspace lifecycle emails use (None when the template doesn't take it). With
    with_email_to=True each tuple also carries the email_to the call forced (email_values), or
    None. Calling it again in the same test starts the list afresh."""
    send_mail = getattr(case, '_captured_send_mail', None)
    if send_mail:
        send_mail.reset_mock()
    else:
        patcher = patch.object(type(case.env['mail.template']), 'send_mail', autospec=True)
        send_mail = case._captured_send_mail = patcher.start()
        case.addCleanup(patcher.stop)
        case.addCleanup(delattr, case, '_captured_send_mail')

    def sent(with_email_to=False):
        calls = [
            ((template.get_external_id()[template.id], res_id, template.env.context.get('gw_recipients')),
             (kwargs.get('email_values') or {}).get('email_to'))
            for (template, res_id), kwargs in send_mail.call_args_list
        ]
        return [call + (email_to,) if with_email_to else call for call, email_to in calls]
    return sent


class _ShiftedClockMeta(type):
    """Stands in for datetime.datetime/date inside odoo.fields (see shift_ems_clock): every
    attribute, call and isinstance() check goes to the real class, except the overridden now()/
    today(), so every value created is still a real datetime/date."""

    def __getattr__(cls, name):
        return getattr(cls._real, name)

    def __call__(cls, *args, **kwargs):
        return cls._real(*args, **kwargs)

    def __instancecheck__(cls, instance):
        return isinstance(instance, cls._real)

    def __subclasscheck__(cls, subclass):
        return issubclass(subclass, cls._real)


def shift_ems_clock(case, hour=10.0, weekdays=None):
    """Move the clock to `hour` (company time) of the company's day, so a fixture built around the
    time of day (a slot that must be the current one, a weekday) holds whenever the suite runs,
    late at night or past local midnight included. The clock keeps running from there, so the
    browser's (which goes on from what the server told it) and the server's stay together. Returns
    the shifted "now", an aware datetime in the company's timezone: take the fixtures' date and
    weekday from it, never from date.today() (UTC in Odoo).

    The shift goes forward to the next `hour` (today's or tomorrow's), never back: what only the
    real clock dates (PostgreSQL's create_date, cr.now()) then always reads as already past,
    never as a future the code would refuse. `weekdays` (0=Monday) moves it on to the next of those
    days, for a fixture that needs a school day (the guard duty board has no weekend), and removes
    the public holidays around it (make_working_day) in the test's own transaction.

    Covers every clock EMS reads: ems.datetime_utils' local now and its server epoch (the web
    client's serverNow() is derived from it, see server_clock.js), and odoo.fields' now/today,
    defaults declared as default=fields.Datetime.now included. Pass the class from setUpClass
    (restored at the end of the class) or the test itself (restored after it)."""
    import datetime as real
    from odoo import api
    from odoo.addons.ems.models.shared.datetime_utils import EmsDatetimeUtils

    utils = case.env['ems.datetime_utils']
    tz = utils.current_tz()
    real_now = real.datetime.now(tz)
    target = utils.time_float_to_local_datetime(real_now.date(), hour)
    if target < real_now:
        target = utils.time_float_to_local_datetime(real_now.date() + real.timedelta(days=1), hour)
    while weekdays is not None and target.weekday() not in weekdays:
        target = utils.time_float_to_local_datetime(target.date() + real.timedelta(days=1), hour)
    # In UTC: between two datetimes of the same zone Python counts wall-clock time, so a shift across a
    # daylight saving change (e.g. a Friday in summer time to the Monday after it ends) was an hour off.
    delta = target.astimezone(real.timezone.utc) - real_now.astimezone(real.timezone.utc)

    def now(tz=None):
        shifted = real.datetime.now(real.timezone.utc) + delta
        return shifted.astimezone(tz) if tz is not None else shifted.astimezone().replace(tzinfo=None)

    def utc_naive_now():
        return now(real.timezone.utc).replace(tzinfo=None)

    shifted_datetime = _ShiftedClockMeta('datetime', (), {
        '_real': real.datetime, 'now': staticmethod(lambda tz=None: utc_naive_now() if tz is None else now(tz))})
    shifted_date = _ShiftedClockMeta('date', (), {
        '_real': real.date, 'today': staticmethod(lambda: utc_naive_now().date())})
    patchers = [
        patch.object(EmsDatetimeUtils, 'get_local_datetime', lambda self: now(self.current_tz())),
        patch.object(EmsDatetimeUtils, 'get_server_epoch_ms',
                     api.model(lambda self: int(now(real.timezone.utc).timestamp() * 1000))),
        patch('odoo.fields.datetime', shifted_datetime),
        patch('odoo.fields.date', shifted_date),
    ]
    add_cleanup = case.addClassCleanup if isinstance(case, type) else case.addCleanup
    for patcher in patchers:
        patcher.start()
        add_cleanup(patcher.stop)
    if weekdays is not None:
        # A school day is also a day the centre works: on a public holiday nobody is expected, so a
        # fixture built on it finds nothing to show (issue #941, Monday 7/12/2026).
        make_working_day(case, target.date())
    return target


def make_working_day(case, day, until=None):
    """Removes the public holidays around `day`, or around every day from `day` to `until` (in the
    test's own rolled-back transaction), for
    a fixture built on the real "today" that needs it to be a day the centre works: on a public
    holiday nothing is expected of anybody, whatever timetable the fixture gives them, so such a
    suite failed whenever it ran on one (found on 2026-10-12). A day either side goes too: the
    holiday is stored in UTC and `day` is read in more than one timezone across the suite."""
    from datetime import datetime, time, timedelta
    case.env['resource.calendar.leaves'].sudo().search([
        ('resource_id', '=', False),
        ('date_from', '<=', datetime.combine((until or day) + timedelta(days=1), time.max)),
        ('date_to', '>=', datetime.combine(day - timedelta(days=1), time.min)),
    ]).unlink()


def cancel_google_account_creation(record):
    """Cancel the automatic Google account creation queued when `record` (an employee or a
    student) was seeded with every field it needs. A queued or running creation hides the
    "Create Google account" button (#582), and the job never runs during a test anyway, so a
    test that needs the button offered calls this first. No-op when the integration is off."""
    record.env['queue.job'].sudo().search([
        ('identity_key', '=', record._gw_create_job_key()),
    ]).button_cancelled()


def force_user_language_to_english(test, user):
    """Force `user`'s language to en_US for the duration of the current test only, restored
    via test.addCleanup() (on top of the test's own transaction rollback, for clarity since
    this mutates a real, pre-existing user rather than one created fresh in the test).

    Required by any tour/HttpCase test that logs in as a real, pre-existing account (e.g.
    base.user_admin, login="admin") and asserts on literal English button/field text - this
    box's real accounts are not guaranteed to have lang='en_US' (this dev DB's admin is
    'es_ES'), and a freshly created res.users record without an explicit 'lang' key isn't
    guaranteed en_US either (confirmed on this box: defaults to 'ca_ES'). See CLAUDE.md's
    "Tour tests and language" testing convention."""
    original_lang = user.lang
    user.lang = 'en_US'
    test.addCleanup(lambda: user.write({'lang': original_lang}))


def make_synchronous_run_in_thread(record):
    """A run_in_thread() replacement that runs setup/compute/store/callback synchronously
    against `record`, for tests that need run_action()'s wiring without real threading or a
    real LimesurveyApi call. Use as: patch.object(type(record), 'run_in_thread',
    side_effect=make_synchronous_run_in_thread(record), autospec=True)."""
    def fake_run_in_thread(self_record, setup, compute, store, callback, *args, **kwargs):
        setup(record)
        compute()
        store(record)
        callback(record)
    return fake_run_in_thread


# Maps a short role name to its ems.group_* xmlid - see security/groups.xml and
# docs/en/developers/employees/role_hierarchy.md for the full implication chain. Used by
# create_role_user() so tours/tests can log in as any EMS role without repeating xmlids.
ROLE_GROUP_XMLIDS = {
    'teacher': 'ems.group_teacher',
    'tutor': 'ems.group_tutor',
    'department_chief': 'ems.group_department_chief',
    'head_of_studies': 'ems.group_head_of_studies',
    'director': 'ems.group_director',
    'academic_admin': 'ems.group_academic_admin',
    'secretary': 'ems.group_secretary',
    'secretary_admin': 'ems.group_secretary_admin',
    'asp_schedule_manager': 'ems.group_asp_schedule_manager',
    'quality': 'ems.group_quality',
    'quality_admin': 'ems.group_quality_admin',
    'coexistence': 'ems.group_coexistence',
    'coexistence_admin': 'ems.group_coexistence_admin',
    'tac': 'ems.group_tac',
    'tac_admin': 'ems.group_tac_admin',
    'orientation': 'ems.group_orientation',
    'orientation_admin': 'ems.group_orientation_admin',
    'settings': 'ems.group_settings',
    'settings_admin': 'ems.group_settings_admin',
    'erasmus': 'ems.group_erasmus',
    'erasmus_coordinator': 'ems.group_erasmus_coordinator',
    'vet_coordinator': 'ems.group_vet_coordinator',
}


CORPORATE_TEST_DOMAIN = 'school.example.com'


def enforce_corporate_email_policy(cls, domain=CORPORATE_TEST_DOMAIN):
    """Makes res.company._ems_is_corporate_email() actually apply for the test class (issue
    #514): sets a fictitious Google Workspace domain on the company and declares the database a
    production one, since this dev box is 'ems.environment_type' = 'dev' (which skips the check)
    and CI's clean database has no value at all. Call once from setUpClass; both writes are
    rolled back with the class transaction."""
    cls.env.company.google_ws_domain = domain
    cls.env['ir.config_parameter'].sudo().set_param('ems.environment_type', 'production')


def create_role_user(cls, role, login, **overrides):
    """Creates a res.users with `role`'s group (see ROLE_GROUP_XMLIDS) plus base.group_user.

    'lang' is set to 'en_US' at creation - required by any tour asserting on English labels,
    since a freshly created res.users does not reliably default to en_US (see CLAUDE.md's "Tour
    tests and language"). `login` doubles as the password, matching start_tour()'s own
    convention. Extracted after the same ~15-line res.users.create() block was hand-written in
    9+ tour test files (e.g. test_student_data_reader_tour.py, test_employee_teacher_kanban_tour.py).

    overrides: any res.users field to override/add (e.g. 'name', 'email')."""
    vals = {
        'name': overrides.pop('name', f'Test {role.replace("_", " ").title()} User'),
        'login': login,
        'password': login,
        'lang': 'en_US',
        'groups_id': [
            (4, cls.env.ref('base.group_user').id),
            (4, cls.env.ref(ROLE_GROUP_XMLIDS[role]).id),
        ],
        **overrides,
    }
    return cls.env['res.users'].with_context(no_reset_password=True).create(vals)


def create_role_employee(cls, user, employee_type='teacher', **overrides):
    """Creates an hr.employee linked to `user`.

    `employee_type` defaults to 'teacher' since most EMS roles that need a paired employee
    (teacher, tutor, orientation, coexistence, tac - all imply ems.group_teacher) are teaching
    roles; pass employee_type='asp' for secretary/settings/quality-style roles. The '0000 '
    name prefix sorts first among the pre-existing teachers in this dev DB's list views, same
    trick used across the existing employee tours (e.g. test_employee_teacher_kanban_tour.py).

    overrides: any hr.employee field to override/add."""
    vals = {
        'name': overrides.pop('name', f'0000 {user.name}'),
        'employee_type': employee_type,
        'user_id': user.id,
        **overrides,
    }
    return cls.env['hr.employee'].create(vals)


def create_head_of_studies_branch(cls, prefix, tutor_employee):
    """Hangs `tutor_employee` below a Department Chief who hangs below a new Head of Studies
    (parent_id set directly, as the department cascade would), plus the people who must stay
    out of that tutor's scope: another Department Chief under the same Head of Studies and a
    second Head of Studies with nothing below them (issue #483). Sets cls.head_of_studies,
    cls.department_chief, cls.other_department_chief and cls.other_head_of_studies (res.users)."""
    key = prefix.lower()
    cls.head_of_studies = create_role_user(cls, 'head_of_studies', f'test_hos_{key}', name=f'{prefix} Head of Studies')
    head = create_role_employee(cls, cls.head_of_studies)
    cls.department_chief = create_role_user(
        cls, 'department_chief', f'test_chief_{key}', name=f'{prefix} Department Chief')
    tutor_employee.parent_id = create_role_employee(cls, cls.department_chief, parent_id=head.id)
    cls.other_department_chief = create_role_user(
        cls, 'department_chief', f'test_other_chief_{key}', name=f'{prefix} Other Department Chief')
    create_role_employee(cls, cls.other_department_chief, parent_id=head.id)
    cls.other_head_of_studies = create_role_user(
        cls, 'head_of_studies', f'test_other_hos_{key}', name=f'{prefix} Other Head of Studies')
    create_role_employee(cls, cls.other_head_of_studies)


def create_student_academic_file(cls, prefix, group, course=None, student=None):
    """Seeds the data the student form's Secretary and Academic history tabs render.

    An EMS enrolment is a `sale.order`, and the Secretary tab's authorizations are resolved
    from it by `res.partner._ems_enrollment_in_force()` - which reads the *running* course, so
    the enrolment has to hang off that one to be found. Returns a dict with every record, so a
    test can assert on any of them.

    Extracted after issue #393 needed the exact same fixture in a TransactionCase and in a tour.
    """
    Course = cls.env['ems.course']
    # Mirrors _ems_enrollment_in_force()'s own two-tier fallback exactly (is_current, then
    # is_enrollment_default) - a plain "first course found" fallback picked whichever course
    # sorts first under ems.course's own _order ('start desc', the LATEST one), which silently
    # never matches what that method falls back to (is_enrollment_default, seeded onto the
    # EARLIEST course when no course is current - see _ems_seed_enrollment_default) on a fresh
    # install with no current course configured. Found 2026-09-09 via CI: this enrolment's own
    # course never matched the one the Secretary tab's lookup resolved to, so it rendered empty
    # on a clean install despite passing on a dev database that already had a current course.
    course = course or Course.search([('is_current', '=', True)], limit=1) \
        or Course.search([('is_enrollment_default', '=', True)], limit=1) \
        or Course.create({'start': 2098, 'end': 2099})

    student = student or cls.env['res.partner'].create({
        'name': f'Test {prefix} Student', 'contact_type': 'student', 'student_id': next_student_id(),
        'student_email': f'test_{prefix.lower()}_student@example.com',
        'main_group_id': group.id,
    })

    order = cls.env['sale.order'].create({
        'partner_id': student.id, 'ems_study_id': group.study_id.id, 'ems_course_id': course.id,
    })
    # Creating the template applies it to every matching draft enrolment, which is what
    # produces the ems.authorization record the Secretary tab lists.
    template = cls.env['ems.authorization.template'].create({
        'name': f'Test {prefix} Image Rights', 'legal_text': '<p>Text</p>', 'auth_type': 'image',
    })
    authorization = order.ems_authorization_ids.filtered(
        lambda auth: auth.template_id == template)
    # Signing needs the PDF in the same write - see ems.authorization.write().
    authorization.write({'status': 'yes',
                         'signed_document': base64.b64encode(b'%PDF-1.4 test'),
                         'signed_document_name': 'signed.pdf'})

    benefit = cls.env['ems.student.benefit'].create({
        'student_id': student.id, 'benefit_type': 'scholarship',
        'document': base64.b64encode(b'%PDF-1.4 test'), 'document_name': 'test.pdf',
    })
    year_record = cls.env['ems.student.year_record'].create({
        'student_id': student.id, 'course_id': course.id,
    })
    return {'student': student, 'course': course, 'order': order, 'auth_template': template,
            'authorization': authorization, 'benefit': benefit, 'year_record': year_record}


class DocsScreenshotMixin:
    """Shared `_capture()` machinery for regenerating user-manual screenshots - extracted from
    `tests/test_docs_screenshots.py`'s original, private version once a second, per-role file
    needed the exact same method (see docs/en/developers/shared/testing.md). Mix into an
    `odoo.tests.common.HttpCase` subclass (needs `self.authenticate`, `self.cr`, `self.base_url()`,
    `self._wait_remaining_requests()`, `self._logger` - all HttpCase-provided).

    Writes PNGs to /tmp/ems_doc_screenshots (override with EMS_SCREENSHOT_DIR) - copy them into
    docs/assets/<role>/ by hand afterwards (the test runs as the `odoo` user, which has no write
    access to the repository). Every screenshot must use fixture data created in the test's own
    (rolled-back) transaction, never real data from this box - see CLAUDE.md's "Screenshots must
    never expose real personal data"."""

    OUTPUT_DIR = os.environ.get('EMS_SCREENSHOT_DIR', '/tmp/ems_doc_screenshots')
    # The web client shows a date and time in the browser's own timezone, and this headless
    # Chrome is on UTC: a screenshot of a screen that shows a time sets its own (e.g. 'Europe/Madrid').
    BROWSER_TIMEZONE = None

    @staticmethod
    def _trim(path, margin=6):
        """Crop the uniform background off the edges - an element's bounding box routinely
        includes a large empty area (an unfilled list, the rest of a form sheet) that only
        makes the image smaller in the manual."""
        from PIL import Image, ImageChops
        image = Image.open(path).convert('RGB')
        background = Image.new('RGB', image.size, image.getpixel((image.width - 1, image.height - 1)))
        difference = ImageChops.difference(image, background)
        box = difference.getbbox()
        if not box:
            return
        left, top, right, bottom = box
        # A screen's scrollbar gutter runs the whole height along the right edge and is not content:
        # without it, the empty bottom of the screen would be kept.
        gutter = 8
        inner = image.width > gutter and difference.crop((0, 0, image.width - gutter, image.height)).getbbox()
        if inner:
            bottom = inner[3]
        image.crop((
            max(left - margin, 0), max(top - margin, 0),
            min(right + margin, image.width), min(bottom + margin, image.height),
        )).save(path)

    @staticmethod
    def _union_clip_js(selectors, element_id='ems-clip'):
        """JS that lays an invisible box over the union of `selectors`, so one shot can cover
        blocks that share no container of their own (clip to '#<element_id>' afterwards)."""
        return ("(function () { var old = document.getElementById(%s); if (old) { old.remove(); }"
                " var rects = %s.map(function (s) { return document.querySelector(s).getBoundingClientRect(); });"
                " var left = Math.min.apply(null, rects.map(function (r) { return r.left; }));"
                " var top = Math.min.apply(null, rects.map(function (r) { return r.top; }));"
                " var right = Math.max.apply(null, rects.map(function (r) { return r.right; }));"
                " var bottom = Math.max.apply(null, rects.map(function (r) { return r.bottom; }));"
                " var box = document.createElement('div'); box.id = %s;"
                " box.style.cssText = 'position:absolute;pointer-events:none;left:' + (left + scrollX) + 'px;top:'"
                " + (top + scrollY) + 'px;width:' + (right - left) + 'px;height:' + (bottom - top) + 'px';"
                " document.body.appendChild(box); })();"
                % (json.dumps(element_id), json.dumps(list(selectors)), json.dumps(element_id)))

    @staticmethod
    def _mouse_click(browser, selector, events=('mouseMoved', 'mousePressed', 'mouseReleased')):
        box = json.loads(browser._websocket_request('Runtime.evaluate', params={
            'expression': """JSON.stringify((function () {
                var r = document.querySelector(%s).getBoundingClientRect();
                return {x: r.x + r.width / 2, y: r.y + r.height / 2};
            })())""" % json.dumps(selector),
            'returnByValue': True,
        })['result']['value'])
        for event in events:
            browser._websocket_request('Input.dispatchMouseEvent', params={
                'type': event, 'x': box['x'], 'y': box['y'], 'button': 'left', 'clickCount': 1,
            })

    def _capture_email(self, subject, body_html, filename, login):
        """An email as it reaches the inbox: its HTML in an iframe under its subject line, so the
        backend's own styles don't touch it."""
        page = (
            '<div id="ems-email" style="background:#fff;padding:16px;width:680px;">'
            '<div style="font-family:Arial,sans-serif;font-size:16px;font-weight:bold;'
            'padding-bottom:12px;margin-bottom:12px;border-bottom:1px solid #dadce0;">%s</div>'
            '<iframe id="ems-email-body" style="border:0;width:100%%;"></iframe></div>'
        ) % html.escape(subject)
        load = (
            'document.body.innerHTML = %s;'
            'var frame = document.getElementById("ems-email-body");'
            'frame.onload = function () {'
            '  frame.style.height = frame.contentDocument.documentElement.scrollHeight + "px";'
            '  frame.classList.add("ems-ready"); };'
            'frame.srcdoc = %s;'
        ) % (json.dumps(page), json.dumps(str(body_html)))
        self._capture(
            '/odoo', '#ems-email', filename, login=login, wait_for='.o_main_navbar',
            run=load, wait_after='#ems-email-body.ems-ready',
        )

    MARK_RADIUS = 13

    def _draw_marks(self, browser, path, clip, marks):
        """Draws a numbered circle next to each marked element, in the style the manuals
        already used for their hand-made callouts. `anchor` places it relative to the element:
        'left' (default, just outside its left edge), 'right', 'top' (above its centre),
        'center', or 'text-right' (right after the element's text rather than its box - for a
        cell or a row that spans far wider than what it says)."""
        from PIL import Image, ImageDraw, ImageFont
        image = Image.open(path).convert('RGB')
        draw = ImageDraw.Draw(image)
        font = ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSans-Bold.ttf', 14)
        radius = self.MARK_RADIUS
        for mark in marks:
            selector, label = mark[0], mark[1]
            anchor = mark[2] if len(mark) > 2 else 'left'
            rect = json.loads(browser._websocket_request('Runtime.evaluate', params={
                'expression': """JSON.stringify((function () {
                    var el = document.querySelector(%s);
                    if (!el) { return null; }
                    var r = el.getBoundingClientRect();
                    if (%s) {
                        // Union of the element's own text nodes only: a cell's box (or a child
                        // stretched to fill it) spans far wider than what it says.
                        var walker = document.createTreeWalker(el, NodeFilter.SHOW_TEXT), node,
                            left = Infinity, top = Infinity, right = -Infinity, bottom = -Infinity;
                        while ((node = walker.nextNode())) {
                            if (!node.textContent.trim()) { continue; }
                            var range = document.createRange();
                            range.selectNodeContents(node);
                            var t = range.getBoundingClientRect();
                            left = Math.min(left, t.left); top = Math.min(top, t.top);
                            right = Math.max(right, t.right); bottom = Math.max(bottom, t.bottom);
                        }
                        if (right > left) {
                            r = {x: left, y: top, width: right - left, height: bottom - top};
                        }
                    }
                    return {x: r.x, y: r.y, width: r.width, height: r.height};
                })())""" % (json.dumps(selector), json.dumps(anchor.startswith('text-'))),
                'returnByValue': True,
            })['result']['value'])
            self.assertTrue(rect, "mark selector matched nothing: %s" % selector)
            x, y = rect['x'] - clip['x'], rect['y'] - clip['y']
            centre = {
                'left': (x - radius - 4, y + rect['height'] / 2),
                'right': (x + rect['width'] + radius + 4, y + rect['height'] / 2),
                'text-right': (x + rect['width'] + radius + 6, y + rect['height'] / 2),
                'top': (x + rect['width'] / 2, y - radius - 2),
                'center': (x + rect['width'] / 2, y + rect['height'] / 2),
            }[anchor]
            cx = min(max(centre[0], radius + 1), image.width - radius - 2)
            cy = min(max(centre[1], radius + 1), image.height - radius - 2)
            draw.ellipse([cx - radius, cy - radius, cx + radius, cy + radius],
                         fill=(239, 144, 42), outline=(0, 0, 0), width=2)
            draw.text((cx, cy), str(label), fill=(0, 0, 0), font=font, anchor='mm')
        image.save(path)

    @staticmethod
    def _appear_code(selector):
        """JS that signals success once `selector` is on the page (plus a beat for the
        rendering to settle), and fails loudly rather than hanging if it never shows up."""
        quoted = json.dumps(selector)
        return """
            (function () {
                var attempts = 0;
                var timer = setInterval(function () {
                    attempts++;
                    if (document.querySelector(%s)) {
                        clearInterval(timer);
                        setTimeout(function () { console.log('screenshot ready'); }, 700);
                    } else if (attempts > 100) {
                        clearInterval(timer);
                        console.error('never appeared: ' + %s);
                    }
                }, 200);
            })();
        """ % (quoted, quoted)

    @staticmethod
    def _poll_for(browser, selector, timeout=20, interval=0.2, settle=0.7):
        """Python-side equivalent of `_appear_code`, for a wait that happens after the first
        one in the same browser instance - see the comment at its call site for why the
        browser's own success-future can't be reused for this."""
        deadline = time.time() + timeout
        quoted = json.dumps(selector)
        while time.time() < deadline:
            found = browser._websocket_request('Runtime.evaluate', params={
                'expression': 'document.querySelector(%s) !== null' % quoted,
                'returnByValue': True,
            })['result']['value']
            if found:
                time.sleep(settle)
                return
            time.sleep(interval)
        raise TimeoutError("never appeared: %s" % selector)

    def _capture(self, url_path, selector, filename, login=None, wait_for=None, padding=8,
                 click=None, run=None, wait_after=None, tour=None, max_height=None, marks=None,
                 beyond_viewport=True, viewport_width=1400):
        """Load url_path as `login`, wait for `wait_for` (defaults to `selector`), optionally
        click `click` (or run arbitrary JS via `run`) and wait for `wait_after`, then write a
        PNG clipped to `selector` into OUTPUT_DIR.

        The click exists for a send/confirm assistant whose preview is built by an onchange,
        which opening the form with defaults does not fire on its own. max_height cuts the shot
        short, for a selector as big as the page whose empty lower part _trim() can't tell apart.
        login=None skips authentication entirely, for a page shown before signing in (e.g. the
        login screen itself) - there is no session to set up. `run` is a raw JS expression (or
        list of them, paired with `wait_after` the same way `click` is) for an interaction a
        plain `.click()` can't express - e.g. setting a <select>'s value and dispatching its own
        change event, needed for an OWL component that reacts to 'change' rather than a click.
        `marks` draws numbered callouts that a manual's text refers to ("click (1), then (2)"):
        a list of (selector, label) or (selector, label, anchor) - see _draw_marks().
        beyond_viewport=False for a shot of an open navbar section dropdown: capturing beyond the
        viewport makes Chrome resize the page, and Odoo closes that dropdown on the resize (the apps
        menu survives it). The clip must then lie inside the viewport (max_height keeps it short).
        viewport_width widens the page for a list whose last columns would otherwise fall off its
        right edge.
        """
        os.makedirs(self.OUTPUT_DIR, exist_ok=True)
        # A tour reports success with Odoo's own signal ('tour succeeded', the one start_tour()
        # waits for); the plain wait for a selector uses ours.
        browser = ChromeBrowser(self, headless=True,
                                success_signal='tour succeeded' if tour else 'screenshot ready')
        try:
            if login:
                self.authenticate(login, login, browser=browser)
            else:
                # No session means no res.users.lang to render against - every other capture
                # gets Catalan from its fixture user's own lang, this is the one path that needs
                # it forced onto the request itself (the login page honours Accept-Language, not
                # the ?lang= query param - confirmed empirically).
                browser._websocket_request('Network.enable')
                browser._websocket_request('Network.setExtraHTTPHeaders',
                                           params={'headers': {'Accept-Language': 'ca'}})
            self.cr.flush()
            self.cr.clear()
            # A taller viewport than the default 1366x768, set BEFORE navigating so the page
            # lays out against it: anything below the fold renders as a grey band otherwise,
            # even with captureBeyondViewport.
            browser._websocket_request('Emulation.setDeviceMetricsOverride', params={
                'width': viewport_width, 'height': 1600, 'deviceScaleFactor': 1, 'mobile': False,
            })
            if self.BROWSER_TIMEZONE:
                browser._websocket_request('Emulation.setTimezoneOverride', params={
                    'timezoneId': self.BROWSER_TIMEZONE,
                })
            url = werkzeug.urls.url_join(self.base_url(), url_path)
            browser.navigate_to(url, wait_stop=True)
            if tour:
                browser._wait_ready('odoo.isTourReady(%s)' % json.dumps(tour))
                browser._wait_code_ok(
                    'odoo.startTour(%s, {stepDelay: 0, keepWatchBrowser: false, debug: false, '
                    'startUrl: %s, delayToCheckUndeterminisms: 0})'
                    % (json.dumps(tour), json.dumps(url_path)), timeout=120)
            else:
                browser._wait_code_ok(self._appear_code(wait_for or selector), timeout=60)
            if click or run:
                # click/run/wait_after each accept either one item or a list, for a sequence of
                # steps that each need their own settle before the next one fires (e.g. a pivot's
                # "Expand all" clicked twice, once per row level - found 2026-09-17 capturing the
                # attendance-reports pivot). click and run are mutually exclusive per call (pick
                # whichever fits the interaction), not mixed within the same list.
                steps = run if run else click
                steps = steps if isinstance(steps, (list, tuple)) else [steps]
                wait_afters = wait_after if isinstance(wait_after, (list, tuple)) else [wait_after] * len(steps)
                for step, step_wait in zip(steps, wait_afters):
                    if not run and step.startswith('mouse:'):
                        # A real (trusted) mouse click at the element's centre, for a control
                        # that ignores a synthetic .click() - e.g. the navbar's section dropdowns.
                        self._mouse_click(browser, step[len('mouse:'):])
                    elif not run and step.startswith('hover:'):
                        # Only moves the pointer there, so that element is the highlighted one.
                        self._mouse_click(browser, step[len('hover:'):], events=('mouseMoved',))
                    else:
                        expression = step if run else 'document.querySelector(%s).click()' % json.dumps(step)
                        browser._websocket_request('Runtime.evaluate', params={'expression': expression})
                    # Not a second browser._wait_code_ok(): ChromeBrowser's own success future
                    # (self._result) is single-use, set once in __init__ and never reset - a SECOND
                    # call just re-reads the FIRST wait's already-resolved value instead of actually
                    # waiting again, so it returns near-instantly regardless of whether wait_after's
                    # own condition is true yet. Harmless for a click whose effect is a synchronous
                    # DOM update (already rendered by the time this line runs), but silently wrong
                    # for one that needs a server round-trip (e.g. opening a dialog whose defaults
                    # come from an onchange) - found 2026-09-17 capturing the "Request Correction"
                    # wizard, where the rect grab right after used to fail with a null selector
                    # because the dialog hadn't mounted yet. Poll from Python instead, which has no
                    # such single-use limitation.
                    self._poll_for(browser, step_wait or selector)
            rect = browser._websocket_request('Runtime.evaluate', params={
                'expression': """JSON.stringify((function () {
                    var el = document.querySelector(%s);
                    var r = el.getBoundingClientRect();
                    return {x: r.x, y: r.y, width: r.width, height: r.height};
                })())""" % json.dumps(selector),
                'returnByValue': True,
            })['result']['value']
            box = json.loads(rect)
            clip = {
                'x': max(box['x'] - padding, 0),
                'y': max(box['y'] - padding, 0),
                'width': box['width'] + padding * 2,
                'height': min(box['height'] + padding * 2, max_height or float('inf')),
                'scale': 1,
            }
            png = browser._websocket_request('Page.captureScreenshot', params={
                'clip': clip, 'captureBeyondViewport': beyond_viewport,
            }, timeout=30.0)['data']
            path = os.path.join(self.OUTPUT_DIR, filename)
            with open(path, 'wb') as handle:
                handle.write(base64.b64decode(png))
            if marks:
                self._draw_marks(browser, path, clip, marks)
            self._trim(path)
            self.assertGreater(os.path.getsize(path), 2000, "%s looks empty" % filename)
            self._logger.info("Wrote %s", path)
        finally:
            browser.stop()
            self._wait_remaining_requests()


def ensure_catchall_address(case):
    """The company's catchall address, giving it a fictitious alias domain first when the
    database has none (a fresh one, as in CI): the fallback reply address of every email, and
    where an emailed answer arrives. Returns the address."""
    company = case.env.company
    if not company.catchall_email:
        company.alias_domain_id = case.env['mail.alias.domain'].create({'name': 'tests-ems.example.com'})
    return company.catchall_email


def view_arch(env, xmlid):
    """The arch of the EMS view `xmlid` as the server serves it (inheritance applied, groups stripped for the
    environment's user), parsed, to assert on its buttons, fields and attributes."""
    view = env.ref(f'ems.{xmlid}')
    return etree.fromstring(env[view.model].get_view(view.id)['arch'])


def read_form(record):
    """What the web client reads to open the model's form on `record`, as its environment's user: the
    fields that user gets, with their x2many lists. Raises whatever would crash the screen."""
    view = record.get_views([(False, 'form')])

    def specification(model, node):
        fields_spec = {}
        for field in node.xpath('.//field[not(ancestor::field)]') if node.tag != 'field' else \
                node.xpath('./list//field | ./kanban//field'):
            name = field.get('name')
            info = view['models'][model]['fields'].get(name) or record.env[model]._fields[name].get_description(record.env)
            fields_spec[name] = {'fields': specification(info['relation'], field)} \
                if info['type'] in ('one2many', 'many2many') else {}
        return fields_spec
    return record.web_read(specification(record._name, etree.fromstring(view['views']['form']['arch'])))


def next_open_monday(env):
    """The first Monday after today (company's calendar), with any public holiday this box's
    calendar has on it removed for the test (rolled back with it): the guard duty board refuses to
    organise a holiday, and a real dev database can have one there (a "festa de lliure disposició").
    A tour moving the board one week forward still lands on it."""
    day = env['ems.datetime_utils'].get_local_today() + timedelta(days=1)
    while day.weekday() != 0:
        day += timedelta(days=1)
    _remove_public_holidays_on(env, day)
    return day


def write_grade_analysis(sessions):
    """The evaluation analysis written (issue #917): without it a session reaches neither the board
    (unless told otherwise) nor the finalisation, and its board minute cannot be sent."""
    sessions.sudo().write({name: 'Written for the test' for name in (
        'analysis_results', 'analysis_improvements', 'analysis_planning', 'analysis_harmonization')})


def start_board(sessions):
    """Start the board session of these sessions' evaluations: until then the board is read only."""
    sessions.evaluation_id.sudo()._ems_board_minutes([('state', '=', 'draft')]).action_start_meeting()
    sessions.env.invalidate_all()


def previous_course(env, course):
    """The course before `course`, created when the database has none (a clean install)."""
    return env['ems.course'].search([('start', '<', course.start)], order='start desc', limit=1) \
        or env['ems.course'].create({'start': course.start - 1, 'end': course.start})


def grade_subject_form_url(env, session):
    """The URL of a grade session's own form: past the open state the evaluation screen only shows the
    students (issue #958), and the form is reached by the pending analysis task, or like this."""
    action = env['ir.actions.act_window'].create({'name': 'Grade session', 'res_model': 'ems.grade_subject', 'view_mode': 'form'})
    return f'/odoo/action-{action.id}/{session.id}'


def fake_id_card_scan(number, name, as_image=False):
    """A made-up ID card scan (PDF or PNG), so the review form's preview shows something legible."""
    if as_image:
        from PIL import Image, ImageDraw
        image = Image.new('RGB', (856, 540), '#dfe9f3')
        draw = ImageDraw.Draw(image)
        draw.rectangle((0, 0, 856, 90), fill='#970a2c')
        draw.text((30, 30), 'TARGETA SANITÀRIA (EXEMPLE)', fill='white')
        draw.text((30, 200), name, fill='black')
        draw.text((30, 260), number, fill='black')
        buffer = io.BytesIO()
        image.save(buffer, format='PNG')
        return base64.b64encode(buffer.getvalue())
    from reportlab.lib.pagesizes import A4
    from reportlab.pdfgen import canvas
    buffer = io.BytesIO()
    pdf = canvas.Canvas(buffer, pagesize=A4)
    pdf.setFillColorRGB(0.87, 0.91, 0.95)
    pdf.roundRect(60, 560, 470, 220, 14, fill=1, stroke=0)
    pdf.setFillColorRGB(0, 0, 0)
    pdf.setFont('Helvetica-Bold', 18)
    pdf.drawString(80, 745, 'DOCUMENT D\'IDENTITAT (EXEMPLE)')
    pdf.setFont('Helvetica', 14)
    pdf.drawString(80, 690, name)
    pdf.setFont('Helvetica-Bold', 22)
    pdf.drawString(80, 640, number)
    pdf.save()
    return base64.b64encode(buffer.getvalue())
