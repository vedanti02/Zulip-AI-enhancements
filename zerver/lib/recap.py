from collections import defaultdict
from urllib.parse import quote

from zerver.models import UserMessage, Recipient, Stream
from zerver.lib.display_recipient import get_display_recipient
from zerver.lib.llm.groq import summarize_conversation

def fetch_unread_user_messages(user_profile):
    return (
        UserMessage.objects
        .filter(user_profile=user_profile)
        .extra(where=[UserMessage.where_unread()])
        .select_related(
            "message",
            "message__sender",
            "message__recipient",
        )
        .order_by("-message__date_sent")[:500]
    )


def group_messages(user_messages, user_profile):
    grouped = defaultdict(list)

    for um in user_messages:
        msg = um.message
        recipient = msg.recipient

        if recipient.type == Recipient.STREAM:
            stream = Stream.objects.filter(id=recipient.type_id).first()
            stream_name = stream.name if stream else "Unknown Stream"
            topic = msg.topic_name()
            key = ("stream", recipient.id, recipient.type_id, stream_name, topic)
        else:
            # Direct messages need to be grouped at the *conversation* level.
            #
            # For legacy 1:1 DMs (Recipient.PERSONAL), messages in the same conversation
            # may have different recipient_ids depending on direction (A->B vs B->A).
            # So grouping by recipient.id is wrong. Instead, group by the participant set.
            display_recipient = get_display_recipient(recipient)

            participant_ids = {msg.sender_id}
            other_full_names = set()

            # display_recipient is a list of user dicts for DMs.
            for user in display_recipient:
                participant_ids.add(user["id"])
                if user["id"] != user_profile.id:
                    other_full_names.add(user["full_name"])

            # For 1:1 DMs, display_recipient might not include the sender (depending on
            # recipient type); ensure title includes the "other" person where possible.
            if msg.sender_id != user_profile.id:
                other_full_names.add(msg.sender.full_name)

            if other_full_names:
                title = ", ".join(sorted(other_full_names))
            else:
                title = "Direct Messages (you)"

            conversation_key = tuple(sorted(participant_ids))
            key = ("dm", conversation_key, title)

        grouped[key].append(msg)

    return grouped


def generate_recap_for_user(user_profile):
    user_messages = fetch_unread_user_messages(user_profile)
    grouped = group_messages(user_messages, user_profile)

    sections = []

    for group_key, msgs in grouped.items():
        kind = group_key[0]
        if kind == "stream":
            _kind, recipient_id, type_id, stream_name, topic = group_key
        else:
            _kind, conversation_key, title, = group_key
            recipient_id = None
            type_id = None
            stream_name = title
            topic = ""
        formatted = [
            f"{m.sender.full_name}: {m.content} (id={m.id})"
            for m in reversed(msgs[:40])
        ]

        title = f"{stream_name} / {topic}" if kind == "stream" else stream_name

        summary = summarize_conversation(title, formatted)

        # Create links for important messages
        important_links = [
            {
                "message_id": mid,
                "url": (
                    f"/#narrow/stream/{type_id}/topic/{quote(topic)}/near/{mid}"
                    if kind == "stream"
                    else f"/#narrow/near/{mid}"
                ),
            }
            for mid in summary["important_message_ids"]
        ]

        # Pair bullets with links if counts match, otherwise bullets are just strings
        bullets_with_links = []
        for i, bullet in enumerate(summary["bullets"]):
            # Ensure bullet is a string - if LLM returns an object, extract text or convert
            if isinstance(bullet, dict):
                bullet_text = bullet.get("text", str(bullet))
            elif isinstance(bullet, str):
                bullet_text = bullet
            else:
                bullet_text = str(bullet)
            
            bullet_data = {"text": bullet_text}
            if i < len(important_links):
                bullet_data["link"] = important_links[i]
            bullets_with_links.append(bullet_data)

        sections.append({
            "title": title,
            "bullets": bullets_with_links,
        })
    return {
        "total_unread": len(user_messages),
        "sections": sections,
    }
