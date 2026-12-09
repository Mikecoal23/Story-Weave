# StoryWeave

**StoryWeave is an adaptive reading app for early readers (grades 1–3) that listens to a child read aloud, finds the phonics patterns they struggle with, and writes them a new personalized story every session.**

![TypeScript](https://img.shields.io/badge/TypeScript-6.0-3178C6?logo=typescript&logoColor=white)
![Python](https://img.shields.io/badge/python-3.12%2B-blue)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-17-4169E1)
![Claude](https://img.shields.io/badge/Claude-Haiku_4.5-D97757)
![Azure Speech](https://img.shields.io/badge/Azure-Speech-0078D4)
[![License](https://img.shields.io/badge/License-Apache_2.0-green)](LICENSE)

![StoryWeave Landing Page](ReadME_assets/StoryWeave.png)

## Overview

StoryWeave is a reading app for early readers in grades 1–3. A child reads a short story out loud, one line at a time. Speech recognition scores each word, and the word turns mint if the child read it well or coral if they struggled. The app records which phonics patterns the child has mastered and which still need work. When the story ends, it writes a new one using mostly patterns the child already knows plus a few new "stretch" patterns, so every story fits where that child is. Caregivers get a dashboard that explains in plain language what their child is working on, shows weekly progress and suggests words to practice at home. Child and parent profiles are each protected by a 4-digit PIN.

We built StoryWeave as a team of three for our one-semester senior project course, over four two-week sprints (September to November 2026).

**Built with:** *React + TypeScript (Vite)*, *FastAPI*, *PostgreSQL*, *Azure Speech* for pronunciation scoring, *Claude Haiku 4.5* for story generation and the *Merriam-Webster Elementary Dictionary* for word definitions.

## Final Presentation

Checkout our final presentation [here](https://mikecoal23.github.io/Story-Weave/)

## Commercial

Watch our commercial [here](https://www.youtube.com/watch?v=N_DEja3cK8o)

## Features

### Read-aloud scoring

The child reads each line into the mic, and every word turns mint (read well) or coral (needs practice). Scoring uses Azure Speech pronunciation assessment.

![Read-Aloud Scoring, Words Scored with Green and Coral](ReadME_assets/AudioScoring.gif)

### AI Story Generation with Guardrails

Claude writes each story, and every word is checked against an approved early-reader vocabulary of 846 words. If a draft fails the check, the app retries, and if all retries fail it uses a pre-written story, so the child never sees an error.

![Story Generates After a Few Seconds](ReadME_assets/StoryGeneration.gif)

### Character/Theme Background Generation

Background of the reading UI is tailored to each story that is generated.

![Story Generates with Background Tailored to Childs Interest](ReadME_assets/ThemeGeneration.gif)

### Parent Dashboard

Shows weekly progress, the patterns the child is working on in plain language, and words to practice at home.

![Parent Dashboard Displays Childs Reading Stats, Missed Words, and What They Should Work On](ReadME_assets/ParentDash.gif)

## Team

| Member | Contribution |
| --- | --- |
| **Hailey Hudson** ([hhutso](https://github.com/hhutso)) | Created user interface, end-to-end connection, login logic, and character/theme generation  |
| **Michael Viera** ([Mikecoal23](https://github.com/Mikecoal23)) | Backend scaffold, schema, Azure scoring, Neon setup, dictionary, PINs |
| **Shokhina Jalilova** ([shokhinaj](https://github.com/shokhinaj)) | Planning, vocabulary, story generation + validator, difficulty engine |

## How to Run this Project

### Requirements:
- [Python 3.12+](https://www.python.org/downloads/)
- UV (0.12.23+)
- [Node.js 22.12+](https://nodejs.org/en/download)
- [Docker Desktop](https://docs.docker.com/desktop/setup/install/windows-install/)
- FFmpeg

### 1. Clone the repo

In your terminal:

```bash
git clone git@github.com:Mikecoal23/Story-Weave.git
cd Story-Weave
```


### 2. Start the database

From the repo root:

```bash
docker compose up -d db
```

This runs Postgres in Docker on `localhost:5432`. The default username and password are for local development only. Copying `.env.example` to `.env` lets you change them, but you don't need to.

### 3. Set up the backend

```bash
cd backend
cp .env.example .env
uv sync
uv run alembic upgrade head
```

- `cp .env.example .env` creates your private settings file. It is git-ignored, so keys never get committed.
- `uv sync` installs the Python packages.
- `alembic upgrade head` creates the 13 tables.

Then add your keys to `backend/.env`:

| Setting | Needed for | Without it |
|---|---|---|
| `ANTHROPIC_API_KEY` | Claude writing stories | You always get a pre-written story |
| `AZURE_SPEECH_KEY`, `AZURE_SPEECH_REGION` | Scoring a read line | The audio route returns 503 |
| `MERRIAM_WEBSTER_API_KEY`| Word Definitions | Definitions on words will not show, returns 502 |
| `PIN_ENCRYPTION_KEY` | Pins | If running for multiple users using same database, keys should be the same. |

To generate the `PIN_ENCRYPTION KEY` run the following command in `backend/`:

```bash
uv run python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

### 4. Load the vocabulary and demo data

Still in `backend/`:

```bash
uv run python -m scripts.seed_vocabulary
uv run python -m scripts.dev_fixtures
```

### 5. Run it

Backend, in `backend/`:

```bash
uv run uvicorn app.main:app --reload
```

Open `http://localhost:8000/docs` to see and try every route.

Frontend, in a second terminal, in `frontend/`:

```bash
npm install
npm run dev
```

Open `http://localhost:5173` and you are all set!

### 6. Login

First, create a new account, as seen below:

![Creating an Account Involves Name, PIN Number, Email, and Consent Box](ReadME_assets/CreateAccount.gif)

After creating an account, returning users can login:

![Returning Users can Login with Existing Email](ReadME_assets/Login.gif)

## Future Work
- Placement using grade level and an intro story to determine base reading level
- Let children pause and have a try again option
- Add a cue other than colours, record repeats, and added words
- Better recognition of line's first words, phoneme-level scoring for articulation
- Server-side consent record, account deletion, real login security before deployment
