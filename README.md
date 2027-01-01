# Math Tutor AI Community Edition

Math Tutor AI is a local math practice application for Windows. It helps learners identify skills to revisit, practice at an appropriate difficulty, and inspect how a solution is built. Hints, interactive models, and review activities give learners several ways to work through the same idea. Progress reflects activity recorded by the app and is intended to guide practice.

## Features

- Skill diagnostics, a curriculum map, and local progress history.
- Generated exercises with adaptive difficulty, answer checking, and worked explanations.
- Guided lessons, interactive visual labs, and Thinking Academy puzzles.
- Local learner profiles and parent controls.
- Russian, German, and English interface options, with separate preferences for exercise and explanation language.

## Requirements

Use Windows 11 with a current browser, CPython 3.14, Node.js 26, and npm 11. Installation needs internet access to obtain dependencies. The tutor uses the CPU and runs locally after setup. Supported minimum RAM and disk requirements have yet to be measured.

## Install and run

Open PowerShell in the project directory.

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r backend/requirements.txt
npm.cmd --prefix frontend ci --ignore-scripts --no-audit --no-fund
npm.cmd --prefix frontend run build
.\Start-Math-Tutor.cmd
```

Open [the local app](http://127.0.0.1:8765/) if your browser does not open automatically. Keep the server window open during use. Press Ctrl+C in that window to stop the server. Port 8765 must be available.

## Architecture and data

- `backend/` contains the FastAPI application, SymPy math engine, curriculum, and tutoring logic.
- `frontend/` contains the React and TypeScript interface. FastAPI serves its Vite build and the API over the loopback interface.
- SQLite stores profiles, exercise attempts, lesson history, and progress in the local `data/` directory. First startup creates the database and generates a new credential in `data/parent.key` for parent controls. Restrict access to this directory using your Windows account and file permissions.

## Scope of v0.1.0

Tutoring uses built-in text explanations. This edition has no language model, microphone input, or speech synthesis. The app is designed for local use on a single computer. Diagnostic and progress indicators are practice heuristics. Translation coverage can vary by activity.

## Contributing

See [CONTRIBUTING.md](CONTRIBUTING.md) for reporting issues and preparing a change. See [CHANGELOG.md](CHANGELOG.md) for the release scope and [THIRD-PARTY.md](THIRD-PARTY.md) for dependency notices. Original Community Edition components are licensed under [Apache License 2.0](LICENSE).
