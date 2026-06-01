# 26PR03SRMIST_AutoDev_Intelligence_GitHub_Repository_Analyzer_Build_Feasibility_Engine
SRIB-PRISM Program

AutoDev Intelligence is a full stack developer intelligence tool that: 
1. Accepts an excel sheet of github urls.
2. Scrapes each repository- metadata, file tree, README, dependency files.
3. Identifies tech stack(60+ frameworks, 10+ languages).
4. Simulates the build process using rule based checks.
5. Classifies the repo as Buildable/Buildable with fixes/Non Buildable
6. Recommends actionable fixes with effort estimates.
7. Exports results to a json,csv and live dashboard.

## Project Structure 
```
AutoDev/
├── backend/
│   ├── main.py                     # FastAPI server (entry point)
│   ├── config.py                   # Configuration
│   ├── models.py                   # Pydantic data models
│   ├── modules/
│   │   ├── input_processor.py      # Excel/CSV parsing & URL validation
│   │   ├── github_scraper.py       # GitHub API scraping engine
│   │   ├── tech_stack_identifier.py# Framework & language detection
│   │   ├── build_engine.py         # Rule-based build simulation
│   │   ├── feasibility_analyzer.py # Scoring & classification
│   │   ├── recommendation_engine.py# Fix suggestions & effort estimation
│   │   └── output_generator.py     # Excel & JSON export
│   ├── requirements.txt
│   ├── uploads/                    # Uploaded Excel files (auto-created)
│   └── results/                    # Generated reports (auto-created)
├── frontend/
│   ├── index.html                  # Dashboard UI
│   ├── css/style.css
│   └── js/
│       ├── app.js                  # Main app logic
│       ├── charts.js               # Chart.js visualizations
│       └── upload.js               # Drag-and-drop upload
├── .env.example                    # Environment variable template                   
└── README.md
```
## Setup 

(Docker desktop should be installed and logged with and the docker engine should be active)
cd backend
python -m venv venv
venv\Scripts\activate        # Windows
pip install -r requirements.txt
python main.py

Open **http://localhost:8000** in your browser.

## Github Token 
Without a token, GitHub API allows only **60 requests/hour**. With a token: **5,000/hour**.

1. Go to https://github.com/settings/tokens
2. Generate a new token (classic) with `public_repo` scope
3. Copy `.env.example` → `.env`
4. Set `GITHUB_TOKEN=your_token_here`

The excel file should contain a URL column for Github Repo URLs (that is being uploaded)

## Supported Build Systems
```
| Language | Build System | Detected Via |

| Python | pip / poetry / pipenv | requirements.txt, pyproject.toml, Pipfile |
| JavaScript / TypeScript | npm / yarn | package.json, yarn.lock |
| Java | Maven / Gradle | pom.xml, build.gradle, gradlew |
| Go | Go modules | go.mod |
| Rust | Cargo | Cargo.toml |
| Ruby | Bundler | Gemfile |
| PHP | Composer | composer.json |
| C/C++ | CMake / Make | CMakeLists.txt, Makefile |
| Any | Docker | Dockerfile |
```
## Tech Stack
```
| Layer | Technology |
|---|---|
| Backend | Python 3.11+, FastAPI, Uvicorn |
| Scraping | requests, BeautifulSoup4 |
| Data | pandas, openpyxl |
| Frontend | HTML5, Vanilla CSS, Vanilla JS |
| Charts | Chart.js v4 |
| Async | FastAPI BackgroundTasks |
```
# Team 
```
Pranav Arora(RA2411003012322)
Aditya Chhetri(RA2411003011789)
Suhani Mehrotra(RA2411003011480)
Anushka Kumari Agrawal(RA2411003012570)
```
