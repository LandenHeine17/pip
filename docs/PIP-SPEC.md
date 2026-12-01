# Pip: what it does

The short, living description of Pip 2.0. Read this first.

**How the docs fit together (for building):** this page says *what* Pip does → [REQUIREMENTS.md](REQUIREMENTS.md) lists every requirement, and its **Detail** link opens the exact behaviour rules in the archived proposal ([archive/pip-v2-proposals-2026-11/](archive/pip-v2-proposals-2026-11/README.md)) → [DECISIONS.md](DECISIONS.md) (`D-nn`) **overrides** anything older, and REQUIREMENTS §0 lists the archived passages that have been overridden. What Ziggletron did (for parity) is in [archive/ziggletron-discovery/](archive/ziggletron-discovery/PRODUCT-OVERVIEW.md).

*Last updated 2026-11-24 · Phase: **M3 (smart home) started 2026-11-15**: home control: the lamps and the fan, switched directly on a Wi-Fi network the Pi hosts or else through Tuya's cloud (D-132, D-139, D-140), and a chat box on the dashboard (D-131). Built before: M1a (steps 1–8: hearing, answers, timers/alarms, memory, people and voices, listening to the room like Ziggletron, the calendar / to-dos / Google modules, the face and the screen by voice, the Settings page and an editable personality), M1b (Pip changing his own code with your approval, since D-152 in a Claude Hub chat; versioned installs that roll back by themselves, the usage meter, D-118) and M2 (explaining himself, conversation notes kept 30 days, smarter memory, conversation polish, a richer face, your data, D-128–D-130). How the code works: [HOW-PIP-WORKS.md](HOW-PIP-WORKS.md). Dashboard: `http://<pi-tailscale-ip>:8790`.*

## 1. In one paragraph

Pip is a playful companion living in a dorm room on a Raspberry Pi 5, with a USB speakerphone and a monitor showing his animated face. You call him with **"Hey Pip"** or **"Pippletron"**, or just talk to him by name. He hears the whole room like Ziggletron did, answers out loud in a sentence or two, like a roommate (D-79), understands whatever words you use for timers, alarms, reminders and the calendar, remembers what you ask him to, and now and then joins a conversation when he has something to add (D-92, D-94). He never claims to have done something he hasn't. He can explain how he works and why he did something, and he can propose changes to his own code, which you review and approve on the dashboard before they go live. He replaces Ziggletron, keeping what worked (the face, interruptions, real ringing alarms, the personality) and fixing what didn't.

## 2. What M0 has found so far

