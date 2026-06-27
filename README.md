# SpeakUp AI — Your Intelligent English Tutor

SpeakUp AI is a web-based English learning platform that helps you improve speaking, grammar, and vocabulary through interactive AI conversations. It uses **Groq (Llama 3.1)** for fast feedback and **Edge TTS** for natural voice responses.

## Key Features

- **Real-time conversation practice** — Chat with SpeakUp, your AI tutor, who corrects grammar and suggests better phrasing.
- **Neural text-to-speech** — Hear responses in a natural English voice (Microsoft Edge TTS).
- **Word of the Day** — Daily vocabulary with definition, example, and pronunciation.
- **Five practice modes** — Coffee Chat, Email Assist, Job Interview, Reflex Drill, and Topic Talk.
- **Mobile-first design** — Responsive layout optimized for phone browsers.
- **Smart caching** — Daily word cache, TTS audio cache, and API response cache to reduce latency and cost.

## Feature Usage

### 1. Setup

1. Install dependencies and add your `GROQ_API_KEY` to a `.env` file (see [Installation](#installation--setup)).
2. Run the app and open `http://localhost:7860` in **Chrome or Edge** (required for microphone speech recognition).
3. Allow microphone access when prompted.

### 2. Dashboard

When you land on the home page:

| Area | What it does |
|------|----------------|
| **Word of the Day** | Tap the speaker icon to hear the word, definition, and example read aloud. |
| **Native language** | Select your language (Hindi, Telugu, Tamil, Spanish, French). This helps the AI tailor Reflex Drill and explanations. Saved in your browser. |
| **Gems & streak** | Earn **5 gems** per response with a score above 70. Your **daily streak** increases when you practice on consecutive days. |
| **Mode cards** | Tap a card to start that practice mode. |

### 3. Practice flow (all modes)

Every mode follows the same voice loop:

```
Dashboard → Pick mode → AI intro → Tap mic → Speak → AI analyzes → Voice reply + feedback
```

1. **Start** — The AI sends a mode-specific welcome message and speaks it aloud.
2. **Speak** — Tap the microphone, say your sentence, and tap again to stop (or wait for auto-stop).
3. **Feedback panel** — Shows your score (0–100), a better version of your sentence, and grammar tips.
4. **Continue** — Tap the mic again for the next turn. Tap **Back** to return to the dashboard.

**Status labels:** `Listening...` → `Thinking...` → `Streaming Voice...` → `Tap to Reply`

### 4. Practice modes

#### Coffee Chat (`conversation`)

- **Purpose:** Casual English conversation with gentle grammar correction.
- **How to use:** Answer naturally — e.g., talk about your day, hobbies, or plans.
- **AI behavior:** Responds conversationally and shows an improved version of your sentence when needed.

#### Email Assist (`email_drafter`)

- **Purpose:** Turn spoken notes into a professional email.
- **How to use:** Say who you're emailing and what you want to say — e.g., *"Email my manager that I need Friday off."*
- **AI behavior:** Returns a full email draft in the **Better Way** panel and coaching notes in the chat.

#### Job Interview (`job_interview`)

- **Purpose:** Mock HR interview with grammar feedback.
- **How to use:** Answer interview questions as you would in a real interview.
- **AI behavior:** Scores your answer, suggests a polished version, gives brief feedback, and asks the next question.

#### Reflex Drill (`reflex_drill`)

- **Purpose:** Speed translation from your native language to English.
- **How to use:** The AI gives a sentence in your selected native language; you speak the English translation.
- **AI behavior:** Checks your translation, shows the best version, and gives the next sentence to translate.

#### Topic Talk (`topic_talk`)

- **Purpose:** One-minute speech practice on any topic.
- **How to use:** Pick a topic (e.g., your hometown, a book, your job) and speak for about a minute.
- **AI behavior:** Evaluates fluency and vocabulary (not the topic itself), polishes your speech, and asks a follow-up question.

### 5. Scoring & rewards

| Score | Meaning |
|-------|---------|
| **80–100** | Strong — few or no errors |
| **60–79** | Good — minor improvements suggested |
| **Below 60** | Needs work — review the Better Way panel |

- **Gems:** +5 gems when score > 70 (stored in browser localStorage).
- **Streak:** +1 day when you practice on consecutive calendar days.

### 6. Browser & device notes

- **Supported:** Chrome, Edge (desktop and mobile) — Web Speech API required.
- **Limited:** Firefox and Safari may not support speech recognition.
- **Debug page:** Visit `/test` to check microphone, speech recognition, and API connectivity.

## Tech Stack

| Layer | Technology |
|-------|------------|
| Backend | Python, Flask |
| AI | Groq API (Llama 3.1 8B Instant) |
| TTS | edge-tts (en-US-AriaNeural) |
| Frontend | HTML5, CSS3, Vanilla JavaScript |
| Storage | JSON file cache (daily word), disk cache (TTS audio) |

## Installation & Setup

### Prerequisites

- Python 3.9+
- A [Groq API key](https://console.groq.com/) (free tier available)
- Chrome or Edge browser for voice input

### 1. Clone the repository

```bash
git clone https://github.com/mani1028/speakupai.git
cd speakupai
```

### 2. Create a virtual environment

```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate
```

### 3. Install dependencies

```bash
pip install -r requirements.txt
```

### 4. Configure environment variables

Create a `.env` file in the project root:

```env
GROQ_API_KEY=gsk_your_groq_api_key_here
FLASK_SECRET=your_random_secret_key_here
FLASK_DEBUG=false
OFFLINE_MODE=false
```

| Variable | Required | Description |
|----------|----------|-------------|
| `GROQ_API_KEY` | Yes (for AI) | Groq API key. Without it, the app starts but AI returns fallback messages. |
| `FLASK_SECRET` | Recommended | Flask session secret for production. |
| `FLASK_DEBUG` | No | Set `true` for development auto-reload. |
| `OFFLINE_MODE` | No | Set `true` to use canned responses without calling Groq. |

### 5. Run the application

```bash
python app.py
```

Open `http://localhost:7860` in Chrome or Edge.

## Vercel Deployment

This app is configured for [Vercel](https://vercel.com) serverless deployment.

### Deploy

1. Import the GitHub repo in Vercel (or run `vercel` from the CLI).
2. Add these **Environment Variables** in Vercel → Project → Settings → Environment Variables:

| Variable | Required | Description |
|----------|----------|-------------|
| `GROQ_API_KEY` | **Yes** | Groq API key for AI responses |
| `FLASK_SECRET` | Recommended | Random secret string for Flask sessions |

3. Deploy. Vercel auto-detects the Flask app from `app.py` at the project root.

### Vercel notes

- Writable cache files use `/tmp` (serverless filesystem is read-only elsewhere).
- TTS and AI calls may take a few seconds; function timeout is set to 60s.
- Use Chrome or Edge on the deployed site for microphone speech recognition.
- Health check: visit `/api/health` to confirm the function is running.

## Docker Support

```bash
docker build -f dockerfile -t speakup-ai .
docker run -p 7860:7860 --env-file .env speakup-ai
```

## API Reference

| Endpoint | Method | Body | Description |
|----------|--------|------|-------------|
| `/api/start` | POST | `{ "mode", "native_lang" }` | Mode-specific intro message |
| `/api/analyze` | POST | `{ "text", "mode", "native_lang", "history" }` | Grammar analysis and reply |
| `/api/analyze_text` | POST | Same as `/api/analyze` | Alias for compatibility |
| `/api/speak` | POST | `{ "text" }` | Returns MP3 audio (Edge TTS) |
| `/api/health` | GET | — | Health check (status, AI availability) |

Rate limits: 20 analyze requests/minute, 30 TTS requests/minute per IP.

## Project Structure

```
speakupai/
├── app.py                  # Flask routes and API (Vercel entry point)
├── pyproject.toml          # Vercel Python entrypoint config
├── vercel.json             # Vercel project config
├── ai_engine.py            # Groq AI logic and prompts
├── requirements.txt        # Python dependencies
├── daily_word_cache.json   # Cached Word of the Day (auto-created)
├── dockerfile              # Docker build file
├── static/
│   ├── css/style.css
│   ├── js/app.js           # Voice UI and API client
│   ├── sw.js               # Service worker (optional PWA)
│   └── audio_cache/        # Generated TTS files (auto-created)
└── templates/
    ├── layout.html
    ├── dashboard.html      # Home page
    ├── speaking.html       # Practice screen
    └── test.html           # Browser compatibility tests
```

## Contributing

Contributions are welcome. Please open a Pull Request with a clear description of your changes.

## License

This project is licensed under the MIT License — see the [LICENSE](LICENSE) file for details.

Built for English learners everywhere.
