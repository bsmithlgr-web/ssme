![SSME. Your screen stays yours, SSME works in its reflection.](docs/banner.png)

**English** | [Français](README.fr.md)

# SSME

SSME uses a computer the way a person does: it sees windows, clicks, types, saves files. It works in its own invisible world, so your screen, your mouse and the application in front of you stay yours.

It is a set of hands, not an assistant. You say what you want done, by text or by voice; it does it and tells you the truth about the result.

> **Early preview, 0.9.** Built and used on one Mac (Apple M3, 8 GB, macOS 27). Expect failures, and please report them.

<p align="center"><img src="docs/demo_en.gif" width="480" alt="You ask for a budget, SSME makes it in its reflection, you say show me, and the result comes to your screen."></p>
<p align="center"><sub>An illustration of the idea, not a recording of the screen.</sub></p>

<p align="center"><img src="docs/explained.png" width="760" alt="Three steps. You ask for a travel budget. SSME makes it in Numbers, in its mirror. You say show me, and the finished budget comes to your screen."></p>
<p align="center"><sub>The two windows are real captures of SSME at work.</sub></p>

## What it does

- **Browser.** A hidden Chromium with its own profile: pages, forms, tables, drag and drop, downloads.
- **Files.** Word, Excel, PowerPoint, PDF, images, sound, video, folders, with a way back for every change.
- **Mac applications.** They open on an invisible screen of their own. SSME reads their controls, clicks and types there, and saves its own documents.
- **Two worlds.** "Do this" happens in its invisible world. "Show me" brings the result to your screen: a document it made, a folder, the Trash, a drawing that leaves when you said so.
- **Your screen.** It looks at your windows only when you speak of them. To click in one, it borrows your mouse for about a tenth of a second and puts it back where it was. You can turn this off in the menu.
- **An avatar** that shows what is going on, takes the colour of the application in use and wears a costume for the job.

## What it will not do

- Click a macOS permission window, type a password, or change a security setting. You answer those yourself.
- Send, pay, publish, call, delete or accept terms without asking you, unless you asked for exactly that.
- Erase or overwrite something in Notes, Calendar, Contacts and similar applications without seeing its name first.
- Solve a CAPTCHA or hide that it is a program.

## Install

You need macOS 14 or later, Python 3.11 or later, the Apple command line tools (`xcode-select --install`) and one model key.

```bash
git clone https://github.com/bsmithlgr-web/ssme.git ssme && cd ssme
./install.sh
./ssme key nvidia --window
bash scripts/launch_ssme.sh
```

It takes about two minutes and 900 MB, most of it for the invisible browser. The key is typed in a window of SSME and kept in your keychain; NVIDIA gives free trial keys on [build.nvidia.com](https://build.nvidia.com). Without a key, only the small model of your Mac's chip answers: enough to read a simple page, not to work on files or applications.

On first use, macOS asks you for two rights. **Accessibility** lets SSME use applications. **Screen Recording** lets it see its own windows; without it, SSME works from the list of controls only.

From the terminal:

```bash
./ssme run "Make expenses.xlsx on the Desktop: rent 900, food 320, transport 75, with a total"
./ssme status
./ssme update
```

## Models

| Provider | State |
|---|---|
| NVIDIA, Nemotron 3.5 Super VL | used for every result below |
| Anthropic, OpenAI | written, not measured live |

## Measured results

Each result was opened and checked by a separate program or by hand, not taken from SSME's word. Details and failures are in [BENCHMARKS.md](BENCHMARKS.md).

| Test | Result |
|---|---|
| Files, Word, Excel, forms and mail on local pages, 11 tasks | 11 done on the last pass of each; some needed several versions of SSME |
| 104 office tasks taken from OSWorld | 48 done. This is **not** an OSWorld score: no virtual machine, the file path is given |
| Ten real websites | 8 done on the last pass, 7 to 9 over five passes. One of the ten asks for a human check, which SSME never bypasses |
| Seven tasks on public demo sites never seen before | 7 of 7 at the first pass, 102 s |
| 11 tasks in the style of public computer-use demos | 9 of 11 on the last full pass; the two failures were repaired and passed when replayed |
| Five video jobs: join, cut silences, subtitles, summary, animated picture | 1 of 5 at first; each passed on its last try after repairs |
| 16 everyday tasks chosen by the author, in applications, on the web, in files and settings | 10 of 16 at the first try. The 6 others passed once SSME was repaired, a poster after several more tries and a route on the web instead of in Maps. On the way it called several wrong or unfinished works done, such as a false total and a false distance; the engine now checks these cases |
| Numbers, screen on, watched every 10 ms | a budget with a right total in 52 s, no window on the person's screen |
| "Show me the budget and explain its formula" | on the person's screen in 12 s, explanation right |
| Apple applications | Notes, Numbers, TextEdit, Calculator and Keynote work. Pages writes and saves the right text on a plain page: it does not lay out a poster. Calendar and Reminders do not finish their task yet. Music finds a song, plays it and reads its words, but playing one passage alone is not proven. TV opens the page of a film on your screen. The others must be measured again |

## Privacy

- The engine runs on your computer and listens on `127.0.0.1` only. There is no account and no telemetry.
- What the model needs to see goes to the provider you chose. With an NVIDIA trial key, personal applications show it only button names, dates, the words of your request and what SSME wrote.
- Keys live in the keychain, never in a file.
- `./ssme update` asks GitHub for the latest version number, and sends nothing about you. It runs only when you type it.

## Known limits

- The invisible screen uses macOS functions that Apple does not document. A system update can break it, and the App Store would refuse it.
- A window can still show on your screen for a moment: a few hundredths of a second now and then, about 0.15 s the first time a folder opens in the mirror, and up to 0.2 s when an application such as Numbers creates a document.
- Keynote can keep a new document in your iCloud folder instead of Documents/SSME, and SSME does not tell you so yet.
- With an NVIDIA trial key, Maps and Weather are veiled: ask for a route or a forecast without naming the application, and SSME looks on the web.
- On a messaging site, with an NVIDIA trial key, SSME can write to somebody but not read your conversations. This was tried on a test page; sending on the real WhatsApp Web is not confirmed yet.
- Without the Screen Recording right, SSME has no eyes in applications: it reads names of controls and cannot place a click on a picture.
- A memory game of eight pairs is won about once in five tries. Slides made to a precise order still fail more often than they succeed.
- Windows and Linux have never been tried on a real computer. Phones are not supported.
- It is slower than a person on simple tasks, often 20 to 60 seconds.

## Take part

Try it on your own work and say what happened: the [issue forms](.github/ISSUE_TEMPLATE) take two minutes. To change the code, read [CONTRIBUTING.md](CONTRIBUTING.md). For a security problem, read [SECURITY.md](SECURITY.md).

MIT licence.
