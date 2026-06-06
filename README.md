# Job Hunting Automation

JobPilot is a Multi-Agent Job Hunt Automation System. It automates the process of finding and applying for jobs using a combination of intelligent agents and a modern web interface.

## Project Structure

This repository is divided into two main components:
- `backend/`: A Python FastAPI application that powers the multi-agent system.
- `frontend/`: A Next.js web application that serves as the user interface.

## Backend (FastAPI)

The backend features a robust multi-agent architecture to handle various stages of the job hunting process. The agents include:
- **Scout**: Finds potential job listings.
- **Filter**: Evaluates jobs based on user preferences.
- **Profile**: Manages the user's professional profile and resume.
- **Apply**: Automates the application submission process.
- **Tracker**: Keeps track of submitted applications and their statuses.
- **Orchestrator**: Coordinates the activities of all other agents.

Currently supported platforms include Y Combinator (yc), with an extensible architecture to add more.

### Getting Started (Backend)
1. Navigate to the `backend` directory: `cd backend`
2. Install the required dependencies (using a virtual environment is recommended): `pip install -r requirements.txt`
3. Run the FastAPI server.

## Frontend (Next.js)

The frontend is a modern, responsive web application built with Next.js, React, and Tailwind CSS. It provides an intuitive dashboard to monitor and interact with the job hunting agents.

### Getting Started (Frontend)
1. Navigate to the `frontend` directory: `cd frontend`
2. Install dependencies: `npm install`
3. Start the development server: `npm run dev`
4. Open [http://localhost:3000](http://localhost:3000) in your browser.

## Technologies Used
- **Backend**: Python, FastAPI, SQLite, Multi-Agent Architecture
- **Frontend**: Next.js, React, Tailwind CSS, TypeScript
