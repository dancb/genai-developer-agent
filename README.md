# Developer Agent

[![CI](https://github.com/dancb/genai-developer-agent/actions/workflows/ci.yml/badge.svg)](https://github.com/dancb/genai-developer-agent/actions/workflows/ci.yml)

A coding assistant for the terminal in a small Python code base, built with the
[Strands Agents SDK](https://strandsagents.com) and Claude on Amazon Bedrock. It reads and edits
files, runs shell commands and Python, and keeps a task journal, with a **hard limit on how many
model calls one request can make**.

> **Learning project.** It is a local tool for one person, meant to show how an agent works and how
> to keep it under control. It is not a hosted service.

This is the code behind the article
[Build Your Own AI Coding Assistant in an Afternoon](https://medium.com/@danielcarrascobez/build-your-own-ai-coding-assistant-in-an-afternoon-fcb67dcaf865).
The design is the same: one agent, four tools, anti-loop rules in the prompt and a 25-call budget in a
hook. Two things changed since it was published: the default model is now Claude Sonnet 4.6 (the
article uses 4.5), and `strands-agents-tools` is pinned below 0.9.

## The problem it solves

An agent decides by itself when to call the model again. If it gets stuck, it keeps going and keeps
spending. Asking it to stop in the prompt helps, but it is a request, not a guarantee.

This project puts the limit in code: a hook counts every model call and cancels the agent when the
budget runs out, whatever the model wants to do next.

## How it works

```mermaid
flowchart TD
    U["You (terminal)"] --> R["REPL<br/>resets the budget each turn"]
    R --> H{"BeforeModelCall hook<br/>budget left?"}
    H -->|no| C["agent.cancel()"]
    C --> R
    H -->|yes| M["Claude on Amazon Bedrock"]
    M --> T{"tool requested?"}
    T -->|no| A["Final answer"]
    A --> R
    T -->|yes| X["editor · shell · python_repl · journal"]
    X -->|result| H
```

One agent owns the loop: no supervisor, no swarm, no graph.

| Safeguard | Where | Type |
|---|---|---|
| At most 25 model calls per request | `src/safeguards.py` | Enforced in code |
| Confirmation before a tool changes files or executes something | Strands community tools | Enforced by the tools |
| Credentials checked before the session starts | `src/developer_agent.py` | Enforced in code |
| No more than two retries of the same failing call, and a progress check every five tool calls | `src/system_prompt.py` | Instruction to the model |

## Requirements

- Python 3.12
- An AWS account that can invoke Claude on Amazon Bedrock
- AWS credentials available to boto3: an SSO profile or a role, no static keys needed

## Run it

```bash
git clone https://github.com/dancb/genai-developer-agent.git
cd genai-developer-agent
python3 -m venv .venv && source .venv/bin/activate
pip install -r requirements.txt
cp .env.example .env        # set AWS_PROFILE and AWS_REGION

python src/developer_agent.py
```

Type a request, or `exit` to leave.

### Bedrock permissions

[`json/bedrock-dev-agent-policy.json`](json/bedrock-dev-agent-policy.json) allows invoking one model
and nothing else. Create it and attach it to the role or permission set you sign in with:

```bash
aws iam create-policy \
  --policy-name BedrockDeveloperAgentAccess \
  --policy-document file://json/bedrock-dev-agent-policy.json
```

If the account has never used an Anthropic model, open it once from the Model catalog in the Bedrock
console, since AWS may ask for use case details first.

## Configuration

| Variable | Default | What it does |
|---|---|---|
| `AWS_REGION` | `us-east-1` | Region used to call Bedrock |
| `AWS_PROFILE` | `default` in `.env.example` | AWS CLI profile |
| `BEDROCK_MODEL_ID` | `us.anthropic.claude-sonnet-4-6` | Inference profile; keep the IAM policy in sync |
| `DEV_AGENT_MAX_ITERATIONS` | `25` | Model calls allowed per request |
| `BYPASS_TOOL_CONSENT` | `false` | `true` removes the confirmation prompts |
| `STRANDS_LOG_LEVEL` | `INFO` | `DEBUG` traces model calls, tools and hook events |

## Tests

```bash
python -m pytest -q
```

They run a real Strands agent against a scripted model that never stops asking for tools, and check
that it is cancelled after exactly the allowed number of calls. No AWS access is needed.

## Security notes

- **The agent has your permissions.** Its shell can read your files and use your AWS credentials.
  Run it in a container or a disposable machine if the code or the request is not yours.
- Keep `BYPASS_TOOL_CONSENT=false` outside a sandbox.
- Text in the files it reads can influence the model. The confirmation prompt is the barrier, so read
  the command before accepting it.
- `.env` is git-ignored and does not need any secret.

## Cost notes

- You pay Bedrock per token. Nothing is deployed, so there is no fixed cost.
- The budget limits the **number** of calls, not their size: long files and long conversations cost more.
- Tool definitions use prompt caching to reduce repeated input.

## Limitations

- The conversation lives in memory and is lost when you exit.
- `strands-agents-tools` is pinned below 0.9, the release that removed the `editor` tool.
- There is no evaluation of the quality of the code it writes.

## Clean up

Delete the folder and, if you created it, the IAM policy (detach it first):

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
aws iam delete-policy --policy-arn "arn:aws:iam::${ACCOUNT_ID}:policy/BedrockDeveloperAgentAccess"
```

## Project layout

```text
src/developer_agent.py   entry point: model, agent and REPL
src/safeguards.py        the model-call budget
src/system_prompt.py     operating rules given to the model
tests/                   budget tests with a scripted model
json/                    least-privilege IAM policy
```

## Author

**Daniel Carrasco**, AWS & Kubernetes Architect

Released under the [MIT License](LICENSE).
