import os
import base64
import json
import traceback
from typing import Optional, Tuple, List, Dict

import requests
from openai import OpenAI

IPFS_API = os.getenv("IPFS_API", "http://127.0.0.1:5001/api/v0")
WEB3_STORAGE_TOKEN = os.getenv("WEB3_STORAGE_TOKEN", "")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY", "")


def _get_openai_client() -> Optional[OpenAI]:
	"""Create client lazily; relies on OPENAI_API_KEY in env."""
	if not OPENAI_API_KEY:
		print("[AI] OPENAI_API_KEY not set; skipping client init")
		return None
	try:
		client = OpenAI()
		print("[AI] OpenAI client initialized")
		return client
	except Exception as ex:
		print("[AI] Failed to init OpenAI client:", ex)
		traceback.print_exc()
		return None


def _openai_responses_http(payload: dict) -> Optional[dict]:
	"""Call OpenAI Responses API via plain HTTP as a fallback to avoid SDK/httpx proxies issues."""
	if not OPENAI_API_KEY:
		print("[AI] No OPENAI_API_KEY; HTTP fallback disabled")
		return None
	try:
		headers = {
			"Authorization": f"Bearer {OPENAI_API_KEY}",
			"Content-Type": "application/json"
		}
		resp = requests.post("https://api.openai.com/v1/responses", headers=headers, json=payload, timeout=30)
		print("[AI][HTTP] status:", resp.status_code)
		try:
			print("[AI][HTTP] body:", resp.text[:800])
		except Exception:
			pass
		if not resp.ok:
			return None
		return resp.json()
	except Exception as ex:
		print("[AI][HTTP] exception:", ex)
		traceback.print_exc()
		return None


def check_ipfs_daemon() -> bool:
	"""Check if IPFS daemon is running and accessible."""
	try:
		resp = requests.post(f"{IPFS_API}/version", timeout=5)
		return resp.ok
	except Exception:
		return False


def upload_to_local_ipfs(filename: str, fileobj, mime_type: str) -> Optional[str]:
	try:
		files = {"file": (filename, fileobj, mime_type)}
		resp = requests.post(f"{IPFS_API}/add", files=files, timeout=30)
		if resp.ok:
			data = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else None
			if data and data.get("Hash"):
				return data["Hash"]
			text = resp.text.strip()
			if text:
				parts = text.split()
				return parts[-1]
	except Exception:
		return None
	return None


def pin_via_web3_storage(filename: str, bytedata: bytes, mime_type: str) -> Optional[str]:
	if not WEB3_STORAGE_TOKEN:
		return None
	try:
		headers = {
			"Authorization": f"Bearer {WEB3_STORAGE_TOKEN}",
			"Content-Type": "application/octet-stream"
		}
		resp = requests.post("https://api.web3.storage/upload", headers=headers, data=bytedata, timeout=60)
		if resp.ok:
			j = resp.json()
			cid = j.get("cid") or (j.get("value") or {}).get("cid")
			return cid
	except Exception:
		return None
	return None


