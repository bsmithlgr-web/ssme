# Changes

## 0.9.3

- A series of presses hits the right controls. Until now the list was numbered again after the first press, so the next ones could land on the neighbour: 125 ÷ 8 + 40 came out as 1,409. A series cut in the middle is never started again from the beginning.
- SSME reads what the Mac consumes: battery, watts, the last time it was unplugged and the applications that cost the most.
- A number that macOS says in words, such as "fifty five point six two five", is read as 55.625.
- A formula typed outside of its cell is refused; SSME writes it in the cell itself.
- Coordinates that were read nowhere are refused: SSME had once guessed the place of a city and given a false distance.
- One page at a time: a page that was just opened is read before another replaces it.
- A failure is never told as a success.
- With a trial key, Maps and Weather are veiled and the past calculations of Calculator stay on your Mac.
- The Delete key of a keypad no longer asks for your agreement.
- A document that SSME already keeps up to date goes to the folder you ask for without another save window.
- The state of the Mac says whether Bluetooth is on, without asking for a permission.
- An error message no longer shows the model a name written in a window.
- The window that saves a document no longer shows the model the names of your files, and Pages saves its documents.
- The engine counts the tables of an open window itself: a false total or rows written twice are refused. So is a total in the answer that its own figures contradict.
- Prices follow the decimal point of your Mac: "12,50" had been taken for a text, and the sum gave 0.
- A document that could not be saved, or that still holds the sample text of a template, is not called done. SSME starts from a blank page unless you ask for a template.

## 0.9.2

- WhatsApp Web opens every time. Until now it opened only the first time after the installation, then failed.
- With a trial key, SSME can write to somebody on a messaging site without showing the page to the model: it receives the names of the buttons and fields and the words of your request. The person, your agreement and the message sent are checked on your Mac. Reading conversations stays closed.
- When a messenger is not linked yet, SSME asks you to sign in, waits, and goes on by itself.
- Pressing Enter in a field such as "Type to Marc" asks for your agreement, like any other message.
- The explanation of a work follows the language of the request, and never invents a currency.
- SSME can film its own mirror: `--film-mirror file seconds`.

## 0.9.1

- "Show me" opens the work SSME made on the person's screen and explains it, instead of making it again.
- The Trash and folders open at once, in the mirror or on the person's screen as they say.
- Quitting SSME in the middle of its work leaves nothing on the screen.
- A new document always starts on a new sheet; a total that counts nothing is refused by the engine itself.
- An order, a purchase or a booking always asks, even when the request says "send it".
- A figure that the evidence contradicts is never told.
- The same failure met five times ends the task with a plain answer instead of sixty tries.
- A drawing asked for the screen is drawn there and leaves after the time given.
- The avatar keeps living while the engine restarts.
- The invisible screen is fenced: a pointer that wanders into it is back in about 30 ms, and the screen returns to its corner by itself.
- Windows of macOS that ask you something always come to your own screen.
- A goal never holds a figure the person did not give, and additions written in a workbook are checked by the engine: a first trial from a fresh install had been pushed to a false total.
- A misread picture can no longer speak against the exact content of a file.
- Without a model key, SSME says so at once and how to add one.
- Steps and answers follow the language of the request.
- Video: the engine checks the length of a montage, and knows which file is to be made and which are given.

## 0.9.0

First public preview.

- Invisible browser, files, and Mac applications on an invisible screen.
- Borrowed mouse for windows on the person's screen, on request only.
- Personal applications are veiled, and nothing unseen is erased.
- SSME no longer says "created" when it only looked.
- `./ssme update` looks for a new version.
