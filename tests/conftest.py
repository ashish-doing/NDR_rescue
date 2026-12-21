import os

# Tests must never touch a real database or TMS.
os.environ.update(DATABASE_URL="sqlite:///:memory:", EVAL_HOOKS="1", OPS_PASS="test",
                  TMS_BASE_URL="http://tms", LLM_API_KEY="", SECRET_KEY="test")
