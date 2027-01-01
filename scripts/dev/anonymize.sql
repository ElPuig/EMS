-- Anonymises a database restored from a production backup, for a development machine.
-- Run by scripts/dev/anonymize.sh (which devel.sh calls), as the postgres superuser:
--   psql -d <database> -v ON_ERROR_STOP=1 -v dev_password_hash='<hash>' -f anonymize.sql
-- Never run it on a production database: it cannot be undone.
--
-- A column or table the dump's version does not have is skipped (pg_temp.anon checks first), so a
-- backup older than this code still goes through. What is not listed here is caught afterwards by
-- scripts/dev/leak_scan.py, which looks for the original values everywhere in the copy and stops
-- the import if any is left.
--
-- Emails are replaced by <kind><id>@example.com: devel.sh then redirects every one of them
-- to the developer's own inbox, so nothing here sends to anyone.

CREATE FUNCTION pg_temp.anon(tbl text, col text, expr text, cond text DEFAULT 'true') RETURNS void
LANGUAGE plpgsql AS $$
BEGIN
    IF EXISTS (SELECT 1 FROM information_schema.columns
               WHERE table_schema = 'public' AND table_name = tbl AND column_name = col) THEN
        EXECUTE format('UPDATE %I SET %I = %s WHERE %s', tbl, col, expr, cond);
    ELSE
        RAISE NOTICE 'skipped %.% (not in this backup)', tbl, col;
    END IF;
END $$;

BEGIN;

-- Persons: every partner except companies, the centre itself and the system's own partners.
CREATE TEMP TABLE system_partner AS
    SELECT partner_id AS id FROM res_company
    UNION SELECT res_id FROM ir_model_data
          WHERE model = 'res.partner' AND module IN ('base', 'mail', 'portal', 'auth_signup', 'ems');
CREATE UNIQUE INDEX ON system_partner (id);
-- A condition reused below, written once.
CREATE FUNCTION pg_temp.is_person(partner_id integer) RETURNS boolean LANGUAGE sql AS $$
    SELECT NOT EXISTS (SELECT 1 FROM system_partner WHERE id = partner_id)
       AND (SELECT NOT COALESCE(is_company, false) OR firstname IS NOT NULL OR lastname IS NOT NULL
              FROM res_partner WHERE id = partner_id) $$;
-- Contact data is replaced for every partner but the system's own, companies included: a company
-- often carries a person's email or phone.
CREATE FUNCTION pg_temp.not_system(partner_id integer) RETURNS boolean LANGUAGE sql AS $$
    SELECT NOT EXISTS (SELECT 1 FROM system_partner WHERE id = partner_id) $$;

-- The names as they are now, to find them inside free text before they are replaced.
CREATE TEMP TABLE person_names AS
    SELECT DISTINCT lower(name) AS n FROM res_partner WHERE pg_temp.is_person(id) AND name LIKE '% %' AND length(name) >= 8
    UNION SELECT DISTINCT lower(name) FROM hr_employee WHERE name LIKE '% %' AND length(name) >= 8;
-- Free text that may quote one of them: the whole text goes (a column is listed here when a scan found it).
DO $$ BEGIN
    IF to_regclass('ems_minute_agenda') IS NOT NULL THEN
        UPDATE ems_minute_agenda SET name = 'Agenda item ' || id
         WHERE EXISTS (SELECT 1 FROM person_names p WHERE lower(ems_minute_agenda.name) LIKE '%' || p.n || '%');
    END IF;
END $$;

