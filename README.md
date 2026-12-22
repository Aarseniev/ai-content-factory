# AI content factory

It turns your own articles into short vertical videos. Claude writes the script only from your text, and every sentence is checked against it. You tap Approve in Telegram, and the video goes out on schedule. Built with n8n.

**[See the case page and make a video yourself](https://aarseniev.github.io/ai-content-factory/)**

![An article about tomatoes becomes a short video, the owner approves it, and it gets a place in the plan](site/assets/demo.gif)

This is a demo for a fictional company, Thistlecombe Garden Centre. The company and its articles are made up.

## What it does

- **Collects topics** from a Telegram message with a link, a row in Google Sheets, or your blog feed. Blog articles are only offered: nothing is made until you say yes.
- **Writes a script** of 20 to 40 seconds with title, description and hashtags. The linked pages are the only source of facts.
- **Checks each sentence** in three ways (see below) and rewrites what fails. What still fails is shown to you with the reason.
- **Makes the video** with moving text, sound effects and quiet music under the voice. Three looks to choose from (below). Computer voice, your pictures, your colours and your closing line. 1080 by 1920 pixels.
- **Uses your own photos first.** The file name says what is in the picture. Gaps are filled with free stock from Pexels or Openverse (only CC0 and public domain).
- **Asks you in Telegram.** Approve, stop, or answer the message with what should be different. You also get the sentence of the article behind each scene.
- **Publishes on schedule** to YouTube Shorts, Instagram Reels and TikTok (through Buffer), each channel once.
- **Keeps the plan** in Google Sheets: topic, status, script, time, links and notes.

## How it works

```mermaid
flowchart LR
  T[Telegram message] --> P[(Plan in Postgres)]
  G[Google Sheet] <--> P
  B[Blog feed] -->|offered first| P
  P --> N[n8n: make the video]
  N --> W["Studio: script<br/>Claude"]
  W --> C["Fact check<br/>quotes, numbers, second reading"]
  C -->|fails| W
  C --> V["Studio: video<br/>voice, pictures, Remotion"]
  V --> A{You approve<br/>in Telegram}
  A -->|another version| P
  A -->|approved| S[n8n: publish at the next free time]
  S --> Y[YouTube]
  S --> I[Instagram]
  S --> K[TikTok through Buffer]
```

| Workflow in `n8n/` | What it does |
|---|---|
| `1-blog-ideas` | Offers new articles of your blog as topics |
| `2-telegram` | New topics and buttons, only from your chat |
| `3-make-video` | Orders script and video from the studio and shows you the result |
| `4-publish` | Posts approved videos at their time and reports the links |
| `5-google-sheet` | Reads new rows and keeps the status up to date |
| `6-errors` | Sends an alert when a workflow fails |

The workflows have no Code nodes. Writing, checking and the voice are a small Python service in [`studio/`](studio). The video design is a [Remotion](https://www.remotion.dev) project in [`motion/`](motion).

**Three looks.** Set `video_style` in `config/settings.json`. All three were made from the same article:

| `video_style` | What you see | Example |
|---|---|---|
| `kinetic` | Big words fly in one by one while they are spoken. Key words are larger and in your accent colour | [MP4](site/recorded/styles/kinetic.mp4) |
| `captions` (default) | The photo fills the screen. Subtitles light up the word being spoken, with small emoji | [MP4](site/recorded/styles/captions.mp4) |
| `broll` | The photo slowly moves on a blurred copy of itself, scenes blend into each other, subtitles below | [MP4](site/recorded/styles/broll.mp4) |

Key words are chosen by a simple rule: numbers first, then words of the title, then long words. Short sound effects mark the cuts and the key words. The music gets quieter while the voice speaks. `background_music: "off"` leaves it out. The older, plainer and faster FFmpeg cut is still there: `VIDEO_MAKER=ffmpeg` in `.env`.

**The fact check.** For each sentence Claude must copy the words of the article it is based on. Then:

1. The program looks for exactly these words in the article.
2. The program compares every number in the video with the article.
3. Claude reads only the article and the finished sentences again and looks for anything that was added or made stronger.

**When something goes wrong.** If Claude, the studio or Telegram does not answer, the topic waits and is tried again. Finished steps are not repeated or paid for twice. If the line breaks in the middle of an upload, nobody knows whether the video is out, so the system does not try again. It asks you to look at the channel. Errors are visible in the sheet and in n8n, and you get an alert in Telegram. If Telegram itself is down, the alerts cannot arrive either.

## Results

Measured on 20 December 2026 with `claude-haiku-5-5`. All texts are made up by me, for eight different trades. Your texts will be different, so a project starts with a test on your own articles.

| What | Result |
|---|---|
| Wrong sentences found by the fact check | 48 of 48 |
| True sentences wrongly marked | 2 of 48 |
| Scripts that passed all checks | 8 of 8 (3 at the first try, the others after corrections) |
| Time for a script | typically 28 s, longest 57 s |
| Claude cost for a script | $0.004 on average |
| Time for a whole video on the small demo server | 82 to 121 s for six videos, typically 97 s |

**How it was measured.**

- [`evals/planted.json`](evals/planted.json) has 48 true and 48 wrong sentences about eight articles: changed numbers, stronger claims, swapped facts, invented facts and lost conditions. The check sees them mixed. The full answers are in [`evals/results`](evals/results).
- In the first run the check also found 48 of 48, but marked four true sentences. Two of these mistakes were in my own number reader, for example "five hundred". I fixed it and measured again, so the second number comes from a set I already knew.
- The scripts were judged by the same checks. No other person has reviewed them.
- The whole videos are the six examples on the case page: 720 by 1280 pixels, made on a server with 2 small cores and 1 GB of memory that also runs other demos.

Run it again: `python evals/run.py planted` and `python evals/run.py write` (needs a Claude key, costs about 5 cents).

## Setup in about 15 minutes

You need a server with Docker and 4 GB of memory, a domain that points to it, a [Claude API key](https://platform.claude.com) and a Telegram bot from [@BotFather](https://t.me/BotFather). Logins for the channels take extra time.

```bash
git clone https://github.com/Aarseniev/ai-content-factory.git
cd ai-content-factory
bash deploy/setup.sh      # creates .env with fresh passwords
nano .env                 # DOMAIN, ANTHROPIC_API_KEY, TELEGRAM_BOT_TOKEN
nano config/settings.json # company, colours, language, posting days, your Telegram chat id
docker compose up -d --build
bash deploy/load.sh       # puts the workflows and logins into n8n
```

1. Open `https://your-domain` right away and create the owner account of n8n. The first visitor gets it. Better: set `N8N_ALLOWED_IPS` in `.env` to your own address first.
2. Your chat id: write to [@userinfobot](https://t.me/userinfobot), or look at the id of your team group.
3. Put some of your own photos in `clips/`. The [file name](clips/README.md) says what they show.
4. Send your bot a topic with a link. The video arrives in a few minutes.

After each change in `.env` or `config/settings.json` run `docker compose up -d` and `bash deploy/load.sh` again. A workflow without its login is loaded but stays off, and the script tells you which one.

### Connect the sheet and the channels

| Account | What to do |
|---|---|
| Google Sheets | Create a service account in Google Cloud, turn on the Sheets API, save its JSON key in `secrets/` and write the file name in `GOOGLE_KEY_FILE`. Make a sheet with a tab `Plan` and this first row: `Number`, `Topic`, `Link`, `Status`, `Title`, `Script`, `Goes out`, `Posts`, `Note`. Share it with the address of the service account. Put its id in `sheet_id` |
| YouTube | Create an OAuth client in Google Cloud, write it in `.env`, run `load.sh`, open the login "Content: youtube" in n8n, sign in, and run `load.sh` again. Videos from a new API project may stay private until Google has audited the project |
| Instagram | A professional account and a Meta app with a long-lived token. Add `instagram` to `channels` and fill in `instagram_account_id` |
| TikTok | Connect TikTok in [Buffer](https://buffer.com), create an API key, add `tiktok` to `channels` and fill in the two Buffer ids |
| Pexels | Optional, for stock clips: a free key in `PEXELS_KEY`. Without it only Openverse is asked, and it allows few searches a day |

**Backup:** `deploy/backup.sh` saves the plan and n8n every day when you add it to cron. `deploy/restore.sh` brings them back.

## Monthly costs

You pay these services directly, in your own accounts. Prices checked in December 2026.

| Service | Cost |
|---|---|
| Claude, 30 videos with a few new versions | under $1 |
| Server with 4 GB of memory | about $8 to $25 |
| Voice (Kokoro), video (Remotion, FFmpeg), n8n on your own server | $0 |
| Telegram, Google Sheets, Pexels, YouTube and Instagram API | $0 |
| Buffer, if you use TikTok | $0 on the free plan |

`DAILY_BUDGET_USD` stops the writing for the day when the limit is reached.

**Remotion licence.** Remotion is free for individuals and for companies with up to 3 people. A larger company needs a [Remotion company licence](https://www.remotion.dev/license) and puts its key in `REMOTION_LICENSE_KEY`. Check the current terms on their site before you start.

## Tests

```bash
pip install -r requirements.txt -r tests/requirements.txt
pytest -q                 # studio, demo and fact check rules
python tests/motion/edges.py  # renders the three looks with very long words and checks that no text is cut
bash tests/stack/run.sh   # the whole system in Docker, about 10 minutes
```

The last test starts the real n8n, database, voice and Remotion. Claude, Telegram, Google Sheets and the channels are stand-ins. It covers a topic from the first message to the post, double taps, strangers, dead links, too few facts, and Claude, Telegram or a channel being down. Both run on GitHub for every change.

**Not tested with live accounts yet:** posting to YouTube, Instagram and Buffer, the Google Sheet and the Telegram bot. In a project this is done with your accounts, with a private test post first.

## Good to know

- The voice is computer-made. Instagram and TikTok get the note that the video is made with AI. The YouTube node of n8n cannot set this yet, so switch it on in YouTube Studio if your video needs it.
- Use only texts you have the right to use. The demo photos and their authors are in [CREDITS.md](demo/photos/CREDITS.md).
- Music, sound effects and the font are free for commercial use. Sources and licences are in [motion/public/CREDITS.md](motion/public/CREDITS.md).
- Speed, measured with the 33-second demo video: about one minute on my PC (8 threads, `MOTION_CONCURRENCY=4`), and 23 minutes on a tiny shared server with 2 slow cores and 1 GB of memory (`MOTION_CONCURRENCY=1`). On the recommended 4 GB server with 2 to 4 cores, set `MOTION_CONCURRENCY` to 2 or 3. Each one needs about 300 MB of memory. The old FFmpeg cut (`VIDEO_MAKER=ffmpeg`) takes under a minute even on the tiny server.
- The public demo runs on that tiny server, so its live videos still use the FFmpeg cut. The three looks on the case page were made with Remotion on my PC.
- The public demo has limits: three videos an hour for each visitor, a short queue and a daily budget. It publishes nothing and deletes videos after a day.

## If you want this for your company

You send one article and see a sample video first. Then you get a short written plan and a fixed price. After delivery you have the workflows and the code, a setup guide, a short video and 14 days of free fixes.
