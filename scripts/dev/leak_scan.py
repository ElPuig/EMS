#!/usr/bin/env python3
"""Looks for personal data that survived anonymisation (scripts/dev/anonymize.sql).

  leak_scan.py tokens --db DB --out FILE   before anonymising: writes the original sensitive values
  leak_scan.py scan   --db DB --tokens FILE after: searches the whole copy for any of them

Instead of trusting a hand-written list of columns, it takes the real values (names, documents,
IBANs, emails, phones) before they are replaced and then looks for each of them in every table of the
copy, free text included. The report names tables and kinds of data, never the values. Exit status 1
means something was found. Run as the postgres user, on the temporary copy only."""
import argparse
import collections
import re
import subprocess
import sys
import tempfile
import threading

import psycopg2

MIN_LENGTH = 6
MAX_CLASSIFIED_PER_TABLE = 200
COLUMNS = {}  # table -> its columns, in the order of the dump
# Text shipped with the code (the authors of every module), identical on any installation.
IGNORED_TABLES = {'ir_module_module'}
SYSTEM_MODULES = "('base', 'mail', 'portal', 'auth_signup', 'ems')"
PERSON = ("(NOT COALESCE(is_company, false) OR firstname IS NOT NULL OR lastname IS NOT NULL) "
          "AND id NOT IN (SELECT partner_id FROM res_company) "
          f"AND id NOT IN (SELECT res_id FROM ir_model_data WHERE model = 'res.partner' AND module IN {SYSTEM_MODULES})")
# A name is looked for only in partners that carry a person's name: a placeholder partner called like a
# subject would match the subject.
NAMED = "(firstname IS NOT NULL OR lastname IS NOT NULL)"
# What an IBAN looks like; the same column holds other documents' numbers, which are not looked for as IBANs.
IBAN = re.compile(r'^[a-z]{2}\d{2}[\da-z ]{8,}$')
# The centre's own contact data is shared with its staff and is not personal.
CENTRE = [('res_company', 'phone'), ('res_company', 'email')]
# Names the centre's own catalogue uses (a contact called "Atenció al client" is also a subject): not personal.
CATALOGUE = [('ems_subject', 'name'), ('ems_study', 'name'), ('ems_level', 'name'), ('ems_outcome', 'name'),
             ('ems_planning', 'name'), ('ems_space', 'name'), ('ems_group', 'name'), ('hr_department', 'name')]
# A value made of a few repeated characters (a placeholder such as all zeros) is not an identifier.
MIN_DISTINCT_CHARACTERS = 5

# (kind, table, column, condition)
SOURCES = [
    ('name', 'res_partner', 'name', PERSON + " AND " + NAMED + " AND name LIKE '% %'"),
    ('email', 'res_partner', 'email', PERSON),
    ('email', 'res_partner', 'student_email', 'true'),
    ('document', 'res_partner', 'document_id', 'true'),
    ('document', 'res_partner', 'previous_document_id', 'true'),
    ('document', 'res_partner', 'passport_id', 'true'),
    ('document', 'res_partner', 'medical_id', 'true'),
    ('document', 'res_partner', 'nuss', 'true'),
    ('document', 'res_partner', 'student_id', 'true'),
    ('document', 'res_partner', 'vat', PERSON),
    ('phone', 'res_partner', 'phone', PERSON),
    ('phone', 'res_partner', 'mobile', PERSON),
    ('document', 'ems_contact_relation', 'document_id', 'true'),
    ('document', 'ems_contact_relation', 'passport_id', 'true'),
    ('name', 'hr_employee', 'name', "name LIKE '% %'"),
    ('email', 'hr_employee', 'work_email', 'true'),
    ('email', 'hr_employee', 'private_email', 'true'),
    ('phone', 'hr_employee', 'work_phone', 'true'),
    ('phone', 'hr_employee', 'mobile_phone', 'true'),
    ('phone', 'hr_employee', 'private_phone', 'true'),
    ('phone', 'hr_employee', 'emergency_phone', 'true'),
    ('document', 'hr_employee', 'identification_id', 'true'),
    ('document', 'hr_employee', 'passport_id', 'true'),
    ('document', 'hr_employee', 'ssnid', 'true'),
    ('iban', 'res_partner_bank', 'acc_number', 'true'),
    ('iban', 'ems_student_document', 'doc_value', 'true'),
    ('iban', 'ems_erasmus_pocket_money', 'bank_account', 'true'),
    ('iban', 'ems_erasmus_grant', 'bank_account', 'true'),
    ('name', 'ems_certificate', 'student_name', "student_name LIKE '% %'"),
    ('document', 'ems_certificate', 'student_document', 'true'),
    ('email', 'ems_certificate', 'applicant_email', 'true'),
    ('email', 'ems_limesurvey_recipient', 'email', 'true'),
]
COPY_LINE = re.compile(r'^COPY (?:public\.)?"?([\w]+)"? \((.*)\) FROM stdin;')


