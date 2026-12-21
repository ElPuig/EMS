[Català](../../ca/secretary/meeting-attendance.md) | [Castellano](../../es/secretary/meeting-attendance.md) | [English](meeting-attendance.md)

---

# Meeting attendance with the NFC tag

Confirm who attends a meeting (staff meeting, department meeting, training) with an NFC reader at the door: each person passes the same tag they use to clock in.

**Role required:** Secretariat, Head of Studies, Director or academic administration.

---

## Setting up the meeting

Go to **Meetings → Attendance** and click **New**.

![Form of a draft meeting](../../assets/secretary/meeting-presence-new.png)

1. Type the name of the meeting (1).
2. In **Starts** and **Duration** (2) set when the meeting starts and how long it lasts (2 hours by default). **Ends** is worked out for you; you can also type it and the duration adjusts.
3. **Convener** (3) shows you. If you are creating the meeting on someone else's behalf, choose them. In **Managers**, add any other people who also need to be able to open the kiosk (see "Meetings page").
4. In **Who is convened** (4) choose **All teachers**, **All staff**, **A department** (it includes the departments under it), **A workgroup**, **A group's teaching team** (the group's teachers and its tutor) or **Chosen by hand**. If you choose a department, a workgroup or a group, select it.
5. In **Kiosk language** (5) choose the language of the screen at the door.
6. If needed, fill in the room and the course.
7. Save. The **People** tab (6) is filled with the convened people.

To add someone to the list, click **Add a line** and pick them. To remove someone, click the bin at the end of their row. If you change **Who is convened** after saving, click **Load convened people**: only the missing people are added.

---

## On the day of the meeting

1. Plug the NFC reader (USB) into the computer at the door.
2. Open the meeting and click **Start attendance**.
3. Click **Open kiosk**. A new tab opens with the screen for the door.
4. Press **F11** to make it full screen and leave it open.
5. Each person passes their tag over the reader.

![Open meeting](../../assets/secretary/meeting-presence-form.png)

To open the kiosk on another computer, copy the **Kiosk link** (1) and paste it in the browser: no login is needed.

The kiosk takes tags from the meeting's **Starts** time until its **Ends** time. To open it earlier, fill in **Kiosk opens minutes before** (up to 60), or let whoever runs the meeting choose it on the meetings page (see "Meetings page"). Until it opens it shows the time it will open at, for example "Attendance opens at 16:45", and once the meeting has ended "Attendance is closed", with no need to reload the screen: it switches on and off by itself. To extend the meeting, increase the **Duration** or the **Ends** time.

Each reading shows the person's name in a colour:

| Colour | Message | Meaning |
|--------|---------|---------|
| Green | Attendance registered | Convened and registered. |
| Blue | Already registered | They had already passed their tag. |
| Orange | Registered, but not on the convened list | Registered, but was not convened. |
| Red | Unknown tag | The tag does not belong to any employee. |
| Grey | Attendance opens at… / Attendance is closed | Outside the time window no tags are taken. |

![Kiosk screen](../../assets/secretary/meeting-presence-kiosk-ok.png)

The screen has three areas:

- **Left, Convened people**: those who have not registered yet.
- **Centre**: the result of the last reading.
- **Right, Attendees**: those who have already registered, with the time; the latest person on top.

The names fit themselves into the space: with few people they are shown big, with many they are smaller and in several columns, so there is never any need to scroll. In the lists names appear without the last surname (for example, "Ada Alsina" for "Ada Alsina Pla"); the card in the middle shows the whole name. When someone passes their tag they move from the left to the right. Whoever passes their tag without being convened appears among the Attendees with the note "(not convened)". People marked as **Justified** appear in neither list.

Anyone with the kiosk link sees these names: do not share it outside the meeting.

If a tag is not read or someone does not have theirs, mark them by hand (see "Marking a person by hand").

While the meeting is open, the form's **Summary** and the **People** list show who has passed their tag (reload the page to refresh them).

---

## Meetings page

Computers with an NFC reader that serve several meetings can keep the meetings page always open. It needs no login: `https://ems.elpuig.xeill.net/ems/meetings` (in your installation, the EMS address followed by `/ems/meetings`). Set it as the browser's home page, in full screen (**F11**).

1. Pass your tag over the reader. The meetings you can open today appear. If you only have one, it is chosen straight away.
2. Click the meeting. If attendance has already started, its kiosk opens.
3. If it has not started yet, the page asks when it should start:
   - **Right now** (1): the kiosk takes tags from this moment.
   - Or how many **minutes before the start** (2) it opens, from 1 to 60 (15 are offered). The page shows the time it will open at (3); click **OK**.

   The kiosk opens and, until that time comes, says when it will take tags.
4. If you are on the convened list, you are marked present as soon as you answer, even if the kiosk opens later.
5. When it is over, click **Meetings**, at the top right of the kiosk, to go back to the meetings page.

![Meetings page after passing a tag](../../assets/secretary/meeting-presence-hub.png)

![The meetings page asking when the kiosk opens](../../assets/secretary/meeting-presence-hub-ask.png)

![Kiosk waiting to open](../../assets/secretary/meeting-presence-kiosk-waiting.png)

To change the time it opens, pass your tag again before then: the question shows again with the minutes you chose. If nobody chooses anything, the kiosk opens at the meeting's **Starts** time.

It lists the meetings whose attendance has started (**Start attendance** on the meeting, or the start of the meeting on its minute) and that have not ended yet, with their times, the room and whether they are **In progress** or **Not started yet**. If nobody picks a meeting, the list clears after 30 seconds; the question, after a minute without an answer.

Each person sees the meetings:

- they convened (the **Convener** field) or are a **Manager** of;
- convened by the people below them: a Department or Seminar Chief, those of their staff; the Head of Studies or the Deputy, those of their whole area;
- the Director, all of them.

---

## People with an absence

Whoever has an absence or a leave request (approved or still awaiting approval) on the day and at the time of the meeting appears as **Justified**, with the note "Has an absence". The reason is never shown. EMS checks it when the people are loaded, when the meeting's date or time changes, and again when attendance is opened and closed:

- If the absence is cancelled or refused before closing, the person goes back to **Pending**.
- If they come anyway and pass their tag, they are marked **Present**.
- A state you change by hand stays as you left it.

---

## Marking a person by hand

In the **People** tab, change the row's **State** column:

- **Present**: for someone who attends but has no tag with them.
- **Justified**: for someone who let you know they will not attend. Write the reason in **Notes**.
- **Pending**: to undo a wrong mark.

---

## Closing the meeting

1. Click **Close attendance** and confirm. Whoever has not passed their tag becomes **Absent**; **Justified** people stay as they are.
2. Click **Print** to get the PDF with the people present (with the time), the justified ones and the absent ones.

To correct something once closed, click **Reopen**.

---

## List of meetings

**Meetings → Attendance** shows the meetings of the current course, with the number of convened and present people.

![List of meetings](../../assets/secretary/meeting-presence-list.png)

---

[← Back to the Secretariat index](index.md)
