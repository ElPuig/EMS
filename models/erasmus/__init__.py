# -*- coding: utf-8 -*-

# attachment first: the mixin of the models with files (issue #1071).
from . import attachment
# commitment, the letter mobilities sign, and the EU Survey they answer, before them.
from . import commitment, eu_survey
# payee before the mobilities: both kinds of payee inherit it (issue #764).
from . import payee
# steps, the mixin of the call's path (issue #1000), before the call.
from . import steps
from . import pending
# evaluation first: the models below inherit it (and call imports application, which imports plan_rating).
from . import (evaluation, call, application, interview, plan_rating, partner, resolution, offer, claim,
               mobility, self_assessment, project, grant, export)
# committee after plan_rating: the call's evaluation committee and its minute (issue #1045).
from . import committee
# What the team does on a call already published: correct its rules, copy the applicants' emails (issue #1045).
from . import call_rules, call_emails
from . import group_mobility
# economy after group_mobility: it adds the economic figures to both kinds of mobility (issue #762).
from . import economy
# The partners and the money cards (issue #1048), on the economy's figures.
from . import project_money
# pocket_money after economy: the group participants' pocket money payments (issue #764).
from . import pocket_money
# document_review after group_mobility: it extends the documents of both kinds of mobility.
from . import document_review
from . import binary
# electronic_signature after document_review: it signs the documents' signature lines through sign_oca.
from . import electronic_signature
from . import history, ir_actions_server, ir_http
# quality_panel last: it shows the figures of the three before it (issue #1044).
from . import satisfaction, student_interest, quality, quality_panel
# The backend screens of staff calls, after every model they extend.
from . import staff_backend, staff_board, staff_wizards
from . import mobility_wizards
# The paths (issue #1002), after satisfaction and economy, whose fields they read: what both share
# first.
from . import path_shared
from . import mobility_path, group_path, project_path
# The portal's task list for a mobility (issue #1066).
from . import mobility_portal, group_portal
from . import group_wizard
# What a change on the path comes from, after every model it extends.
from . import step_sources
from . import application_board
from . import mobility_board
from . import project_board
from . import ranking_board
from . import configuration
# After group_mobility, which gives the resolutions their second owner.
from . import resolution_board
