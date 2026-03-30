import os
from datetime import datetime
from urllib.parse import urlparse

from flask import Flask, render_template, request, redirect, url_for, session, send_from_directory, jsonify
from sqlalchemy import create_engine, text
from sqlalchemy.exc import SQLAlchemyError
from dotenv import load_dotenv

load_dotenv()

app = Flask(__name__, static_folder="static", template_folder="templates")
app.secret_key = os.getenv("SECRET_KEY", "dev-secret")

DATABASE_URL = os.getenv("DATABASE_URL", "postgresql+psycopg2://postgres:postgres@localhost:5432/complaints")
engine = create_engine(DATABASE_URL, future=True)

ALLOWED_EXTENSIONS = {"png", "jpg", "jpeg", "webp", "txt", "pdf"}
MAX_FILE_MB = int(os.getenv("MAX_FILE_MB", "10"))
MAX_FILES_PER_COMPLAINT = int(os.getenv("MAX_FILES_PER_COMPLAINT", "5"))
MAX_TOTAL_MB = int(os.getenv("MAX_TOTAL_MB", "30"))

# Simple helpers

def is_logged_in():
	return "user_id" in session


def current_user():
	if not is_logged_in():
		return None
	with engine.connect() as conn:
		row = conn.execute(
			text("SELECT id, email, role FROM users WHERE id=:id"), {"id": session["user_id"]}
		).mappings().fetchone()
		return row if row else None


def allowed_file(filename: str) -> bool:
	return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_EXTENSIONS


@app.get("/")
def index():
	return render_template("index.html")


# Auth (very simple, no email verification, plaintext-like password storage for college demo)
@app.route("/register", methods=["GET", "POST"])
def register():
	if request.method == "GET":
		return render_template("register.html")
	email = request.form.get("email", "").strip().lower()
	password = request.form.get("password", "")
	role = request.form.get("role", "citizen")
	if role not in ("citizen", "authority"):
		role = "citizen"
	if not email or not password:
		return render_template("register.html", error="Email and password required")
	try:
		with engine.begin() as conn:
			conn.execute(text("INSERT INTO users(email, password_hash, role, created_at) VALUES(:e, :p, :r, :t)"),
				{"e": email, "p": password, "r": role, "t": datetime.utcnow()})
		return redirect(url_for("login"))
	except SQLAlchemyError as e:
		return render_template("register.html", error="Registration failed: possibly duplicate email")


@app.route("/login", methods=["GET", "POST"])
def login():
	if request.method == "GET":
		return render_template("login.html")
	email = request.form.get("email", "").strip().lower()
	password = request.form.get("password", "")
	with engine.connect() as conn:
		res = conn.execute(text("SELECT id, password_hash, role FROM users WHERE email=:e"), {"e": email})
		row = res.fetchone()
		if not row or row.password_hash != password:
			return render_template("login.html", error="Invalid credentials")
		session["user_id"] = row.id
		session["role"] = row.role
		return redirect(url_for("dashboard"))


@app.get("/logout")
def logout():
	session.clear()
	return redirect(url_for("index"))


@app.get("/dashboard")
def dashboard():
	user = current_user()
	if not user:
		return redirect(url_for("login"))
	if user["role"] == "authority":
		return redirect(url_for("authority_dashboard"))
	return redirect(url_for("citizen_dashboard"))


# Citizen pages
@app.get("/citizen/")
def citizen_dashboard():
	user = current_user()
	if not user or user["role"] != "citizen":
		return redirect(url_for("login"))
	with engine.connect() as conn:
		rows = conn.execute(text("SELECT id, title, status, created_at FROM complaints WHERE citizen_id=:cid AND status != 'blocked' ORDER BY created_at DESC"), {"cid": user["id"]}).mappings().all()
	return render_template("citizen/dashboard.html", complaints=rows)


