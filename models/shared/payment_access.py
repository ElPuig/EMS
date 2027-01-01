# -*- coding: utf-8 -*-

# Who reads the payments of a student and their family: enrollment prices, invoices, AMPA fee, bonifications
# and exemptions, bank accounts (issue #544). The secretary's office (Odoo's accounting groups) and the Head
# of Studies, Deputy and Director included; the administrator implies them. Odoo's salespeople read invoices
# natively. Nobody else does, a student's own tutor included.
INVOICE_READER_GROUPS = ('ems.group_head_of_studies,account.group_account_invoice,'
                         'account.group_account_readonly,sales_team.group_sale_salesman')
# The family also reads what its own enrollment costs, on the portal.
PRICE_READER_GROUPS = f'{INVOICE_READER_GROUPS},base.group_portal'
