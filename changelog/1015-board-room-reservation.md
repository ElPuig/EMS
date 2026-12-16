# Changes

## Start and end of each evaluation board:

- "Create evaluation" and "Modify evaluation" ask for the start and the end of each board (the end comes one hour after the start). Changing only the end does not send the call again.
- While a board has not started, its length is read only in the minute, like its date and room.
- A board takes over the own reservation of the room made by whoever dates it, keeping the rest of it reserved.

# Fixes

## Evaluation boards could not be started because their room was already reserved:

- Starting a board moved the room's reservation to the current time, so it failed against the next board's reservation or a lesson of the weekly schedule. The reservation is now the plan: starting, finishing or swapping the order of boards never touches it, and the minute records the real times.
- Boards marked as online to get around it are put back to in person.
