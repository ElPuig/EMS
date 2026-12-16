# Fixes

## Meeting emails sent one per person (the server refused more than 50 recipients):

- The call, the draft and the approved minute of a meeting were one email with every convened person in it; Amazon SES refuses a message with more than 50 recipients, so the call of a staff meeting (claustre, 123 people) reached nobody while the screen said it had been sent. They now go to each person in an email of their own, as strikes and notices already did, with the body rendered once for all.
- They are queued instead of sent within the click, so the screen answers at once whatever the number of people; the mail queue is woken up right away (its cron only runs hourly), so they leave within seconds.
