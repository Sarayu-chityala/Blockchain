# Blockchain Complaint System (College Project)

A Flask-based web application with two dashboards (citizen, authority) for submitting and managing complaints. It features simple email/password authentication, file uploads, IPFS integration, OpenAI GPT-4o-mini checks for text validity and image relevance, and Ethereum blockchain integration (via local Ganache) to store permanent, immutable records of complaints.

## Prerequisites
- Python 3.10+
- Neon Postgres (Cloud PostgreSQL) or local PostgreSQL
- Ganache (for local blockchain testing)
- Optional: Local IPFS node (Kubo) running on default API port 5001

## Setup
1. Create and fill `.env` in the project root:
```env
# Postgres (local or cloud)
DATABASE_URL=postgresql://neondb_owner:password@your-neon-db-url...

# Flask
SECRET_KEY=dev-secret
FLASK_ENV=development

# File limits
MAX_FILE_MB=10
MAX_FILES_PER_COMPLAINT=5
MAX_TOTAL_MB=30

# IPFS
IPFS_API=http://127.0.0.1:5001/api/v0

# OpenAI
OPENAI_API_KEY=your_openai_key
WEB3_STORAGE_TOKEN=

# Blockchain / Web3 (Ganache)
GANACHE_URL=http://127.0.0.1:8545
PRIVATE_KEY=your_ganache_private_key
```

2. Install dependencies
```bash
python -m venv .venv

# On Windows:
.venv\Scripts\activate
# On Linux/Mac:
source .venv/bin/activate

pip install -r requirements.txt
```

3. Initialize database
```bash
python app/db_init.py
```

4. Run Ganache
Make sure your Ganache workspace is running on `127.0.0.1:8545` and copy one of the private keys into your `.env` file.

5. Run app
```bash
python app/app.py
```

Open `http://127.0.0.1:5000`.

## Notes
- This is intentionally simple for educational purposes: no Docker, minimal security.
- Uses OpenAI's `gpt-4o-mini` with Vision support to validate the relevance of uploaded evidence images and to filter out spam/abusive text.
- Connects to a local Ganache instance to store a transaction hash as immutable proof of complaint submission.
- Uses HTML/CSS only for UI; minimal JS.