def connect(db):
    return psycopg2.connect(dbname=db)


def has_column(cursor, table, column):
    cursor.execute("SELECT 1 FROM information_schema.columns WHERE table_schema = 'public' "
                   "AND table_name = %s AND column_name = %s", (table, column))
    return bool(cursor.fetchone())


def variants(kind, value):
    value = value.strip().lower()
    yield value
    if kind in ('phone', 'iban'):
        compact = re.sub(r'[\s.\-]', '', value)
        if compact != value:
            yield compact
        digits = re.sub(r'\D', '', value)
        if kind == 'phone' and digits not in (value, compact):
            yield digits


def extract(db, out):
    tokens = {}
    with connect(db) as connection, connection.cursor() as cursor:
        for kind, table, column, condition in SOURCES:
            if not has_column(cursor, table, column):
                continue
            cursor.execute(f'SELECT DISTINCT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL AND ({condition})')
            for (value,) in cursor.fetchall():
                for variant in variants(kind, str(value)):
                    if kind == 'iban' and not IBAN.match(variant.replace(' ', '')):
                        continue
                    if len(variant) >= MIN_LENGTH and len(set(variant)) >= MIN_DISTINCT_CHARACTERS \
                            and '\t' not in variant and '\n' not in variant:
                        tokens.setdefault(variant, kind)
        for table, column in CENTRE:
            if has_column(cursor, table, column):
                cursor.execute(f'SELECT "{column}" FROM "{table}" WHERE "{column}" IS NOT NULL')
                for (value,) in cursor.fetchall():
                    for variant in variants('phone', str(value)):
                        tokens.pop(variant, None)
        cursor.execute("SELECT phone, mobile, email FROM res_partner WHERE id IN (SELECT partner_id FROM res_company "
                       f"UNION SELECT res_id FROM ir_model_data WHERE model = 'res.partner' AND module IN {SYSTEM_MODULES})")
        for row in cursor.fetchall():
            for value in row:
                for variant in variants('phone', str(value or '')):
                    tokens.pop(variant, None)
        # Administrators keep their login, so a developer still finds their own: not a leak.
        cursor.execute("SELECT u.login FROM res_users u JOIN res_groups_users_rel r ON r.uid = u.id "
                       "JOIN ir_model_data g ON g.res_id = r.gid AND g.model = 'res.groups' "
                       "AND g.module = 'base' AND g.name = 'group_system'")
        for (login,) in cursor.fetchall():
            tokens.pop(login.lower(), None)
        for table, column in CATALOGUE:
            if has_column(cursor, table, column):
                cursor.execute(f'SELECT lower("{column}"::text) FROM "{table}" WHERE "{column}" IS NOT NULL')
                catalogue = {value for (value,) in cursor.fetchall()}
                for token in [t for t, kind in tokens.items() if kind == 'name' and any(t in c for c in catalogue)]:
                    del tokens[token]
    with open(out, 'w', encoding='utf-8') as handle:
        for value, kind in tokens.items():
            handle.write(f'{kind}\t{value}\n')
    counts = collections.Counter(tokens.values())
    print(f"{len(tokens)} sensitive values to look for: " + ', '.join(f'{k} {n}' for k, n in sorted(counts.items())))