@app.route("/citizen/complaints/new", methods=["GET", "POST"])
def citizen_new_complaint():
	user = current_user()
	if not user or user["role"] != "citizen":
		return redirect(url_for("login"))
	if request.method == "GET":
		return render_template("citizen/new_complaint.html")
	title = request.form.get("title", "").strip()
	complaint_text = request.form.get("text", "").strip()
	files = request.files.getlist("evidence")
	if not title or not complaint_text:
		return render_template("citizen/new_complaint.html", error="Title and text required")

	# Basic file checks
	total_bytes = 0
	valid_files = []
	for f in files[:MAX_FILES_PER_COMPLAINT]:
		if f and allowed_file(f.filename):
			f.seek(0, os.SEEK_END)
			size = f.tell()
			f.seek(0)
			total_bytes += size
			valid_files.append((f, size))
	if total_bytes > MAX_TOTAL_MB * 1024 * 1024:
		return render_template("citizen/new_complaint.html", error="Total files too large")

	# AI validation (simple via OpenAI; falls back to ok)
	from services import (
		validate_complaint_text,
		upload_to_local_ipfs,
		pin_via_web3_storage,
		upload_json_metadata,
		validate_image_relevance,
		check_ipfs_daemon,
	)
	
	# Check IPFS daemon status first
	# if not check_ipfs_daemon():
	# 	return render_template("citizen/new_complaint.html", error="IPFS daemon is not running. Please start IPFS daemon before submitting complaints.")
	
	print("[AI_CALL] validate_complaint_text START")
	ok_text, ai_text_label, ai_text_score, reason = validate_complaint_text(complaint_text)
	print("[AI_CALL] validate_complaint_text RESULT:", ok_text, ai_text_label, ai_text_score, reason[:100] if reason else "")
	
	# Store complaint first (with blocked status if AI validation fails)
	with engine.begin() as conn:
		complaint_status = 'pending' if ok_text else 'blocked'
		complaint_id = conn.execute(text(
			"""
			INSERT INTO complaints(citizen_id, title, text, status, created_at, updated_at, ai_text_label, ai_text_score)
			VALUES(:cid, :title, :text, :status, :now, :now, :label, :score) RETURNING id
			"""
		), {"cid": user["id"], "title": title, "text": complaint_text, "status": complaint_status, "now": datetime.utcnow(), "label": ai_text_label, "score": ai_text_score}).scalar()
	
	if not ok_text:
		# Text validation failed, complaint is already stored with 'blocked' status
		label = (ai_text_label or "invalid").lower()
		desc = "Your complaint text didn't pass our checks. Please revise and try again."
		if label == "gibberish":
			desc = "Your complaint doesn't appear to describe an issue clearly. Add what happened, where, and when so we can help."
		elif label == "abusive":
			desc = "Your text includes abusive or inappropriate language. Please rephrase respectfully and resubmit."
		elif label == "spam":
			desc = "Your text looks unrelated or promotional. Focus on the specific issue you want to report."
		elif label == "threat":
			desc = "Your text seems to include threatening language. Remove threats and describe the issue calmly."
		elif reason:
			desc = reason
		return render_template("citizen/new_complaint.html", error=desc)

	# Save files to IPFS/Web3.Storage and record metadata (best-effort)
	file_entries = []
	
	# Only process files if any were uploaded
	if valid_files:
		print(f"[DEBUG] Processing {len(valid_files)} uploaded files")
		for f, size in valid_files:
			filename = f.filename
			mime_type = f.mimetype
			# Read bytes first for relevance check and Web3 upload
			try:
				f.seek(0)
				file_bytes = f.read()
			finally:
				f.seek(0)
			if mime_type.startswith("image/"):
				print("[AI_CALL] validate_image_relevance START for", filename)
				ok_img, label, score, rsn = validate_image_relevance(file_bytes, mime_type, title, complaint_text)
				print("[AI_CALL] validate_image_relevance RESULT:", ok_img, label, score, (rsn or "")[:100])
				if not ok_img:
					# Update complaint status to blocked since image validation failed
					with engine.begin() as conn:
						conn.execute(text("UPDATE complaints SET status='blocked' WHERE id=:id"), {"id": complaint_id})
					
					msg = "This image doesn't seem to support your complaint. Please attach photos that clearly show the issue."
					if (label or "").lower() == "unsafe":
						msg = "Your image may contain unsafe or inappropriate content. Please choose a different photo."
					elif rsn:
						msg = rsn
					return render_template("citizen/new_complaint.html", error=msg)
			# Uploads
			print(f"[DEBUG] Uploading file: {filename} ({size} bytes)")
			ipfs_cid = upload_to_local_ipfs(filename, f.stream, mime_type)
			web3_cid = pin_via_web3_storage(filename, file_bytes, mime_type) if file_bytes else None
			print(f"[DEBUG] Upload results - IPFS CID: {ipfs_cid}, Web3 CID: {web3_cid}")
			
			# Store evidence in database with a new connection
			with engine.begin() as conn:
				conn.execute(text(
					"""
					INSERT INTO complaint_evidence(complaint_id, filename, mime_type, size_bytes, ipfs_cid, web3_storage_cid, created_at)
					VALUES(:comp, :fn, :mt, :sz, :cid, :wcid, :now)
					"""
				), {"comp": complaint_id, "fn": filename, "mt": mime_type, "sz": size, "cid": ipfs_cid, "wcid": web3_cid, "now": datetime.utcnow()})
			file_entries.append({"filename": filename, "mime_type": mime_type, "size_bytes": size, "ipfs_cid": ipfs_cid, "web3_storage_cid": web3_cid})
	else:
		print("[DEBUG] No files uploaded - skipping image validation")

	# Build and upload complaint metadata JSON
	metadata = {
		"complaint_id": complaint_id,
		"title": title,
		"text": complaint_text,
		"status": "pending",
		"created_at": datetime.utcnow().isoformat() + "Z",
		"files": file_entries
	}
	meta_ipfs_cid, meta_web3_cid = upload_json_metadata(metadata)
	
	# Store complaint transaction on blockchain
	blockchain_tx_hash = None
	try:
		from blockchain_service import blockchain_service
		print(f"[BLOCKCHAIN] Service connected: {blockchain_service.is_connected()}")
		print(f"[BLOCKCHAIN] Account: {blockchain_service.account.address if blockchain_service.account else 'None'}")
		
		if blockchain_service.is_connected():
			print(f"[BLOCKCHAIN] Storing complaint transaction for complaint {complaint_id}...")
			success, tx_hash = blockchain_service.store_complaint_transaction(
				title, complaint_text, meta_ipfs_cid or ""
			)
			print(f"[BLOCKCHAIN] Transaction result - Success: {success}, Hash: {tx_hash}")
			
			if success:
				blockchain_tx_hash = tx_hash
				print(f"[BLOCKCHAIN] Transaction stored: {tx_hash}")
			else:
				print(f"[BLOCKCHAIN] Failed: {tx_hash}")
		else:
			print("[BLOCKCHAIN] Not connected - check GANACHE_URL and ensure Ganache is running")
	except Exception as e:
		print(f"[BLOCKCHAIN] Exception: {e}")
		import traceback
		traceback.print_exc()
	
	if meta_ipfs_cid:
		with engine.begin() as conn:
			conn.execute(text("UPDATE complaints SET metadata_cid=:cid WHERE id=:id"), {"cid": meta_ipfs_cid, "id": complaint_id})
	
	# Store blockchain transaction hash (always try, regardless of meta_ipfs_cid)
	if blockchain_tx_hash:
		try:
			with engine.begin() as conn:
				# First ensure the column exists
				conn.execute(text("ALTER TABLE complaints ADD COLUMN blockchain_tx_hash TEXT"))
		except Exception:
			pass  # Column might already exist
		
		try:
			with engine.begin() as conn:
				conn.execute(text("UPDATE complaints SET blockchain_tx_hash=:tx_hash WHERE id=:id"), {"tx_hash": blockchain_tx_hash, "id": complaint_id})
				print(f"[BLOCKCHAIN] Saved tx_hash to DB: {blockchain_tx_hash}")
		except Exception as e:
			print(f"[BLOCKCHAIN] Error saving tx_hash to DB: {e}")

	return redirect(url_for("citizen_dashboard"))