| Question | Answer | Decision |
|---|---|---|
| Which speech-to-text? | **Groq Whisper Turbo with a word list**: 1–7% of words wrong close up, 93% of names and terms right, answers in < 0.5 s | D-48 |
| Across the room? | 35–40% of words wrong (speakerphone position). Accepted: talk from nearer; Pip asks you to repeat when unsure | D-49 |
| Can the Pi transcribe the room itself? | No, the on-device models were too slow or inaccurate, so room speech goes to Groq, like Ziggletron | D-50, D-51 |
| Can Pip be interrupted? | Yes. Echo cancellation removes Pip's own voice almost completely, and speech over him was understood 6/6 | — |
| Is the name easy to detect? (history: the detector was removed by D-134) | "Pip" alone is too short. Trained **"Hey Pip"**: 85% heard up close, 14% across the room, 0 false wakes. Trained **"Pippletron"**: **100% up close**, 33% across the room, 1 false wake (on "Hey Ziggletron") in 181 clips. "Hey Pip" v2 (trained with half your recordings) did *worse* (67% vs 89% up close on the same clips). All-day false-wake checks: see the strictness row below | D-68 |
| Which voice? | **Piper "lessac"** (starts in 0.3 s). Your favourite, Kokoro "puck", adds 2–3 s per answer on this Pi | D-73 |
| Can self-changes be sandboxed? | Yes, with no installs: secrets, recordings, the repo and the internet were all blocked | — |
| Local AI fallback usable? | Yes for simple questions: first word ~0.6 s, reply ~4.5 s. **Qwen 2.5 1.5B** chosen (Llama 3.2 1B said leaving cooked rice out overnight was fine). Both falsely claimed to set a timer, so the fallback may **never** claim actions; real actions use Pip's offline commands | D-05, D-75 |
| Which wake word? | **Both "Pippletron" and "Hey Pip"** (until D-134, 2026-11-16: no wake-word detector now; his name in the transcript calls him) | D-74 |
| Your test of Pip (step 2) | Pippletron 5/5 close and fine across the room; Hey Pip ~12/15 close, weaker far; talking over Pip stopped him every time, never by itself; no false wakes in chat; "Ziggletron" didn't wake him | — |
| How fast does Pip answer? | First words about **2 s** after you finish (Groq 0.4 s + pre-started Claude 1.25 s + voice 0.3 s). Web searches take much longer (~19 s in M0), so weather comes from Open-Meteo instead and Pip says "Let me look that up" when he must search | — |
| Does "Ziggletron" wake Pip? | With synthetic speech, "Ziggletron" woke the Pippletron detector 13/20 times at strictness 0.5 and 4/20 at 0.8 ("Pippletron" itself: 19/20 at 0.8). So Pippletron uses **0.8**, step 3 adds a transcript check, and a retrain with more "Ziggletron" examples is planned | — |
| Why did step 3 feel worse than Ziggletron? (owner test) | Answers too long and assistant-like; the detector alone missed many "Hey Pip"s (Ziggletron reads the words instead); the default Claude model is slower (first words 2.3 s vs 0.9 s for sonnet); web search ~16 s with the "look that up" line not always said. Fixed by D-79 and D-80. Owner retest: hears his name "most of the time", never woke by mistake, but still too long and slower, because saying only the name made Pip wait 1.2 s, say "Yes?" over you, then start again. Fixed by D-81 (0.7 s waits, no "Yes?", joins a paused sentence, two-sentence cap). Web search is still ~15 s: that's Claude's search itself | — |
| Can the Pi hear commands with no internet? (D-83) | Yes, with **Whisper base on the Pi**: about 2.4 s per request on your recordings (vs 0.4 s for Groq). Without its built-in speech filter it "heard" *Pippletron* in plain noise (it copies the word list), which could stop an alarm by mistake, so the filter is always on: noise now gives nothing | D-83 |
| Can Pip tell a phantom "Thank you." from a real one? (D-85) | **Not from the words or Whisper's confidence**: Groq always reports "no speech" as 0%, and a click came back as "Thank you." more confidently than real speech said "Okay." A **voice detector on the Pi (Silero)** separated them perfectly: no voice in any of 12 noises (click, knock, hiss, breath, beep), voice found in all 56 real clips, including quiet one-word "yes" and "thank you", in about 10 ms each. Your step 4 test had 24 such phantoms in one day | D-85 |
| Can Claude turn odd wordings into timer/calendar actions? (D-84) | Yes: 5 of 5 tried came back as correct actions ("remove that", "Mom's birthday November 20th all day", "half an hour earlier than my alarm", "every Sunday evening at 8, laundry"); it asked rather than guess when a dentist visit already existed; ordinary questions were still answered in words | D-84 |
| Can Pip recognise who's talking? (D-87) | Yes, on the Pi: TitaNet small, ~40 ms per request. Learned from 8 of your M0 clips, it was **sure it was you 82%** of the time (probably-you 94%) and **never took any of 24 other voices for you**. With TV in the background it can't tell (you become "Someone"). The other voices were studio recordings, so it needs a check with a roommate | D-87 |
| Can two claps switch Pip off without false alarms? (D-91) | **Yes, on the separate JLab mic** (Session F, 2026-11-08): all 7 double claps heard; a single clap, tongue clicks, snaps, knocks, three or more claps, talking and a door were not; across your 211 other recordings it went off once (tongue clicks). Rules: very loud, 25 dB above the room, over within 0.25 s, exactly two, 0.15–1.5 s apart. Before: **Not through the speakerphone** (Session E, 2026-11-07): its built-in noise filter erases claps, snaps and knocks (most clap recordings peak at 5 of 32,768; tongue clicks come through at full strength), and it has no setting to turn that off. So claps get their own cheap plain USB microphone (D-91 changed); tuned on Session F. Earlier: first live try (2026-11-07): mostly **not heard**. Through the speakerphone claps are quieter (peaks -35 to -2 dBFS), take 20–30 ms to build up, the second is often turned down by its noise suppression, and its echo looked like a third clap; tongue clicks got through instead. Loosened accordingly (claps 0.1–1.5 s apart, quieter second clap allowed, echoes ignored): still no false triggers on your 197 M0 recordings except one double click. **Telling claps from tongue clicks needs real recordings: Session E on the recording page** | D-91 |
| Does Pip know when to join in, and when not to reply? (D-92) | With real Claude, 12/12 as intended: joined in with something useful (egg timing, a movie name), stayed quiet in a tense talk about rent, in two people's own plans and after being ignored; passed when merely mentioned, answered when invited; stays quiet on "never mind, we're good" but answers questions and thanks. About 2 s per decision | D-92 |
| Can Claude run the calendar and to-dos by voice? (D-98, D-100) | Yes, 7 of 7: "add eggs to my to-do list" (onto the speaker's list), "move my 3 o'clock on Monday to 4" (the right event), "dinner with Sam Friday at 7, keep it private" (private), "I bought the milk" (ticked off), "put rent due on Sam's calendar for the 15th" (all-day, on Sam's), and answered "what does Sam have tomorrow?" from the calendar. Google sync itself was tested against a pretend Google; the real one is your first test | D-98, D-100 |
| Does Claude look the calendar up when it only sees today and tomorrow? (D-102, D-103) | Yes, 5 of 5 on the owner's real calendar: "what do I have on Wednesday?" → looked up that day, then answered (≈2 s extra); "tomorrow" → answered straight away; "which calendar is my IP Group meeting on?" → looked up within the right calendar and named it; "put a study session on my IP Group 14 calendar" and "make a Gym calendar, green" → the right actions. The calendar part of each message went from ~2,300 tokens to ~150 | D-102, D-103 |
| Does Claude go quiet when told to, and stay out of passing mentions? (D-105) | Yes, 10 of 10 with the new wording: "shut up", "stop", "enough", "never mind", "be quiet, I'm on the phone" → silence; three passing mentions ("Pip was glitchy", "I'll ask Pip later", a story about him) → silence; "does Pip know when the game starts?" and a direct question → answered | D-105 |
| Does Claude handle "remember / forget" well? (D-88) | Yes: 8 of 8 after one fix. It words memories in the third person ("Alex takes his coffee black"), marks health things sensitive (to the inbox), updates on "actually…", forgets the right one, and asks "Who's this?" when an unrecognised voice says "remember I like…" | D-88 |
| Can the Pi run Pip comfortably? | Yes: 10 min of everyday work used 16% CPU on average (55% peak), 1.5 GB memory, 68 °C; the wake detector never fell behind | — |
| How strict should the wake words be? (D-74; the detector was removed by D-134) | **Keep Pippletron 0.8 and Hey Pip 0.5.** From 14:21 to 07:30 (17 h) they gave 0 unexplained "Hey Pip" wakes and 1 "Pippletron" (00:24), and all 55 times Pip woke someone really spoke. Looser settings would have added near-misses (Hey Pip 0.42, Pippletron 0.65). The room was silent 94% of the time, so this is about 1 h of real sound: keep watching it in daily use | D-74 |
| Which Claude model gives Pip the most personality, and how fast? (D-137, 2026-11-18, `tools/model_compare.py`, results `~/pip-data/m0/results/model-compare.json`) | Same 10 made-up situations × 2 with Pip's instructions, effort low: median time until the reply was out **Haiku 1.33 s, Sonnet 1.59 s, Opus 1.56 s**. All three got the timer, "never mind" and a mention right. Opus's teases and roasts were clearly the sharpest (Ziggletron's model); Haiku's mostly "Ha, fair." **Opus chosen** | D-137 |
| How long does Pip really take, and why? (D-122–D-124, measured 2026-11-12 from 48 h of the trace, `tools/latency.py`) | **5.4 s** (median; 12 s for the slowest 1 in 10) from the end of your speech to his voice, over 321 answers: 0.7 s pause + 0.4 s speech-to-text + **1.55 s "are you done?"** (the pause was paid twice, and +1 s was on for a minute after every talk-over) + **2.0 s Claude** + 0.3 s voice. Timers and other actions: **7 s**. Of 113 talk-overs, about 1 in 7 was followed by nothing or noise. 342 requests came in the follow-up window; Claude passed on 61 (room talk caught by it, and "stop"). Claude was asked 139 times whether to join in and spoke 28 times. Recheck with `tools/latency.py` after a day on the new version; the baseline is `~/pip-data/m0/results/conv-baseline.json` | D-122, D-123, D-124 |
| Can Pip switch the Eightree smart plugs? (D-36, 2026-11-15, one plug) | **Yes, through Tuya's cloud** (0.2 s per command); they're Tuya inside (ET01BG; on/off, timers, child lock; no power metering). **Locally, not yet:** on the campus NU-IoT Wi-Fi the Pi hears none of the plug's broadcasts and sees almost no other devices, so the network probably keeps devices apart. Decided: Tuya's cloud for now, and later a Wi-Fi network the Pi hosts for the plugs | D-132 |
| Does Pip reach every home device directly? (D-36, D-139, D-140, 2026-11-19, four devices) | **Yes, for the three on `pip-plugs`:** found by their MAC address (they speak Tuya's protocol 3.5 and don't announce themselves), switched directly in a median 0.045 s (sometimes about 1 s); tv-lamp, still on the campus Wi-Fi, through the cloud in 0.24 s. The Pi's Ethernet needed no registration; Docker's firewall had to let `pip-plugs` reach the internet (plugs pair through Tuya's cloud) | D-140 |
| Can the monitor play YouTube's embedded player from Pip's local address? (D-141, 2026-11-23, `youtube-embed`) | **Yes:** in the Pi's Chromium (headless and muted, nothing shown), YouTube's player loaded from 127.0.0.1 started by itself and played with no error. The sound through the speakerphone, and Pip not hearing the video as people, are still to try in the daytime | Build the video box on the monitor with YouTube's own player (D-141) |
| Does Pip hear a YouTube video playing on the monitor? (D-141, 2026-11-23 evening, `youtube-speakerphone`) | **No:** the monitor's browser plays through the speakerphone, and over 140 s of a narrated video with listening on, none of it reached speech-to-text; everything heard was people. Chromium used about 20% of one core | Keep "quieter while he listens"; no need to pause the video when he's called (D-141) |
| Does Pip hear himself through a phone (D-149, `phone-echo`)? | **Not measured yet:** on `/phone` the phone's own echo cancelling (Chrome's) has to keep his voice, and a video's sound, out of what he hears, as the speakerphone does in the room. To be measured once the owner has used it (talked-over counts and loudness from the trace, no words) |
| Is text in the fixed part of what Claude is told cheaper than the same text in each message? (D-146, 2026-11-24, `prompt-cache`, made-up text) | **Yes.** With about 11,000 letters in each message, the second request wrote about 5,100 tokens to Claude's cache (about $0.051); with the same letters in the fixed part, about 1,800 and then 1,400 ($0.024, then $0.013). What's in the fixed part is re-read from the cache; what's in the message is paid for in full every time | The memories that always go travel in the fixed part; the weather, which changes, in the message (D-146) |

Live results are on the dashboard (`http://<pi-tailscale-ip>:8780`).

## 3. How Pip behaves

### Hearing and being called
- Everything said in the room is transcribed, and he answers when he's called by name in the words, like Ziggletron (Pip, Pipp, Pippy, Pips, Pippletron and close mishearings; never "Ziggletron") (D-80, D-92). There is no wake-word detector (D-134). Just his name on its own chimes, waits 2.5 s for more, then answers what was said in the 30 s before it.
- After he speaks, **anyone** can reply without the name for 8 s (12 s if he asked something). It's taken as said to him: he answers, and reacts in kind to a joke or a tease; Claude passes only if it was clearly for someone else (D-136).
- **He answers at the pause, like Ziggletron** (D-106, D-122, D-137): 0.7 s after you stop talking, counted from then, so he starts as soon as the words are in. Only a half-finished sentence ("remind me to…") is held, for 3 s. If you go on before he's said anything, the answer he was working on is dropped and it's all taken as one.
- **Clear commands are instant** (D-123): "stop", "never mind", "snooze", "what time is it", "set a pasta timer for 10 minutes", "cancel the timer", "how long is left" are done on the Pi without Claude when that's the whole sentence; anything more goes to Claude.
- **"Stop", "shut up", "enough", "never mind"** (D-105): he goes silent (no "okay, stopping"), stops listening for a follow-up and goes back to idle. The chime can be switched off on the dashboard (Listening & sounds).
- **Interruptions:** talking over him stops him, if it's a voice (a knock or clap doesn't, D-122). Since D-128 a voice first only makes him quieter: if you keep talking (about half a second) he stops; a short laugh or "yeah" and he comes back up without stopping. "Hold on" makes him wait (up to 30 s) until "go on". He says the whole answer (D-130): keeping it short is Claude's job, and a long one (a recipe, steps) can also go up in a notes box on the monitor. He then hears what you said and decides whether it needs an answer ("never mind" gets silence). If it was only "yeah", "mhm", a laugh or nothing, he carries on from where he was cut off. "Actually…" corrects your last request instead of making a new one (D-54, D-92).
- Long silence from the speakerphone means "muted or very quiet", shown as a status, never an error (D-38).