def upload_json_metadata(obj: dict) -> Tuple[Optional[str], Optional[str]]:
	"""Return (ipfs_cid, web3_cid)."""
	data = json.dumps(obj, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
	ipfs_cid = None
	web3_cid = None
	try:
		files = {"file": ("metadata.json", data, "application/json")}
		resp = requests.post(f"{IPFS_API}/add", files=files, timeout=30)
		if resp.ok:
			j = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else None
			if j and j.get("Hash"):
				ipfs_cid = j["Hash"]
			else:
				text = resp.text.strip()
				if text:
					parts = text.split()
					ipfs_cid = parts[-1]
	except Exception:
		pass
	web3_cid = pin_via_web3_storage("metadata.json", data, "application/json")
	return (ipfs_cid, web3_cid)


def analyze_text_with_openai(text: str) -> Tuple[str, float]:
	"""Legacy simple classifier. Return (label, score)."""
	client = _get_openai_client()
	print("client", client)
	if not client:
		return ("ok", 0.9)
	prompt = (
		"Classify the following complaint text as one of: ok, spam, threat, gibberish. "
		"Return a single JSON object with keys label and score (0-1 confidence). Text:\n" + text[:2000]
	)
	try:
		print("[AI] analyze_text prompt:", prompt[:200])
		resp = client.chat.completions.create(
			model="gpt-4o-mini",
			messages=[{"role": "user", "content": prompt}]
		)
		print("[AI] analyze_text raw response:", resp)
		try:
			print("[AI] analyze_text output_text:", resp.choices[0].message.content)
		except Exception:
			pass
		content = resp.choices[0].message.content.strip()
		label = "ok"
		score = 0.8
		lower = content.lower()
		if "spam" in lower:
			label = "spam"
		elif "threat" in lower:
			label = "threat"
		elif "gibberish" in lower:
			label = "gibberish"
		return (label, score)
	except Exception as ex:
		print("[AI] analyze_text exception:", ex)
		traceback.print_exc()
		return ("ok", 0.8)


def analyze_image_with_openai_placeholder() -> Tuple[Optional[str], Optional[float]]:
	return (None, None)


# Strict validators

def validate_complaint_text(text_value: str) -> Tuple[bool, str, float, str]:
	"""Return (ok, label, score, reason). Blocks abusive, threats, spam, gibberish."""
	# First try SDK; if client fails, use HTTP fallback
	client = _get_openai_client()
	instr = (
		"You are a content validator for complaint submissions."
		" Classify the text into one of: ok, spam, abusive, threat, gibberish."
		" Consider whether it makes sense as a complaint (has a clear issue, subject, or details)."
		" Respond ONLY with a JSON object: {\"label\": string, \"score\": number, \"reason\": string}."
	)
	user_input = f"{instr}\nText:\n{text_value[:4000]}"
	print("[AI] validate_text input:", user_input[:200])
	try:
		if client:
			resp = client.chat.completions.create(model="gpt-4o-mini", messages=[{"role": "user", "content": user_input}])
			parsed_text = (resp.choices[0].message.content or "").strip()
		else:
			payload = {"model": "gpt-4o-mini", "input": user_input}
			j = _openai_responses_http(payload)
			if not j:
				return (True, "ok", 0.9, "fallback ok")
			# Try Responses API shape: output[0].content[0].text
			parsed_text = ""
			try:
				out = j.get("output") or []
				if out and out[0].get("content"):
					parts = out[0]["content"]
					for p in parts:
						if p.get("type") == "output_text" and p.get("text"):
							parsed_text = p["text"]
							break
			except Exception:
				parsed_text = (j.get("output_text") or "").strip()
		if not parsed_text:
			parsed_text = "{\"label\": \"ok\", \"score\": 0.8, \"reason\": \"empty\"}"
		print("[AI] validate_text parsed_text:", parsed_text[:300])
		# Extract JSON fields
		label = "ok"
		score = 0.8
		reason = ""
		try:
			obj = json.loads(parsed_text)
			label = str(obj.get("label") or "ok").lower()
			score = float(obj.get("score") or 0.8)
			reason = str(obj.get("reason") or "")
		except Exception:
			lower = parsed_text.lower()
			if "abusive" in lower:
				label = "abusive"
			elif "threat" in lower:
				label = "threat"
			elif "spam" in lower:
				label = "spam"
			elif "gibberish" in lower:
				label = "gibberish"
		ok = label == "ok"
		print("[AI] validate_text extracted:", label, score, reason[:120] if reason else "")
		return (ok, label, score, reason or parsed_text[:200])
	except Exception as ex:
		print("[AI] validate_text exception:", ex)
		traceback.print_exc()
		return (True, "ok", 0.8, "fallback ok")


def validate_image_relevance(image_bytes: bytes, mime_type: str, title: str, text_value: str) -> Tuple[bool, str, float, str]:
	"""Return (ok, label, score, reason). Blocks if irrelevant to the described problem."""
	client = _get_openai_client()
	
	if not client:
		print("[AI] No OpenAI client available for image validation - will use HTTP fallback")
	
	# Validate input parameters
	if not image_bytes or len(image_bytes) == 0:
		return (False, "empty", 0.0, "No image data provided")
	
	if not mime_type or not mime_type.startswith("image/"):
		return (False, "unsupported", 0.0, "Not a valid image format")
	
	# Check file size limits (OpenAI Vision API has limits)
	max_size = 20 * 1024 * 1024  # 20MB limit
	if len(image_bytes) > max_size:
		return (False, "too_large", 0.0, "Image file is too large (max 20MB)")
	
	# Convert image to base64 for OpenAI Vision API
	try:
		import base64
		image_base64 = base64.b64encode(image_bytes).decode('utf-8')
		
		# Check base64 size limits
		if len(image_base64) > 100 * 1024 * 1024:  # 100MB base64 limit
			return (False, "too_large", 0.0, "Image file is too large for processing")
			
	except Exception as ex:
		print("[AI] Failed to encode image:", ex)
		return (True, "relevant", 0.8, "fallback - encoding failed")
	
	# Create the prompt for image analysis
	instr = (
		"You are a content validator for complaint image evidence. "
		"Analyze the uploaded image and determine if it provides relevant evidence for the complaint described below. "
		"Consider: Does the image show the actual problem mentioned in the complaint? "
		"Is it related to the issue being reported? "
		"Also check if the image contains inappropriate, unsafe, or abusive content. "
		"Classify as: relevant, irrelevant, abusive, unsafe. "
		"Respond ONLY with a JSON object: {\"label\": string, \"score\": number, \"reason\": string}."
	)
	
	user_input = f"{instr}\n\nComplaint Title: {title[:200]}\nComplaint Description: {text_value[:800]}"
	
	print("[AI] validate_image input:", user_input[:200])
	
	try:
		if client:
			# Use OpenAI Vision API to analyze the image
			response = client.chat.completions.create(
				model="gpt-4o-mini",  # Using gpt-4o-mini which supports vision
				messages=[
					{
						"role": "user",
						"content": [
							{"type": "text", "text": user_input},
							{
								"type": "image_url",
								"image_url": {
									"url": f"data:{mime_type};base64,{image_base64}"
								}
							}
						]
					}
				],
				max_tokens=300,
				timeout=30  # Add timeout for API call
			)
			
			if not response or not response.choices or len(response.choices) == 0:
				print("[AI] Empty response from OpenAI Vision API")
				return (True, "relevant", 0.8, "fallback - empty response")
			
			parsed_text = response.choices[0].message.content.strip()
			print("[AI] validate_image parsed_text:", parsed_text[:300])
			
			if not parsed_text:
				print("[AI] No content in OpenAI response")
				return (True, "relevant", 0.8, "fallback - no content")
		else:
			# Fallback to HTTP API for vision (similar to text validation)
			print("[AI] Using HTTP fallback for image validation")
			payload = {
				"model": "gpt-4o-mini",
				"messages": [
					{
						"role": "user",
						"content": [
							{"type": "text", "text": user_input},
							{
								"type": "image_url",
								"image_url": {
									"url": f"data:{mime_type};base64,{image_base64}"
								}
							}
						]
					}
				],
				"max_tokens": 300
			}
			
			headers = {
				"Authorization": f"Bearer {OPENAI_API_KEY}",
				"Content-Type": "application/json"
			}
			
			resp = requests.post("https://api.openai.com/v1/chat/completions", headers=headers, json=payload, timeout=30)
			print("[AI][HTTP] Vision API status:", resp.status_code)
			
			if not resp.ok:
				print("[AI][HTTP] Vision API failed:", resp.text[:200])
				return (True, "relevant", 0.8, "fallback - HTTP API failed")
			
			j = resp.json()
			print("[AI][HTTP] Vision API response keys:", list(j.keys()))
			
			# Extract response from HTTP API
			parsed_text = ""
			try:
				if j.get("choices") and len(j["choices"]) > 0:
					content = j["choices"][0].get("message", {}).get("content", "")
					parsed_text = content.strip()
				else:
					print("[AI][HTTP] No choices in response")
					return (True, "relevant", 0.8, "fallback - no choices")
			except Exception as e:
				print("[AI][HTTP] Error parsing response:", e)
				return (True, "relevant", 0.8, "fallback - parse error")
			
			print("[AI] validate_image HTTP parsed_text:", parsed_text[:300])
			
			if not parsed_text:
				print("[AI] No content in HTTP response")
				return (True, "relevant", 0.8, "fallback - no content")
		
		# Extract JSON fields
		label = "relevant"
		score = 0.8
		reason = ""
		
		try:
			obj = json.loads(parsed_text)
			label = str(obj.get("label") or "relevant").lower()
			score = float(obj.get("score") or 0.8)
			reason = str(obj.get("reason") or "")
		except Exception:
			# Fallback parsing if JSON parsing fails
			lower = parsed_text.lower()
			if "irrelevant" in lower:
				label = "irrelevant"
			elif "abusive" in lower:
				label = "abusive"
			elif "unsafe" in lower:
				label = "unsafe"
			else:
				label = "relevant"
		
		ok = label == "relevant"
		print("[AI] validate_image extracted:", label, score, reason[:120] if reason else "")
		return (ok, label, score, reason or parsed_text[:200])
		
	except Exception as ex:
		print("[AI] validate_image exception:", ex)
		traceback.print_exc()
		
		# More specific error handling
		error_msg = str(ex).lower()
		if "timeout" in error_msg:
			return (True, "relevant", 0.8, "fallback - API timeout")
		elif "rate" in error_msg or "quota" in error_msg:
			return (True, "relevant", 0.8, "fallback - API rate limit")
		elif "invalid" in error_msg or "format" in error_msg:
			return (False, "invalid", 0.0, "Invalid image format for AI analysis")
		else:
			return (True, "relevant", 0.8, "fallback - API error") 