@app.get("/citizen/complaints/<int:complaint_id>")
def citizen_view_complaint(complaint_id: int):
	user = current_user()
	if not user or user["role"] != "citizen":
		return redirect(url_for("login"))
	with engine.connect() as conn:
		comp = conn.execute(text("SELECT * FROM complaints WHERE id=:id AND citizen_id=:cid"), {"id": complaint_id, "cid": user["id"]}).mappings().first()
		if not comp:
			return redirect(url_for("citizen_dashboard"))
		evidence = conn.execute(text("SELECT * FROM complaint_evidence WHERE complaint_id=:id"), {"id": complaint_id}).mappings().all()
		status_history = conn.execute(text("SELECT * FROM status_history WHERE complaint_id=:id ORDER BY created_at DESC"), {"id": complaint_id}).mappings().all()
		print(f"[DEBUG] Citizen viewing complaint {complaint_id}: {len(evidence)} evidence files")
		for e in evidence:
			print(f"[DEBUG] Evidence: {e.filename}, IPFS CID: {e.ipfs_cid}, Web3 CID: {e.web3_storage_cid}")
	return render_template("citizen/view_complaint.html", complaint=comp, evidence=evidence, history=status_history)


# Authority pages
@app.get("/authority/")
def authority_dashboard():
	user = current_user()
	if not user or user["role"] != "authority":
		return redirect(url_for("login"))
	with engine.connect() as conn:
		rows = conn.execute(text("SELECT id, citizen_id, title, status, created_at FROM complaints WHERE status != 'blocked' ORDER BY created_at DESC")).mappings().all()
	return render_template("authority/dashboard.html", complaints=rows)


