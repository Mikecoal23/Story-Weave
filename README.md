# StoryWeave

**StoryWeave is an adaptive reading app for early readers (grades 1–3) that listens to a child read aloud, finds the phonics patterns they struggle with, and writes them a new personalized story every session.**

(Picture go here)

(tags too maybe??)

## Overview

StoryWeave is a reading app for early readers in grades 1–3. A child reads a short story out loud, one line at a time. Speech recognition scores each word, and the word turns mint if the child read it well or coral if they struggled. The app records which phonics patterns the child has mastered and which still need work. When the story ends, it writes a new one using mostly patterns the child already knows plus a few new "stretch" patterns, so every story fits where that child is.

Caregivers get a dashboard that explains in plain language what their child is working on, shows weekly progress and suggests words to practice at home. Child and parent profiles are each protected by a 4-digit PIN.

We built StoryWeave as a team of three for our one-semester senior project course. Over four two-week sprints (September to November 2026), each of us owned part of the system: Michael built the speech and phoneme scoring, Shokhina built the adaptive difficulty engine and story generation, and Hailey built the child reading interface and the parent dashboard.

**Built with:** *React + TypeScript (Vite)*, *FastAPI*, *PostgreSQL*, *Azure Speech* for pronunciation scoring, *Claude Haiku 4.5* for story generation and the *Merriam-Webster Elementary Dictionary* for word definitions.

## Final Presentation

Checkout our final presentation here (insert link later)

## Demo

Watch our demonstration here (insert link later)

## Features
### Read-aloud scoring

The child reads each line into the mic, and every word turns mint (read well) or coral (needs practice). Scoring uses Azure Speech pronunciation assessment.

(gif go here)

### Adaptive Stories

The app tracks the child's mastery of each phonics pattern. Each new story reviews up to 2 mastered patterns and introduces the next 2 the child hasn't learned yet.

(gif go here)

### AI Story Generation with Guardrails

Claude writes each story, and every word is checked against an approved early-reader vocabulary of 846 words. If a draft fails the check, the app retries, and if all retries fail it uses a pre-written story, so the child never sees an error.

(gif go here)

### Parent Dashboard

Shows weekly progress, the patterns the child is working on in plain language, and words to practice at home.

(gif go here)

## Team

(TABLE)

## Sprint Overview

(GANTT CHART)

## How to Run this Project

### Requirements:
- Python 3.12+
- UV
- Node.js 22.12+
- Docker Desktop
- FFmpeg


