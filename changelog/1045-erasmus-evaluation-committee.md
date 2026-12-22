# What's new:

## Erasmus+ evaluation committee and its minute (issue #1045):

- Every call, for students and for staff, has an "Evaluation committee" from the day it is published. A new or duplicated call starts with the latest call's, without whoever has left the centre, and the interviews' wizard offers its members as evaluators.
- A new step of the call's path, right after publishing, prepares the minute that names the committee: a meeting held by email with the members, the four items of its agenda and a deadline to answer, to be reviewed and opened by hand. EMS never sends it. One minute per call; one written by hand can be linked.
- The step says where the minute is (to prepare, in preparation, waiting for answers or for approval) and is done once it is approved. It reminds without stopping the call. Calls already published get no task.
- If the committee changes later, a minute in preparation is updated; one already opened only says that they differ.

## Replacing the rules of a published Erasmus+ call (issue #1045):

- "Replace the rules", in "Actions", changes the call's PDF, the information for applicants or both once it is published, always with a reason. The reason and what they replace stay in the call's history; applicants and staff read the new ones. Nothing else of a published call can change, and nobody is emailed.

## The emails of a call's applicants, to copy (issue #1045):

- "Copy the applicants' emails", in "Actions", shows the addresses of everybody who submitted an application, once each and separated by commas, with a copy button and a reminder to paste them in BCC. Drafts and families are left out, and whoever has no address is named.

# Fixes:

## A minute lost the title written by hand (issue #1045):

- Changing the date of a meeting, which opening its email thread also does, put the default title back over the one written.

# Internal changes:

## Erasmus+ steps that remind (issue #1045):

- `reminder` and `link` keys in the steps mixin: a pending reminder takes the path's card only while the current step waits for somebody else, and has its own row in "Home".
- Migration `18.0.0.58.5`: drops the old translations of the renamed labels.

# Related with

- Closes #1045
- Closes #972
