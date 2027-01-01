# What's new:
## Laptops follow their life cycle:
- Received, registered, available, assigned, lent and retired: the state changes by itself, and the menus follow it (Reception, Configuration, Loans, Inventory).
- Reception lists everything that has arrived and is still to be registered, whatever its delivery note. Reading the label is the only way to register it.
- Configuration lists what the technician has to do to each laptop: write its addresses, prepare it with Ansible, change its password or check it after a return. Only configured laptops can be lent.
- Laptops may work with a shared guest user, with no particular person.

- VPN and WiFi addresses can be given to several laptops at once, one after another and skipping those in use.
- EMS says which laptops are already in a file for Ansible. Marking them as configured asks for confirmation and tells where each one goes.

## Laptop loans:
- They are accepted as a loan, with no mention of custody. The email comes from the centre, in the reader's language.
- Lending to a group can assign the laptops by itself, and a laptop already chosen is not offered again.
- The laptop of a new loan can be chosen by reading its label, with a barcode reader, the camera or a photo.
- The place where a laptop is kept is required on its return, and the loan keeps the group the student was in.

## Police reports:
- The report of a stolen or lost laptop can be attached, one for several, and goes in the documents for a claim.

## Laptop labels read from a photo:
- A photo of the box is enough: the serial number, the WiFi address and the model are taken from it, in the browser. Several boxes may be in the same photo.
- The photo is kept with the laptop, and added to the documents of a claim.

## Who registers laptops:
- The secretariat uploads the delivery notes; registering is up to the TAC coordination, Direction and both Heads of Studies, also checked on the server.

## WiFi address reservations for Kea:
- EMS gives a file with the reservations the DHCP server lacks, ready to paste in its configuration, and says which ones have changed and have to be replaced.
- Laptops imported as already in use count as reserved.

## INDIC and GLPI warnings:
- EMS only asks to register the types of equipment it keeps, so desktops and projectors no longer fill the list. The types are taken from the files.
- New warning: a laptop INDIC has as missing that has been seen on the network lately.
- The date column of the real GLPI export is recognised.