def annotated_dump(db, sink):
    """Writes every data line of the copy to `sink` prefixed with its table."""
    dump = subprocess.Popen(['pg_dump', '--data-only', '--no-owner', '-d', db],
                            stdout=subprocess.PIPE, stderr=subprocess.DEVNULL)
    table = None
    for raw in dump.stdout:
        line = raw.decode('utf-8', errors='replace')
        match = COPY_LINE.match(line)
        if match:
            table = match.group(1)
            COLUMNS[table] = [column.strip().strip('"') for column in match.group(2).split(',')]
        elif line.startswith('\\.'):
            table = None
        elif table and table not in IGNORED_TABLES:
            sink.write(f'{table}\t{line}'.encode('utf-8'))
    sink.close()
    if dump.wait():
        raise RuntimeError('pg_dump failed')


def kinds_by_table(kinds, table):
    return {place: found for place, found in kinds.items() if place.startswith(f'{table}.')}


def scan(db, tokens_file):
    tokens = {}
    with open(tokens_file, encoding='utf-8') as handle:
        for line in handle:
            kind, _, value = line.rstrip('\n').partition('\t')
            tokens[value] = kind
    with tempfile.NamedTemporaryFile('w', suffix='.txt', encoding='utf-8') as patterns:
        patterns.write('\n'.join(tokens) + '\n')
        patterns.flush()
        grep = subprocess.Popen(['grep', '-a', '-i', '-F', '-f', patterns.name],
                                stdin=subprocess.PIPE, stdout=subprocess.PIPE)
        errors = []

        def feed():
            try:
                annotated_dump(db, grep.stdin)
            except Exception as error:  # noqa: BLE001
                errors.append(error)
                grep.stdin.close()

        feeder = threading.Thread(target=feed)
        feeder.start()
        rows = collections.Counter()
        kinds = collections.defaultdict(collections.Counter)
        classified = collections.Counter()
        for raw in grep.stdout:
            table, _, rest = raw.decode('utf-8', errors='replace').partition('\t')
            rows[table] += 1
            if classified[table] < MAX_CLASSIFIED_PER_TABLE:
                classified[table] += 1
                columns = COLUMNS.get(table, [])
                for position, field in enumerate(rest.rstrip('\n').lower().split('\t')):
                    column = columns[position] if position < len(columns) else f'#{position}'
                    for value, kind in tokens.items():
                        if value in field:
                            kinds[f'{table}.{column}'][kind] += 1
        feeder.join()
        grep.wait()
    if errors:
        print(f'The scan could not finish: {errors[0]}', file=sys.stderr)
        return 2
    if not rows:
        print('Leak scan: no original sensitive value found in the copy.')
        return 0
    print('Leak scan: original sensitive values are still in the copy (rows are an estimate by table):')
    for table, count in rows.most_common():
        print(f'  {table}: {count} rows')
        for place, found in sorted(kinds_by_table(kinds, table).items()):
            print(f'      {place}: ' + ', '.join(f'{kind} {n}' for kind, n in sorted(found.items())))
    return 1


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest='command', required=True)
    first = sub.add_parser('tokens')
    first.add_argument('--db', required=True)
    first.add_argument('--out', required=True)
    second = sub.add_parser('scan')
    second.add_argument('--db', required=True)
    second.add_argument('--tokens', required=True)
    args = parser.parse_args()
    if args.command == 'tokens':
        extract(args.db, args.out)
        return 0
    return scan(args.db, args.tokens)


if __name__ == '__main__':
    sys.exit(main())
