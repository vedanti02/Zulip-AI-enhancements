"""
API endpoint for topic drift detection.

This endpoint checks if a topic's discussion has drifted from its title
and suggests better titles. Cost-optimization is built in via heuristics.
"""

import logging

from django.http import HttpRequest, HttpResponse
from pydantic import Json

from zerver.lib.llm.topic_drift import detect_topic_drift
from zerver.lib.response import json_success
from zerver.lib.streams import access_stream_by_id
from zerver.lib.typed_endpoint import typed_endpoint
from zerver.models import Message, UserProfile

logger = logging.getLogger(__name__)

# Configuration for drift detection heuristics
MIN_MESSAGES_FOR_DRIFT_CHECK = 5  # Don't check topics with fewer messages 
MIN_MESSAGES_SINCE_LAST_CHECK = 5  # Wait for N new messages before re-checking
DRIFT_CHECK_COOLDOWN_MESSAGES = 10  # After a check, wait this many messages


def get_recent_topic_messages(
    stream_id: int,
    topic_name: str,
    limit: int = 20,
) -> list[Message]:
    """Get recent messages from a topic, ordered by date."""
    return list(
        Message.objects.filter(
            recipient__type_id=stream_id,
            recipient__type=2,  # Recipient.STREAM
            subject__iexact=topic_name,
        )
        .select_related("sender")
        .order_by("-date_sent")[:limit]
    )


def should_check_drift(
    stream_id: int,
    topic_name: str,
    message_count: int | None = None,
) -> tuple[bool, str]:
    """
    Heuristic check to determine if we should run drift detection.
    Returns (should_check, reason).
    
    Cost optimization: This prevents unnecessary LLM calls.
    """
    # Get message count if not provided
    if message_count is None:
        message_count = Message.objects.filter(
            recipient__type_id=stream_id,
            recipient__type=2,
            subject__iexact=topic_name,
        ).count()
    
    # Don't check very short topics
    if message_count < MIN_MESSAGES_FOR_DRIFT_CHECK:
        return False, f"Topic has only {message_count} messages (min: {MIN_MESSAGES_FOR_DRIFT_CHECK})"
    
    return True, "Eligible for drift check"


@typed_endpoint
def check_topic_drift(
    request: HttpRequest,
    user_profile: UserProfile,
    *,
    stream_id: Json[int],
    topic_name: str,
) -> HttpResponse:
    """
    Check if a topic has drifted from its title and get a suggested new title.
    
    This endpoint is designed to be called after posting a message to a topic.
    It uses heuristics to avoid excessive LLM API calls.
    """
    # Verify the stream exists and user has access
    stream, sub = access_stream_by_id(user_profile, stream_id)
    
    # Apply heuristics to decide if we should check
    should_check, reason = should_check_drift(stream_id, topic_name)
    
    if not should_check:
        return json_success(
            request,
            data={
                "checked": False,
                "reason": reason,
                "has_drift": False,
                "suggested_title": None,
            },
        )
    
    # Fetch recent messages
    messages = get_recent_topic_messages(stream_id, topic_name, limit=20)
    
    if not messages:
        return json_success(
            request,
            data={
                "checked": False,
                "reason": "No messages found in topic",
                "has_drift": False,
                "suggested_title": None,
            },
        )
    
    # Format messages for LLM
    # Reverse to get chronological order (oldest first)
    formatted_messages = [
        f"{msg.sender.full_name}: {msg.content}"
        for msg in reversed(messages)
    ]
    
    # Run drift detection
    result = detect_topic_drift(
        current_topic=topic_name,
        messages=formatted_messages,
        stream_name=stream.name,
    )
    
    return json_success(
        request,
        data={
            "checked": True,
            "has_drift": result["has_drift"],
            "confidence": result["confidence"],
            "suggested_title": result["suggested_title"],
            "reason": result["reason"],
        },
    )