SELECT pg_temp.anon('res_partner', 'firstname', $$'Nom' || id$$, 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'lastname', $$'Cognom' || id$$, 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'name', $$'Nom' || id || ' Cognom' || id$$, 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'complete_name', $$'Nom' || id || ' Cognom' || id$$, 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'email', $$'partner' || id || '@example.com'$$, 'pg_temp.not_system(id) AND email IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'email_normalized', $$'partner' || id || '@example.com'$$, 'pg_temp.not_system(id) AND email_normalized IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'student_email', $$'student' || id || '@example.com'$$, 'pg_temp.not_system(id) AND student_email IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'phone', $$'+3400' || lpad(id::text, 7, '0')$$, 'pg_temp.not_system(id) AND phone IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'mobile', $$'+3411' || lpad(id::text, 7, '0')$$, 'pg_temp.not_system(id) AND mobile IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'phone_sanitized', $$'+3400' || lpad(id::text, 7, '0')$$, 'pg_temp.not_system(id) AND phone_sanitized IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'street', $$'Carrer ' || id$$, 'street IS NOT NULL AND pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'street2', 'NULL', 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'zip', $$'08000'$$, 'zip IS NOT NULL AND pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'birth_date', $$date_trunc('year', birth_date)::date + 181$$, 'birth_date IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'document_id', $$'D' || lpad(id::text, 7, '0') || 'X'$$, 'document_id IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'previous_document_id', $$'P' || lpad(id::text, 7, '0') || 'X'$$, 'previous_document_id IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'passport_id', $$'PA' || lpad(id::text, 7, '0')$$, 'passport_id IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'medical_id', $$'MED' || lpad(id::text, 8, '0')$$, 'medical_id IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'nuss', $$'NUSS' || lpad(id::text, 8, '0')$$, 'nuss IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'student_id', $$'ID' || lpad(id::text, 8, '0')$$, 'student_id IS NOT NULL');
SELECT pg_temp.anon('res_partner', 'vat', $$'ESX' || lpad(id::text, 7, '0')$$, 'vat IS NOT NULL AND pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'barcode', 'NULL');
SELECT pg_temp.anon('res_partner', 'function', 'NULL', 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'peppol_endpoint', 'NULL');
SELECT pg_temp.anon('res_partner', 'website', 'NULL', 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'ems_card_token', 'NULL');
SELECT pg_temp.anon('res_partner', 'comment', 'NULL');
SELECT pg_temp.anon('res_partner', 'exit_reason', 'NULL');
SELECT pg_temp.anon('res_partner', 'withdrawal_expected_note', 'NULL');
SELECT pg_temp.anon('res_partner', 'company_name', 'NULL', 'pg_temp.is_person(id)');
SELECT pg_temp.anon('res_partner', 'commercial_company_name', 'NULL', 'pg_temp.is_person(id)');

-- Relations (parents, guardians) hold their own copy of the person's data.
SELECT pg_temp.anon('ems_contact_relation', 'document_id', $$'R' || lpad(id::text, 7, '0') || 'X'$$, 'document_id IS NOT NULL');
SELECT pg_temp.anon('ems_contact_relation', 'passport_id', $$'RP' || lpad(id::text, 7, '0')$$, 'passport_id IS NOT NULL');

-- Staff.
SELECT pg_temp.anon('resource_resource', 'name', $$'Nom' || id || ' Cognom' || id$$,
    'id IN (SELECT resource_id FROM hr_employee)');
SELECT pg_temp.anon('hr_employee', 'name', $$'Nom' || id || ' Cognom' || id$$);
SELECT pg_temp.anon('hr_employee', 'work_email', $$'employee' || id || '@example.com'$$, 'work_email IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'private_email', $$'private' || id || '@example.com'$$, 'private_email IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'work_phone', $$'+3422' || lpad(id::text, 7, '0')$$, 'work_phone IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'mobile_phone', $$'+3433' || lpad(id::text, 7, '0')$$, 'mobile_phone IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'private_phone', $$'+3444' || lpad(id::text, 7, '0')$$, 'private_phone IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'emergency_phone', $$'+3455' || lpad(id::text, 7, '0')$$, 'emergency_phone IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'identification_id', $$'E' || lpad(id::text, 7, '0') || 'X'$$, 'identification_id IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'passport_id', $$'EP' || lpad(id::text, 7, '0')$$, 'passport_id IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'id_card', 'NULL');
SELECT pg_temp.anon('hr_employee', 'ssnid', $$'SS' || lpad(id::text, 8, '0')$$, 'ssnid IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'birthday', $$date_trunc('year', birthday)::date + 181$$, 'birthday IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'spouse_birthdate', 'NULL');
SELECT pg_temp.anon('hr_employee', 'spouse_complete_name', 'NULL');
SELECT pg_temp.anon('hr_employee', 'place_of_birth', 'NULL');
SELECT pg_temp.anon('hr_employee', 'private_car_plate', 'NULL');
SELECT pg_temp.anon('hr_employee', 'private_street', 'NULL');
SELECT pg_temp.anon('hr_employee', 'private_street2', 'NULL');
SELECT pg_temp.anon('hr_employee', 'private_city', 'NULL');
SELECT pg_temp.anon('hr_employee', 'private_zip', 'NULL');
SELECT pg_temp.anon('hr_employee', 'barcode', 'NULL');
SELECT pg_temp.anon('hr_employee', 'notes', 'NULL');
SELECT pg_temp.anon('hr_employee', 'additional_note', 'NULL');
SELECT pg_temp.anon('hr_employee', 'departure_description', 'NULL');
SELECT pg_temp.anon('hr_employee', 'google_ws_login', $$'employee' || id$$, 'google_ws_login IS NOT NULL');
SELECT pg_temp.anon('hr_employee', 'google_credentials_pdf', 'NULL');
SELECT pg_temp.anon('hr_employee', 'google_credentials_filename', 'NULL');

-- Bank accounts and the IBAN a student or an Erasmus+ file carries.
SELECT pg_temp.anon('res_partner_bank', 'acc_number', $$'ES00' || lpad(id::text, 20, '0')$$);
SELECT pg_temp.anon('res_partner_bank', 'sanitized_acc_number', $$'ES00' || lpad(id::text, 20, '0')$$);
SELECT pg_temp.anon('res_partner_bank', 'acc_holder_name', $$'Nom' || id$$, 'acc_holder_name IS NOT NULL');
SELECT pg_temp.anon('ems_student_document', 'doc_value', $$'ES00' || lpad(id::text, 20, '0')$$, 'doc_value IS NOT NULL');
SELECT pg_temp.anon('ems_student_document', 'doc_value2', 'NULL');
SELECT pg_temp.anon('ems_student_document', 'doc_file_name', 'NULL');
SELECT pg_temp.anon('ems_student_document', 'rejection_reason', 'NULL');
SELECT pg_temp.anon('ems_erasmus_pocket_money', 'bank_account', $$'ES00' || lpad(id::text, 20, '0')$$, 'bank_account IS NOT NULL');
SELECT pg_temp.anon('ems_erasmus_grant', 'bank_account', $$'ES00' || lpad(id::text, 20, '0')$$, 'bank_account IS NOT NULL');

-- Certificates.
SELECT pg_temp.anon('ems_certificate', 'student_name', $$'Nom' || id || ' Cognom' || id$$, 'student_name IS NOT NULL');
SELECT pg_temp.anon('ems_certificate', 'student_document', $$'C' || lpad(id::text, 7, '0') || 'X'$$, 'student_document IS NOT NULL');
SELECT pg_temp.anon('ems_certificate', 'applicant_email', $$'applicant' || id || '@example.com'$$, 'applicant_email IS NOT NULL');
SELECT pg_temp.anon('ems_certificate', 'access_token', 'NULL');
SELECT pg_temp.anon('ems_certificate', 'cancel_reason', 'NULL');
SELECT pg_temp.anon('ems_certificate', 'reject_reason', 'NULL');
SELECT pg_temp.anon('ems_certificate', 'return_reason', 'NULL');
SELECT pg_temp.anon('ems_certificate_value', 'value_char', 'NULL');
SELECT pg_temp.anon('ems_certificate_value', 'value_text', 'NULL');
SELECT pg_temp.anon('ems_certificate_value', 'value_date', 'NULL');
SELECT pg_temp.anon('ems_certificate_value', 'value_vat', 'NULL');

-- LimeSurvey recipients.
SELECT pg_temp.anon('ems_limesurvey_recipient', 'name', $$'Nom' || id$$, 'name IS NOT NULL');
SELECT pg_temp.anon('ems_limesurvey_recipient', 'email', $$'recipient' || id || '@example.com'$$, 'email IS NOT NULL');
SELECT pg_temp.anon('ems_limesurvey_recipient', 'token', 'NULL');
SELECT pg_temp.anon('ems_limesurvey_recipient', 'notes', 'NULL');


-- Text and names the models copy for display or write by hand.
SELECT pg_temp.anon('ems_attendance_session_line', 'notes', 'NULL');
SELECT pg_temp.anon('ems_attendance_session_line', 'subject_label', $$'Subject ' || id$$);
SELECT pg_temp.anon('ems_student_document', 'name', $$'Document ' || id$$);
SELECT pg_temp.anon('ems_student_document', 'doc_number', $$'N' || id$$, 'doc_number IS NOT NULL');
SELECT pg_temp.anon('ems_student_year_record', 'certificate_filename', 'NULL');
SELECT pg_temp.anon('account_move', 'invoice_partner_display_name', $$'Partner ' || COALESCE(partner_id, 0)$$, 'invoice_partner_display_name IS NOT NULL');
SELECT pg_temp.anon('account_move_line', 'name', $$'Line ' || id$$, 'name IS NOT NULL');
SELECT pg_temp.anon('sale_order_line', 'name', $$'Line ' || id$$);
DELETE FROM queue_job;
SELECT pg_temp.anon('ems_strike', 'send_to', $$'recipient' || id || '@example.com'$$, 'send_to IS NOT NULL');
SELECT pg_temp.anon('mail_notification', 'failure_reason', 'NULL');
SELECT pg_temp.anon('mailing_contact', 'email', $$'contact' || id || '@example.com'$$, 'email IS NOT NULL');
SELECT pg_temp.anon('mailing_contact', 'email_normalized', $$'contact' || id || '@example.com'$$, 'email_normalized IS NOT NULL');
SELECT pg_temp.anon('mailing_contact', 'name', $$'Contact ' || id$$, 'name IS NOT NULL');
SELECT pg_temp.anon('mailing_contact', 'first_name', 'NULL');
SELECT pg_temp.anon('mailing_contact', 'last_name', 'NULL');
SELECT pg_temp.anon('mailing_contact', 'company_name', 'NULL');

-- Live messages still queued for the browsers, and whatever a wizard was holding when the backup was
-- taken: both quote people, and neither is worth keeping.
DO $$
DECLARE wizard record;
BEGIN
    IF to_regclass('bus_bus') IS NOT NULL THEN DELETE FROM bus_bus; END IF;
    FOR wizard IN SELECT replace(model, '.', '_') AS tbl FROM ir_model WHERE transient LOOP
        IF EXISTS (SELECT 1 FROM pg_tables WHERE schemaname = 'public' AND tablename = wizard.tbl) THEN
            EXECUTE format('DELETE FROM %I', wizard.tbl);
        END IF;
    END LOOP;
END $$;

SELECT pg_temp.anon('ems_grade_claim', 'reason', $$'(anonymised)'$$, 'reason IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'teacher_details', $$'(anonymised)'$$, 'teacher_details IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'escalation_reason', $$'(anonymised)'$$, 'escalation_reason IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'tutor_details', $$'(anonymised)'$$, 'tutor_details IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'review_message', $$'(anonymised)'$$, 'review_message IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'review_details', $$'(anonymised)'$$, 'review_details IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'head_escalation_reason', $$'(anonymised)'$$, 'head_escalation_reason IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'head_details', $$'(anonymised)'$$, 'head_details IS NOT NULL');
SELECT pg_temp.anon('ems_grade_claim', 'head_talk_note', $$'(anonymised)'$$, 'head_talk_note IS NOT NULL');
SELECT pg_temp.anon('ems_grade_change_request', 'reason', $$'(anonymised)'$$, 'reason IS NOT NULL');
SELECT pg_temp.anon('ems_grade_change_request', 'answer_note', $$'(anonymised)'$$, 'answer_note IS NOT NULL');
SELECT pg_temp.anon('ems_attendance_issue_status', 'notes', 'NULL');
SELECT pg_temp.anon('ems_attendance_issue_status', 'send_to', $$'recipient' || id || '@example.com'$$, 'send_to IS NOT NULL');
SELECT pg_temp.anon('ems_student_year_record', 'tutor_name', $$'Tutor'$$, 'tutor_name IS NOT NULL');
SELECT pg_temp.anon('ems_student_year_record_subject', 'review_note', 'NULL');
SELECT pg_temp.anon('ems_minute_board_analysis', 'teacher_names', 'NULL');
SELECT pg_temp.anon('ems_minute_board_analysis', 'analysis_harmonization', 'NULL');
SELECT pg_temp.anon('ems_minute_board_analysis', 'analysis_improvements', 'NULL');
SELECT pg_temp.anon('ems_minute_board_analysis', 'analysis_results', 'NULL');
SELECT pg_temp.anon('ems_grade_department_analysis', 'results_analysis', 'NULL');
SELECT pg_temp.anon('ems_grade_department_analysis', 'improvement_proposals', 'NULL');
SELECT pg_temp.anon('ems_grade_department_analysis', 'figures_archive', 'NULL');
SELECT pg_temp.anon('ems_grade_subject', 'analysis_harmonization', 'NULL');
SELECT pg_temp.anon('ems_grade_subject', 'analysis_improvements', 'NULL');
SELECT pg_temp.anon('ems_grade_subject', 'analysis_results', 'NULL');
SELECT pg_temp.anon('mail_activity', 'note', 'NULL');
SELECT pg_temp.anon('mail_activity', 'summary', 'NULL');
SELECT pg_temp.anon('mail_activity', 'res_name', $$'Record ' || res_id$$, 'res_name IS NOT NULL');
SELECT pg_temp.anon('resource_calendar', 'name', $$'Calendar ' || id$$, 'employee_id IS NOT NULL');
SELECT pg_temp.anon('resource_calendar_leaves', 'name', $$'Leave ' || id$$, 'name IS NOT NULL');
SELECT pg_temp.anon('calendar_attendee', 'common_name', $$'Attendee ' || id$$, 'common_name IS NOT NULL');
SELECT pg_temp.anon('calendar_event', 'name', $$'Event ' || id$$);
SELECT pg_temp.anon('discuss_channel', 'name', $$'Channel ' || id$$, $$channel_type IN ('chat', 'group')$$);
SELECT pg_temp.anon('ems_info_notice', 'body', $$'(anonymised)'$$);
SELECT pg_temp.anon('sms_sms', 'number', $$'+3400000000'$$);
SELECT pg_temp.anon('mail_notification', 'sms_number', $$'+3400000000'$$, 'sms_number IS NOT NULL');
SELECT pg_temp.anon('ems_contact_data_request_line', 'old_value', $$'(anonymised)'$$, 'old_value IS NOT NULL');
SELECT pg_temp.anon('ems_contact_data_request_line', 'new_value', $$'(anonymised)'$$, 'new_value IS NOT NULL');
SELECT pg_temp.anon('ems_notice_line', 'email', $$'recipient' || id || '@example.com'$$, 'email IS NOT NULL');
SELECT pg_temp.anon('ems_minute', 'absence_notes', 'NULL');
SELECT pg_temp.anon('ems_minute', 'board_draft_snapshot', 'NULL');
SELECT pg_temp.anon('ems_minute', 'board_withdrawals', 'NULL');
SELECT pg_temp.anon('ems_minute_agenda', 'notes', 'NULL');
SELECT pg_temp.anon('ems_student_previous_curriculum_record', 'notes', 'NULL');
SELECT pg_temp.anon('ems_minute_section_value', 'content', $$'(anonymised)'$$, 'content IS NOT NULL');
SELECT pg_temp.anon('ems_notice', 'message', $$'(anonymised)'$$, 'message IS NOT NULL');
SELECT pg_temp.anon('ems_notice', 'signature', 'NULL');
SELECT pg_temp.anon('ems_student_benefit', 'document_name', 'NULL');
SELECT pg_temp.anon('ems_attendance_justification', 'details', 'NULL');
SELECT pg_temp.anon('ems_convalidation', 'student_notes', 'NULL');
SELECT pg_temp.anon('ems_convalidation_document', 'details', 'NULL');
SELECT pg_temp.anon('ems_convalidation_document', 'verification_notes', 'NULL');
SELECT pg_temp.anon('ems_strike', 'notes', 'NULL');
SELECT pg_temp.anon('ems_minute_board_student', 'comments', 'NULL');
SELECT pg_temp.anon('ems_student_private_note', 'notes', 'NULL');

-- The identifiers records imported from the centre's files carry in their external id (the
-- student's IDALU, the staff's document number).
UPDATE ir_model_data SET name = replace(model, '.', '_') || '_' || res_id
 WHERE module = '__import__'
   AND model IN ('res.partner', 'hr.employee', 'res.users', 'ems.student.year_record');

-- Users: only the administrators keep their login, so a developer still finds their own.
SELECT pg_temp.anon('res_users', 'login', $$'user' || id$$,
    $$NOT EXISTS (SELECT 1 FROM ir_model_data d WHERE d.model = 'res.users' AND d.res_id = res_users.id AND d.module = 'base')
      AND NOT EXISTS (SELECT 1 FROM res_groups_users_rel r JOIN ir_model_data g ON g.res_id = r.gid AND g.model = 'res.groups'
                      AND g.module = 'base' AND g.name = 'group_system' WHERE r.uid = res_users.id)$$);

-- Whatever was written about people in messages, notes and attachments.
DELETE FROM mail_mail;
DELETE FROM mail_tracking_value;
DELETE FROM mail_followers WHERE partner_id IN (SELECT id FROM res_partner WHERE pg_temp.is_person(id));
UPDATE mail_message SET body = '<p>(anonymised)</p>', subject = NULL, email_from = NULL, record_name = NULL,
                        reply_to = NULL, message_id = NULL
 WHERE model IS NOT NULL OR body IS NOT NULL;
DELETE FROM ir_attachment WHERE store_fname IS NOT NULL OR db_datas IS NOT NULL;

-- Credentials: logins keep working with one known development password; nothing talks to the
-- outside world with production's secrets. The outgoing mail servers are the exception, kept as they
-- are (with the Gmail client they may sign in with): a development machine only ever delivers to the
-- developer's own inbox and the allowed addresses (models/settings/mail_guard.py), and real deliveries
-- have to be tried out.
SELECT pg_temp.anon('res_users', 'password', quote_literal(:'dev_password_hash'), 'true');
SELECT pg_temp.anon('res_users', 'oauth_access_token', 'NULL');
SELECT pg_temp.anon('res_users', 'signature', 'NULL');
SELECT pg_temp.anon('res_users', 'totp_secret', 'NULL');
DO $$ BEGIN
    IF to_regclass('res_users_apikeys') IS NOT NULL THEN DELETE FROM res_users_apikeys; END IF;
    IF to_regclass('auth_totp_device') IS NOT NULL THEN DELETE FROM auth_totp_device; END IF;
    IF to_regclass('res_device') IS NOT NULL THEN DELETE FROM res_device; END IF;
    IF to_regclass('res_device_log') IS NOT NULL THEN DELETE FROM res_device_log; END IF;
    IF to_regclass('mail_push_device') IS NOT NULL THEN DELETE FROM mail_push_device; END IF;
    IF to_regclass('mail_push') IS NOT NULL THEN DELETE FROM mail_push; END IF;
    IF to_regclass('bus_presence') IS NOT NULL THEN DELETE FROM bus_presence; END IF;
END $$;
SELECT pg_temp.anon('res_company', 'limesurvey_pwd_encrypted', 'NULL');
SELECT pg_temp.anon('res_company', 'limesurvey_usr', 'NULL');
SELECT pg_temp.anon('res_company', 'limesurvey_api', 'NULL');
SELECT pg_temp.anon('res_company', 'google_ws_sa_json_encrypted', 'NULL');
SELECT pg_temp.anon('res_company', 'backup_drive_folder_url', 'NULL');
SELECT pg_temp.anon('res_company', 'minute_drive_folder_url', 'NULL');
SELECT pg_temp.anon('res_company', 'google_ws_enabled', 'false');
SELECT pg_temp.anon('res_company', 'google_ws_dry_run', 'true');
SELECT pg_temp.anon('fetchmail_server', 'password', 'NULL');
SELECT pg_temp.anon('fetchmail_server', 'user', 'NULL');
SELECT pg_temp.anon('fetchmail_server', 'google_gmail_access_token', 'NULL');
SELECT pg_temp.anon('fetchmail_server', 'google_gmail_refresh_token', 'NULL');
DELETE FROM ir_config_parameter
 WHERE key IN ('iap_vies.client_token',
               'mail.web_push_vapid_private_key', 'mail.web_push_vapid_public_key', 'auth_signup.reset_password')
    OR key LIKE 'ems.google%' OR key ~* '(password|api_key|credential)';

-- Laptops: who has each one, the user created on it (the part before the @ of their email), what
-- was written about it and the text of the loan they accepted, which names them.
SELECT pg_temp.anon('ems_equipment', 'installed_username', $$'user' || id$$, 'installed_username IS NOT NULL');
SELECT pg_temp.anon('ems_equipment', 'note', 'NULL');
SELECT pg_temp.anon('ems_equipment', 'retire_note', 'NULL');
SELECT pg_temp.anon('ems_equipment', 'retire_report_name', 'NULL');
SELECT pg_temp.anon('ems_equipment', 'ansible_key', 'NULL');
SELECT pg_temp.anon('ems_equipment_delivery', 'note', 'NULL');
SELECT pg_temp.anon('ems_equipment_loan', 'borrower_name', $$'Borrower ' || id$$);
SELECT pg_temp.anon('ems_equipment_loan', 'username', $$'user' || id$$, 'username IS NOT NULL');
SELECT pg_temp.anon('ems_equipment_loan', 'previous_username', $$'user' || id$$, 'previous_username IS NOT NULL');
SELECT pg_temp.anon('ems_equipment_loan', 'note', 'NULL');
SELECT pg_temp.anon('ems_equipment_loan', 'delivery_note', 'NULL');
SELECT pg_temp.anon('ems_equipment_loan', 'return_note', 'NULL');
SELECT pg_temp.anon('ems_equipment_loan', 'acceptance_text', 'NULL');

DO $$ BEGIN
    IF to_regclass('ems_equipment_password') IS NOT NULL THEN
        DELETE FROM ems_equipment_password;
        DELETE FROM ems_equipment_password_view;
        UPDATE ems_equipment_loan SET password_state = 'none';
    END IF;
END $$;

COMMIT;
