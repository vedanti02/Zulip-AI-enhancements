# Implementation Documentation

This document describes the implementation of two LLM-powered features in Zulip:
1. **Message Recap** - Summarizes unread messages for users
2. **Topic Title Improver** - Detects topic drift and suggests better titles

---

## Feature 1: Message Recap

### Overview

The Message Recap feature provides users with an AI-generated summary of their unread messages, grouped by conversation (stream/topic or direct message). Each summary includes links to the original messages for easy navigation.

### Demo Video

[Link to Message Recap Demo Video](https://youtu.be/hCJAnWmV0q8)

### Backend Implementation

#### Architecture

The backend implementation consists of three main components:

1. **Data Fetching** (`zerver/lib/recap.py`)
2. **LLM Summarization** (`zerver/lib/llm/groq.py`)
3. **API Endpoint** (`zerver/views/recap.py`)

#### How It Works

##### 1. Fetching Unread Messages

```python
# zerver/lib/recap.py
def fetch_unread_user_messages(user_profile):
    return (
        UserMessage.objects
        .filter(user_profile=user_profile)
        .extra(where=[UserMessage.where_unread()])
        .select_related("message", "message__sender", "message__recipient")
        .order_by("-message__date_sent")[:500]
    )
```

The system fetches up to 500 most recent unread messages for the user, including related sender and recipient information for efficient processing.

##### 2. Grouping Messages by Conversation

Messages are grouped at the conversation level:
- **Stream messages**: Grouped by `(stream_id, topic_name)`
- **Direct messages**: Grouped by participant set (tuple of sorted user IDs)

For direct messages, grouping by participant IDs ensures that messages in the same conversation are grouped together regardless of sender direction (A→B vs B→A).

```python
def group_messages(user_messages, user_profile):
    grouped = defaultdict(list)
    for um in user_messages:
        msg = um.message
        recipient = msg.recipient
        
        if recipient.type == Recipient.STREAM:
            # Group by stream and topic
            key = ("stream", recipient.id, type_id, stream_name, topic)
        else:
            # Group by conversation participants
            participant_ids = {msg.sender_id}
            for user in display_recipient:
                participant_ids.add(user["id"])
            conversation_key = tuple(sorted(participant_ids))
            key = ("dm", conversation_key, title)
        
        grouped[key].append(msg)
    return grouped
```

##### 3. LLM Summarization

The Groq API with the `llama-3.3-70b-versatile` model is used for summarization:

```python
# zerver/lib/llm/groq.py
def summarize_conversation(title: str, messages: list[str]) -> dict[str, Any]:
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
    
    client = Groq(api_key=api_key)
    response = client.chat.completions.create(
        model="llama-3.3-70b-versatile",
        messages=[{"role": "user", "content": prompt}],
        temperature=0.4,
        max_tokens=400,
    )
    return json.loads(response.choices[0].message.content)
```

##### 4. Creating Links to Individual Messages

Each message is formatted with its ID embedded for reference:

```python
formatted = [
    f"{m.sender.full_name}: {m.content} (id={m.id})"
    for m in reversed(msgs[:40])
]
```

The LLM returns `important_message_ids` which are then converted to clickable URLs:

```python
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
```

Each bullet point is paired with its corresponding link:

```python
bullets_with_links = []
for i, bullet in enumerate(summary["bullets"]):
    bullet_data = {"text": bullet_text}
    if i < len(important_links):
        bullet_data["link"] = important_links[i]
    bullets_with_links.append(bullet_data)
```

##### 5. API Response Structure

```json
{
  "result": "success",
  "total_unread": 15,
  "sections": [
    {
      "title": "Denmark / Planning",
      "bullets": [
        {
          "text": "Team discussed the upcoming sprint planning meeting",
          "link": {
            "message_id": 123,
            "url": "/#narrow/stream/1/topic/Planning/near/123"
          }
        }
      ]
    }
  ]
}
```

### Frontend Implementation

#### Components

1. **Recap Overlay** (`web/src/recap_overlay_ui.ts`) - Main overlay UI
2. **Recap Data Fetching** (`web/src/recap.ts`) - API communication
3. **Templates** (`web/templates/recap_table_body.hbs`, `web/templates/recap_list.hbs`)

#### User Flow

1. User clicks "Recap" in the left sidebar
2. Overlay opens with loading state
3. Frontend fetches `/json/recap`
4. Summary sections are rendered with clickable "View message" links
5. User can click links to navigate to original messages
6. User can delete recap (marks all messages as read)

---

## Feature 2: Topic Title Improver

### Overview

The Topic Title Improver detects when a Zulip topic's discussion has drifted from its original title and suggests better titles. The feature is designed for cost-efficiency and scalability.

### Demo Video

[Link to Topic Title Improver Demo Video](https://youtu.be/YSLFFDIlyIw)

### Backend Implementation

#### Architecture

1. **LLM Drift Detection** (`zerver/lib/llm/topic_drift.py`)
2. **API Endpoint** (`zerver/views/topic_drift.py`)
3. **Frontend Integration** (`web/src/topic_drift.ts`)

#### Latency, Cost, and Scalability Considerations

##### 1. Multi-Layer Filtering (Cost Optimization)

The feature uses a cascading filter approach to minimize LLM API calls:

**Client-Side Filtering:**
```typescript
// web/src/topic_drift.ts
const CHECK_PROBABILITY = 0.3;     // Only check 30% of eligible messages
const COOLDOWN_MS = 5 * 60 * 1000; // 5-minute cooldown per topic

function should_check_drift_client_side(stream_id, topic): boolean {
    // Check cooldown
    const last_check = recent_checks.get(key);
    if (last_check && Date.now() - last_check < COOLDOWN_MS) {
        return false;
    }
    
    // Probabilistic check (70% of requests never reach server)
    if (Math.random() > CHECK_PROBABILITY) {
        return false;
    }
    return true;
}
```

**Server-Side Filtering:**
```python
# zerver/views/topic_drift.py
MIN_MESSAGES_FOR_DRIFT_CHECK = 5  # Don't check short topics

def should_check_drift(stream_id, topic_name, message_count):
    if message_count < MIN_MESSAGES_FOR_DRIFT_CHECK:
        return False, "Topic has too few messages"
    return True, "Eligible for drift check"
```

##### 2. Model Selection (Latency & Cost)

A smaller, faster model is used for drift detection:

```python
# zerver/lib/llm/topic_drift.py
model = getattr(settings, "TOPIC_DRIFT_MODEL", "llama-3.1-8b-instant")
```

| Model | Use Case | Latency | Cost |
|-------|----------|---------|------|
| `llama-3.1-8b-instant` | Drift detection | ~200ms | Low |
| `llama-3.3-70b-versatile` | Recap summarization | ~1-2s | Higher |

##### 3. Minimal Context Window (Cost)

Only the 15 most recent messages are sent to the LLM:

```python
MAX_MESSAGES = 15
recent_messages = messages[-MAX_MESSAGES:]
```

##### 4. Small Response Size (Latency & Cost)

```python
response = client.chat.completions.create(
    model=model,
    messages=[{"role": "user", "content": prompt}],
    temperature=0.3,  # Lower for consistency
    max_tokens=200,   # Small response
)
```

##### 5. Fire-and-Forget Pattern (Latency)

The drift check is non-blocking:

```typescript
// web/src/compose.ts
// Check runs asynchronously after message send
topic_drift.on_message_sent(sent_message.stream_id, sent_message.topic);
```

##### 6. Confidence Threshold (Quality)

Only high-confidence drift is reported:

```python
# Require 60%+ confidence before flagging
if has_drift and confidence < 0.6:
    has_drift = False
    suggested_title = None
```

#### How Drift Detection Works

##### 1. LLM Prompt

```python
prompt = f"""Analyze this Zulip conversation and determine if the discussion 
has drifted from the topic title.

Current topic title: "{current_topic}"

Recent messages:
{conversation_text}

Determine:
1. Has the conversation significantly drifted from what the topic title suggests?
2. If drifted, suggest a concise, specific new title (max 60 chars).

Return JSON only:
{{
  "has_drift": true/false,
  "confidence": 0.0-1.0,
  "suggested_title": "New Title" or null,
  "reason": "Brief explanation"
}}

Be conservative - only flag drift if the mismatch is clear."""
```

##### 2. Response Processing

```python
result = json.loads(response_text)

# Validate confidence
has_drift = bool(result.get("has_drift", False))
confidence = min(1.0, max(0.0, float(result.get("confidence", 0.0))))

# Sanitize suggested title
if suggested_title:
    suggested_title = str(suggested_title).strip()[:60]
    if suggested_title.lower() == current_topic.lower():
        suggested_title = None
        has_drift = False
```

#### API Response

```json
{
  "checked": true,
  "has_drift": true,
  "confidence": 0.85,
  "suggested_title": "Sprint Planning Discussion",
  "reason": "Discussion shifted from general greetings to planning specifics"
}
```

### Frontend Implementation

#### Components

1. **Drift Detection Module** (`web/src/topic_drift.ts`)
2. **Banner Template** (`web/templates/compose_banner/topic_drift_banner.hbs`)
3. **Integration Hook** in `web/src/compose.ts`

#### User Flow

1. User sends a message to a stream topic
2. Client-side heuristics decide if drift check should run
3. If eligible, async call to `/json/topic_drift`
4. If drift detected, banner appears in compose area
5. User can:
   - **"Rename topic"** - Renames all messages in the topic
   - **"Dismiss"** - Hides the suggestion (won't re-suggest same title)

#### Banner UI

```handlebars
<div class="compose_banner info topic_drift_suggestion">
    <span class="banner_message">
        <i class="zulip-icon zulip-icon-lightbulb"></i>
        Topic may have drifted. Suggested title: <strong>"{suggested_title}"</strong>
    </span>
    <div class="banner_actions">
        <button class="accept-suggestion">Rename topic</button>
        <button class="dismiss-suggestion quiet">Dismiss</button>
    </div>
</div>
```

---

## Configuration

Both features require a Groq API key configured in settings:

```python
# In local settings or environment
GROQ_API_KEY = "your-api-key"

# Optional: Override default models
TOPIC_SUMMARIZATION_MODEL = "llama-3.3-70b-versatile"  # For recap
TOPIC_DRIFT_MODEL = "llama-3.1-8b-instant"             # For drift detection
```

---

## Cost Analysis

### Message Recap
- **Trigger**: On-demand (user clicks Recap)
- **Model**: `llama-3.3-70b-versatile`
- **Tokens**: ~500-1000 input, ~400 output per conversation
- **Estimated cost**: ~$0.001-0.003 per recap request

### Topic Title Improver
- **Trigger**: ~30% of stream messages (after filters)
- **Model**: `llama-3.1-8b-instant`
- **Tokens**: ~300-500 input, ~200 output
- **Estimated cost**: ~$0.0001-0.0003 per check

At scale with 1000 messages/day:
- Recap: Minimal (on-demand only)
- Drift: ~300 checks/day × $0.0002 = ~$0.06/day

---

## Files Modified/Created

### Feature 1: Message Recap
- `zerver/lib/recap.py` - Backend logic
- `zerver/lib/llm/groq.py` - LLM integration
- `zerver/views/recap.py` - API endpoint
- `web/src/recap.ts` - Frontend data fetching
- `web/src/recap_overlay_ui.ts` - Overlay UI
- `web/templates/recap_table_body.hbs` - Overlay template
- `web/templates/recap_list.hbs` - List template

### Feature 2: Topic Title Improver
- `zerver/lib/llm/topic_drift.py` - LLM drift detection
- `zerver/views/topic_drift.py` - API endpoint
- `web/src/topic_drift.ts` - Frontend module
- `web/templates/compose_banner/topic_drift_banner.hbs` - Banner template
- `web/src/compose.ts` - Hook after message send
- `zproject/urls.py` - URL routing
