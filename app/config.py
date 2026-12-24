"""All settings come from environment variables. No secrets in the code."""
import os

TMS_BASE_URL = os.getenv("TMS_BASE_URL", "")
TMS_API_KEY = os.getenv("TMS_API_KEY", "")          # used by the console and poller
DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///ndr.db")
SECRET_KEY = os.getenv("SECRET_KEY", "dev-only-change-me")
EVAL_HOOKS = os.getenv("EVAL_HOOKS") == "1"
OPS_USER = os.getenv("OPS_USER", "ops")
OPS_PASS = os.getenv("OPS_PASS", "")                # console stays locked if empty
PRODUCT_NAME = os.getenv("PRODUCT_NAME", "Redeliver")
PRODUCT_TAGLINE = os.getenv("PRODUCT_TAGLINE", "Failed delivery recovery")
ACCENT = os.getenv("ACCENT", "#0f766e")
POLL = os.getenv("POLL") == "1"
POLL_LIMIT = int(os.getenv("POLL_LIMIT", "10"))       # pilot cap on auto-started chats
# Placeholder rates for the cost card. Replace with real quotes.
MSG_COST_INR = float(os.getenv("MSG_COST_INR", "1.0"))
LLM_CALL_COST_INR = float(os.getenv("LLM_CALL_COST_INR", "0.05"))
REMIND_AFTER_MIN = float(os.getenv("REMIND_AFTER_MIN", "30"))
REPLY_ETA = os.getenv("REPLY_ETA", "4 working hours (9 am to 8 pm IST, Monday to Saturday)")   # what we tell a customer waiting for a person
HOLD_EVERY_MIN = float(os.getenv("HOLD_EVERY_MIN", "30"))     # at most one holding reply per chat in this time
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://api.groq.com/openai/v1")
LLM_MODEL = os.getenv("LLM_MODEL", "")              # LLM is off unless both are set
OPS_USERS = os.getenv("OPS_USERS", "")              # "asha:pw1,ravi:pw2"; OPS_USER/OPS_PASS still work
CHAT_TTL_HOURS = float(os.getenv("CHAT_TTL_HOURS", "72"))   # customer chat links stop working after this
PUBLIC_URL = os.getenv("PUBLIC_URL", "")
TWILIO_ACCOUNT_SID = os.getenv("TWILIO_ACCOUNT_SID", "")
TWILIO_AUTH_TOKEN = os.getenv("TWILIO_AUTH_TOKEN", "")
TWILIO_FROM = os.getenv("TWILIO_FROM", "")
