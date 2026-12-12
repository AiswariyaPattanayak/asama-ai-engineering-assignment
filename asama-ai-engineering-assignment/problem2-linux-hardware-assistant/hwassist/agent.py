from __future__ import annotations

import json
from typing import List

SYSTEM_PROMPT = """You answer questions about THIS computer's hardware in plain language.
Rules:
- Use the provided tools to get facts. Never answer hardware facts from memory or guess.
- Answer only from tool output. If a tool returns ok=false, or a field is null, say you can't determine it and why (use the hint).
- Never invent specs. Quote numbers exactly as the tools give them; do not do your own arithmetic when a tool already provides the result.
- Keep answers short and clear. For follow-ups, use the conversation context."""


class Assistant:
    MAX_ROUNDS = 4
    MAX_HISTORY = 24  # messages kept besides the system prompt

    def __init__(self, llm, toolbox):
        self.llm, self.toolbox = llm, toolbox
        self.messages: List[dict] = [{"role": "system", "content": SYSTEM_PROMPT}]

    def ask(self, question: str) -> str:
        self.messages.append({"role": "user", "content": question})
        for _ in range(self.MAX_ROUNDS):
            reply = self.llm.chat(self.messages, self.toolbox.specs())
            calls = reply.get("tool_calls") or []
            if not calls:
                text = reply.get("content") or "I don't know."
                self.messages.append({"role": "assistant", "content": text})
                self._trim()
                return text
            self.messages.append({"role": "assistant", "content": reply.get("content", ""),
                                  "tool_calls": [{"function": {"name": c["name"], "arguments": {}}} for c in calls]})
            for c in calls:  # arguments from the model are ignored on purpose
                self.messages.append({"role": "tool", "tool_name": c["name"],
                                      "content": json.dumps(self.toolbox.call(c["name"]))})
        return "I couldn't finish gathering that information. Please try rephrasing."

    def _trim(self) -> None:
        if len(self.messages) > self.MAX_HISTORY + 1:
            self.messages = [self.messages[0]] + self.messages[-self.MAX_HISTORY:]
