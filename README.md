# 🤖 Lyla - AI Personal Assistant

> *"I've got your back."* - Lyla, AI hologram companion from Spider-Man 2099

A clean, modern personal assistant dashboard built with React and FastAPI.

## Features

- ☀️ **Weather Dashboard** - Real-time weather for your zip code (default: 97236)
- 📧 **Email Integration** - Coming soon (Gmail support for multiple accounts)
- 📅 **Calendar** - Coming soon (Google Calendar support for multiple accounts)

## Project Structure

```
lyla/
├── frontend/          # React + TypeScript + Vite
├── backend/           # FastAPI server
├── credentials/       # OAuth credentials (gitignored)
└── reference/         # Old daily-minutes app for reference
```

## Quick Start

### 1. Get an OpenWeatherMap API Key

1. Go to [https://openweathermap.org/api](https://openweathermap.org/api)
2. Sign up for a free account
3. Get your API key from the dashboard

### 2. Set up Environment

```bash
# Copy the example env file
cp .env.example .env

# Edit .env and add your OpenWeatherMap API key
nano .env
```

### 3. Start the Backend

```bash
cd backend
./venv/bin/python main.py
```

The backend will run on `http://localhost:8000`

### 4. Start the Frontend

```bash
cd frontend
npm run dev
```

The frontend will run on `http://localhost:5173`

### 5. Open in Browser

Navigate to `http://localhost:5173` and you should see Lyla's dashboard!

## Development

### Backend (FastAPI)

- Location: `backend/`
- Main file: `backend/main.py`
- Dependencies: FastAPI, Uvicorn, requests, google-auth libraries

### Frontend (React + TypeScript)

- Location: `frontend/`
- Built with: Vite + React + TypeScript
- Styling: Pure CSS (no framework needed!)

## Upcoming Features

- [ ] Gmail integration (multiple accounts)
- [ ] Google Calendar integration (multiple accounts)
- [ ] Email filtering and search
- [ ] Calendar event management
- [ ] Dark mode
- [ ] Notifications

## Credits

Built by James, inspired by the Lyla AI hologram from Spider-Man 2099.

Reference implementation: `reference/daily-minutes-old/` (original Daily Minutes app)
