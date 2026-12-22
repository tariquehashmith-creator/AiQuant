"""Manual zero-price OpenRouter reviews. The paid reservation ledger is untouched."""
from time import perf_counter
from uuid import uuid4

import httpx

from . import store
from .store import audit, encode, query

URL = "https://openrouter.ai/api/v1/chat/completions"
OUTPUT = 4096
VERSION = "free-filing-v2"


def request_body(cfg, packet, instructions, schema):
    if not cfg.free or cfg.active_model not in store.FREE_MODELS or not cfg.ready():
        raise ValueError("Set the OpenRouter key and a supported free model in .env.real")
    names = sorted(packet["metrics"])
    if not names:
        raise ValueError("At least one verified metric is required")
    citations = schema["properties"]["citations"]
    citations.update(minItems=1, maxItems=min(5, len(names)))
    citations["items"]["enum"] = names
    for key in ("focus", "challenge"):
        schema["properties"][key].update(minLength=1, maxLength=480, pattern="^[^0-9]+$")
    instructions += (
        " You only have the calculated ratios in this JSON. You have no access to a report or pages."
        " Write one short qualitative sentence each for focus and challenge. No digits, dates or figures."
        " When a metric is positive you may describe its direction but never assume a comparison."
        " The citations array must contain at least one exact case-sensitive string copied from this list: "
        + encode(names) + ". Never cite document sections, formulas or page numbers."
        " For an Insufficient assessment always choose Abstain."
    )
    body = {
        "model": cfg.active_model,
        "messages": [
            {"role": "system", "content": instructions},
            {"role": "user", "content": encode(packet)},
        ],
        "response_format": {"type": "json_schema", "json_schema": {
            "name": "opinion", "strict": True, "schema": schema,
        }},
        "max_tokens": OUTPUT,
        "provider": {
            "require_parameters": True,
            "allow_fallbacks": False,
            "max_price": {"prompt": 0, "completion": 0, "request": 0},
        },
    }
    if len(encode(body).encode()) + 1024 > cfg.input_bound:
        raise ValueError("Evidence exceeds the configured input ceiling")
    return body


def invoke(cfg, uid, role, key, packet, instructions, schema, validate, check_candidates):
    body = request_body(cfg, packet, instructions, schema)
    meta = dict(source=str(uid), role=role, model=cfg.active_model, fingerprint=key, attempt=str(uuid4()))
    with store.transaction() as c:
        query(c, "SELECT pg_advisory_xact_lock(55003)")
        recent = query(c, """SELECT event,details,created>clock_timestamp()-interval '3 minutes' AS active
            FROM audit WHERE event IN ('Free request','Free result') AND details->>'fingerprint'=:key
            ORDER BY created DESC LIMIT 1""", key=key).first()
        if recent:
            if recent.details.get("status") == "Complete":
                return validate(encode(recent.details["response"]), packet["metrics"])
            if recent.event == "Free request" and recent.active:
                raise ValueError("This free review is already in progress")
        check_candidates(c, uid)
        audit(c, "Free request", **meta)

    started = perf_counter()
    answer = usage = None
    status = "Unavailable"
    message = "OpenRouter could not complete this role. Retry manually or select another free model."
    try:
        response = httpx.post(URL, json=body, timeout=75, follow_redirects=False,
            headers={"Authorization": "Bearer " + cfg.openrouter_key.get_secret_value()})
        if response.status_code in (401,403):
            message = "OpenRouter denied access. Check the key and provider privacy settings."
        elif response.status_code == 429:
            message = "OpenRouter free quota or capacity reached. Retry later."
        response.raise_for_status()
        data = response.json()
        status = "Invalid"
        message = "OpenRouter response failed the free-model, usage or evidence checks."
        if data.get("model") not in (cfg.active_model, cfg.active_model.removesuffix(":free")):
            raise ValueError()
        info = data["usage"]
        if type(info.get("cost")) not in (int, float) or info["cost"] != 0:
            raise ValueError()
        n, m = info["prompt_tokens"], info["completion_tokens"]
        if type(n) is not int or type(m) is not int or not (0 <= n <= cfg.input_bound and 0 <= m <= OUTPUT):
            raise ValueError()
        usage = dict(input=n, output=m)
        choice, = data["choices"]
        if choice["finish_reason"] != "stop" or choice["message"].get("refusal"):
            raise ValueError()
        answer = validate(choice["message"]["content"], packet["metrics"])
        status = "Complete"
    except (httpx.HTTPError, KeyError, TypeError, ValueError, AttributeError):
        pass
    with store.transaction() as c:
        audit(c, "Free result", **meta, status=status, usage=usage, response=answer,
              elapsed=int((perf_counter()-started)*1000))
    if answer is None:
        raise ValueError(message)
    return answer
