# Zulip with LLM-Powered Features

This repository contains a modified version of Zulip with two LLM-powered features:
1. **Message Recap** - AI-generated summaries of unread messages
2. **Topic Title Improver** - Detects topic drift and suggests better titles

## Prerequisites

- [Vagrant](https://www.vagrantup.com/downloads) (2.2.6 or later)
- [VirtualBox](https://www.virtualbox.org/wiki/Downloads) (6.1 or later) or another supported provider
- At least 8GB RAM recommended
- Git

## Installation

### 1. Clone the Repository

```bash
git clone <repository-url>
cd <repository-directory>
```

### 2. Start the Vagrant VM

```bash
vagrant up
```

This will:
- Create a virtual machine with all dependencies
- Install Python packages, Node.js, PostgreSQL, etc.
- Set up the development database

**Note:** First-time setup takes 15-30 minutes depending on your internet speed.

### 3. SSH into the VM

```bash
vagrant ssh
```

### 4. Configure the Groq API Key

The LLM features require a [Groq](https://groq.com/) API key. 

**Option A: Add to dev_settings.py (Recommended for development)**

Edit `/srv/zulip/zproject/dev_settings.py` inside the VM and add:

```python
GROQ_API_KEY = "your-groq-api-key-here"
```

**Option B: Set as environment variable**

```bash
export GROQ_API_KEY="your-groq-api-key-here"
```

**How to get a Groq API key:**
1. Go to [https://console.groq.com/](https://console.groq.com/)
2. Sign up or log in
3. Navigate to "API Keys" in the sidebar
4. Click "Create API Key"
5. Copy the key and add it to your settings

### 5. Start the Development Server

Inside the Vagrant VM (`vagrant ssh`):

```bash
cd /srv/zulip
./tools/run-dev
```

The server will start at: **http://localhost:9991**

### 6. Access Zulip

Open your browser and go to: `http://localhost:9991`

**Default development credentials:**
- Email: `iago@zulip.com`
- Password: `abcd1234`

## Using the New Features

### Feature 1: Message Recap

The Message Recap feature provides AI-generated summaries of your unread messages.

**How to use:**
1. Log in to Zulip
2. Let some messages accumulate (or mark some as unread)
3. Click **"Recap"** in the left sidebar
4. An overlay will open showing summaries grouped by conversation
5. Click **"View message"** links to navigate to original messages
6. Click **"Delete recap"** to mark all messages as read

**Demo Video:** [https://youtu.be/hCJAnWmV0q8](https://youtu.be/hCJAnWmV0q8)

### Feature 2: Topic Title Improver

The Topic Title Improver detects when a conversation has drifted from its original topic and suggests better titles.

**How to use:**
1. Create or find a topic with 5+ messages
2. Send messages that are off-topic from the title
3. After sending a message, if drift is detected, a banner will appear
4. Click **"Rename topic"** to accept the suggestion, or **"Dismiss"** to ignore

**Note:** To reduce API costs, drift checks only run for ~30% of messages and have a 5-minute cooldown per topic.

**Demo Video:** [https://youtu.be/YSLFFDIlyIw](https://youtu.be/YSLFFDIlyIw)

## Configuration Options

Add these to `zproject/dev_settings.py` to customize:

```python
# Required: Groq API key
GROQ_API_KEY = "your-api-key"

# Optional: Override default models
TOPIC_SUMMARIZATION_MODEL = "llama-3.3-70b-versatile"  # For message recap
TOPIC_DRIFT_MODEL = "llama-3.1-8b-instant"             # For drift detection
```

## Stopping the Server

Press `Ctrl+C` in the terminal running `./tools/run-dev`

Or from another terminal:
```bash
./tools/stop-run-dev
```

## Troubleshooting

### "GROQ_API_KEY not configured" error
Make sure you've added the API key to `zproject/dev_settings.py` and restarted the dev server.

### Features not working after code changes
Restart the dev server to recompile:
```bash
./tools/stop-run-dev
./tools/run-dev
```

Then hard refresh your browser (`Cmd+Shift+R` on Mac, `Ctrl+Shift+R` on Windows/Linux).

### Vagrant issues
```bash
vagrant halt
vagrant up
vagrant ssh
```

## Documentation

For detailed implementation documentation, see [implementation.md](implementation.md).

## Dependencies

All dependencies are automatically installed by Vagrant. The LLM features use:
- **groq** Python package (already in requirements)
- Groq API with Llama models

No additional manual dependency installation is required.
