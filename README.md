# Enterprise Document Management System (DMS) - Data Mapping Application

## Overview
This project replaces a monolithic, hardcoded Streamlit data-processing script with a modern, full-stack Universal "Common Code" Engine. It dynamically maps messy, highly unstandardized document file paths to structured analytical columns (`Module`, `Assembly_Line`, `Product`, `Customer`, `Document_Type`, and structured Dates) based on rules defined in an Excel Master Sheet.

## 🏗 Technology Stack

- **Frontend:** React, Vite, Tailwind CSS, Lucide Icons
- **Backend:** FastAPI (Python), Pandas, Uvicorn
- **Database:** SQLite (via SQLAlchemy ORM)
- **Data Processing:** Regex, Pandas for high-speed DataFrame manipulation

## 🌟 Key Features & Accomplishments

### 1. Modern Dashboard (React/Tailwind)
- **Sleek UI:** A fully responsive, dark-mode prioritized dashboard using glassmorphism and gradient accents.
- **Interactive Drag-and-Drop:** Intuitive zones to upload raw file lists (`.xlsx`) and master rule sheets.
- **Data Preview:** Real-time data tables that display mapping results *before* committing to a download.
- **Exception Review:** Dedicated tabs showing which files failed to map completely so the user can easily spot missing rules.
- **Unit Context Switching:** A dropdown allowing users to select scopes like `"ALL"` or `"UNIT 18"` which routes to specialized backend logic.

### 2. High-Performance Universal Engine (`engine.py`)
- **Dynamic Rule Ingestion:** Reads the Master Sheet, auto-detects columns, generates synonyms, and stores rules securely in the database.
- **Smart Matching Algorithms:** 
  - **Longest Match First:** Sorts keywords by length descending to prevent substring collisions (e.g., `invoice_de` is read before `invoice`).
  - **Multi-Match Appending:** Capable of finding combinations like `cal & bal` and outputting `ALL`.
- **Built-in Abbreviation Knowledge (`builtin_keywords.py`):** Automatically injects industry-standard structural abbreviations into the rules engine at runtime (e.g., mapping `BRACKETASSYOUTPUT` seamlessly to `BAL`).
- **Post-Processing Logic:** Mirrors business workflows—if a `Module` is found but `Assembly_Line` is missing, it dynamically infers or fills `"ALL"` based on legacy requirements.

### 3. Production Parity Routing (`unit18_engine.py`)
- For **Unit 18**, the engine leverages strict, proven regex logic directly ported from the original legacy application to guarantee 100% hallucination-free output accuracy for highly domain-specific terms. 

### 4. Advanced Date Parsing
- An incredibly robust mathematical and Regex-based date engine capable of digesting extremely noisy file names (e.g., `U18_MAINT_CALIBRATION_RECORD2_MAY-01-2015_SEP-30-2018.pdf`).
- Extracts precise analytical fields: `Year`, `Month`, `From_Date`, and `To_Date` utilizing calendar limit inference.

### 5. Smart Discovery (`discovery.py`)
- Analyzes failed paths to suggest missing tokens to the user, allowing them to rapidly build up the Master Sheet rules without manually scrubbing thousands of lines of Excel paths.

## 📂 Project Structure

```
e:\DMS\
├── frontend/                 # React UI Application
│   ├── src/
│   │   ├── components/       # Reusable UI widgets (Tables, Uploaders)
│   │   ├── App.jsx           # Main routing & layout controller
│   │   └── index.css         # Tailwind directives and custom animations
│   ├── package.json          
│   └── vite.config.js        
│
└── backend/                  # FastAPI Application
    ├── main.py               # REST API Endpoints (/api/process-excel, etc.)
    ├── dms_rules.db          # SQLite Database storing rules
    ├── venv/                 
        ├── database.py       # SQLAlchemy Database configuration & Models
        ├── engine.py         # Universal Matching Engine core logic
        ├── unit18_engine.py  # Hardcoded legacy scripts for 100% Unit 18 parity
        ├── ingester.py       # Master Sheet parsing & auto-column mapping
        ├── discovery.py      # Smart token/rule inference
        └── builtin_keywords.py # Central dictionary of known abbreviations
```

## 🚀 How to Run Locally

1. **Start the Backend:**
   ```bash
   cd e:\DMS\backend
   .\venv\Scripts\activate
   uvicorn main:app --reload
   ```
   *The API will run on http://localhost:8000*

2. **Start the Frontend:**
   ```bash
   cd e:\DMS\frontend
   npm run dev
   ```
   *The UI will run on http://localhost:5173*
