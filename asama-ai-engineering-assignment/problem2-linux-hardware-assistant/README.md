# Linux hardware Q&A assistant

A CLI chatbot that answers questions about the machine it runs on. The LLM calls **read-only, allow-listed tools**; it never writes shell commands.

## Run
Python 3.8+, standard library only.

    py -m unittest -v                          # tests (any OS; uses recorded Linux output)
    py cli.py --mock                           # chat using bundled sample laptop data (any OS)
    python3 cli.py                             # on Linux: real hardware + local Ollama model
    python3 cli.py --offline --ask "How much RAM do I have?"

Local model (optional): `ollama pull qwen2.5:7b` then `ollama serve`. With no model, the assistant falls back to a keyword router so everything still works.

## Design
| Concern | Choice |
|---|---|
| Tool calling | 7 argument-less tools (`get_cpu`, `get_memory_slots`, ...). Model picks a name only; arguments are ignored. |
| Safety | `runner.py` has a fixed command allow-list, argv lists (no shell), 5s timeout, 200KB output cap. No arbitrary exec path exists. |
| Parsing | Prefer machine-readable output (`lscpu -J`, `lsblk -J`); parsers return small normalised dicts; malformed output raises, never guesses. |
| Accuracy | Prompt says answer only from tool output. Failures return `{ok:false, error, hint}`; unknown fields are `null`. RAM-upgrade arithmetic is done in code. |
| Permissions | `dmidecode` needs root: use `sudo -n` if allowed, else report `permission_denied` with a hint. Optional sudoers rule below. |
| Portability | Missing tools -> `not_installed`; VMs lacking DMI -> `unavailable`; parsing tolerant of lsblk/lscpu version differences. |
| Privacy | Local model by default. Serial numbers/UUIDs are never collected or parsed. Nothing is sent anywhere. |
| Follow-ups | Conversation history is kept (trimmed); tool results cached 30s. |

### Optional: let the assistant read memory slots without running everything as root
    echo "$USER ALL=(root) NOPASSWD: /usr/sbin/dmidecode -t memory" | sudo tee /etc/sudoers.d/hwassist
    sudo chmod 440 /etc/sudoers.d/hwassist
This grants exactly one fixed command.

## Layout
    cli.py              chat loop and flags
    hwassist/runner.py  allow-listed execution (+ FakeRunner for tests)
    hwassist/parsers.py raw output -> structured data
    hwassist/tools.py   tool registry, caching, RAM-upgrade logic
    hwassist/llm.py     Ollama client + offline KeywordLLM
    hwassist/agent.py   tool-calling loop, system prompt, history
    hwassist/fixtures.py sample outputs
