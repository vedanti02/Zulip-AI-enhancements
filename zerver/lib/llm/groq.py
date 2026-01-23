import json
import logging
import re
from typing import Any

from django.conf import settings
from groq import Groq

logger = logging.getLogger(__name__)

def summarize_conversation(title: str, messages: list[str]) -> dict[str, Any]:
    if not messages:
        return {
            "bullets": ["No messages to summarize."],
            "important_message_ids": [],
        }

    MAX_MESSAGES = 25
    messages = messages[-MAX_MESSAGES:]

    message_id_map = {}
    for msg in messages:
        match = re.search(r"\(id=(\d+)\)$", msg)
        if match:
            message_id_map[int(match.group(1))] = msg

    conversation_text = "\n".join(messages)

    prompt = f"""
Summarize the following Zulip conversation titled "{title}".

Conversation:
{conversation_text}

Return JSON only, with this exact structure:
{{
  "bullets": ["..."],
  "important_message_ids": [123]
}}
"""

    api_key = getattr(settings, "GROQ_API_KEY", None)
    if not api_key:
        return {
            "bullets": ["Summary unavailable - LLM not configured."],
            "important_message_ids": [],
        }

    client = Groq(api_key=api_key)

    response = client.chat.completions.create(
        model=getattr(settings, "TOPIC_SUMMARIZATION_MODEL", "llama-3.3-70b-versatile"),
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
        max_tokens=400,
    )

    response_text = response.choices[0].message.content.strip()

    json_match = re.search(r"\{[\s\S]*\}", response_text)
    if not json_match:
        raise ValueError("Groq response did not contain JSON")

    result = json.loads(json_match.group())

    valid_ids = set(message_id_map.keys())
    result["important_message_ids"] = [
        mid for mid in result.get("important_message_ids", [])
        if mid in valid_ids
    ]

    if not result.get("bullets"):
        result["bullets"] = ["Unread messages in this conversation."]
    
    # Ensure all bullets are strings (convert objects/dicts to strings if needed)
    bullets = result.get("bullets", [])
    result["bullets"] = [
        str(bullet) if not isinstance(bullet, str) else bullet
        for bullet in bullets
    ]

    return result