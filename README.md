# SleepRadioPi-OS

**A bedside radio station in a box.** Plug it in and, about 40 seconds
later, a friendly DJ says good evening and starts playing *your* music
through its own speakers — back-announcing the song that just finished,
introducing the next, dropping in 70s-style patter, station idents and
jingles, the time, the news on the hour, and happy-birthday wishes for your
family. No phone, no app, no subscription and no screen: one knob for the
volume, and a web page for everything else. The presenter's voice is made on
the device (offline neural text-to-speech, even in your own cloned voice), so
it works with no internet at all.

It runs on a **Raspberry Pi Zero 2 W** with a **HiFiBerry MiniAmp** and two
small speakers in a 3D-printed art deco cabinet (in [`hardware/case/`](hardware/case/)).
This repo builds everything: a small, fast-booting, read-only Linux image
(Buildroot) that you can pull the plug on at any moment, with the radio
software, and the case to print.

![The radio: blue body, white front, back and knob, sunburst grilles and knob, blue lettering](hardware/case/mockup_logo_sunburst.jpg)

The web page for a computer is a small desktop: your music, stations,
podcasts and programmes are folders, the radio itself sits on it, and
setting it up is dragging things onto it. Here its night look, with the
Actions, Sleep timer and Radio folders open:

![The desktop page at night: folders down the left; the Actions folder open showing the time, the pips, the news, say the address, DJ on/off, day/night buttons and the Sleep timer and Noise folders; the Sleep timer folder showing sleep times from 5 to 90 minutes; the Radio folder showing Buttons, Hold the knob, When switched on, Speaker sounds, Voices, Wi-Fi networks and Backups; and the radio on the right with its knob and four buttons](docs/desktop.jpg)

## What it does

### On air

- **A real show, made from your music library.** A proper shuffle — a
  shuffled deck: every song plays once before any plays again, the same
  artist spaced out, and its place kept through a power cut — with the
  DJ talking between songs: *"That was Girl, by The Beatles. Coming up, Pink
  Moon, by Nick Drake."* How often it talks is up to you (before every song,
  or every 2, 3 or 5).
- **Time checks** worded for the exact moment they're spoken (twice as often
  in the morning), and a greeting for the time of day.
- **News** — BBC News bulletins at :00 (top stories) and :30 (softer
  stories), none in the night-time quiet hours.
