import os
from sqlalchemy import create_engine, text
from dotenv import load_dotenv

load_dotenv()

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/complaints")
print(DATABASE_URL)
engine = create_engine(DATABASE_URL, future=True)

schema_sql = """
CREATE TABLE IF NOT EXISTS users (
	id SERIAL PRIMARY KEY,
	email TEXT UNIQUE NOT NULL,
	password_hash TEXT NOT NULL,
	role TEXT NOT NULL CHECK (role IN ('citizen','authority')),
	created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS complaints (
	id SERIAL PRIMARY KEY,
	citizen_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
	title TEXT NOT NULL,
	text TEXT NOT NULL,
	status TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending','under_review','resolved','rejected','blocked')),
	created_at TIMESTAMP NOT NULL,
	updated_at TIMESTAMP NOT NULL,
	ai_text_label TEXT,
	ai_text_score FLOAT
);

CREATE TABLE IF NOT EXISTS complaint_evidence (
	id SERIAL PRIMARY KEY,
	complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
	filename TEXT NOT NULL,
	mime_type TEXT NOT NULL,
	size_bytes BIGINT NOT NULL,
	ipfs_cid TEXT,
	web3_storage_cid TEXT,
	ai_image_score FLOAT,
	ai_flags TEXT,
	created_at TIMESTAMP NOT NULL
);

CREATE TABLE IF NOT EXISTS status_history (
	id SERIAL PRIMARY KEY,
	complaint_id INTEGER NOT NULL REFERENCES complaints(id) ON DELETE CASCADE,
	changed_by_user_id INTEGER NOT NULL REFERENCES users(id) ON DELETE CASCADE,
	from_status TEXT,
	to_status TEXT,
	note TEXT,
	created_at TIMESTAMP NOT NULL
);

-- Add metadata_cid to complaints if missing
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS metadata_cid TEXT;

-- Add blockchain transaction hash to complaints
ALTER TABLE complaints ADD COLUMN IF NOT EXISTS blockchain_tx_hash TEXT;

-- Fix the status constraint to include 'blocked'
ALTER TABLE complaints DROP CONSTRAINT IF EXISTS complaints_status_check;
ALTER TABLE complaints ADD CONSTRAINT complaints_status_check CHECK (status IN ('pending','under_review','resolved','rejected','blocked'));
"""

if __name__ == "__main__":
	with engine.begin() as conn:
		for statement in schema_sql.split(";\n\n"):
			stmt = statement.strip()
			if stmt:
				conn.execute(text(stmt))
	print("Database initialized.") 