@app.get("/authority/complaints/<int:complaint_id>")
def authority_view_complaint(complaint_id: int):
	user = current_user()
	if not user or user["role"] != "authority":
		return redirect(url_for("login"))
	with engine.connect() as conn:
		comp = conn.execute(text("SELECT * FROM complaints WHERE id=:id"), {"id": complaint_id}).mappings().first()
		if not comp:
			return redirect(url_for("authority_dashboard"))
		evidence = conn.execute(text("SELECT * FROM complaint_evidence WHERE complaint_id=:id"), {"id": complaint_id}).mappings().all()
		status_history = conn.execute(text("SELECT * FROM status_history WHERE complaint_id=:id ORDER BY created_at DESC"), {"id": complaint_id}).mappings().all()
		print(f"[DEBUG] Authority viewing complaint {complaint_id}: {len(evidence)} evidence files")
		for e in evidence:
			print(f"[DEBUG] Evidence: {e.filename}, IPFS CID: {e.ipfs_cid}, Web3 CID: {e.web3_storage_cid}")
	return render_template("authority/view_complaint.html", complaint=comp, evidence=evidence, history=status_history)


@app.post("/authority/complaints/<int:complaint_id>/status")
def authority_update_status(complaint_id: int):
	user = current_user()
	if not user or user["role"] != "authority":
		return redirect(url_for("login"))
	new_status = request.form.get("status", "").strip()
	note = request.form.get("note", "").strip()
	if new_status not in ("pending", "under_review", "resolved", "rejected", "blocked"):
		new_status = "under_review"
	with engine.begin() as conn:
		row = conn.execute(text("SELECT status FROM complaints WHERE id=:id"), {"id": complaint_id}).first()
		if not row:
			return redirect(url_for("authority_dashboard"))
		old_status = row.status
		conn.execute(text("UPDATE complaints SET status=:s, updated_at=:t WHERE id=:id"), {"s": new_status, "t": datetime.utcnow(), "id": complaint_id})
		conn.execute(text(
			"""
			INSERT INTO status_history(complaint_id, changed_by_user_id, from_status, to_status, note, created_at)
			VALUES(:cid, :uid, :froms, :tos, :note, :now)
			"""
		), {"cid": complaint_id, "uid": user["id"], "froms": old_status, "tos": new_status, "note": note, "now": datetime.utcnow()})
	return redirect(url_for("authority_view_complaint", complaint_id=complaint_id))


# Simple blockchain status route
@app.get("/blockchain/status")
def blockchain_status():
	"""Get simple blockchain status"""
	try:
		from blockchain_service import blockchain_service
		return jsonify({
			"connected": blockchain_service.is_connected(),
			"account_balance": blockchain_service.get_account_balance(),
			"account_address": blockchain_service.account.address if blockchain_service.account else None
		})
	except Exception as e:
		return jsonify({"error": str(e)})


# Blockchain transaction details route
@app.get("/blockchain/tx/<tx_hash>")
def blockchain_tx_details(tx_hash):
	"""Get blockchain transaction details"""
	try:
		from blockchain_service import blockchain_service
		if not blockchain_service.is_connected():
			return jsonify({"error": "Blockchain not connected"}), 503
		
		tx = blockchain_service.w3.eth.get_transaction(tx_hash)
		tx_receipt = blockchain_service.w3.eth.get_transaction_receipt(tx_hash)
		
		return jsonify({
			"hash": tx.hash.hex() if hasattr(tx.hash, 'hex') else str(tx.hash),
			"from": tx.get("from"),
			"to": tx.get("to"),
			"value": blockchain_service.w3.from_wei(tx.value, 'ether'),
			"gas": tx.get("gas"),
			"gas_price": blockchain_service.w3.from_wei(tx.gas_price, 'gwei'),
			"status": "success" if tx_receipt.status == 1 else "failed" if tx_receipt.status == 0 else "pending",
			"block_number": tx_receipt.block_number,
			"gas_used": tx_receipt.gas_used
		})
	except Exception as e:
		return jsonify({"error": str(e)}), 500


# Static files for CSS
@app.get("/static/<path:filename>")
def static_files(filename):
	return send_from_directory(app.static_folder, filename)


if __name__ == "__main__":
	app.run(debug=True) 