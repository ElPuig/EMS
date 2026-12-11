# What's new:

## Erasmus+ corrections that reach the applicant (issue #979):
- While the call is open, marking a document as "Needs changes" sends nothing: "Notify the changes"
  (Actions of the application, and the list for several) sends one email per application with every
  document to change, the team's comment of each and the closing date. Every marked document needs
  its comment; otherwise that application is not notified and the team is told which one.
- After closing, "Request corrections" on the call asks every submitted application with documents
  to change or missing at once, with one deadline for everybody: the call's new "Days to correct"
  (3 school days by default, art. 9 of the rules), counted from that day at 14:00 and stored as the
  call's corrections deadline. The list and the application's form follow the same rule: a deadline
  still to come is reused, otherwise it is worked out and stored on the call, so nobody gets a
  deadline of their own. While the call is open, corrections cannot be requested.
- The list notifications of "Request corrections", "Notify the changes" and "Admit" share one
  helper: they do what they can and say why not the rest.
- Applications list: "To correct" column and "With documents to correct" filter (stored count,
  filtered in SQL). The application form warns when there are documents to change after closing
  and the corrections have not been requested, and when the corrections deadline has passed, with
  "Fill in the reason" writing "Has not corrected [documents] within the deadline." in the
  exclusion reason (editable; excluding stays by hand).

# Changes:

## Erasmus+ corrections deadline no longer filled in from the closing date (issue #979):
- The corrections deadline is set when the corrections are asked for, not 7 days after closing; the
  other three deadlines still follow the closing date and are not moved when it is set (the existing
  date order warning says when they end up out of order). The call form shows "Set when asking for
  the corrections" while it is empty. Calls already closed keep their stored value (no migration).
