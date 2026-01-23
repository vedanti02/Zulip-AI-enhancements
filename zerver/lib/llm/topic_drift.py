"""
Topic Drift Detection and Title Suggestion using LLM.

This module detects when a Zulip topic has drifted from its original title
and suggests better titles. Designed for cost-efficiency:
- Uses a fast, cheap model (llama-3.1-8b-instant)
- Single API call for both detection and suggestion
- Should only be called after heuristic pre-filtering
"""

import json
import logging
import re
from typing import Any

from django.conf import settings
from groq import Groq

logger = logging.getLogger(__name__)


def detect_topic_drift(
    current_topic: str,
    messages: list[str],
    stream_name: str | None = None,
) -> dict[str, Any]:
    """
    Detect if a topic has drifted from its title and suggest a better one.
    
    Args:
        current_topic: The current topic title
        messages: List of recent messages in format "Sender: content"
        stream_name: Optional stream name for context
    
    Returns:
        dict with keys:
            - has_drift: bool - whether the topic has drifted
            - confidence: float - confidence score (0-1)
            - suggested_title: str | None - suggested new title if drift detected
            - reason: str - brief explanation
    """
    if not messages or len(messages) < 3:
        return {
            "has_drift": False,
            "confidence": 0.0,
            "suggested_title": None,
            "reason": "Not enough messages to detect drift",
        }

    # Limit messages to reduce cost and focus on recent conversation
    MAX_MESSAGES = 15
    recent_messages = messages[-MAX_MESSAGES:]
    
    conversation_text = "\n".join(recent_messages)
    
    stream_context = f' in the "{stream_name}" channel' if stream_name else ""

    prompt = f"""Analyze this Zulip conversation{stream_context} and determine if the discussion has drifted from the topic title.

Current topic title: "{current_topic}"

Recent messages:
{conversation_text}

Determine:
1. Has the conversation significantly drifted from what the topic title suggests? (Consider: Is the current discussion about something different than the title implies?)
2. If drifted, suggest a concise, specific new title (max 60 chars) that better describes the CURRENT discussion.

Return JSON only:
{{
  "has_drift": true/false,
  "confidence": 0.0-1.0,
  "suggested_title": "New Title" or null,
  "reason": "Brief explanation"
}}

Be conservative - only flag drift if the mismatch is clear. Minor tangents are normal."""

    api_key = getattr(settings, "GROQ_API_KEY", None)
    if not api_key:
        return {
            "has_drift": False,
            "confidence": 0.0,
            "suggested_title": None,
            "reason": "LLM not configured",
        }

    try:
        client = Groq(api_key=api_key)

        # Use a fast, cheap model for drift detection
        # llama-3.1-8b-instant is much cheaper than 70b models
        model = getattr(settings, "TOPIC_DRIFT_MODEL", "llama-3.1-8b-instant")
        
        response = client.chat.completions.create(
            model=model,
            messages=[{"role": "user", "content": prompt}],
            temperature=0.3,  # Lower temperature for more consistent results
            max_tokens=200,   # Small response needed
        )

        response_text = response.choices[0].message.content.strip()

        # Extract JSON from response
        json_match = re.search(r"\{[\s\S]*\}", response_text)
        if not json_match:
            logger.warning("Topic drift response did not contain JSON: %s", response_text)
            return {
                "has_drift": False,
                "confidence": 0.0,
                "suggested_title": None,
                "reason": "Failed to parse LLM response",
            }

        result = json.loads(json_match.group())
        
        # Validate and sanitize the result
        has_drift = bool(result.get("has_drift", False))
        confidence = min(1.0, max(0.0, float(result.get("confidence", 0.0))))
        suggested_title = result.get("suggested_title")
        reason = str(result.get("reason", ""))
        
        # Ensure suggested_title is valid
        if suggested_title:
            suggested_title = str(suggested_title).strip()
            # Truncate if too long
            if len(suggested_title) > 60:
                suggested_title = suggested_title[:57] + "..."
            # Don't suggest if it's the same as current
            if suggested_title.lower() == current_topic.lower():
                suggested_title = None
                has_drift = False
        
        # Only return drift if confidence is high enough
        if has_drift and confidence < 0.6:
            has_drift = False
            suggested_title = None
            reason = "Low confidence - not flagging drift"

        return {
            "has_drift": has_drift,
            "confidence": confidence,
            "suggested_title": suggested_title if has_drift else None,
            "reason": reason,
        }

    except Exception as e:
        logger.exception("Error detecting topic drift: %s", e)
        return {
            "has_drift": False,
            "confidence": 0.0,
            "suggested_title": None,
            "reason": f"Error: {str(e)}",
        }
