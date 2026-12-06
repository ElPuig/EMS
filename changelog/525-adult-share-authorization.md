# Fixes

## The authorization to share a student's data with the family is only asked of adults (issue #525):

A minor's enrollment no longer offers it and it is not sent to minors, since their family already has access. The day a student turns 18, the answer their family gave is cancelled, the family stops seeing the student, and the student gets an email asking them to answer it from the portal. On upgrade, pending copies on minors' open enrollments are removed and the answers a family gave before the student turned 18 are revoked silently (no email).
