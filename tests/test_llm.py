import asyncio

import httpx

from app import config, llm


def ask(handler, text="parso shaam ko 9876543210"):
    config.LLM_API_KEY, config.LLM_MODEL = "k", "m"
    llm.transport = httpx.MockTransport(handler)
    try:
        return asyncio.run(llm.simplify(text, ["Ravi"]))
    finally:
        config.LLM_API_KEY = config.LLM_MODEL = ""
        llm.transport = None


def test_reads_answer_and_never_sends_digits():
    seen = []
    def ok(request):
        seen.append(request.content.decode())
        return httpx.Response(200, json={"choices": [{"message": {"content": " Day after tomorrow evening \n"}}]})
    assert ask(ok) == "day after tomorrow evening"
    assert "9876543210" not in seen[0] and "Bearer" not in seen[0]


def test_failure_means_no_answer():
    assert ask(lambda r: httpx.Response(429)) is None
    assert ask(lambda r: httpx.Response(200, json={"oops": 1})) is None
    assert ask(lambda r: httpx.Response(200, json={"choices": [{"message": {"content": "unknown"}}]})) is None


def test_what_may_leave_the_server():
    config.LLM_API_KEY, config.LLM_MODEL = "k", "m"
    try:
        assert llm.allowed("parso ke aas paas aa jana", "CUSTOMER_NOT_REACHABLE")
        assert not llm.allowed("parso ke aas paas aa jana", "ADDRESS_ISSUE")          # address chats stay home
        assert not llm.allowed("call me on 98765 43210", "CUSTOMER_NOT_REACHABLE")    # digits stay home
        assert not llm.allowed("x" * 141, "CUSTOMER_NOT_REACHABLE")
    finally:
        config.LLM_API_KEY = config.LLM_MODEL = ""