### Listening modes and privacy
- **Pip listens like Ziggletron** (D-92, built 2026-11-07). Everything said in the room is transcribed by Groq (D-51) and kept in a short room transcript, in memory only, with who said it. Claude sees it, so Pip follows the conversation:
  - **called** ("Pip, …", "what's the weather, Pip?", "thanks, Pip", or right after he spoke) → he chimes and answers. His name in the words is how he's called: there's no wake-word detector (D-134). **Just his name** ("what's the weather… Pip?", or "Hey Pip" again after he missed it) answers what was said in the 30 s before it, the most recent first; with nothing said before, he listens for the rest;
  - **mentioned** ("Pip's been glitchy") → Claude decides whether a person would expect him to answer, and usually stays quiet;
  - **neither** → after a short pause in a live conversation he **may join in**, at most every ~15 s ("chatty" mood, D-136; "Pip, set chattiness to low / normal / high" changes it), encouraged to join when he has something to add, never during private or tense talk, never after someone asked someone else a question, and not for 15 minutes after being told "not now" or talked over while joining in (D-124).
  - He can always **choose not to reply** ("never mind, we're good" gets silence).

```mermaid
flowchart LR
    S["Someone speaks"] --> T["Groq → room transcript<br/>(who said it, names spelled right)"]
    T --> Q{"For Pip?"}
    Q -- "called by name / follow-up" --> A["Chime → answer<br/>(or stay quiet if it needs no reply)"]
    Q -- "just mentioned" --> M["Claude: answer only if<br/>a person would expect it"]
    Q -- "no" --> J{"Pause, live conversation,<br/>15 s since he last considered it?<br/>(chatty; normal 40 s, quiet 2 min)"}
    J -- yes --> C["Claude: join in (SAY) or PASS"]
    J -- no --> N["Just listens"]
```
- **Privacy is the mic switch** (D-90, D-91): a **Listening** switch on the dashboard. **Two claps** do the same (a falling tone, and he stops listening; clap twice again for a rising tone), heard on a **second USB microphone** (Ziggletron's old JLab mic) chosen on the dashboard (Listening & sounds), because the speakerphone's noise filter erases claps. Tuned on your Session F recordings and switched on by you. To switch him **off**, the claps must come in a quiet moment (nobody talking in the 1.5 s before) and be short and close together, because talking and laughing set it off by mistake (D-135); switching back on is as before; with "Two claps switch listening" unticked, claps only show on the conversation feed as a trial. The two are separate: if the dashboard switched him off, claps can't turn him on. Off only stops him hearing anything new: something he'd already heard is still answered (D-114). Clapped off, he ignores the speakerphone completely and only the clap mic listens; switched off on the dashboard, nothing at all. The speakerphone's mute button works too. **While an alarm rings, he listens even when switched off**, but only for "stop", "snooze" or his name; nothing else said then is kept or answered, and he's off again afterwards (D-127). "Leave me out" was removed. Pip's notice to new people will use your wording (D-61; not built yet). You tell your roommate yourself (D-67).
- Quiet hours 23:00–07:00: no joining in or welcome-backs; alarms still ring (D-66).
- **Welcome back:** after the room was quiet for 20 minutes, someone he recognises gets "Hey Landen, welcome back." (once an hour).

### Personality and voice
- **Personality like Ziggletron's** (D-92, D-137): part of the household, warm and a bit cheeky, with opinions; mostly a few words, reacts like a person ("oh nice", "ugh, Mondays"). He roasts the people he knows and gives it right back when teased, never cruel, gentle when someone's down (D-137). Short answers (D-79), "he" (D-55–D-59).
- Voice: Piper "lessac", talking speed 1.05 like Ziggletron (D-137). The voice and its speed are chosen in Settings. The voice engine is **swappable** (PIP-NEW-097, D-73): the code allows other engines, but Piper is the only one so far.
- He says what actually happened ("Timer's on" only once the timer exists), asks one short question when unsure, and says so when he doesn't know.

### Memory (built in step 5)
- Saves things **when you ask** ("Pip, remember the bins go out Tuesday night"). **Never** saves overheard conversation. Funny moments have their own place, the Hall of Fame (below, D-147). Never deletes old memories by itself (D-54). Since D-128 he may ask once, "Want me to remember that?", when you tell him something lasting; "yes" saves it.
- New memories are visible to the household by default; one can be made private, and then it's only used when its owner's voice is recognised for sure (D-16). The dashboard has no logins (D-116) and is only on the owner's Tailscale devices, so it shows every memory, private ones too (D-15).
- **Every memory is saved straight away** (D-119, owner, 2026-11-10): sensitive ones, ones about someone else, ones from a voice Pip doesn't recognise, and ones said while he's offline. Only passwords, codes, card and phone numbers are refused. A memory asked to be private stays private; if Pip didn't recognise the voice, it's used for nobody until its owner is set in the Memory Center.
- A **Memory Center** on the dashboard: search, add, edit, make private, archive (kept but not used) and delete. Each memory says where it came from and when. A new memory that may contradict one already kept ("Sam's birthday is June 3" after "May 3") is flagged: keep this one, keep the old one, or both are right (D-128). "To review" shows those and memories over 6 months old. There's no inbox: every memory is saved straight away (D-119), and the inbox that held Ziggletron's import was removed (D-154).
- No conversation transcripts or recordings are kept as logs. Your test recordings and voice-trained models stay on the Pi (D-72).

| Say | Pip |
|---|---|
| "Remember the bins go out Tuesday night" · "remember I take my coffee black" | "Saved: The bins go out Tuesday night." (exact wording, so you know what he kept) |
| "Remember Sam is allergic to peanuts" (sensitive, or about someone else) | "Saved: Sam is allergic to peanuts." (saved straight away, D-119) |
| "Remember the spare key is under the plant, keep it private" (a voice Pip doesn't recognise) | "Saved privately: … I didn't recognise your voice, so set whose it is in the Memory Center on the dashboard." |
| "Actually, I take it with oat milk now" · "forget what I said about coffee" | "Updated: …" · "Forgot: …" |
| "Remember the door code is 4821" | Refused: passwords, codes, card and phone numbers aren't memories |
| "What do you remember about me?" · "how do I take my coffee?" | Answers from what he remembers |

```mermaid
flowchart LR
    A["'Pip, remember…'"] --> C["Claude words it:<br/>'Sam is allergic to peanuts'<br/>and sorts it"]
    C --> K{"Pip's code checks"}
    K -- "password, code, card or phone number" --> R["Refused"]
    K -- "everything else (D-119)" --> S["Saved and confirmed:<br/>'Saved: …'"]
```

### People and voices (built in step 5)
- **"That was Sam, not me"** fixes who said the last line, and if Pip recognises you for sure, teaches him Sam's voice from it (D-128). Removing someone on the dashboard also disconnects their Google account and deletes the conversation notes they were in.
- **People** are added on the dashboard (you first, as Admin). Pip recognises voices on the Pi; the voiceprints never leave it and are never sent to Claude (D-87, D-89).
- **Learning a voice:** once your name is on the list, **introduce yourself however you like** ("Pip, I'm Sam", "hey, it's Sam", "learn my voice"; Claude understands it, D-94). Pip says hi and beeps; **five short sentences appear on the dashboard**, and you read one after each beep (about a minute). If one is too short or he hears nothing, he asks again; if that happens twice in a row he stops. The "Learn my voice" button does the same, and the owner can use his M0 recordings instead (nothing to read). What you read is only turned into a voiceprint on the Pi, never transcribed.

```mermaid
flowchart LR
    A["'Pip, I'm Sam'"] --> B{"Sam on the<br/>household list?"}
    B -- "no" --> G["Visitor: remembered<br/>for this visit<br/>(dashboard: Add to household)"]
    B -- "yes, voice not learned" --> L["'Hi Sam! Let's learn your voice'<br/>beep → read sentence 1 … 5<br/>(shown on the dashboard)"]
    B -- "yes, learned, sounds like Sam" --> M["One more sample"]
    B -- "yes, learned, doesn't sound like Sam" --> D["'Use Learn my voice<br/>on the dashboard'"]
    L --> K["'I know your voice now'"]
```
- Pip is **sure** ("Landen"), **probably** ("Landen?") or doesn't know ("Someone"). Claude is told who's talking, so "my" and "me" mean the right person. The conversation feed shows the name.
- **Visitors** who say "Pip, I'm Jordan" are remembered for that visit only (forgotten after 2 hours of quiet or a restart).
- "Pip, who am I?" says who he thinks you are.
- **Names are spelled the household's way** (D-93): Groq is told the names on the list, and a name that sounds the same ("Landon") is corrected to "Landen" everywhere, so "Pip, I'm Landon" finds you instead of making a new person.
- Voice alone is never enough for admin things (settings, approving changes); those need the dashboard.

### Timers, reminders, calendar, lists
- What Ziggletron did (timers, repeating reminders, the calendar, alarms that keep ringing until answered), plus voice snooze and making them on the dashboard. Not yet: "earned" alarms and reminders for one person (below).
- **Any wording** (D-94): there are no phrasings you have to learn. Clearly worded commands ("timer ten minutes") are done by Pip's own code straight away (D-123); anything else goes to Claude, which turns it into an action; **Pip's own code checks it, does it and confirms**, so he only says "Timer's on" once it's really saved (PIP-NEW-039, D-84). Through Claude it takes about 2 s (the thinking tone plays). If it's unclear, he asks.
- **Offline** (no internet), simple phrasings still work for the basics, understood on the Pi (D-83).

```mermaid
flowchart LR
    Y["You: 'throw ten minutes on<br/>for the laundry'"] --> O{"Online?"}
    O -- "yes" --> C["Claude turns it into an action:<br/>add timer · laundry · 10 min"]
    O -- "no" --> R["Pip's offline commands<br/>(simple phrasings only)"]
    C --> CHK{"Checks out?<br/>(real item, future time)"}
    CHK -- "yes" --> DO["Pip's code does it"]
    CHK -- "no" --> F["'Sorry, that didn't work.<br/>Nothing was changed.'"]
    R --> DO
    DO --> S["Pip says it:<br/>'Laundry timer's on, 10 minutes.'"]
```

Examples (any similar wording works; tested with real Claude, test `natural-language`):

| Say | Pip |
|---|---|
| "Throw ten minutes on the clock for the laundry" | "Laundry timer's on, 10 minutes." |
| "I gotta be up at like quarter to seven" · "set an alarm for 6:30 every weekday" | "Alarm set for 6:45 AM tomorrow." |
| "Bug me about calling Mom at 6" · "every Monday at 9, bins" | "Okay, I'll remind you at 6 PM." |
| "Bump my alarm back half an hour" · "make it 15 minutes" · "move the dentist to Saturday" | Moves the **same** item (never adds a second one). Works for timers, alarms, reminders and events alike |
| "Ditch the pasta one" · "cancel that" · "take the dentist off the calendar" | "That" / "it" means the item just talked about, or the one that just rang |
| "What have I got going on?" · "how long's left on the pasta?" · "what time is it?" | Answers from what's set |
| While ringing: "okay" / "stop" / "snooze" / his name | Instant, no Claude needed |
| While ringing: "Hey Pip" | Quiet at once; then "snooze" snoozes, and anything else (or nothing for 20 s) stops it (D-133) |
| While ringing: "ugh, five more" · "I'm awake, kill it" | Claude: snoozes 5 minutes / turns it off |

A time with no AM/PM means the next one coming ("at 6" in the afternoon is 6 PM), except an **alarm for a named day** is the morning ("wake me up tomorrow at 6" is 6 AM). "Tonight at 1" means after midnight. **"Tomorrow" means after you next sleep** (D-114): until 4 AM it's still the day before, so at 00:30 "wake me up tomorrow at 7" is that same morning. A time already past means tomorrow. "In 8 hours" is 8 real hours, even across a clock change. Repeats keep their clock time across daylight saving, and **snoozing a repeating alarm doesn't move it** (tomorrow's is still at its usual time). Moving something that's ringing stops it and it rings again at the new time. A bare "later" while ringing doesn't snooze ("okay, I'll do it later" stops it). If a request has several parts and one is wrong, **none** of it is done.

```mermaid
flowchart LR
    D["Due"] --> R["Rings: ringtone loops,<br/>'Your pasta timer is done.'<br/>again every 30 s"]
    R -- "'okay' / 'stop' / 'I'm up' / his name (instant),<br/>anything like 'kill it' (Claude),<br/>or Shut off on the dashboard" --> X["Stops<br/>(repeating ones move to their next time)"]
    R -- "'snooze' (instant), 'give me five more' (Claude),<br/>or Snooze on the dashboard" --> S["Rings again later<br/>(default 5 min)"]
    R -- "TV or chatter" --> R
    R -- "nobody answers for 5 min" --> N["Stops by itself,<br/>noted on the dashboard"]
```

- **Survives restarts and power cuts**: saved the moment it's made. If Pip was off when something was due, it still rings if it's less than 30 minutes late; otherwise the dashboard shows it as missed.
- **The dashboard** (`:8790`) shows Pip's state on every page, and on its Overview live countdowns, alarms, reminders, the next two weeks of the calendar and the open to-dos. When something rings, whatever page is open: one big **Shut off** and one **Snooze** (5 min; ▾ for other lengths). Plus Cancel and a "Start timer" form.
- **Offline**: Whisper on the Pi hears the request (about 2.4 s, more mistakes), and Pip's simple built-in phrasings do the basics ("timer ten minutes", "stop", "snooze", "wake me up at 7"). Anything else: he stays quiet (no repeated "I'm offline" line, D-115); his face says "Offline" and a small grey **offline** label shows at the top of the dashboard while he can't reach the internet (D-95).
- **Speech-to-text's daily limit** (D-115): Groq's free plan allows 2,000 requests a day per model, and Pip hears the whole room, so a busy day can use them up. He then switches to a second model with its own 2,000. If both run out, that's **not** offline: what's said to him is heard by Whisper on the Pi (slower, more mistakes) and Claude answers as usual, while room talk isn't written down until the limit resets. The Conversation feed shows a bar when this starts and ends.
- **Ringtones** (classic, kitchen, chimes, gentle) for each kind, and how long it rings, are in Settings → Voice & sounds.
- **Still to come**: alarms you have to earn (FEAT-038, needs Claude to judge), reminders for one person (needs person-bound delivery).
- Later (M3): shared shopping lists, phone notifications via ntfy on the Pi (D-66).

### Calendar, to-dos and Google (built as modules, 2026-11-07)
The calendar, to-dos and Google accounts are **modules** that plug into Pip (D-96; how modules work: ARCHITECTURE §7).

- **Connect Google, per person** (D-97): on Pip's dashboard → **Google**, the owner sets up a free Google Cloud "client" once (4 guided steps, ~10 minutes). Then **each person connects their own account** (People → their profile → Connect Google): sign in, **tick "Select all" on Google's "what Pip can access" screen** (the boxes start unticked; if they're left unticked, the Google page says so in red instead of pretending it's connected), then paste back the address Google sends you to (it won't load; that's expected). A roommate can connect his too.
- **Settings for each account** (D-109): on the person's profile page (People → the person; the Google page's **Settings** leads there too, D-148). Per calendar: use or ignore it, show it on the calendar page, list it in the dashboard's two weeks, only when asked (D-151), and **heads-ups**: off / **only ones you set** (default: events where you added a reminder in Google yourself, so classes stay quiet) / every event / a fixed time. Per account: no heads-ups at night (on), the household calendar, who Pip may mention it to. To-do lists: use or ignore. The timers list shows only the next 24 hours of heads-ups.
- **Two-way calendar** (D-98): your Google events show on Pip's calendar and he knows about them ("what have I got tomorrow?"); events added by voice or on the dashboard appear in Google within a couple of minutes, and changes on your phone reach Pip the same way. If both sides changed the same event, Google's version wins. Offline, Pip's changes wait and go when he's back.
- **Whose calendar?** "Put it on Sam's calendar" → Sam's. Otherwise the speaker's (if Pip is sure who it is and they're connected), else the **household calendar** (the first admin's).
- **Who may hear about it:** each person chooses on the Google page whether Pip mentions their events and to-dos **to everyone** (default) or **only to them**. "Only to them" also keeps their events and heads-ups **off the room's monitor**.
- **Keeping in step with Google:** once a week Pip fetches the whole calendar again, so events far ahead arrive as they come into his 6-month window. If Google refuses one change (say a heads-up longer than its 4-week limit, or a calendar Pip may no longer write to), only that change is dropped (a new event stays on Pip) and the rest keeps syncing. An event running past midnight is listed once, at its start, and told to Claude with its days ("Sun 9:00–Tue 17:00").
- **Private events** (D-99): mark an event private (in Google, by saying "make it private", or the Private box on the page) and Pip **ignores it**: never mentioned, no heads-up. It still shows on the calendar page, marked private.
- **The Calendar page** (D-101, the Calendar button): month grid with a colour per calendar, tap a day to see its events, add / edit / delete, tick calendars on or off.
- **Which calendar** (D-103): Pip knows each event's calendar ("Landen: Work"). "Put it on my Work calendar", "move standup to my main calendar", "make a Gym calendar, green", "rename Gym to Fitness", "hide the Family calendar", "delete the Gym calendar" (he asks first; main calendars can't be deleted). The Calendar page's **Calendars** button does the same. Making, renaming and deleting need Google's full calendar permission: press Connect Google again and tick Select all (the Google page says so if it's missing).
- **Things Pip doesn't bring up** (D-151): something on your calendar you don't go to? Say **"Pip, I don't go to that"** (or "stop bringing up office hours"), or press **Mute** on the event on the Calendar page. Every event with that name stays on the calendar, but Pip isn't told about it, gives no heads-up for it and leaves it out of a briefing. He still finds it when you ask ("when are office hours?"). "Pip, bring office hours back" or Unmute undoes it. A whole calendar can be set to **only when asked** in its account's calendar settings (a tick box), with the same effect for everything on it.
- **Ignoring calendars** (D-104): on the Google page, under your account, **Calendars → Ignore** on any you don't want (e.g. Holidays). Ignored calendars aren't fetched, don't appear on the Calendar page, and Pip never hears about them.
- **To-dos** (D-100): "Pip, add milk to my to-do list", "I bought the milk", "what's on my list?"; a To-dos page; synced both ways with Google Tasks. Without Google there's a household list on the Pi.

```mermaid
flowchart LR
    V["You: 'put the dentist<br/>on Friday at 3'"] --> C["Claude → ACTION add event"]
    C --> P["Pip's calendar module<br/>(on the Pi; works offline)"]
    D["Calendar page:<br/>add / edit / delete"] --> P
    P <-- "both ways, every ~2 min<br/>(Pip's changes at once)" --> G["Each connected person's<br/>Google Calendar & Tasks"]
    P --> S["What Claude is told:<br/>today + tomorrow, counts for the week,<br/>calendar names; looks up the rest<br/>(never private events)"]
```

### Pip's state (what the face shows)
Pip is always in **one of 8 states**, each with its own colour, shown by the face on the monitor and the circle on the dashboard (D-86, D-91, D-108). When a question goes to Claude, a **soft thinking tone** plays straight away (instead of "One sec."); it can be set to always, only-if-slow, or off. It doesn't play for a reply said without his name right after he spoke, which Claude may pass on; if people go on talking while he thinks about such a reply, it was room talk: he drops it and the follow-up window closes (D-145).

```mermaid
stateDiagram-v2
    [*] --> Idle
    Idle --> Listening: his name in what's said (chime)
    Listening --> Thinking: you've finished (thinking tone)
    Thinking --> Speaking: first words
    Speaking --> Listening: follow-up window (8 s)
    Listening --> Idle: nothing more said
    Speaking --> Interrupted: someone talks over him
    Interrupted --> Listening: he listens instead
    Idle --> Ringing: timer or alarm due
    Ringing --> Idle: "stop" / snooze / Shut off
    Idle --> Offline: no internet (only the basics work)
    Idle --> MicOff: two claps or the dashboard switch
    MicOff --> Idle: two claps / switch on
```

**What exactly he's doing** (D-112, D-113). Within each state he's in a situation, with words under his face (also next to the dashboard's circle, and as Conversation bars if you tick the box under Listening & sounds). The busier ones have their own face too. Nothing is ever blank:

| State (colour) | Situations: the words shown |
|---|---|
| Idle (grey) | Say my name if you need me · Following the conversation · Heard my name mentioned: is it for me? · Thinking about joining in |
| Listening (green) | Heard my name: go on (counts down) · Working out what you said · Waiting to see if you're done (counts down) · Listening for your reply (counts down) · Learning a voice |
| Thinking (purple) | Working on an answer · Searching the web · Looking it up · Getting the words out |
| Speaking (blue) | Answering · Joining in · Saying hi · Saying what I did · Saying something went wrong · Guiding voice learning |
| Interrupted (orange) | Someone talked over me |
| Ringing (red) | Say "stop" or "snooze" |
| Not listening (dark grey) | Clap twice to turn me back on · Switched off on the dashboard |
| Offline (slate) | No internet: timers and alarms still work |

The monitor has three of its own: **Starting up** (connecting to Pip), **Can't reach Pip** (trying again), and **Dozing** after 10 quiet minutes. How it all works in the code, and how to change it: [HOW-PIP-WORKS.md §3](HOW-PIP-WORKS.md#3-the-face-state-machine).

Sounds without a human voice in them (a click, a cough, a hiss) are dropped before speech-to-text, so Pip no longer "hears" a phantom "Thank you." (D-85). Some sounds still get through: on 2026-11-12, 1 in 10 of everything transcribed was exactly 10 letters ("Thank you."), almost all from a voice Pip didn't recognise. So "Thank you.", "you", "Bye." and "Thanks for watching" on their own, from a voice he doesn't know, are now treated as noise; from a known voice they're kept.

### Screen and dashboard
- **What Pip hears and does** (D-108): the Conversation box shows everything heard (grey = not for Pip, green = to Pip, "mentioned Pip"), his replies, and small bars for what happened (chimed, waiting for you to finish, stayed quiet, interrupted, mic off/on and for how long, timers ringing, offline). Live only, never saved. The **coloured circle** at the top shows his state: grey idle, green listening, purple thinking, blue speaking, orange interrupted, red ringing, dark grey mic off, slate offline, with what exactly he's doing next to it. The face on the monitor uses the same colours.
- **The face on the monitor** (D-110, built 2026-11-08): Ziggletron's face, with Pip's state colours and a face and words for each situation (see Pip's state above), weather clothing (Santa hat in the holidays, umbrella in rain, sunglasses when it's sunny and warm), reactions (six-seven, pleased when thanked) and a mouth that moves with his voice. He dozes after 10 quiet minutes. Next to it: the clock, the weather, timers and alarms with countdowns, and today's and tomorrow's events (never private ones). Captions under the face show what was said to Pip and his reply for a minute (only those). A ringing alarm shows a banner. The screen drifts slightly so nothing burns in. Six seven: see below (the `six_seven` module sets it off, with the chant).
- **Changing the screen by voice** (D-111, built 2026-11-08): "show the morning screen", "put the weather up", "take the calendar off", "make the clock bigger", "make your face small", "colour the clock blue", "put the shopping list up", "put a note up called Hall of Fame with …", "save this as the study screen", "undo that", "what can go on the screen?", and **several changes in one request** ("make the clock big at the top, take the weather off and put the Pi health up": one change, one undo; owner's feedback 2026-11-10). Ready-made screens: **Default** (big face; clock, weather, timers, calendar), **Morning** (clock, weather, calendar, to-do list), **Focus** (big clock and timers), **Night** (dimmed, clock only). Boxes: clock, weather, timers & alarms, calendar, a to-do list (only lists Pip may mention to everyone), Notes, Pi health, and Conversation (what's said to Pip and his replies, plus **room talk in grey**, unless you ask for it without; room talk reaches the monitor only while that box is up, and is never saved). Pip moves other boxes out of the way himself; if something still won't fit he offers a fix and waits for "okay". "Undo that" goes back one change (up to 10). Pip's dashboard has a **Screen** page with a preview, the screens to pick from, and Undo.
- **Typing to Pip** (D-131): the chat box on the dashboard's Overview and Talk pages (above the conversation). He answers it like the same words said to him, as the person picked next to it; the reply shows under the box, and he says it out loud only if "say it out loud" is ticked. While an alarm rings, typing "snooze" snoozes it and "okay" stops it. Each typed message is its own request: what Pip is saying to the room meanwhile carries on, and anything it asks him to do is done as the person picked.
- **Talking to Pip on a phone** (D-149): the Talk page's **📱 Talk to Pip on this phone** opens `/phone` on Pip's https address (`https://<pi-name>.<tailnet>.ts.net:8791/phone`; phones only allow a microphone on https). It's the monitor's screen, the face on top and the boxes below when the phone is upright, with one big **Talk to Pip here** button. Tap it and the phone is Pip's microphone and speaker: the dorm's speakerphone isn't listened to and he speaks only on the phone, while the monitor shows him as usual with a small "☎ On a phone" (and the dashboard's status bar "📱 on a phone"). He knows who's talking by voice, as in the room, and everything said counts exactly as in the room. Videos and song clips play on the phone (muted on the monitor). Alarms ring in both places, and "stop" works from either. He goes back to the room when you tap again, close the page or lock the phone, after 10 minutes with nobody talking (a setting), or when another phone takes over. Not while listening is switched off.
- **How the dashboard is laid out** (D-148, the owner's pick of three mockups, 2026-11-24): the same menu on every page, down the left on a laptop and as tabs at the bottom on a phone (Overview, Talk, Home, People, and More for every other page), with the modules grouped (Around the house, Fun, Pip himself) and System (Health & trace, Claude, Changes, Guide) and Settings. A status bar along the top of every page shows Pip's state and the Listening switch; a ringing alarm's Shut off / Snooze and the sentences to read while he learns a voice appear there too, whatever page is open. **The Overview** has just the basics: what needs you (memories to approve or check, a change waiting, a program not running, Claude's usage pause, a voice not learned), timers and alarms, the chat box with the last few lines, the calendar's next two weeks, the open to-dos (tick one off there) and routines. The lamps are switched on the Home page. Everything else has its own page: **Talk** (all that's heard, and the chat box), **People** and **a profile per person** (voice, role, their memories, their Google account with its calendars and to-do lists), **Memory**, **Health & trace** (programs, Claude's usage, the decision trace), and **every module** (one without its own page gets a simple one: what it does, things to say, its settings).
- **The dashboard has no logins** (D-116). It works from your phone and computer over Tailscale, and only devices on your Tailscale network can open it: **`https://<pi-name>.<tailnet>.ts.net`** (a proper https address, once you've run `sudo sh ~/pip/deploy/install-https.sh`) or `http://<pi-tailscale-ip>:8790`. A **same-site check** stops any other website open on your phone from changing Pip: changes are only accepted from Pip's own pages (D-10, D-53).
- **YouTube videos on the monitor** (D-141, built 2026-11-23): "Pip, pull up a YouTube video explaining matrix multiplication" puts the best video up, big, with his face small beside it, and he says which it is. Then, with his name: "pause the video" (or "stop the video"), "play", "fast forward" (10 s, or "fast forward a minute"), "go back", "go to 4:30", "start it over", "louder" / "quieter", "mute the video" (it keeps playing, silent) / "unmute", "set the volume to 30", "a different one", and "take down the video", which puts the screen back as it was. Those are done at once, also as a reply right after he speaks; other wordings go through Claude. While he's listening or talking the video plays quieter, and Pip doesn't hear the video itself (tested). A minute after it ends, or after 30 minutes paused (a setting), it's taken down by itself. The dashboard's **Video** page shows what's up, with buttons and a box to find one. Needs a free YouTube key in `~/pip-data/secrets.toml` (`[youtube] api_key`); nothing is kept, and Pip restarting takes the video down.
- **What Pip sends to Claude** (the dashboard's **Claude** page, `/prompts`; owner's feedback 2026-11-10): the fixed part of every request in full (personality, rules, what he can do, each module's instructions and the memories that always go, with their sizes), and the last 20 requests as sizes and Claude's own token counts (sent, cached, written, reply) and cost. The same sizes and counts go into the decision trace with each answer, so a change can be compared before and after (D-146). What people said is never shown or kept; the list is in memory only.

### Settings and personality (built in step 8, 2026-11-09)
- **The face** (D-129): Settings → Face picks his eye shape (rounded, round, square, tall) and colours (a colour per state, or one colour), with drawings that change as you choose. He has more expressions (confused, amused, surprised, sleepy in quiet hours) and small corner icons for listening off, no internet, quiet hours, and Claude's or speech-to-text's daily limit; both can be switched off.
- **Your data** (D-129): Settings → Your data downloads everything Pip knows as one file (who lives here, memories, conversation notes, settings, personality; never voiceprints or passwords) and can delete everything (type DELETE): memories, voices and conversation notes go; people, settings, timers and the calendar stay.
- **The Settings page** (Settings in the dashboard's menu, D-117, D-126; a row of shortcuts at the top jumps to each section, D-148): every setting Pip has, grouped (Voice & sounds, Listening, Taking turns, Conversation & joining in, Face, Location & weather, Brain, Personality, a group for each module, and Advanced folded away), each with a one-line explanation and its default. Pip checks a change before saving it. Saving restarts only the part of Pip that uses it, **once he's quiet** (he waits up to 2 minutes), so a change never cuts him off mid-sentence. Sounds, claps and the state bars still change instantly. A new voice is downloaded first. "Try it" plays a ringtone or says a sentence in his current voice. Numbers are sliders, and the conversation settings show what they do as you change them (D-126): a timeline of how long after you stop he answers each kind of turn, what happens when someone talks over him, who he answers after he's spoken, which commands skip Claude, how often he'd think of joining in, and the quiet hours on a clock. A changed setting shows what it was; a saved one flashes and says "applying…", then "applied" once Pip is using it.
- **His personality** is editable there: who he is, how he talks, joining in. "Try it" asks a question and shows his answer as text (nothing is said out loud). The last 20 versions are kept, and any can be used again. The rules for actions, memory and privacy are fixed in the code, so a personality can't change what he's allowed to do.
- **Brought over from Ziggletron** once (D-117): his memories (approved through the inbox) and his personality text. Done, so the import and the inbox were removed (D-154); what came over stays.

### Switched over from Ziggletron (done)
- Pip has taken over: Ziggletron is switched off (D-82), the monitor shows Pip's face (D-110), and Ziggletron's memories and personality were brought over (D-117). Ziggletron stays installed as the owner's fallback; only the owner starts it.

### Explaining himself (built 2026-11-13, M2, D-128)
- "What can you do?" / "can you…?": answered from a list of his built-in features and each module's summary (`common/capabilities.py`), never by guessing; for anything else he says he can't yet and that you could ask him to learn it.
- "Why didn't you answer me?", "why did you stop?": he looks at what he heard and decided in the last 10 minutes (the decision trace: times and labels, never the words) and explains it.
- "How long do you wait?", "are you okay?", "why do you remember that?": his current settings, how his programs, internet and speech-to-text are doing, and where a memory came from (who, when, how).
- "How does your memory work?", "where's that in your code?": answered from his own docs (PIP-SPEC, HOW-PIP-WORKS) and a read-only look at his code, from the version that's running (D-129).
- Problems (no internet, a usage limit, hearing on the Pi) are never announced out loud: they show on the dashboard and as small icons on the monitor (D-129).

### Remembering conversations (built 2026-11-13, M2, D-128)
- Once the room has been quiet 10 minutes, Claude writes Pip **a few lines of notes** about the conversation: the topics, anything planned, who was there. Never quotes (the only words kept are a Hall of Fame moment someone asks for, D-147), never anything secret; health, money and relationships only as a topic.
- Notes are **kept 30 days**, then deleted. The dashboard's **Conversations** page lists them by day; delete any, or all.
- Pip reads the last day's notes with every request, and looks older ones up when you ask ("what were we talking about last week?", "what did Caleb say about the trip on Tuesday?").
- Nothing is noted while listening is off, or from an alarm heard with listening off.

### Six seven (built 2026-11-10, D-121; changed 2026-11-23, D-142, 2026-11-24, D-150, and 2026-11-25, D-153)
- Pip offers everything he hears (room talk, and what's said to him) to his modules, and a module may answer with something for him to say. The `six_seven` module uses it, and is the one place the joke lives. It goes off **whenever a six is straight followed by a seven**, said to Pip, in the room or typed in the dashboard's chat box ("six seven", "6-7", "67", "six, seven"; not "6:07", "167", "6.7", "6/7", "sixty seven" or "seven six"), **whatever he's doing**: idle, listening for a reply, thinking or talking. All on the Pi, at once; Claude is never asked. Then **his face on the monitor freaks out**, **the lamps flash on and off like a disco** for about 4 seconds (setting `disco_seconds`, 0 = off; only lamps on Pip's own plug network, never the fan; each goes back as it was after, and one someone switches meanwhile stays as they switched it), and Pip shouts "six seven! six seven! six seven, let's go!" (setting `chant`; no swearing, D-153) if he's free to talk (when he's busy, only the face and the lamps). On the monitor nothing cuts the six-seven face short, not even going from listening to thinking (D-150). A reply without his name right after he spoke ("bro that's so 67") gets the chant. Only a **request** to him by name or typed in the chat box ("Pip, set a timer for 67 minutes") gets no chant: he freaks out and the request is done as usual. It goes off **every time** (the owner: "67 will never be unfunny"); setting `pause_seconds` can add a rest. **Any hour**, quiet hours too (owner, 2026-11-10). It keeps nothing of what was said. Switch it off with `enabled = false` under `[modules.six_seven]`.

### Web search (built 2026-11-12, D-125)
- For current facts (news, scores, opening hours), Claude asks Pip to look it up; the `websearch` module asks the **Brave Search API** and hands Claude a few short results, and Claude answers in a sentence. About 5 s, where Claude's own web search took 10–15 s (9.7, 11.9 and 15.7 s in the trace, 2026-11-12). "Let me look that up." if it takes over a second. Nothing is kept, and only Brave is reached. Needs a key in `~/pip-data/secrets.toml` (`[websearch] api_key`); Claude's own search can be switched back on in Settings (`thinker.web_search`).

### Changing himself (built in M1b, 2026-11-09; in Claude Hub since D-152, 2026-11-24)
- **Asking:** say it to Pip ("Pip, keep track of whose turn it is for the dishes"), or complain about something he does ("you always cut me off"). He offers: **"Want me to write that up as a change?"** Only after a yes does he write it up and send it. Anyone may ask, guests too. Questions about how he works and what-ifs never become a change.
- **Everything else happens in Claude Hub.** His write-up opens a chat in his code, titled "Pip change #N: …", **in plan mode**. Its first message is the write-up, saying who asked and how. Claude reads the code, asks you its questions as question cards and shows a plan. Nothing changes until you approve it. Then it builds the change, runs the tests, commits it, and asks whether to install it. To start one yourself, the Changes page has **New change in Claude Hub**.
- **The Changes page shows where each one is:** planning, building, ready (committed, not installed), live or dropped. It also says whether Claude is working or waiting for you, who asked and when, and has a link to its chat.
- **When it's live** (or dropped), Pip tells the room once, when he's free and not between 23:00 and 07:00.
- **Undo:** the Undo button on a live change takes it back out (a new commit, installed the same way, with the automatic rollback).
- What he writes up is private. It goes only into the Claude Hub chat, it's deleted from his records after 90 days, and Claude is told never to copy it into code, docs or commit messages. Pip never pushes to GitHub unless you ask.

```mermaid
flowchart TD
    A["Someone asks, or complains"] --> O{"Pip: Want me to write<br/>that up as a change?"}
    O -- "no" --> N["Nothing happens"]
    O -- "yes" --> H["Claude Hub opens a chat<br/>in plan mode, with his write-up"]
    H --> Q["You answer Claude's questions<br/>and approve the plan"]
    Q -- "no" --> R["Dropped (Pip says so)"]
    Q -- "yes" --> B["Claude builds it, tests it,<br/>commits it (Pip-Change: N)"]
    B --> I{"Install now? (you)"}
    I -- "yes" --> D["Installed as a new version"]
    D --> HL{"Healthy?"}
    HL -- "yes" --> L["Live: Pip tells the room<br/>(Undo button)"]
    HL -- "no" --> RB["Rolled back by itself"]
```

- He can suggest improvements from recurring problems, but never acts on them himself (M4).

### Reliability
- Alarms and "stop" can never be blocked by slower work. A watchdog restarts stuck parts, and a part that stops listening or speaking restarts itself rather than carrying on deaf. A module's background job (Google sync) that fails starts again by itself.
- **Every update rolls back by itself** (built in M1b, PIP-NEW-080): Pip runs from a separate copy (`~/pip-app`); a new version goes live only once he's healthy on it (checked for up to 2 minutes, then 30 s more), otherwise he switches back to the one before. The last 3 versions are kept. The dashboard header shows which version is running.
- Brain: your **Claude Pro subscription** via Claude Code, using **Opus** at low effort like Ziggletron (D-137), no local model for now (D-128; PIP-NEW-081 later): when Claude is unavailable his own offline commands do the basics.
- **Usage meter** (built in M1b, PIP-NEW-089): the dashboard shows "Claude today: N requests (≈$X)". When Claude says the plan's usage limit is reached, he stops joining in until it resets (or for an hour); replies to people keep trying (D-69). There's no early "80%" warning: the Pro plan doesn't say how much is left (D-05, D-17, D-65).
- Heavy jobs run under a memory cap (lesson from the M0 freeze).

### Devices (M3, started 2026-11-15)
- **Home control** (D-132, D-139, D-140): the lamps and the fan, each on a smart plug. "Pip, turn on the lights" (every lamp, never the fan) / "turn off the desk lamp" / "turn on the tv lamp" / "is the fan on?" / "turn everything off". The devices are the ones paired in the Smart Life app, called by their names there (hyphens don't matter) or other names in Settings → home_control (nicknames); a device with lamp, light or bulb in its names is a light. The dashboard has a **Home** page (each device, how Pip reaches it, the groups) and a Home card on the front page with an On/Off button each. The Pi, on Ethernet, hosts a Wi-Fi network for the plugs (`pip-plugs`); a device on it is switched directly (no internet needed once Pip has started), any other through Tuya's cloud.
- Pip becomes the device hub on the Pi, with no Home Assistant (D-18, D-36): the Eightree plugs already switch over the local Tuya protocol (above); still to come, ESP32/ESPHome devices announcing themselves over MQTT and appearing on the dashboard for approval. New brands are added as one adapter module each.
- Music from the household's own library on Pip's speaker (D-20, D-156): see Music below.

### Routines (built 2026-11-24, D-143)
- A routine is a few steps done together by one phrase: switch a device or group, say a line, read something out. Anyone in the room can run them. Five come built in, and your own are made on the dashboard's **Routines** page (not by voice); the built-ins can be changed there and put back.
- **"Pip, goodnight"**: every lamp off at once, the fan on, then when the next alarm is set for and tomorrow's first event.
- **The wake-up alarm**: an ordinary alarm with "wake up" in its name ("Pip, set my wake-up alarm for 7:30 on weekdays"). As it rings, every lamp comes on (they're plugs, so on or off, no dimming). Once someone stops it, Pip gives the **morning briefing**: the weather (the same source as the monitor), today's events, the open to-dos, and something fun (a cheerful "on this day" from Wikipedia, else a joke). Snoozing doesn't give the briefing, and nobody answering gives none. "Pip, good morning" gives it too. The briefing has nobody in particular asking, so it reads only the events and to-dos everyone may hear.
- **"Pip, I'm heading out"**: everything off, lamps and fan. Anything that rings with nobody answering while you're out is kept, and **"Pip, I'm back"** turns the lamps on and tells you, once.
- Said to Pip in a routine's own words, it runs at once on the Pi without Claude; in other words ("night night, Pip") Claude works out which one. The page's "Run now" does it for real and shows what Pip would say.

### Games (built 2026-11-24, D-144)
- The `games` module plugs in and out on its own: switch it off in Settings → games and Pip is as he was. Only when someone asks ("Pip, let's play trivia"), at any hour; the game goes up on the monitor, Pip's face small beside it.
- **Trivia**: ten questions from Open Trivia DB ("trivia about science, hard"), or eight Claude writes for any other topic ("trivia about Minecraft"). Answer with the letter or the answer, to Pip or just out loud; the first answer counts.
- **20 questions**: Pip thinks of something and says what kind of thing; Claude answers the yes-or-no questions. Name it to win; if nobody does in 20, Pip wins.
- **Would you rather**: Pip asks, the two choices go up, and Claude roasts what you pick. "Next" asks another.
- **Guess the song**: a 30-second clip from Deezer plays on the monitor (never the title); name the song or who sings it. "Play it again" replays it.
- "Skip", "repeat the question", "what's the score", "stop the game" are done at once. Points go to whoever Pip recognises by voice, else "Guest"; finished games count on the Games page's all-time board.

### Party Fowl on the TV (built 2026-11-30, D-155)
- The `party` module puts the owner's party game, **Party Fowl** (like Jackbox: everyone plays on their phones), on the monitor: "Pip, start Party Fowl", or the Party Fowl page. "Pip, end the party" takes it down. Both are done at once, without Claude.
- The game's host screen waits on "Click anywhere to start the party"; **Pip presses it himself** (through the monitor browser's DevTools port), so its sound comes on and it **fills the whole screen**. His face comes back when it's taken down; he still hears and talks meanwhile. If the monitor's page reloads (the 4 am fresh browser), he presses it again, which opens a new room.
- It opens only on the monitor itself, never on a phone or laptop showing the screen (that would be a second host screen). The address is the laptop's own (`[modules.party] url`): the game only lets a TV screen in from there. Nothing is kept.

### Music (built 2026-11-30, D-156)
- The household's own "Spotify": the music files in `~/music` on the Pi (a folder per artist and album, tagged), served by **Navidrome**, a music server that runs beside Pip (set up once with `deploy/music-server.sh`). Its web app, at the dashboard's address plus `/m/music/app/`, is the music app on any of the owner's devices (browse, playlists, listen there). Nothing streams from outside, and nothing about the music leaves the Pi.
- **"Pip, play some jazz" / "play Taylor Swift" / "play the Road trip playlist"**: an artist, album, song, playlist or genre. **"Pip, put on something chill" / "something Sam would like"**: Claude looks through the library first and picks songs that are there, using what it knows of their taste. "Queue up …" adds after what's playing. "Play my liked songs".
- When the songs run out, **the radio** keeps going with more like them (the same artists, then the same genre) until "Pip, stop the radio".
- Said to Pip, done at once without Claude: pause, play, skip / next, back, play that again, stop the music, louder, quieter, volume 30, mute, shuffle, **"what's this song?"**, **"I like this song"** (kept in your liked songs if Pip knows your voice, and starred in the music app), "show the music" (big on the monitor) and "take down the music".
- It plays from the monitor through the speakerphone, **quieter while Pip listens or talks**, with a small now-playing strip at the bottom of the screen. While a video, a game or a party is on the monitor it waits, and carries on after. On a phone that has Pip (D-149), it plays there.
- **Offers**: now and then, when people are hanging out and nothing's on, Pip may offer to put music on (between 10:00 and 22:00, at most once in 4 hours; settings). He never starts it himself.
- **Routines** have a Music step ("play lofi", or "stop"); Goodnight and Heading out stop the music (for routines made from now on, or put back on the Routines page).
- The **Music** page: what's playing, the controls, the queue, search and play, the genres, "Look for new music", and the link to the music app. Paused for an hour, the music is cleared away. Kept: only liked songs (Settings → Your data); never what was said.

### Hall of Fame (built 2026-11-24, D-147)
- The `hall_of_fame` module: the funny moments from talking with Pip, kept apart from his memories. A memory is a fact he uses in every answer; a moment is something to look back on, so it isn't sent to Claude with every request.
- **"Pip, save that to the hall of fame"** keeps the lines that made the moment, **word for word**, with who said each (Pip's own lines too; a voice he doesn't know is "Someone"), under a short title. Only when someone asks: he never saves one on his own. At most 8 lines; passwords, codes and numbers are refused; the same moment isn't saved twice.
- This is the one place where what people said is kept (the owner's exception, D-147). So: **anyone can say "Pip, take that one out of the hall of fame"**; moments are part of Settings → Your data; removing a person removes the moments they're in; nothing of it is in the logs.
- "What's in the hall of fame?" or "tell me the one about the goose": Pip looks it up (a moment longer to answer) and tells it. With each request he gets only a few titles (starred ones first), so he can bring one up himself; switch that off in Settings (`bring_up`).
- "Pip, show the hall of fame" puts one on the monitor for a minute ("take it down" removes it); a Hall of Fame box can also be added to a screen, showing a different moment each day.
- The **Hall of Fame page** lists them: star, edit, add one yourself, show on the monitor, delete.
- **Memories that are really funny moments** can be moved over: every memory on the dashboard's Memory card has a "→ Hall of Fame" button, and `tools/propose_moments.py` has Claude pick the likely ones, which then wait under "to review" for Move or Keep. A moved memory is a retelling, not exact words; a label in front of it ("Pip's quote list (lines that got big laughs): …") is taken off, leaving the quote with who said it.

### The owner's conversation rules (CB-001–050), where they stand (2026-11-12)
From the owner's spec `~/Pip_Conversational_Behavior_Specification_v2.md` (background; decisions win).

| Rules | Status |
|---|---|
| CB-001–010 turn-taking (separate "stopped" / "finished" / "may speak", hold unfinished turns, resumed speech) | **Changed (D-122):** one budget from the end of speech, more unfinished endings, a turn stays open if they start again during speech-to-text. Not yet: prosody (intonation) as a cue; turns over 12 s are split and joined, not one capture |
| CB-011–017 addressing, who has the floor | Already: called vs mentioned (D-80, D-92); voice match never grants trust by itself (D-87, D-118). **Changed (D-124, D-127, D-136):** follow-ups from anyone right after he spoke, taken as for him but Claude may pass; no joining in after a question to someone else. Not yet: TV/media voices told apart (CB-016); per-guest opt-out conflicts with D-90 unless the owner decides |
| CB-018–025 interruptions and repair | **Changed (D-122):** only a voice cuts him off; a "yeah"/laugh/nothing and he carries on; the transcript keeps only what was heard; a laugh still stops him (it's a voice), but he carries on once it's heard as one ("haha", "(laughs)", Whisper's phantom "Thank you."; fixed 2026-11-12, D-126: in the first day he never once carried on; a setting switches carrying on off); Claude told to pick up after a cut and fix corrections briefly; "you're right" only when agreeing. Not yet: spoken backchannels from Pip himself (CB-025) |
| CB-026–034 joining in | Already: mood, quiet hours, cooldown, never acts on overheard talk (D-92). **Changed (D-124):** told off or talked over → out for 15 min (a setting, D-126); late replies dropped; older talk marked as older ("(25 minutes later)") so he doesn't bring it back (D-126). Not yet: a visual-only channel for low-priority ideas (CB-033) |
| CB-035–042 style and delivery | Already in the personality and rules: short answers, no "Great question", not ending on a question, confirmation only after the action is done (D-79, D-84). **Changed:** nothing made up (D-124); the first spoken piece starts sooner (D-122); Claude's notes to itself ("Keep it short and cheeky.") are never said, and a reply of only notes is asked again (D-126) |
| CB-043–050 privacy | Already: D-90/D-91 mic switches, D-114, D-118, D-119, trace without words. Reason codes: `turn.decision` (D-122). Mic-off surviving a restart: already (`core/mic.py`) |

## 4. A request, start to finish

```mermaid
flowchart LR
    A["You: 'Pip, throw ten minutes<br/>on for the laundry'"] --> B["Speakerphone<br/>(echo cancelled)"]
    B --> V["Voice check on the Pi<br/>(noise dropped)"]
    V --> D["Groq: speech → text<br/>(household names spelled right)"]
    D --> T["Room transcript<br/>(who said what)"]
    T --> E{"Online?"}
    E -- "yes" --> G["Claude reads the transcript,<br/>what's set and memories →<br/>ACTION add timer"]
    E -- "no" --> L["Pip's offline commands"]
    G --> F["Pip's code checks it<br/>and creates the timer"]
    L --> F
    F --> I["Piper voice: 'Laundry timer's on, 10 minutes.'"]
    F --> J["Dashboard and the face update"]
```

### What Claude sees
Each time Pip asks Claude something (an answer, a mention, or whether to join in), Claude gets:
- **The room conversation**: the last 40 lines (up to 3 hours back), with who said each ("Landen", "Landen?" if he's only fairly sure, "Someone"), including Pip's own lines and where someone talked over him. Kept in memory only, never saved.
- **Who's speaking** and who lives here; **what's set** (timers, alarms, reminders, and what's ringing); **the calendar: only what's left of today** (D-151; without events you've muted or on an "only when asked" calendar); for any other day, tomorrow included, and for the calendars' names, Claude asks Pip to **look it up** first, which adds about 2 s (D-102); and **open to-dos** (only what this speaker may hear; never private events or ignored calendars). **Join-in checks** get only the rest of today and no to-dos, since they run every ~15 s (D-136); **what Pip remembers about the people talking** (memories about one person only when that person is in the conversation, D-137; plus the speaker's private ones if he's sure who it is); the last day's conversation notes (D-128); the home devices, each one's kind and whether it's on (D-140); the date and time; the weather.
- **The fixed part**, the same for every request: his personality, the rules, what he can do, each module's instructions, and **the memories that go whoever is talking** (rules, household facts, preferences, devices). Claude keeps this part in its cache and re-reads it at about a tenth of the price, so nothing that changes often is in it (D-146).
- **What's asked**: answer (it was said to you), decide (your name came up), or join in or stay quiet.

**Compared with Ziggletron:** the same idea, since step 6: Ziggletron also sent the recent conversation (40 lines, with speaker names) plus what's set and memories. Two differences: Ziggletron picked only memories that matched words in the conversation (Pip sends all active ones, except those about someone who isn't in the conversation, D-137; the ones that always go are in the fixed part, D-146), and Ziggletron added sound tags like "[sound: Doorbell]" (Pip doesn't detect sounds yet). Before step 6, Pip only sent his own back-and-forth with one person.

## 5. Building it

- **Milestones:** M0 measure (done) → architecture design (approved, D-78) → **M1a** groundwork + Ziggletron's features (done) → **M1b** safe self-changes (built 2026-11-09, installed 2026-11-10) → **M2** smarter conversation, memory and self-knowledge (built 2026-11-13, D-128–D-130) → **M3** smart home: devices, lists, music (started 2026-11-15, D-131, D-132; home control on the Pi's own Wi-Fi network, D-139, D-140) → **M4** Pip suggesting improvements (D-08, D-29).
- **Made to be understood and extended** (D-70, D-71): plain-language docs and diagrams for every part; module templates so a new feature (a command, a widget, a device type) is fill-in-the-blanks; swappable speech, voice and AI services; a fresh clone of the repo works without anyone's personal data (PIP-NEW-091–097).
- **May be open-sourced later:** nothing personal ever goes to GitHub, enforced by a commit check.
- **How it's built:** [ARCHITECTURE.md](ARCHITECTURE.md) (approved, D-78).
- **Changing the project:** see [CONTRIBUTING.md](../CONTRIBUTING.md) and [PROJECT-MAP.md](PROJECT-MAP.md).