- **Birthdays** — tell it whose birthday is when, and on the day the DJ
  wishes them a happy one between songs (*"happy forty-first birthday to
  Sarah"*), a few times through the day.
- **Messages** — short notes written on the web page that the DJ reads
  between songs, each belonging to a theme and each with its own timing
  (e.g. every 15 minutes at :07, :22, :37 and :52 between 8 am and 9 pm, or
  at set times), opening with the day and date if you like: for
  someone with a poor memory, *"It's Tuesday, the twenty-ninth of September.
  You're at Willow Court, and you're safe here."* A message can have a last
  day (for "coming to see you on Sunday").
- **Messages from away** — for a radio you can't reach from home (a care
  home's Wi-Fi lets nothing in), the messages can live in a document of
  your own that the radio fetches: a Google Doc is the easy one, since you
  edit it on your phone and its link never changes. Share it so that
  *anyone with the link can view*, and paste the link into the radio's
  Messages window (*From a document elsewhere*) before it leaves home. The
  radio looks every half hour (or 15 minutes, an hour, 3 hours) and says
  those messages with its own. Each paragraph is a message; notes in
  square brackets at its start say when, for example
  `[at 10:00 16:00] [until 2026-10-18] Dylan is coming to see you on
  Sunday.` -- also `[every 60]`, `[from 09:00 to 18:00]`, `[days sat sun]`,
  `[date 12-25]`, `[no date]`, `[theme Carisbrooke]`, `[off]`; a line
  beginning with `#` is a note to yourself. A paragraph whose notes aren't
  understood is left out and listed in the Messages window, rather than
  said at the wrong times. What was last fetched is kept, so the radio
  goes on saying it through a restart or a week with no internet (give a
  dated message an `[until ...]`). The link is the secret: anyone with it
  can read the messages, only you can change them, and nothing but
  messages can come from it.
- **Themes: the radio's stations** — Sleep Radio itself is the first, playing
  all your music; make more from named lists of artists, each a station of
  its own (a theme called "Carisbrooke" is *"Carisbrooke Radio"*) with its own
  jingles, messages and DJ settings. **Artist radio** plays just one artist
  (the DJ says *"welcome to Beatles Radio"*).
- **Play next** — search the library from your phone and queue songs; the
  DJ introduces them.
- **Internet radio** — when it's online, play a station instead of the show
  (the web page's Find tab): your saved stations, or search thousands in the
  [Radio Browser](https://www.radio-browser.info/) directory. What's playing
  shows on the page; same speakers, knob and sleep timer.
- **Noise to sleep to** — white, pink, brown, blue and more, played on top of
  whatever's on, with a balance control; the sleep timer fades the programme
  but leaves the noise playing. A preset button can switch it on and off.
- **Audiobooks** — mp3 or m4a folders, or m4b, m4a or mp3 files, in their own folder, read with
  nothing from the DJ; each book remembers its place (a minute back after the
  sleep timer, for when you drifted off) and picks up there at once, however
  far into a long book, with a whole-book progress bar and
  one-minute back / forward on the web page. At the end of a book the radio
  pauses instead of waking you with the show.
- **LibriVox books** — free public-domain audiobooks, read by volunteers.
  *Find a LibriVox book* (in Audiobooks) searches by title or author; **Follow**
  puts a book in Audiobooks, where its parts read in order. They stream over the
  internet (the radio needs Wi-Fi for these, like podcasts, and writes nothing
  to the card but the part list and where you are); each part remembers its
  place, the radio plays on from one part to the next with nothing from the DJ,
  and pauses at the end of the book. Under the hood a followed book is a podcast
  (address `librivox:<id>`), so preset buttons, resuming and the knob's
  press-and-turn all work.
  **Download for offline** (in the book's window) keeps the whole book on the radio
  as a folder of its chapters in Audiobooks, so it plays with no Wi-Fi: it shows
  the size first (about 0.5 MB a minute), says if there isn't room, shows progress
  with a Stop button, and carries on where it stopped if Wi-Fi or power goes. The
  place you had reached while streaming comes with it, and the streamed copy is
  replaced by the downloaded one. It writes to the card only when you press the
  button, one book at a time, like an upload.
- **Ebooks** — the radio reads text books aloud. Upload epub, text (Project
  Gutenberg's) or html files to the **Ebooks** folder on the desktop (or drop them
  there), or press **Find an ebook...** to search Project Gutenberg's free books and add one
  (it downloads straight away, and asks first for a big one: over 3 MB); open it and press play. The radio's voice reads them with no DJ, a chapter
  at a time, and remembers its place (a few seconds back to the start of the sentence
  after a pause; a minute back after the sleep timer, like a book), with the usual
  back / forward a minute and progress bar. The progress is an estimate (the real
  length of speech isn't known until it's spoken). Abbreviations are said in full
  ("Mr. Bennet" is *Mister Bennet*) and footnote marks, picture captions and licence
  text are left out. It reads in the **stock voice** unless you choose another with
  **Reading voice and speed...** on the Ebooks folder (the same window sets the pace,
  0.85 of the voice's own by default, and the pause between sentences): the personal
  voice makes speech only as fast as it plays on a Pi Zero 2 W, so it can stutter
  there. **Three Flite voices** can read instead (a Scottish man, an American man, an American
  woman: *Reading voice*): small and robotic, but the same voice every sentence (the neural
  voice drifts from sentence to sentence), using 20-25 MB while speaking instead of 230-260,
  and about seven times faster than real time on a Zero 2 W. With one of them, **Reading speed**
  is Slow, Medium, Normal or Fast (about 150, 175, 200 and 230 words a minute, whichever
  voice). They read ebooks only: the DJ and the news keep the neural voice, and the neural
  voice's worker is left asleep (its memory freed) while a Flite voice reads. The radio switches to the book's voice (about 15 s at the start) and back to
  the DJ's afterwards. A Pi Zero 2 W makes speech only a little faster than it plays, so
  the voice works ahead (a 45 s buffer; measured over 20 minutes with no gaps), and
  the first sound comes about 20 s after pressing play. Known limits: there can still be
  a gap of a few seconds now and again, the loudness and intonation vary from sentence
  to sentence (each is spoken on its own), and the personal voice is unusable here (its
  worker reloads every 20-40 s, ~18 s of silence each time). Reading aloud needs the memory of a **Pi 3 or better**: a Pi Zero 2 W (about 470 MB) hasn't room
  for the voice beside the station and ran out of memory, so there the Ebooks folder is hidden and ebooks
  are refused (setting `ebooks`: `auto` by default, or `on` / `off` in the config to force it). Needs the broadcast voice on.
- **Podcasts** — search the directory, follow shows, and play episodes (again
  with nothing from the DJ), each remembering its place like a book. Put a
  show on a preset button starting from any episode, and the radio plays on
  through the newer ones in order, pausing after the latest.
- **Album mode** — or pick a whole album: the DJ introduces it, then it plays
  start to finish like a record (no talk between tracks), and the DJ
  back-announces it at the end. **Browse** the albums A–Z, or the folders as
  they are on the radio, for anything untagged.
- **The desktop** (`/desktop`, on a computer) — the new interface, being built:
  icons for your folders, albums, stations, podcasts, books, playlists and
  programmes; windows you open, move and resize; the radio itself on the
  desktop (drop anything on its dial to play it, on a button to keep it there,
  scroll its knob for the volume); programmes built on a timeline; settings on
  the back of the radio, with a box there to find any setting by a word or
  two (it opens the setting's window and points at it). Light, dark, or following the radio (the default:
  dark at night by the clock -- the buttons' Night from / Day from times,
  21:00-07:00 unless changed -- and while it uses its Night buttons); the
  phone remote does the same.
- **Playlists** — your own lists of songs (add with ＋ from search, Browse or
  the song playing), played in order or shuffled, with the DJ between songs
  only if the DJ is on; one can go on a preset button. **⏮ Back** beside Skip
  works like a CD player.
- **On demand** — a second library for things you pick yourself but never
  want in the show (storms, old radio shows, long classical pieces): any
  layout, played straight through with no DJ, now or after the song playing.
  Any file or folder in it can be set to **remember its place**, exactly like
  an audiobook (a serial, a lecture, a book that isn't in Audiobooks).
- **Routines** — a programme can be one that starts when you start it (from
  a button, say), its times counted from that moment: half an hour of a
  station, then an audiobook, with the noise on for eight hours.
- **A tag editor** — change a track's title, artist and album, or a whole
  folder's at once, from the desktop page: for names that are long, wrong or
  in letters the DJ can't say. The originals are kept, to put back.
- **Jingles** from your own collection, shuffled, and a short one to open
  the show. **Each station has its own:** Jingles › Sleep Radio for the main
  show, and a folder for each theme, made when the theme is (an empty one:
  no jingles on that station). **Jingles › Power-on** plays at start-up,
  whatever the radio goes on to play, so keep it nameless (an instrumental).

### How it sounds

- **Every song at the same loudness.** Each track is measured once and
  turned up or down to a common level, with a soft limit so nothing clips.
- **No dead air.** Silence at the start and end of songs is trimmed, so the
  DJ comes in as the song ends.
- **A broadcast voice.** The presenter is EQ'd like a radio voice and
  levelled to sit with the music; every line is prepared while the previous
  song plays, so there's never a wait.
- **Tuned for small speakers.** A 3-band EQ with a low cut, stereo or mono,
  all done in software (the MiniAmp has no controls of its own); an optional
  bass-port back panel for the case.
- **Even out the volume.** For stations, podcasts, audiobooks and receivers
  whose volume jumps about: a continuous two-sided compressor (Off, Gentle or
  Strong, in Speakers) brings quiet stretches up and holds loud ones down, with
  a limiter on top. It works after the radio's slow levelling, so it behaves the
  same on every station; silence and hiss are not brought up. About 6% of one
  core on a Pi Zero 2 W.

### Using it

- **Power on and it plays.** About 10 seconds after you plug it in it chimes
  and the DJ says it's warming up, so you know it's alive, then ticks softly
  every few seconds, like a clock, until the show starts. Like a real
  station, it never waits in silence for the DJ: if the welcome isn't ready
  yet (the voice takes a while to load on a Zero 2 W), a short jingle plays
  and then the music, and the DJ joins between songs; the same coming back
  to Sleep Radio from a station, album, audiobook or podcast, and between
  songs. (An LED flickers while it boots and
  pulses when it's on air.)
- **One knob.** Turn for volume; press to pause or play. **Hold it down
  and turn it right, left, then right again** (5 clicks each way; a tick
  after each way) to get in to it: on a network, the radio reads out its
  address (handy away from home); **do it again within a minute** and it
  makes its own network to join instead (for a network whose devices
  can't reach each other, like some care homes'); set to work without
  Wi-Fi, or with no network to be on, the first twist turns the Wi-Fi
  back on and makes its own network (a rising tune, and it tells you how
  to join once it's up). Nothing is a long hold: these used to be a
  3-second and a 15-second hold, but a listener who presses and holds the
  knob a lot set them off by chance. A 3-second hold does only what's put
  on it (below); empty, it's just a press.
- **The volume's zero is off**, like an old radio's switch: turn the
  knob right down and it pauses, turn it up and it plays, each with the
  click of a switch.
- **Tuning, with just the knob** (a radio set to the *Knob only: tuning*
  style: Settings → The radio → This radio). **Press the knob** while it
  plays, or **twist it left, right, left** without pressing (handy when
  the press is awkward to reach), and it becomes a tuning dial over all the radio's stations, like
  an old radio's: a click a station, each said by name, a faint hiss
  between them, and the station you stop on tunes by itself. Once it has
  played 5 seconds with the knob left alone, the knob is the volume again
  (a soft tick); a press does that at once. The other styles (Buttons,
  Selector, Knob only: simple) keep the press as pause / play.
  **What it tunes over is yours:** on the page the radio shows an old
  radio's tuning scale. Drop stations, audiobooks, podcasts, albums onto
  it in the order you want them, drag them along to reorder or off to
  take them away, and give each its own sound, like a button. Its red
  needle follows the real knob, it pops out big to work on, and it has
  a day set and a night set, like the buttons. (Or tune over all the
  stations.)
- **Four preset buttons** (optional), like a car radio's: each plays what
  it holds — Sleep Radio, an artist or list, an internet station, an album
  straight through, a single track (then the radio pauses) — or does something: say the time, read the news now,
  a sleep timer of 5 to 90 minutes (on or off with a single pip, never words), say the address. Buttons only ever
  play: pausing is the knob's job. **A button can hold several things** (up
  to six: your stations on one, podcasts on the next, audiobooks on a
  third): press it again to step on to the next, round and round. The radio
  waits a moment after your last press, **says the step's name** ("BBC
  Radio 2": the names are made ahead of time, so there's no wait; until one
  is ready, or with the DJ off, it gives one pip for step one, two for step
  two...) and plays; come back to a button later and it picks
  up at the step it was on. On the desktop page there's a **Buttons folder
  with a folder for each button** (four for the day, four for the night):
  drag things onto one, open it to drag them into another order, or to the
  Trash to take them off; drag one button onto another to swap them. Three
  more folders work the same way: **Noise** (each colour is a thing: drag
  one onto a button, or double-click it to switch it on), **Hold the knob**
  (drop one thing in and a 3-second hold of the knob does that; empty, a
  hold is just a press: pause or play) and **When switched on** (drop a station, theme,
  album or programme in and the radio starts with it; empty, it carries on
  with what was on last). **Backups** keeps saved settings on the radio
  itself: save them now, drag one onto the radio to load it (the settings
  as they were are kept, so a load can be undone), or to the Trash to
  delete it. And a voice from **Voices** dragged onto **The DJ** becomes
  his voice. **Speaker sounds** keeps the EQ, low cut and mono under names:
  drag one onto the radio's speakers to hear it. **Wi-Fi networks** shows
  the networks the radio knows: drag one to the Trash to forget it. And a
  programme can have a **Night buttons** bar (drag *Day / night buttons*
  from Actions onto its timeline): the night set is in use for that
  stretch. The folders that set the radio up are kept together in one
  **Radio** folder on the desktop; the sleep times and the noise colours
  are in folders inside **Actions**, with everything else a button can do. (The phone page is a remote control only.) There's no
  hold-to-store on the case, so a long press can't wipe one. The same four are on the web page's front.
  There are **two sets of the four, day and night**: hold **buttons 2 and
  3** together for a second to swap (or use the page's ☀ / ☾ switch), and
  optionally let the radio swap them by the clock.
- **The DJ can be switched off** (Settings → The DJ, or a button): the show
  becomes music only, with no speech at all (no links, time checks, news or
  messages).
- **A service menu** for getting a radio back when its page can't be
  reached: **hold buttons 1 and 4 together for 5 seconds** (it ticks once a
  second while they're held) and the DJ reads out the choices, with the
  music paused until you leave the menu. **1** restarts the radio;
  **2** resets the Wi-Fi (forgets the networks added on the page and makes
  the radio's own SleepRadio-Setup network to set a new one up) — or, on a
  radio set to work without Wi-Fi, turns the Wi-Fi back on and forgets
  nothing; **3** gives
  a status report — address, Wi-Fi, software version, songs and free space —
  and then **3 again** goes back to the previous version of the software;
  **4** is a **factory reset**, confirmed by pressing **2, then 3**: every
  setting back to how it came, Wi-Fi and the page's password included,
  keeping the music, audiobooks and voices. Doing nothing closes it. The
  web page's buttons work the same way (two fingers for 1 and 4), with a
  countdown from 5 under them.
- **The web page** — http://sleepradiopi.local/ from any phone or computer
  on your network (optionally with a password) is its remote control.
  Everyday controls up front: now playing and skip, volume and a sleep timer
  that fades the speakers out, artist radio, play next (and, if you switch
  it on, listening in the browser too), and the four preset buttons, on a
  **Radio** tab drawn like the radio itself. **Find** searches everything at
  once: artists and lists, albums, songs and internet stations. Under
  **Settings**: the music
  library (add and delete music, jingles, audiobooks and On demand from the page), the
  speakers (stereo/mono, EQ, low cut), the DJ (voice, how often it talks,
  hooks, jingles, news, DJ and news speaking speeds), voices (download the standard one, upload your
  own), your artist lists, birthdays, test sounds for
  checking speakers and wiring, the password, a settings backup you can
  download and load back, and restart or shut down.
- **Wi-Fi anywhere, quietly.** Add networks on the web page (Settings →
  Wi-Fi) as well as the one set up on the card; it joins whichever is in
  range. If the network drops (a router restarting, a weak signal in the
  night) it **keeps quietly reconnecting**, for as long as it takes, and never
  switches to its own network or says anything by itself, so nothing wakes
  you. Its own network — **SleepRadio-Setup**, password **sleepradio** —
  comes on when you ask (Settings → Wi-Fi → *Switch to the hotspot now*, e.g.
  before taking it somewhere new), or on a radio with no network set up: join
  it on your phone, open http://192.168.4.1 (phones usually offer to), and add
  your Wi-Fi: the page lists the networks nearby (looked for just before the
  radio's own network came on; *Look again* looks without dropping you).
  **Setting it up is the one time it isn't quiet:** each step has its own
  short tune, played at once, and then the words. Two rising pairs of notes
  and how to join, when its own network comes on; two pips and "Joining your
  Wi-Fi now"; three rising notes, "I'm on" your network's name and its new
  address; or two falling notes and "I couldn't join" it (a mistyped
  password) -- and then its own network comes back within a minute so you can
  put it right, rather than the radio trying for ever out of reach. These
  lines are in a **plain voice** (eSpeak, `tts/plain.py`), not the DJ's: it's
  in the image and makes a sentence in a fraction of a second, so even a new
  radio that has no DJ's voice yet talks you through it. (The knob's twist
  still says the address in the DJ's voice; the plain one only if there's no
  other.) The plain voice also stands in wherever the radio has to say
  something before the DJ can: on a radio with no DJ's voice yet it says the
  update notices and that it's downloading its voice ("I have no voice of my
  own yet…", then "My voice is ready. I'm restarting to use it."); the
  service menu uses it for any line the DJ hasn't made yet; and the
  left/right speaker test uses it until the DJ's voice has loaded. A radio with no network set up makes its own network about 10
  seconds after the Wi-Fi starts.
- **Your own receiver as a station.** [`receiver/`](receiver/README.md) turns an
  RTL-SDR dongle on a spare Pi into a station the radio can tune in to: a
  whole band watched at once (2 m, marine VHF: whichever channel opens is
  what you hear, and its name is the "now playing" title), one frequency, or
  broadcast FM (a band of its own beside those: one station at a time). It's a separate small service, installed on that computer
  with `receiver/install.sh`; the radio needs nothing new. With an
  upconverter in front of the dongle it's a short-wave receiver instead: the
  amateur bands from 160 m to 10 m in sideband and Morse, and the broadcast
  bands from medium wave to 16 m in AM, each tuned like a rig.
- **DAB Stations.** With a receiver of your own that has DAB switched on
  (`--dab`: see [`receiver/`](receiver/README.md)), a *DAB Stations* folder
  is on the desktop beside *Stations*: every DAB and DAB+ station the aerial
  brings in, by name, with the multiplex each is on. *Scan for stations*
  looks for them, as a DAB radio does (a minute or two). They're stations
  like any other: double-click to listen, drag one onto a button, the Dial or
  into a programme, or drop it on *Stations* to keep it there; *Find a
  station* finds them with the internet's. What the station says is on is
  shown as its title. One dongle takes in one multiplex, so every radio
  playing DAB from the same receiver is on the same one: the last to choose
  decides.
- **A receiver that's busy says so.** If the dongle is lent out (a satellite
  pass, a DAB scan), the station chosen waits for it and starts by itself,
  and the page and the remote show why and for how long. Chosen on the radio
  itself -- a button, the dial, or coming back at power-on -- it's said aloud,
  once.
- **Ham radio: a front panel for the amateur bands.** The *Ham radio* icon on
  the desktop opens a page that looks and works like a transceiver's front
  panel: band and mode buttons, a tuning knob, a signal meter, a scope and
  waterfall, and a screen that reads Morse, FT8, FT4, PSK31 and RTTY. It works
  your own receiver or one on the internet, and the sound comes from the radio
  or from the computer or phone you're using.
- **Other people's receivers as stations.** Thousands of software radios are
  on the internet for anyone to tune, mostly radio amateurs' own. A station
  whose address is a receiver's own link plays it, with no browser: an
  **OpenWebRX** (`http://HOST:8073/#freq=145500000,mod=nfm`: FM with an
  automatic squelch, so it's silent until someone transmits) or a
  **KiwiSDR** for short wave (`http://HOST:8073/?f=7150.00lsb`). *Find a
  receiver* on the desktop searches the public directory (receiverbook.de,
  over a thousand of them) by place or callsign, the nearest first; pick
  one and open it as a rig, or give it a frequency and listen or save it
  as a station. Or copy the link from the receiver's own page once it's tuned.
  Public receivers have few listener slots and time limits: the radio says
  why if one won't have it. See `app/sleepradiopi/playback/receiver.py`
  and `receivers_dir.py`.
- **A receiver opens as a rig.** On the desktop every receiver -- your own,
  a KiwiSDR, an OpenWebRX -- is an object in the *Receivers* folder, and
  opens as a radio amateur's rig: the frequency, an S meter, the band's
  spectrum over a live waterfall. Click the scope to tune, band keys down
  one side and modes down the other, and drag the frequency onto one of the
  radio's buttons to keep it there. On an internet receiver ◀ ▶ and the
  mouse wheel tune in steps from 10 Hz to 9 kHz (the step key; Shift with
  the wheel is a tenth of it), and a click lands as finely as the mode
  needs: on a Morse signal within 10 Hz. In CW the frequency and the red
  line are the signal's own: put the line on the signal and it's tuned,
  heard as a tone.
  Your own receiver hears a whole band at
  once, so there's scan, hold and skip -- and in sideband and Morse (USB,
  LSB, CW: 12 m, CB, 10 m, 6 m and the weak-signal end of 2 m have keys) it
  is one frequency tuned like a rig, with the same click, steps and zoom; an
  internet receiver is tuned where it is, through the one connection the
  radio holds to it.
  A restart -- an update, say -- comes back where your own receiver was
  tuned (not the band its station started on), with the reader that was
  on (Morse, FT8, PSK31, SSTV...) on again.

  ![The rig: a short-wave receiver's window on 40 m, with its waterfall and, under it, FT8 messages being read off the air; along the bottom the keys for calibrating it, noise reduction, the Morse, FT8, FT4, PSK31 and teleprinter readers, and where to listen](docs/rig.jpg)
- **What's this?** A key in a receiver's window that names what you're
  hearing: the radio listens to what it's playing for twelve seconds and
  says, in a sentence, what it most likely is and which key reads it --
  *"Morse, about 24 words a minute. It reads: “DL1BUG …”. The CW key reads
  it."*, *"The German weather service's teleprinter: 50 baud, the two
  tones 450 Hz apart."*, *"FT8, most likely: 8 signals of its width on
  FT8's frequency on 80 m."*, *"Speech, most likely: aviation weather
  read out by Shannon. If it sounds like a duck, it's the other sideband."* It
  goes by where the signal is (what's usually on that frequency), how it
  sounds, and what the radio's own readers make of it, and it always says
  how sure it is: read, likely, or a guess. Nothing but noise is said to
  be that, with whose part of the band it is. See
  `app/sleepradiopi/audio/identify.py`.
- **The mode keys.** Every reader's key in a receiver's window -- FT8,
  FT4, WSPR, PSK, RTTY, CW, SSTV, Fax, Hell -- works the same way: it
  takes the receiver to where that mode is used on the band it's on (the
  Morse end, the PSK frequency, the nearest weather fax station...), or
  leaves it where it is if you're already in that mode's part of the band,
  so a signal you've tuned to is read where it is.
- **Morse, read as text.** The *CW* key in a receiver's window has the radio
  read the Morse in what that receiver is playing: a paper tape of the dots
  and dashes with each letter under its own, and under it a log of what was
  read: a line an over with its time (UTC, as in every reader and every
  Heard list), pitch and speed, coloured by sender so
  the two sides of a contact read apart, callsigns picked out (click one to
  copy it) and a doubtful letter fainter. The log scrolls back, and *Copy*
  takes all of it. It reads **every Morse signal in what's heard**, up to
  four at once, each an over at a time, a second or so after the sender
  stops: in upper sideband that's a couple of kHz of band, a pile-up or
  two contacts side by side, and the rig's CW mode narrows the receiver
  to the one you're tuned to. Each line gives the signal's own frequency,
  and a **Heard** row keeps the callsigns read, the newest first, each
  with where it was: click one to go there. Only what's read well is said
  of the weaker ones, and on a Zero 2 W the reader follows fewer signals
  by itself when it can't keep up (never fewer than the strongest). The noise reduction (the *NR*
  key) is for your ears only: the reader takes the sound before it, and has
  a far narrower filter of its own.
  A tight filter round the tone and a best-fit reading of the timing (not a
  threshold) read a weak or shaky sender that a simple decoder loses; what
  doesn't stand up as Morse is left unsaid. See `app/sleepradiopi/audio/morse.py`.
- **WSPR.** The *WSPR* key beside FT8 and FT4 listens for the amateur
  bands' two-minute propagation beacons -- a watt or less, often a fifth of
  one -- and lists each one heard with its locator, how far away it is and
  the power it's sending: "200 mW, 1,408 km" says a good deal about the
  band. The decoder is K9AN and K1JT's wsprd, from WSJT-X (GPL), built into
  the image. See `app/sleepradiopi/audio/ft8.py`.
- **Pictures: SSTV and weather fax.** The *SSTV* key draws slow-scan
  television pictures in a receiver's window as they're sent, line by line
  (the amateur bands' picture mode: 14.230 MHz; the space station uses it
  too); *Fax* does the same for the weather services' charts -- isobars,
  fronts and coastlines from Hamburg and Northwood, round the clock. The
  last eight stay to look at and save, on the radio's card: they're still
  there after a restart. An SSTV picture that's already under way when
  you arrive is picked up from its line pulses (their spacing says which
  mode it is) and drawn from there down. *Clean* takes the speckle of a
  weak signal out of the picture shown. *Slide…*, for a chart begun by
  hand (its lines then start part of the way across): click where its
  left edge really is, and it's turned round to put it there, the lines
  still to come as well. *Hell* reads Hellschreiber, a teleprinter of
  1929 that sends text as a picture of itself: it's printed on a tape,
  twice over as the paper ones were, a strip at a time. The radio's own
  reader again, tried on a made-up test card in nine SSTV modes and on a
  real chart from Northwood on 4.610 MHz; the late start and Hellschreiber
  only on made-up signals so far. See `app/sleepradiopi/audio/sstv.py`
  and `pictures.py`.
- **PSK31 and RTTY, read as text.** The *PSK* and *RTTY* keys in a
  receiver's window read the two keyboard modes as they're typed. PSK31,
  PSK63 (the same at twice the speed) and QPSK31 (the four-phase kind,
  with error correction, either way up): every signal in what the
  receiver hears at once, a line each, each as what it is (the key
  goes to the band's PSK31 frequency, 14.070 MHz on 20 m). RTTY, the radio
  teleprinter: every pair of tones there, up to four at once, each at
  whatever speed and spacing it has -- an amateur contest at 45 baud with
  stations side by side, or the German weather service's shipping
  bulletins on 10.1008 MHz, which run all day. A callsign in what's read
  is picked out: click it to copy it. Both are
  the radio's own readers (no outside program), tried on signals off the
  air; neither says anything of noise or a plain whistle. See
  `app/sleepradiopi/audio/psk.py`, `rtty.py` and `keyboard.py`.
- **Where to listen.** *Modes…* in a receiver's window opens a table: a
  band a row, a mode a column (FT8, FT4, WSPR, PSK31, teleprinter, Morse, SSTV), each
  square a key that takes the receiver to that mode's place on that band
  and switches its reader on; and the German weather service's teleprinter
  broadcasts. *Survey* goes round them by itself -- a whole slot on each
  band's FT8 frequency, or everything -- and writes on the keys what was
  there: "24 · 3,174 km" is twenty-four stations, the farthest that far.
  A picture of which bands are open, in about five minutes. A receiver of
  your own is surveyed by the radio itself: it listens to the receiver
  directly, not through the speaker, so the page can be closed and nothing
  is heard unless the radio is playing that receiver. It can also go round
  by itself on the hour (every hour, or every 2, 3 or 6), whenever it isn't
  playing that receiver; the radio keeps what it finds, and each key then
  shows the band's last day as a row of small bars -- when it opened, when
  it was busiest. Under the survey's keys a line says when the **last
  survey** was and what it came to (how many places had something, the
  busiest, the farthest). Morse and amateur teleprinters have no one frequency, so
  for those the radio sweeps their part of each band (*Find Morse,
  teleprinters and PSK*, or as part of *Everything*): it watches the receiver's
  waterfall for what comes and goes, listens a few seconds to each such
  thing, and lets the reader for the mode be the judge. PSK31 is
  listened to straight through, from a kilohertz under its frequency to
  four over, and only a signal the PSK reader can read letters from
  counts (so FT8 next door doesn't). A key then says
  how many it found ("3 found") and goes to the strongest; pointing at it
  lists where each is, with a Morse signal's speed or what a PSK signal
  was saying. On 40 m one afternoon:
  four Morse contacts, at 15 to 29 words a minute.
- **How the bands are.** At the top of *Where to listen*, in plain words,
  from what the radio has itself heard: "20 m is good: open to Europe and
  North America, 16 stations, the farthest 5,516 km. 40 m is fair: open,
  but only round about. Nothing on 12 m and 10 m." It's made from the
  survey's count of FT8 stations on each band -- how many, how far, and
  which parts of the world they're in -- and from who's been heard in the
  last hour on the band you're listening to; it says when a band has
  opened or closed since the last look, and with the survey set to go by
  itself it keeps itself up to date. After a few days of that it also
  knows what's usual: the survey keeps a week of each band, and a band
  well up or down on the same hour of the days before says so ("Better
  than usual for this hour: about 6 on the last 3 days"), as do the bands
  all together. A second yardstick is the German weather service's
  teleprinters: always on, from near Hamburg, on a few frequencies from
  4.6 to 14.5 MHz, so how strong each is ("strong on 7.6 MHz, fair on 10.1
  MHz, not heard on 4.6 MHz") says how those parts of the short waves are
  carrying even when no amateurs are about; the survey by itself now
  listens to them too. Under it, what the sun is doing, from
  NOAA when there's internet: the solar flux, the K index, and any radio
  blackout or geomagnetic storm, each with what it means for the bands.
  Then N0NBH's forecast from hamqsl.com (good, fair or poor for 80-40,
  30-20, 17-15 and 12-10 m, today or tonight by the sun at the radio's
  locator, with any sporadic E on 6, 4 or 2 m in Europe), and AuroraWatch
  UK's alert (green, yellow, amber or red, credited and linked as they
  ask). What the radio has heard is how the bands are *here*, with this
  aerial; the forecast is for everyone, so the DJ says it only when
  nothing's been heard lately. **Alerts** (off until you choose them):
  the DJ says it in the next gap when AuroraWatch UK goes to amber or
  red, sporadic E opens, or NOAA reports a strong radio blackout or
  storm -- once, when it starts. With no internet these lines just aren't
  there. It's
  there when you ask for it and not otherwise: **Bands**, in the menu
  bar, shows it at a click (with a key to survey the bands now), and the
  DJ can say a short version between songs, like the news -- every hour,
  or every 2, 3 or 6 -- "The short wave bands. 20 metres is good, open to
  Europe and North America. 40 metres is fair, but only round about. The
  sun is middling and the earth's field is quiet." Off until you choose
  it, in that window. See `app/sleepradiopi/playback/conditions.py`.
- **The world outside.** A folder on the desktop with a tile for each
  thing the radio knows from outside -- the bands, the sun, the aurora,
  VHF openings -- each showing its live value on its face ("20 m",
  "K 2", "AMBER", "6 m Es") in green, amber or red, as a station's name
  shows on its tile. A red badge on the folder counts alerts you haven't
  seen; while an alert lasts, a pill in the menu bar says it ("Aurora:
  amber · possible tonight") and opens the folder. Nothing is ever said
  aloud from here: the DJ says it only as set in Band conditions, and
  only while the DJ is on. **Earthquakes**: one tile, the last 12 hours
  -- the world's largest (the US Geological Survey, 4.5 and over) on its
  face, and under it where that was, or a UK one (the British Geological
  Survey) if there's been one -- opening a window that lists both with
  how far each is from you. With Alerts on,
  the DJ says a fresh one once: 6.5 or more anywhere, 3 or more in the
  UK, or 2 or more within 100 km. **Warnings**: the Met Office's
  severe weather warnings for your region (worked out from the locator,
  or chosen) and the Environment Agency's flood alerts and warnings
  within 30 km (England only); with Alerts on, the DJ says a new amber or
  red warning or a flood warning. **My signal**: who has heard your
  callsign in the last day, from PSK Reporter -- how many, the farthest,
  and a list with distances, bands and reports. Every tile opens a window
  of its own: the sun's figures explained, the aurora's colours, which
  VHF bands are open; Band conditions has N0NBH's day and night table.
  **QRZ logbook**: type your logbook's API access key into its window
  (it's kept by the radio, never shown again, never in a backup file,
  sent only to QRZ) and the tile shows your QSO total, countries and
  latest contact; the window the figures and your recent QSOs. With
  Alerts on, the DJ says it when a new country goes in. Reading a
  logbook needs a QRZ Logbook subscription: without one, the window
  says what QRZ said. **Lightning**: strikes within 100 km of your
  locator, from Blitzortung.org's live feed of every strike in the world
  (off until you switch it on in its window; then the radio listens 30 seconds every 10 minutes, and all the time while
  a storm is near); the tile shows the nearest in the last hour. A real
  bell (a public-domain recording) rings on the radio when a storm first
  comes within 40 km and again within 10 km -- twice a storm at most, not
  in the quiet hours -- and with Alerts on, the DJ says where it is.
  Blitzortung's is a community network: not for protecting life or
  property, and its feed may change without notice. **Aircraft**: if you
  run a dump1090 or readsb receiver on your network, type its address
  (like `192.168.1.5:8080`) into the Aircraft window (the *Aircraft...*
  button in The world outside) and the tile shows how many aircraft it
  hears and the nearest; the window lists the nearest with distance,
  bearing, height, speed and heading. The tile is there only while the
  receiver answers, so a radio away from home (or the receiver switched
  off) just has no Aircraft tile, and nothing is written to the card.
  An aircraft squawking 7500, 7600 or 7700 is always shown. Every aircraft
  alert has the same three notification levels as the other alerts
  (Muted, Armed: playing, Armed: playing or paused, set in the Aircraft
  window or Notifications; nothing is said in the quiet hours), and all
  start Muted. An aircraft **low and close**
  (under 2,000 ft within 3 nm) and any on your **watch list** (callsigns
  starting so, like `RRR`; `#43C0A1` an address; `#43C000-43CFFF` a range;
  `mil` the UK and US military) turn the tile red, say what and where in it,
  ring it on the scope and badge the folder. So do these (each with its own
  Show switch in the window: one not shown is never said): one **heading for you** (on course to pass within
  2 nm in the next 8 minutes), one **circling** (within 5 nm of a spot for
  15 minutes: helicopters, survey flights), an **emergency descent**
  (over 4,000 ft/min, from high up), **long range** (heard beyond 250 nm),
  **night flights** (low and near in the quiet hours), **helicopters** and
  **heavy jets low** (for the aircraft that send their category), and a
  **busy sky** (twice the usual). The radio works out "usual" and "circling"
  from what it has seen since it started (nothing is kept on the card).
  **The scope** has four labelled distance rings in round numbers, and a map
  under them: the coast, the larger towns and the airfields (with their ICAO
  codes), drawn by the radio from public-domain data it carries itself
  (Natural Earth and OurAirports), in the same projection as the rings, so
  aircraft are exactly where the map says. Nothing is fetched from anyone, so
  it works with no internet; the *Map* switch under the scope hides it. The
  **range** buttons under the scope (Auto, 8, 20, 40, 80, 160, 320 nm) fix how
  far it shows, to keep to local traffic: the choice is kept in the radio's
  settings (it survives a restart and applies to every browser), and aircraft
  beyond it are neither drawn nor listed below (the caption counts them). An
  aircraft with an alert gets a flashing ring and a ▲ by its name, and is
  never hidden by the range: out of range, it sits on the rim with its distance.
  The **Flat / 3D** switch above the scope (kept by the browser) turns it into a
  3D view: the rings laid flat as the ground with the map on them, and each
  aircraft drawn as an outline pointing along its heading, at its height, on a
  stalk down to where it is over the ground, with a height scale at the aerial
  (every 10,000 ft) and a trail of where it has been in the last few minutes.
  Click an aircraft and it tows a banner with its callsign and height (click it
  again to take it off); one squawking an emergency always has one, and one
  with an alert has a ▲ banner to begin with (a click gives its details, which
  say what the alert is -- low and close, on your watch list, heading for you...;
  a second click takes the banner off). An alert that has ended stays at the
  top of the window for 10 minutes, dashed and marked *EARLIER* with its times
  and the aircraft's callsign, so one opened late still says which aircraft it
  was (kept in memory only). The colours are the scope's; the height is also the stalk and the
  label, never colour alone. Between pictures each aircraft glides on along its
  heading. Drag to turn it, the wheel to zoom; a click also gives its details.
  *Full screen* (beside *Reset view*, where the browser allows it) fills the
  screen with it, still updating; Esc comes back.
  The window updates itself while it's open (the radio asks the receiver about
  every 30 seconds).
  And if the receiver answers but has heard no aircraft at all for an hour,
  or its best range over the last hour is far below its usual, the
  "something's wrong" light says to check its aerial.
- **433 MHz.** If a receiver of yours runs the background service
  (`receiver/sleepradio_background.py`: it scans 433.92 MHz with `rtl_433`
  whenever nobody is using its dongle, and listens for radiosondes in the
  launch hours), type its address (like `192.168.50.4:8076`) into the 433 MHz
  window (the *433 MHz...* button in The world outside) and a tile shows how
  many devices -- thermometers, weather stations, doorbells -- it has heard in
  the last hour. The window says what the scan is doing in words (scanning, or
  paused because the VHF receiver is in use, or for radiosondes), draws a day of
  messages, and shows **everything each device says**: a card per device with its
  temperature and humidity (and battery, pressure, wind, rain...), a day of its
  temperature as a line, its signal and how long ago it was heard. A device you
  name in `known.json` on the receiver (the ID shown under it) comes first with
  your name; a car's tyre sensors are read but their ID is never shown, as it
  would follow the car about. The radio asks the receiver (it never sends),
  nothing is written to the card, and the history is in memory: it begins again
  when the radio does. Away from home there is simply no tile.
- **Ships.** If that receiver also runs the experiments
  (`receiver/experiments`) and is near the sea, a *Ships* tile and window show
  the ships it hears (AIS, which ships send so that others can see them): a
  chart round your aerial on the same built-in map, and a list. Each ship's
  shape says what it's doing -- a hull pointing the way it's going, a square
  moored, an anchor, a ring stopped -- and a click says what it is, how long,
  how fast and where it's bound. The receiver listens for 2 minutes in every 10,
  so each says how long ago it was heard, and one not heard for half an hour is
  drawn as an outline. For interest only: never for navigation or safety.
- **Satellites.** With the experiments' satellite roll-call, a *Satellites*
  tile and window show the next day's passes of ten satellites (amateur ones,
  the space station, two weather satellites) drawn across a circle of sky, the
  horizon at its edge and straight up in the middle, so you can see where to
  look or point an aerial. *Been* is the passes the receiver listened to, and
  whether each was heard; *Stations heard* is the radio amateurs whose FT4 or
  FT8 messages came through one, with their country and how far away, on a map.
- **Radiosondes.** The same service also listens for the weather balloons
  launched twice a day (about 11:15 and 23:15 UTC) on 400-406 MHz. With the
  receiver's address set (one address does both), a *Radiosondes* tile and window
  show each flight: height, climb or descent rate, how far and which way from
  your aerial, the temperature up there, and its track on the same built-in map as
  the Aircraft scope (solid line up, dashed after the burst, ✕ where it was last
  heard). The last few flights stay in the radio's memory (not the card; pin one
  to keep it over a restart, or Download it and Import it back later), with the
  last position as text and a link to open it on a map, for anyone who wants to
  find a sonde. Nothing is uploaded anywhere. Each flight's readings are kept
  over time too (a row every 5 s or so on the receiver; up to 600 per flight on
  the radio), and *The flight in 3D* draws the whole flight above the built-in
  map: drag to turn it, the wheel to zoom, a height stretch (×1, ×3, ×10), and a
  slider (or a click on the path, or Play) for the height, temperature,
  humidity, pressure, climb, drift and distance at any moment, with charts of
  temperature, humidity and pressure by height and the climb over time. Pinned
  and downloaded flights keep their readings. A bar at the top of the window
  (it stays there as you scroll) is a carousel of the flights, newest first: a
  card each with its height profile, highest point and state; click one, or ◀ ▶,
  to show it, and Pin or Delete the one shown.
  While a balloon is being heard, a *Sonde console* opens by itself (once per
  flight): live panels for the signal, height, climb, temperature, humidity and
  pressure, where to point your aerial (bearing and elevation), the drift, the
  ground track, a log of what has happened (burst, signal lost) and, on the way
  down, an estimate of when it lands.
- **Quiet hours (do not disturb).** In The DJ's window: from and until
  (23:00 to 06:00 to begin with), or off. No news, birthday wishes, alerts
  or lightning bell in them; music and programmes play as usual.
- **Receivers with names.** *Name…* in a receiver's window calls it what
  you like -- "Short wave", "VHF" -- in Receivers, on its window and
  wherever it's mentioned: two dongles on one computer are otherwise told
  apart only by their port numbers.
- **Calibrate.** A cheap dongle behind an upconverter is a few hundred Hz
  out on short wave, by a different amount on every band, and drifts as it
  warms. *Calibrate* in a short-wave receiver's window takes it round the
  broadcast bands, measures a dozen stations whose frequencies are known
  (they keep to a 5 kHz raster) and the German weather service's
  teleprinters, and sets the dongle's two corrections. Better still, with a
  KiwiSDR among your stations it compares FT8 heard on both at the same
  moment, band by band: the same station's message, a Hz or two apart or
  a hundred. The receiver itself
  now also allows for the steps its tuner chip moves in, which were up to
  140 Hz of that. On the author's: from 83 Hz out at 6 MHz to within a few
  Hz from 7 to 14 MHz, checked against someone else's receiver. A dongle
  goes on drifting, so the radio can do it by itself, a receiver at a time
  (the choice is in the key's own question): each night between 3 and 5,
  if the radio isn't playing that receiver, or while you listen -- half an
  hour after you switch to it, when it's warm, then every three hours
  (you hear it go round). What it found last is shown there too.
- **FT8 and FT4, read as text.** The *FT8* and *FT4* keys in a receiver's
  window take it to the mode's frequency on the band it's on and list every
  message heard, each time a slot ends (15 seconds for FT8, 7.5 for FT4):
  who's calling CQ, who's answering whom, how strong, and from which
  locator square. On a busy band that's twenty or so stations a slot, from
  a few hundred to several thousand miles away. Tell the radio its own
  locator and each line says how far the station is and which way; *Heard*
  lists who's been heard on the band, the farthest first, and *Map* draws
  their locator squares on a map of the world, the brighter the more
  lately heard. The radio keeps the list over a restart (written to the
  card a quarter of an hour apart at most). A message that names your own
  callsign (the one kept for the rooms) is picked out in amber. Morse and
  PSK31/RTTY have the same *Heard* and *Map* keys: the radio keeps one
  list of who's been heard for all of them, a station going on it from
  the call after "DE" once it has been read twice. The decoding is ft8_lib's
  (MIT), built into the image; receive only -- nothing is sent on the air.
  See `app/sleepradiopi/audio/ft8.py`.
- **Reporting what's heard.** PSK Reporter (pskreporter.info) and WSPRnet
  (wsprnet.org) collect who heard whom from receivers all over the world
  and map it. The *Report* key, in every reader's panel and in Settings ->
  This radio -> *Your station* (with your callsign and locator), sends them
  what the radio reads: FT8, FT4, PSK, RTTY and Morse to PSK Reporter (a
  PSK, RTTY or Morse station once its call has been read twice), WSPR
  beacons to WSPRnet, as heard by your callsign at your locator. Those are public websites and both appear
  on their maps, so it is off until you switch it on (it asks first), and
  it needs both set. Only a receiver of your own is reported -- one where
  your locator says it is -- never one on the internet. It keeps to the
  websites' pace: a report every five minutes or so, a station on a band
  no more than once in half an hour. See `app/sleepradiopi/audio/report.py`.
- **Rooms: radio amateurs' digital voice.** Yaesu "System Fusion" radios
  talk across the internet through reflectors -- rooms like CQ-UK or America
  Link, the network a Pi-Star hotspot uses, with many of Yaesu's WIRES-X
  rooms bridged onto it or onto its sister FCS network. *Find a room* on the
  desktop searches the public registers of both; a room plays like any station, with the callsign of
  whoever is speaking as what's playing, and stays tuned through the long
  quiet between overs -- or *monitor* it, and it comes over whatever else
  is playing when someone speaks. It only ever listens, and joins under your own
  callsign, which you give it once (rooms are for licensed amateurs, and
  show who is connected). **Hearing a room needs a voice decoder that is
  not part of Sleep Radio**: see [Rooms and the voice decoder](#rooms-and-the-voice-decoder).
- **Offline is normal.** Without the internet it keeps playing and talking;
  it only leaves out what needs the right time (time checks, news, birthday
  wishes) until the clock is known, from the internet or an optional
  real-time clock module.
- **Pull the plug any time.** The system and the music are read-only, logs
  live in RAM, and settings are written atomically, so a power cut can't
  corrupt anything.
- **A radio with no Wi-Fi at all.** Some radios live where there is no
  network (a care home, a shed, a caravan) and just play. Set one up as
  usual, then tell it so: Settings → Wi-Fi → **Without Wi-Fi** → *Turn the
  Wi-Fi off for good* (or, on a new radio's set-up page on a phone, *This
  radio will never have Wi-Fi*). From then on it starts with the Wi-Fi off:
  no network of its own for passers-by to find, nothing tried, and nothing
  said about Wi-Fi when it's switched on. *Try it for 10 minutes* turns
  the Wi-Fi off and back on by itself, to see that all is well first.
  **To get back in** (to change something, add music, or update it): **hold
  the knob down and, still holding it, turn it 5 clicks right, 5 left,
  then 5 right again** — a tick after each way (start turning within 3
  seconds, or the 3-second hold does its usual thing first), and at the end
  a rising tune and "Turning the Wi-Fi on". The Wi-Fi
  comes back on **for good**, and once the radio's own network is up (about
  10 seconds) it says how to join (the service menu's **2** does the same). Nothing is
  forgotten, and from then on it's an ordinary Wi-Fi radio: a network
  joined from its page is kept. When you've finished, turn *Without Wi-Fi*
  on again on the page. A radio can also be let in from a PC: an empty file called `wifi-on.txt` on the card's first
  partition keeps the Wi-Fi on for as long as it's there. Do put the DJ's voice on first: fetching it needs
  the internet once. The time comes from the radio's clock chip, if it has
  one; without one, an offline radio doesn't say the time.
- **A fixed address.** A router with no room left to reserve an address
  hands the radio a new one now and then. Settings → Wi-Fi → **Fixed
  address** gives it its own on your home network: *Use what it has now*
  fills in the gateway and DNS, then change the address to one **outside
  the router's own (DHCP) range**. The radio still joins with an automatic
  address and then moves, but only if nothing else answers for the fixed one,
  and it keeps it only if the router answers from there. Otherwise it stays
  automatic and the page says why. Other places and networks always get an
  automatic address, and the setting is never synced to another radio. A
  settings reset puts it back to automatic.
- **Updates from the web page.** Settings → Updates checks for a new release
  on GitHub and installs it into a spare system slot while the music plays;
  the radio restarts, and the DJ says it's been updated. If a new version
  doesn't come on air within 5 minutes, the radio goes back to the old one
  by itself (and says so). **A radio with no internet** takes the same
  update from a file: fetch `sleepradio-VERSION.update` from the
  [releases page](https://github.com/dylan7474/SleepRadioPi-OS/releases) on
  a phone or computer, join the radio's own network, and send it with
  Settings → Updates → *Send an update file*. It's checked and installed
  the same way, with the same way back.

### Radios together

- **Other radios** — radios on the same network find each other and can be
  paired; paired radios keep everything they can share the same, both ways
  -- settings, stations, themes and their jingles, voice packs, playlists, programmes (each
  radio decides if one starts by itself), messages, birthdays, podcasts, the
  DJ's own lines, Wi-Fi networks -- while each keeps its
  own hardware set-up, buttons and volume. **Music, On demand, audiobooks and
  ebooks** can be shared too, each ticked under *Share* for a paired radio
  (set on both radios at once): each gets what the other has, a file deleted
  on either goes from both, the same track as a FLAC on one and an MP3 on the
  other ends as the MP3 on both, nothing is copied that won't fit, and the
  copying waits while a radio plays. A sync compares fingerprints first and
  sends only what differs, so the sound isn't interrupted, and a change to a
  music list waits until neither radio is playing (two hours at most). Each thing is ticked to share or not, for
  each paired radio (the settings in four groups), and syncing can be paused;
  where each book and podcast was left can be shared too, so one picks up
  where the other stopped.
  The window shows, for each paired radio,
  how many of each thing both radios have, whether they're the same, and a
  progress bar while a sync or a copy runs. See the [app README](app/README.md)
  for how it merges.

## Build one

You need a Raspberry Pi Zero 2 W, a HiFiBerry MiniAmp, one or two small
speakers (4–8 Ω), a rotary encoder with a push switch (a KY-040 module is
easiest), a 5 V 2.5 A micro-USB supply and a microSD card; a DS3231 clock
module and four 16 mm momentary push buttons (the presets) are optional. The case is in [`hardware/case/`](hardware/case/).

![Wiring diagram: the Pi's header, the MiniAmp, the rotary encoder, the optional RTC, speakers and power](hardware/wiring/wiring.svg)

| From | To the Pi's header |
|---|---|
| MiniAmp | plugged onto all 40 pins (or wired: 5 V → 2 and 4, GND → 6 and 39, BCLK → 12, LRCLK → 35, DIN → 40) |
| Encoder CLK / DT / SW | pins 11 / 13 / 15 (GPIO17 / 27 / 22) |
| Encoder GND | pin 25 (any GND pin) |
| Encoder + (KY-040 only) | pin 17 (3.3 V — **never 5 V**) |
| RTC VCC / SDA / SCL / GND (optional) | pins 1 / 3 / 5 / 9 (3.3 V only) |
| Preset buttons 1 / 2 / 3 / 4 (optional) | pins 29 / 31 / 36 / 24 (GPIO5 / 6 / 16 / 8); each button's other leg to GND (pin 30, 34, 39, or 25 next to button 4's). Not GPIO26 (pin 37): that's the MiniAmp's shutdown line |
| Speakers | the MiniAmp's terminal: left + and −, right + and − |

The knob and RTC pins are under the MiniAmp. Either solder their wires to
the underside of the Pi's header, or use a 1-to-2 GPIO splitter. This build
uses a GeeekPi 1-to-2 40-pin GPIO Edge Adapter Board, from Amazon: the MiniAmp
goes on one of its headers, and the knob and RTC wire to the other. A
stacking header between the Pi and the MiniAmp works too. Then [put the software on a card](#put-it-on-a-card).

**Testing the knob:** with the radio playing, turn the knob — the volume on
the web page moves with it (if it goes the wrong way, swap CLK and DT);
press and let go — it pauses, and again — it plays; hold it for 3 seconds —
it beeps and reads out its network address.

**Tuning the speakers:** on the radio's page, from a phone, Settings →
Speakers → **Tune speakers…**. The radio plays bursts of hiss, and the
[spectrum analyser](https://dylan7474.github.io/SleepRadioPi-OS/) opens and listens to them through the
phone's mic. It suggests an EQ setting (it sets the ten bands) and a low cut, and
**Apply on the radio** brings them back to the radio's page, ready to
**Apply**, with **Undo** to compare by ear (details in
[the app's README](app/README.md#tuning-the-speakers)).

## Put it on a card

You need a microSD card (16 GB or more, depending on your music) and any
computer: Windows, Mac or Linux. Nothing here needs a command line.

1. **Download** `sdcard.img.xz` from the
   [latest release](https://github.com/dylan7474/SleepRadioPi-OS/releases/latest).
2. **Flash it** with [Raspberry Pi Imager](https://www.raspberrypi.com/software/):
   - Device: Raspberry Pi Zero 2 W (a Pi 3 Model B or B+ starts from the
     same image, from v1.9.7).
   - OS: *Use custom*, then pick the downloaded `sdcard.img.xz`. You don't need
     to unpack it.
   - Storage: your card.
   - When it offers OS customisation, choose **No**. Those settings (Wi-Fi,
     user name) are for Raspberry Pi OS: this radio doesn't read them, and
     your Wi-Fi goes in at step 5.

   [balenaEtcher](https://etcher.balena.io/) works just as well. On Linux you
   can also use
   `xz -dc sdcard.img.xz | sudo dd of=/dev/sdX bs=4M conv=fsync status=progress`.
3. **Optional, before you eject the card:** the boot partition (FAT, readable
   on any computer) can hold two files:
   - `wpa_supplicant.conf`: your Wi-Fi, so you can skip step 5. Copy
     [the example](board/sleepradiopi/wpa_supplicant.conf.example) and fill in
     your network's name and password.
   - `authorized_keys`: your ssh public key(s), one per line, if you want to
     log in (see [Using the Pi](#using-the-pi)).
4. **Put the card in the Pi and power on.** The first start takes a minute or
   two longer than later ones: the radio makes room for your music in the
   rest of the card and restarts itself once while it does (see
   [Card layout](#card-layout)). Leave it plugged in.
5. **Connect it to your Wi-Fi.** With no network it knows, the radio makes its
   own within half a minute of starting, plays two rising pairs of notes
   and says how to join it (in a plain voice: the DJ's comes later):
   **SleepRadio-Setup**, password **sleepradio**. Join it on your phone or
   computer and open **http://192.168.4.1**: a phone usually offers to, but a
   computer may show a page that never loads instead (its own check for
   internet), so type the address yourself, with `http://` in front. Pick
   your Wi-Fi from the list and type its password. Two pips mean it's
   joining; three rising notes mean it's on, and it says its address. Two
   falling notes mean it couldn't: its own network comes back within a
   minute, so join that again and check the password. The Zero 2 W and the
   Pi 3 Model B only do 2.4 GHz Wi-Fi; a Pi 3 can use a network cable
   instead and skip this step.
6. **The first time it's online**, it downloads the standard DJ voice (67 MB,
   a few minutes). Open **http://sleepradiopi.local** to control it, or hold
   the knob down and turn it right, left, then right again (5 clicks each
   way) and it reads out its address.
7. **Add your music**, from the same computer, on the radio's page: open
   **Music** and use *Upload…*, *Upload a folder…* (an album, or an artist's
   folder of albums), or ***Sync a folder…*** -- choose your whole music
   folder and the radio is brought up to date with it, now and whenever you
   do it again. Folders of albums are fine; jingles go in a station's
   folder in **Jingles**, with *Upload…*. Over a Zero's Wi-Fi a big library
   takes hours the first time (leave the page open); after that only
   what's new is sent.

**One speaker or two:** a new radio takes it that it has two. For one, open
Settings → Speakers and choose mono.

**A quicker way for a big library, with a Linux PC and a card reader:**
`scripts/provision-media.sh` copies the music straight onto the card, in
minutes where Wi-Fi takes hours. With the card in the reader and not
mounted (`/dev/sdX` is the card):

```sh
git clone https://github.com/dylan7474/SleepRadioPi-OS
cd SleepRadioPi-OS
sudo scripts/provision-media.sh /dev/sdX --music ~/Music --stereo   # or --mono
```

It can be run on a freshly flashed card, before step 4 (it adds the music
partition itself, and the radio then leaves the card as it finds it), or
on one the radio has already set up; run it again later to sync changes.
`--jingles <folder>` adds station jingles (mp3). Details are in
[Building](#building).

Later versions install from the web page (Settings → Updates), and your
music and settings stay put.

## The appliance image

- **Pull the plug at any time.** Boot, root (squashfs) and the media library
  are read-only; logs and runtime state live in RAM. The only thing written
  is a small data partition, and only by atomic replace.
- **Fast boot, more free RAM.** No desktop, no systemd, no services you don't
  need: BusyBox init, eudev, Wi-Fi, mDNS, ssh, and the station; plus 256 MB
  of compressed swap in RAM (zram), so the neural voice has room to work
  without starving the music.
- **No click at a restart.** Shut down or restarted (an update, the Power
  button), the amp is muted first while its sound card still runs, then the
  radio stops (`amp-quiet`, first of init's shutdown steps; the station does
  the same when it alone is stopped).
- **Looks after itself.** If the sound card ever refuses to open, the radio
  restarts itself after 2 minutes (at most once an hour) rather than sitting
  there silent; a broken update undoes itself; a Wi-Fi drop is reconnected
  quietly.
- **The radio software** is plain Python (sherpa-onnx for the voice, ffmpeg
  for audio, numpy for the EQ) in [`app/`](app/), with its own README (the
  settings, the web page's API, how it's put together) and tests.
  `package/sleepradiopi` installs it into the image from there.

## Another sound board: HiFiBerry Digi2 Pro

The image is made for the MiniAmp. It also works with a **HiFiBerry Digi2 Pro**,
which has no amplifier: optical and coax S/PDIF, for a hi-fi amp, active
speakers or a DAC with a digital input. Tried on a Zero 2 W
with the coax output; the optical one not yet. (If the Wi-Fi is weak with the board on
top of the Pi, turn the radio over: the aerial is under it.)

`scripts/board-image.sh digi2pro` makes its card image from the one `make`
built, in `output/images-digi2pro/`. Only `config.txt` differs, so everything
else on this page applies (a Zero 2 W or a Pi 3). Flash it with
`sudo IMAGES=output/images-digi2pro scripts/flash.sh /dev/sdX --full`.

- **Preset buttons 1 and 2 are on GPIO16 (pin 36) and GPIO26 (pin 37)**: the
  board uses GPIO5 and 6 for its clocks. The knob, the other buttons and the
  RTC are where they always are.
- Leave `amp_mute_gpio` at 0: there's no amp to mute. If your amp or DAC cuts
  off the first moment of sound after a pause, set `amp_keep_awake` to true:
  the radio then plays silence while paused, so the digital signal never stops.
- Updates keep the board: the radio's own `config.txt` says which it has, and a
  release's is changed to match (`app/sleepradiopi/config/soundboard.py`).

## Building

Needs about 15 GB of disk space. The first build takes an hour or more; later
builds reuse `dl/` and ccache.

```sh
git clone --recurse-submodules <this repo>
cd SleepRadioPi-OS
cp board/sleepradiopi/wpa_supplicant.conf.example local/wpa_supplicant.conf
$EDITOR local/wpa_supplicant.conf     # your Wi-Fi network (optional)
cp ~/.ssh/id_ed25519.pub local/authorized_keys   # who can ssh in (optional)
make
```

The image is `output/images/sdcard.img`. With the card in the PC's reader:

```sh
sudo scripts/flash.sh /dev/mmcblk0          # new card: the whole image
sudo scripts/provision-media.sh /dev/mmcblk0 \
    --music ~/Music/SleepRadioMusic --voices ~/voices \
    --jingles ~/Music/SleepRadioJingles --mono    # or --stereo
```

`provision-media.sh` adds the media partition (filling the card) on its first
run and syncs the folders on later runs; it also writes a starter config to
`/data` that points at `/media`. `--voices` is a folder of voice packs, one
per subfolder (`stock/`, `personal/`: `model.onnx`, `tokens.txt`,
`espeak-ng-data/`). The 70s DJ hooks come with the app; `--hooks FILE` puts
your own list on `/media` instead. `--mono` (one speaker, or two playing the
same) or `--stereo` picks the model; a new config defaults to stereo.

After a rebuild, the same `flash.sh` command on a provisioned card rewrites
only boot and root, keeping `/data` and `/media`; `--full` wipes the card.

### Changing the radio software

The code is in `app/`. Run its tests on the PC (`cd app`, then as in
[`app/README.md`](app/README.md#running-it)), rebuild just the app into the
image, and update the Pi:

```sh
make sleepradiopi-dirclean && make && scripts/update.sh
```

### Releases, and updating from the web page

`scripts/release.sh 1.2.0 --notes "What's new."` builds the image with that
version in it and publishes a GitHub release (tag `v1.2.0`) with the system
image, `config.txt` and a `manifest.json` of sizes and SHA-256s (and the
kernel's). `--sdcard` also attaches the whole card image for new builds;
`--local` builds the files without tagging or publishing, to test an update
from a local web server (set `"update_source": "http://<PC>:8765/manifest.json"`
in the radio's config).

A radio updates itself from its page (Settings → Updates): the station asks
the root helper `update-watch` (`app/sleepradiopi/updater.py`), which
refuses a kernel change, streams the image into the spare root slot,
checks it against the SHA-256 (and reads it back from the card), updates
`config.txt` if needed, switches `cmdline.txt` and reboots. The station
confirms the update once music plays (on a radio that was paused for the
update: played unheard, and it stays paused); if it hasn't within 5 minutes,
`S98update-watchdog` switches back to the old slot and reboots. Logs:
`grep update /var/log/messages`. An update sent as a file (the release's
`sleepradio-VERSION.update`: a plain tar of `manifest.json`, the image and
`config.txt`) is kept in `/data/radio/.update/bundle.update` and goes down
the same road, read from the file instead of fetched. It isn't signed: it
is as trusted as whoever can use the radio's page, so set the page's
password on a radio others can reach.

### Updating over Wi-Fi from the PC

```sh
make && scripts/update.sh
```

Writes the new root to the slot the Pi isn't running from (p2 or p3),
verifies it, updates `config.txt` if it changed, switches `cmdline.txt` to
it and reboots, then waits for the station (about 2 minutes). The previous root stays in the other slot. If the
Pi doesn't come back, put the card in the PC and set `root=` in
`cmdline.txt` on the boot partition back to the other slot. Kernel changes
can't be done this way (the kernel is on the shared boot partition): the
script refuses, and you use `flash.sh`.

### Rooms and the voice decoder

A room's speech is not ordinary audio. A Fusion radio squeezes a voice into
a few thousand bits a second with a codec called AMBE+2, and that is what a
room passes round. To hear it, something has to turn those bits back into
sound.

AMBE+2 belongs to a company (Digital Voice Systems, Inc.) and is patented.
Radio makers pay to use it. There is an open implementation, **mbelib**,
that decodes it well -- but its own authors attach a notice saying that
using it may be covered by patents, and that it's for you to check. People
disagree about which of those patents are still in force, and it varies by
country. This project can't settle that for you, so it takes the careful
line:

- **Sleep Radio contains no AMBE decoder.** Not in this repository, not in
  the image, not in any release. What's here is only the part that joins a
  room, reads who is talking, and unpacks the voice bits.
- **Without a decoder a room still works, silently**: you see who is
  talking and who was heard last. *Find a room* says plainly whether a
  decoder is on the radio.
- **Adding the decoder is a step you take yourself**, knowingly, on your
  own radio:

  ```sh
  make                                             # (once: it needs the image's toolchain)
  scripts/build-voice-decoder.sh sleepradiopi-os   # fetch mbelib, build it, put it on the radio
  ```

  The script fetches mbelib from its own home on GitHub (a fixed version),
  shows you its patent notice, builds it for the radio, and copies one
  file to the radio's data partition: `/data/radio/decoders/libmbe.so`.
  That partition is yours -- updates never touch it and release images never
  contain it -- so the decoder stays through updates, and deleting the file
  takes it away again. A factory reset leaves the file where it is (it
  clears the settings, your callsign among them).

If you'd rather not rely on software for this at all, the fully licensed
route is a hardware decoder (a DVSI USB stick); Sleep Radio doesn't support
one yet.

### Going back to the previous version

The card holds two copies of the system, in partitions 2 and 3. The radio
runs one, and each update goes into the other, so the version you had before
is still on the card. If a new version doesn't come on air within 5 minutes,
the radio goes back by itself. To go back by choice, change which one it
boots. That's one word in `cmdline.txt` on the boot partition:

```
root=/dev/mmcblk0p3 rootfstype=squashfs ro rootwait ...
```

- **On a PC:** put the card in, open `cmdline.txt` on the boot partition (FAT,
  readable on any computer), change `mmcblk0p3` to `mmcblk0p2` or the other
  way round, and save. Keep it all on one line and change nothing else.
- **Over ssh:** `grep -o 'root=[^ ]*' /proc/cmdline` shows the running one.
  To go to the other one (here, from p3 to p2):

  ```sh
  mount -o remount,rw /boot
  sed -i 's#root=/dev/mmcblk0p3#root=/dev/mmcblk0p2#' /boot/cmdline.txt
  sync; mount -o remount,ro /boot; reboot
  ```

Good to know:

- **A new card has only one version.** Partition 3 stays empty until the first
  update, so there's nothing to go back to. Booting an empty slot just leaves
  the LED steady; set it back on a PC.
- **Only one earlier version is kept.** The next update overwrites the slot
  you're not running.
- **Settings, music and voices are shared** by both versions (they're on
  `/data` and `/media`), and so are the kernel and boot files (updates
  never change the kernel).
- After going back, Settings → Updates offers the newer version again.

`local/` is git-ignored. Its `wpa_supplicant.conf` and `authorized_keys` go
on the boot partition of the cards you build, but never into a release
(`scripts/release.sh` builds without them and checks). The system itself
holds no keys. Each radio makes its own ssh host key on its first boot, in
`/data/ssh`, and adds any `authorized_keys` from the boot partition to
`/data/ssh/authorized_keys` (`S49sshkeys`). After a new card, or on first
moving to 1.0.4, your ssh client will warn that the host key has changed:
`ssh-keygen -R sleepradiopi.local` clears it.

Every radio starts as `sleepradiopi` on the network. Name one on its page
(Settings → This radio) and that becomes its network name too: "Carisbrooke"
is http://carisbrooke.local, "Dad's Radio" http://dads-radio.local. So with
several radios in the house, name each, one at a time as you set them up.
The station keeps the name in `/data/radio/hostname`; root's `radio-hostname`
sets it at start-up (`S01hostname`) and when it changes. Give
`scripts/update.sh` the radio's name or address.

Other targets are passed through to Buildroot: `make menuconfig`,
`make savedefconfig`, `make linux-menuconfig`, `make <pkg>-rebuild`, ...

## Using the Pi

- `ssh root@sleepradiopi.local`: key only, and only with an
  `authorized_keys` file on the boot partition (one public key per line;
  it's added to `/data/ssh/authorized_keys` at the next boot). Without one,
  ssh stays closed.
- Green ACT LED: flickers while booting; a **heartbeat** while the station
  starts; **3 slow pulses** once it's playing, then dark. Wi-Fi isn't shown:
  offline is normal. A heartbeat that never ends means the station isn't
  starting (see the logs); a steady light means the kernel didn't start or
  mount the root.
- Wi-Fi driver options: `/etc/modprobe.d/brcmfmac.conf`, the same line Raspberry
  Pi OS ships. The Zero 2 W comes with one of two Wi-Fi chips (`dmesg | grep
  brcmfmac` says `BCM43430/1` or `BCM43430/2`, both on a "Rev 1.0" board), and
  without it the second joined the network but then sent nothing, so it never
  got an address (fixed in v1.9.106).
- Wi-Fi: `wpa_supplicant.conf` on the boot partition (FAT, readable on
  any PC), plus any networks added on the web page (`/data/radio/wifi.json`,
  kept as WPA keys, not passwords). The manager (`sleepradiopi/wifi.py`,
  started by `S35wifi`, logs tagged `wifi`) joins a saved network and, without
  one, keeps reconnecting (`wpa_cli reassociate` every 30 s, backing off to
  2 min, and a full Wi-Fi restart every 10 min). The hotspot (hostapd +
  dnsmasq, 192.168.4.1) only runs when asked for, or with no network set up at
  all. `"offline": true` in `wifi.json` (the page's *Without Wi-Fi*) leaves
  the Wi-Fi down from start-up (`ip link set wlan0 down`; the log says
  `wifi: off`); the knob held and turned right, left, right (or the service menu's 2) sets it back
  to `false` and asks for the hotspot, and `/boot/wifi-on.txt` overrides the
  setting. If the manager can't run, `S35wifi` joins the card's network directly
  after 20 s. `"static"` in `wifi.json` (the page's *Fixed address*: one SSID,
  address/prefix, gateway, DNS) is applied once that network is joined:
  `arping -D` first, then udhcpc is stopped, the address and default route set,
  `/etc/resolv.conf` written and the udhcpc hooks run (ntpd); if the gateway
  doesn't answer (`arping`) it flushes and restarts udhcpc. The log says
  `wifi: on the fixed address …` or `wifi: the fixed address … isn't used: …`;
  STATUS carries `"static": {"state": "on" | "failed" | "elsewhere"}`.
- Serial console: GPIO14/15, 115200 baud (Bluetooth is disabled so the full
  UART is used).
- Logs: `/var/log/messages` (in RAM, lost at power-off).
- Radio dropouts leave a trace: when an internet station's sound runs dry and comes back the log says
  `radio: <station>: stalled for N s (slowest segment …, last …; Wi-Fi … dBm); stall K`, and a segment that took
  more than half its length to arrive says `radio: slow segment: …`. Both are `grep stalled` / `grep slow`.
- The station starts at boot as user `radio` and is restarted if it exits.
  Settings: `/data/radio/.config/sleepradiopi/config.json`; logs:
  `grep sleepradiopi /var/log/messages`; restart: `pkill -f sleepradiopi.main`;
  keep it off: `touch /data/radio/station.off`.
- It plays through the MiniAmp from power-up (`speaker_enabled`). The knob:
  turn for volume (remembered), press to pause; **hold it 3 s** and the radio
  beeps and reads out its IP address (or says it isn't connected), for
  finding the web page away from home.
- **The web page** (http://sleepradiopi.local/) is the control panel
  (the Radio, Find and Settings tabs):
  volume, stereo/mono, a 3-band EQ and low cut, a sleep timer that fades the
  speakers, the DJ (voice, how often it talks, hooks, jingles, news, speaking speeds), **play next** (search the library and queue songs; the DJ
  introduces them), artist radio ("Beatles Radio") and your own lists of
  artists ("Friday List"), birthdays the DJ wishes on the day, test sounds (sweeps,
  pink noise, left/right (spoken) and phase checks), a virtual knob, skip, save/load
  settings and restart or shut down (see *What it does*, above). Everything on it is a
  small JSON API too, e.g. `wget -qO- http://127.0.0.1/api/status` over
  ssh.
- **Web password** (optional, off by default): set it on the page under
  Settings → Password. Forgotten it? `sleepradio-password clear` on the Pi
  (or `scripts/web-password.sh clear` from the PC) opens the page again at
  once; `set` chooses a new one. The radio itself never needs it.
- **Remote access** (off by default; Settings → Remote access): the page from
  anywhere, through a Cloudflare Tunnel, for a radio on a network you can't
  reach (family, a care home). Make a tunnel in Cloudflare Zero Trust, point
  its public hostname at `http://localhost:80`, put an Access policy in front
  so only you get in (one wildcard Access application for the domain covers every radio), and paste the tunnel token into the page: the token alone, or any command or text that holds it. The page lists these steps itself. The token is
  kept in `/data/cloudflared/token` (mode 600; never shown again, never in a
  settings backup) and the switch is the file `/data/cloudflared/enabled`.
  `remote-access-watch` (root, from inittab) then runs `cloudflared`, as user
  `radio`, niced below the music with a small memory limit, once NTP has set
  the clock (the certificates are checked against it) and the radio has been up
  two minutes. It only makes one outgoing connection; nothing is opened on the
  network. With no network it isn't started and the radio plays as always.
  Requests that come through the tunnel still need the web password if one is
  set (Cloudflare's headers mark them as not the radio itself).
- **Shut down** from the web page (http://sleepradiopi.local/, bottom of
  the page): the station creates `/run/sleepradiopi/poweroff`, and
  `power-request-watch` (root, from inittab) runs `poweroff`, which saves the
  clock and unmounts `/data` as usual. Unplug after about 20 seconds; plug
  it back in to turn it on.
- Mono or stereo (`speaker_mono`; only the speaker, the web stream stays
  stereo): the **Speakers** buttons on the web page switch it at once and
  save it. `scripts/speaker-mode.sh mono|stereo` from the PC does the same
  but restarts the station; with no argument it shows the current mode.
- Speaker EQ (`speaker_eq`, ten bands, ±12 dB) and low cut
  (`speaker_highpass_hz`): the **Speaker EQ** card on the web page. The
  MiniAmp has no EQ, so the app does it in software; it's heard at once and
  saved on `/data`. With the case's bass port back panel, set the low cut
  to 140 Hz.
- **Save / Load settings** on the web page: a JSON copy of the settings and
  volume on your computer or phone, to load back after re-flashing the card
  or onto another radio (each radio keeps its own folders, port and pins).
  If a loaded setting needs it, the station restarts itself (init respawns
  it; `SLEEPRADIOPI_SUPERVISED=1` in `sleepradiopi-station` allows this).
- **Offline is normal.** The station only says the time and schedules news
  once the clock can be trusted (`/run/time-synced`): either NTP has set it
  since power-on, or an **RTC** answered at boot with a sensible time (read
  as its second ticks over, so the clock starts within a few hundredths; its
  oscillator hasn't stopped since it was last set, and it's no earlier than
  the image build or the last saved time; `S12rtc`, logged as `rtc` in
  `/var/log/messages`). A DS3231 flags a stopped oscillator -- a flat or
  missing battery -- but the kernel reads its time all the same, so
  `rtc-stopped` asks the chip itself: a clock that stopped isn't trusted
  until NTP sets it again, which also clears the flag (`clock-save`). Until
  then it says no times, greets with "Hello" and skips news. Without an RTC
  the clock is still restored from `/data/clock` at boot, but that can be
  hours out. When Wi-Fi comes up, a udhcpc hook restarts ntpd so the clock
  is set within seconds, and every NTP update (on sync, then every 11
  minutes) is written to the RTC as the second ticks over (`rtc-sync set`;
  `hwclock -w` alone leaves it up to a second behind). To test offline:
  `touch /data/wifi-off-once; reboot` (Wi-Fi off for 5 minutes).
- **How well the RTC keeps time is written down.** Setting the RTC from the
  internet time wipes the evidence, so just before it does, `clock-save`
  notes how far out the RTC was -- at the first sync after power-on, and
  after any 3 hours without one -- in `/data/clock.log` (the last 200 lines;
  also logged as `rtc`): `the RTC was 0.41 s slow after 6 d 2 h 10 min
  without the internet time (the radio's own clock: 0.39 s slow)`, with a
  warning past a minute. Both clocks are read as their seconds tick over
  (`rtc-sync diff`), so the figure is good to a few hundredths of a second.
- **Off Wi-Fi for good, the clock follows the RTC.** While the radio is on,
  the Pi's own crystal keeps the time and wanders by seconds a day; the RTC
  is only read at boot. So with no internet time for 3 hours, `rtc-sync`
  (started by `S12rtc`, once a day) sets the clock from the RTC again, notes
  the wander in `/data/clock.log` (`clock re-read from the RTC: the radio's
  own clock had gone 2.31 s fast`) and saves the time to `/data/clock`. It
  leaves both alone if the RTC has stopped or the two are more than 10
  minutes apart.
- **An update restarts the station, and it plays at start-up.** To update a
  paused radio without it starting to play: `POST /api/speaker
  {"volume": 0}`, wait 4 s (the volume is saved), run `update.sh`, then as
  soon as the page answers `{"pause": true}` and put the volume back.
- `media-rw` / `media-rw off`: make `/media` writable for a quick change over
  ssh (a card reader is much faster for anything big).

## Hardware and wiring

| Part | Notes |
|---|---|
| Raspberry Pi Zero 2 W | With a full 2×20 header soldered on. |
| HiFiBerry MiniAmp | 2 × 3 W class-D amp, a pHAT on the 40-pin header, powered from the Pi's 5 V. No volume control of its own: the radio does it in software. |
| Two speakers | 4–8 Ω; the case takes two 40 mm Gikfun EK1794. One speaker works too (set mono). |
| Rotary encoder with push switch | Volume, pause, and the long press. A bare encoder or a KY-040-style module. |
| DS3231 RTC module (optional) | Keeps the time with no network. |
| 40-pin GPIO splitter (optional) | Reaches the knob and RTC pins under the MiniAmp without soldering to the header. This build uses a GeeekPi 1-to-2 40-pin GPIO Edge Adapter Board (from Amazon; it fits the Zero 2 W too). |
| 5 V supply, 2.5 A or more | The amp draws from the Pi's 5 V. |

The wiring diagram is under [*Build one*](#build-one), above. (It's drawn by
`hardware/wiring/make_wiring.py`; keep it in step with
`board/sleepradiopi/config.txt` if a pin ever changes.)

The MiniAmp covers the pins the knob and RTC need, so either solder their
wires to the underside of the Pi's header, or use a GPIO splitter (see the
parts list) or a stacking header between the Pi and the amp.

| Use | GPIO | Header pin |
|---|---|---|
| MiniAmp I2S | 18, 19, 21 | 12, 35, 40 (+ 5 V on 2/4, GND 6) |
| Encoder A / B / switch | 17 / 27 / 22 | 11 / 13 / 15 (GND: any, e.g. 25) |
| RTC SDA / SCL | 2 / 3 | 3 / 5 (3.3 V on 1, GND 9) |
| Preset buttons 1–4 | 5 / 6 / 16 / 8 | 29 / 31 / 36 / 24 (GND: 30, 34, 39 or 25) |

- The encoder pins have the Pi's internal pull-ups on, so a bare encoder
  works. A module with its own pull-ups (KY-040) has a `+` pin: put it on
  **3.3 V (pin 1 or 17), never 5 V**.
- Power the RTC from **3.3 V, never 5 V** (its I2C pull-ups go to its
  supply, and the Pi's pins are 3.3 V only). The common ZS-042 board charges
  its battery for a rechargeable LIR2032; with an ordinary CR2032, remove its
  charging resistor (often marked 201) or diode.
- Each speaker to its own channel's + and − on the MiniAmp; never join the
  two − terminals. A loose or reversed wire makes centred vocals vanish in
  stereo: the web page's test sounds (left/right, *Left, then right* and a phase check) find it.

`board/sleepradiopi/config.txt` sets the MiniAmp, encoder and switch
overlays (and the encoder pull-ups), the preset buttons (`gpio-key`, with
pull-ups, sending KEY_1–KEY_4; harmless with none fitted), and the RTC overlay
(`dtoverlay=i2c-rtc,ds3231`, which also turns I2C on; harmless with no RTC
fitted). A new RTC is set from NTP the first time the Pi is online. `update.sh` brings `config.txt` up to date on
the Pi, so none of this needs the card reader.

### Case

**Version 2** ([`hardware/case_v2/`](hardware/case_v2/), designed, not printed
yet) is the cabinet sized from the speakers' acoustics: a sealed 0.4 L chamber
for each speaker under a shelf, and an electronics bay across the top (the Pi
lies on a tray on the back panel; the power lead plugs straight in), 152 × 100
× 115 mm. Its README explains the design.

Version 1: [`hardware/case/`](hardware/case/) is a 3D-printable stereo cabinet for this
build: two 40 mm speakers behind hex or art deco sunburst grilles (with
optional SLEEP RADIO lettering), the Pi, MiniAmp and RTC on the removable
back panel, and the encoder knob in the top. There's an optional **bass
port** back panel (~160 Hz) with a grommet for the cable slot; compare the
panels with the web page's test sounds. OpenSCAD source, ready STLs and
assembly notes are there (work in progress: the panels are printed and
fitted to a test ring; the full tube isn't printed yet).

## Card layout

| # | Partition | Size | Mounted | Holds |
|---|---|---|---|---|
| 1 | boot, FAT | 64 MB | `/boot` ro | firmware, kernel, `wpa_supplicant.conf` |
| 2 | rootA, squashfs | 256 MB | `/` ro | the system and the app |
| 3 | rootB | 256 MB | `/` ro when active | the other root slot: `update.sh` alternates between p2 and p3 |
| 5 | data, ext4 | 256 MB | `/data` rw | settings, caches, the random seed |
| 6 | media, ext4 | rest of the card | `/media` ro | music, voices, jingles |

Partitions 5 and 6 are in an extended partition (MBR: the Zero 2 W can't boot
from GPT). `S00data` checks `/data` with `e2fsck -p` and mounts it before
anything else starts.

Partition 6 isn't in the image: it's added to fill whatever card the image is
written to. `scripts/provision-media.sh` does that on a Linux PC, and copies
the music across. A card that has never been near one is given its partition
6 by the radio itself (`app/sleepradiopi/mediapart.py`, from `S00data`): at
the first start it writes the partition table -- the same bytes `sfdisk`
writes on the PC -- and restarts once; at the second it formats the
partition it made, gives it its folders and the radio its first settings
(where the music is, and that there's a speaker: what the PC script writes
as a starter config), and music is then put on from the web page. It touches only a card laid out exactly as the image leaves it,
with room after the settings; a card that already has a partition 6 never
gets as far as being looked at, and only the partition it made itself (a
note in `/data` says where it begins and how big it is), with no filesystem
on it, is ever formatted. So a card flashed again over its old music gets
its music back rather than a blank partition. First tried on a real card
in a Pi 3 Model B with v1.9.6: the partition was made and formatted as it
should be, and the test showed up the first settings as missing (added in
v1.9.7).

## Layout

| Path | What |
|---|---|
| `app/` | The radio software (Python): the station, the DJ, the web page and API, and its tests |
| `receiver/` | For the computer with RTL-SDR dongles: a receiver of your own, balloons and 433 MHz, the [experiments](receiver/experiments/README.md) behind the DEV window; and [how to rebuild it all](receiver/REBUILD.md) |
| `buildroot/` | Buildroot 2026.02.x LTS, pinned as a submodule |
| `configs/sleepradiopi_zero2w_defconfig` | The image config |
| `board/sleepradiopi/` | Boot config, cmdline, genimage layout, build scripts |
| `board/sleepradiopi/rootfs-overlay/` | Files copied into the root filesystem |
| `board/sleepradiopi/linux.fragment` | Kernel options on top of `bcm2711_defconfig` (squashfs built in; unused drivers trimmed) |
| `package/` | `python-sherpa-onnx` (PyPI wheels) and `sleepradiopi` (installs `app/`) |
| `scripts/` | `flash.sh`, `provision-media.sh`, `update.sh`, `release.sh`, `speaker-mode.sh`, `web-password.sh` (run on the PC) |
| `app/sleepradiopi/web/analyser/` | The spectrum analyser web page that suggests speaker settings (published to GitHub Pages, and served by the radio at `/analyser/`) |
| `hardware/case/` | The 3D-printed case (OpenSCAD source, STLs, assembly notes) |
| `hardware/case_v2/` | Version 2 of the case, designed around the speakers (sealed chambers) |
| `hardware/wiring/` | The wiring diagram (`wiring.svg`) and the script that draws it |

## Roadmap

What's left to do (everything else described here is built and running):

- **Radios that sync: what's left** — paired radios already keep their
  settings, stations, themes, playlists, programmes, messages, birthdays,
  podcasts, DJ lines, theme jingles, voice packs and Wi-Fi networks the same
  both ways (*Other radios*), and the music, On demand, audiobooks and ebooks
  when shared, and Other radios shows counts, status and progress for each.
  What's shared is chosen item by item (the settings in four groups), with
  warnings where one item needs another, syncing can be paused, places in
  books and podcasts can be shared, and the window lists the recent syncs.
  Still to do: a radio with a web password pairing with its partners (today
  such a radio stays out of sync).
- **Ham radio front panel: what's left** — a satellites view: the next passes,
  and what has been heard.
- **More ways to pick the sound** — the sound by kind of audio is built (music, radio, audiobook,
  ebook, podcast). Buttons can carry a sound too (day and night sets each have their own). Still open: a sound per
  music genre (needs reliable tags), a Music/Talk tag for stations played from the page, and the same on
  the cathedral radio (its selector would pick the sound).
- **Ebooks on a Pi Zero 2 W** — the Flite voices need 20-25 MB, so a Zero may be able to read
  ebooks after all (the neural voice ran it out of memory). Still to do: read a long book for an hour
  on a Zero with the station running (watch free memory, the first sound, the gaps), then let
  `ebooks: auto` turn on for a Zero when a Flite voice is the reading voice; and see whether a
  more natural small voice (a better Flite voice, MBROLA) is worth the work.
- **A needle VU meter** — a physical meter driven from a PWM pin, with the
  Android app's ballistics; one meter first.
- **A dongle inside the radio** — the bigger radios (a Pi 3 inside) have
  the room and the processor for an RTL-SDR of their own: one with a
  temperature-compensated crystal (a Nooelec NESDR SMArt v5), so that it
  stays on frequency without calibrating, as a receiver that's simply
  there in Receivers with no second computer.
- **Morse across the band: wider** — the Morse reader reads every signal
  in what's playing (up to four, across the couple of kHz a sideband
  gives) and lists who's been heard. Still to do: a KiwiSDR's wide "IQ"
  mode, about 10 kHz at once (the radio then has to make the sound you
  hear itself); each signal named by its callsign on the waterfall; and
  the heard list kept by the radio, not only in the page.
- **Band conditions: more of it** — *How the bands are* says it from the
  last survey and the last hour's listening, in the Bands window or by
  the DJ, against the same hour on the days before, with the weather
  teleprinters' strength as a second yardstick, N0NBH's forecast,
  AuroraWatch UK and alerts. Still to do: where your own receiver's
  reports put you among others', once *Report* is on; more from outside
  in The world outside (a barometer; earthquakes, warnings, PSK Reporter
  spots of your own callsign, your QRZ logbook, lightning, aircraft from a local dump1090 and the 433 MHz devices from the receiver's background scan are done).
- **A laser-cut wood cathedral** — a real-wood version of the cathedral case:
  - the face and fretwork cut from walnut-veneered plywood, the sides and
    back from plywood or MDF;
  - the arch kerf-bent (cut so the plywood bends) or built from stacked
    profiles;
  - printed parts where that's easier (knob, meter bezel, speaker ring,
    brackets);
  - the flat parts exported as DXF/SVG for the laser from the same OpenSCAD
    design.
- **Messages from away: a recorded clip** — the messages can now be kept
  in a document the radio fetches (see *Messages from away*). Maybe a
  recorded clip, in your own voice, as well as the DJ's reading.
- **A glow behind the grilles** — warm-white LEDs (a 5 V COB strip)
  lighting the grille from behind, for a soft glow at night: dimmable from the
  page, fading with the sleep timer, shared with the VU meter's backlight. On
  the box it glows round each speaker (a clip-in holder inside the collar,
  wired with the speakers). On the cathedral radio it's behind the grille
  cloth, so the sunburst shows in silhouette.
- **A cathedral radio** — a 1930s art deco cathedral set in wood (a ported
  4-inch speaker, the VU meter as its dial, a six-way selector) is now its own
  project, **Phonosphere** (private for now). It runs this software; its
  differences (six presets, the selector, a back button, the meter and the
  grille light) are the `"cathedral"` hardware profile here (software done;
  the image's GPIO keys and PWM next — see *Two radios* in the app README).
- **Auto-tune with a USB mic** — a cheap USB mic in the Zero's data port,
  where you sit, and an **Auto-tune** button on the radio's page:
  - it plays the pink noise, records the box and works out the EQ and low
    cut with the analyser's maths (and `audio/eq.py`);
  - it applies them, measures again, and goes back to the old settings if
    they didn't help;
  - no phone or laptop needed; re-run it after changing the back panel or
    moving the radio (a new cathedral box especially);
  - needs USB audio in the trimmed kernel.
- **A carry strap** — designed, still to print and fit: a leather strap
  through two printed side loops, with a drill guide for a case that's already
  printed (see [the case README](hardware/case/README.md#carry-strap)).

## Licence

See [`LICENSE`](LICENSE) and [`NOTICE`](NOTICE).

Build scripts, configs and the case design: GPL-2.0-or-later, the same as Buildroot. The radio
software in `app/` is GPL-3.0-or-later (`app/LICENSE`; its offline voice engine links eSpeak-NG,
which is GPL; the image also has eSpeak itself, GPL-3.0-or-later, as the plain voice for setting up). The standard voice, downloaded by the radio when it has none, is Piper's
"southern_english_female" (low) via sherpa-onnx; its training data is OpenSLR 83, CC BY-SA 4.0. The image
contains many packages under their own licences; `make legal-info` lists them.
