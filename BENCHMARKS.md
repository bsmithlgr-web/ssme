# Benchmarks

One Mac (M3, 8 GB), one model (NVIDIA Nemotron 3.5 Super VL, trial key), December 2026. A task counts only when a separate check opens the result.

## Everyday work

11 tasks: rename photos from what they show, sort a folder, enter an order, correct a workbook, spot a trapped invoice, enter three leads, write a contract in Word, build a budget in Excel, answer a mail with an attachment, answer a chat, write letters to guests. All web tasks run on local pages, with fictional people.

- Last pass of each: 11 of 11. They were not all won in one single run: budget and chat failed at 172 s first, then passed in 69 s and 20 s after a change.
- Typical times: 20 to 110 s.

## Office tasks from OSWorld

104 tasks that fit this setup: 48 done (spreadsheets 21 of 39, slides 15 of 44, text 12 of 21), median 35 s.

This is not an OSWorld score. There is no virtual machine, SSME is given the path of the file and works on the file instead of the screen, and only office tasks are included. In many failures SSME said that it had succeeded.

## Apple applications

An earlier score of 9 of 18 was withdrawn: objects left by earlier trials could count as successes. Trials now use a new random name each time.

| Application | State |
|---|---|
| Numbers | a budget with a total by formula, 52 s, no window seen on the person's screen by a witness reading it every 10 ms (26 December, screen on). Two earlier runs that day claimed success with a total of 0: the engine now adds up the numbers itself |
| Finder folders and Trash | in the mirror 2.2 s, on the person's screen 0.7 s |
| Music | song found, played and its words read; playing only the refrain is not proven |
| TV | the page of a film opened on the person's screen, nothing rented or bought, 106 s, 48 of them lost because macOS reopened SSME after a new right was given |
| Notes | a new note, 28 s |
| Calendar | the day and the hour are set correctly, no complete task yet |
| Reminders | the title is written, the date is not |
| Contacts, Messages, Shortcuts, Freeform, Stocks, App Store, Maps, Weather | to be measured again |

## Real websites

- Ten websites chosen for their traps (Desmos, Excalidraw, OpenStreetMap, PyPI, MDN and others): 8 of 10 on the last pass, none claimed wrongly, 249 s. Five passes on 26 December gave 9, 7, 8, 9 and 8, with one wrong claim in the second. One site asks for a human check and is left alone.
- Seven tasks on public demo sites never seen before (a filtered list, a flight without buying it, a date in a calendar, a slider, a table, a delayed text, a package version): 7 of 7 at the first pass, 102 s.
- Eleven tasks in the style of public computer-use demos: 9 of 11 on the last full pass, 411 s. The two failures were repaired and passed when replayed. These are our own versions: SSME and the other products were never run side by side.
- A memory game of eight pairs: 1 win in 5 tries.

## Editing video

Five jobs checked frame by frame: join three shots with cross-fades and music, cut the silences, burn subtitles, make a summary with a title, make an animated picture. First pass: 1 of 5. After repairs each one passed on its last try, in 25 to 87 s. The engine now measures the length of every montage itself, because SSME had announced a film one second too short.

## Borrowing the mouse

One measured trial on a test window: one click, the pointer away for 42 ms, back within one point, 96 ms in all.

## About these numbers

The trial programs are not part of this copy. They use SSME on real sites and real applications, and each result is opened and checked by another program. A number here never comes from what SSME says of itself. If you run your own trials, please share the failures: they are worth more than the wins.
