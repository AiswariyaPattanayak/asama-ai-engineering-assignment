"""Hardware Q&A assistant (CLI).

  python cli.py                 # real system + local Ollama model (falls back to offline mode)
  python cli.py --offline       # no model: keyword router + templated answers
  python cli.py --mock          # use bundled sample laptop data (works on Windows/macOS too)
  python cli.py --ask "How much RAM do I have?"
"""
import argparse

from hwassist.agent import Assistant
from hwassist.fixtures import mock_runner
from hwassist.llm import KeywordLLM, OllamaClient
from hwassist.runner import SystemRunner
from hwassist.tools import Toolbox


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--model", default="qwen2.5:7b", help="local Ollama model (needs tool calling)")
    ap.add_argument("--offline", action="store_true", help="skip the LLM; keyword routing only")
    ap.add_argument("--mock", action="store_true", help="use bundled sample hardware data")
    ap.add_argument("--ask", help="ask one question and exit")
    a = ap.parse_args()

    llm = KeywordLLM()
    if not a.offline:
        client = OllamaClient(a.model)
        if client.available():
            llm = client
        else:
            print(f"({client.reason}; using offline mode.)")
    box = Toolbox(mock_runner() if a.mock else SystemRunner())
    bot = Assistant(llm, box)

    if a.ask:
        print(bot.ask(a.ask))
        return
    print("Ask about your hardware (CPU, RAM, storage, GPU...). Type 'exit' to quit.")
    while True:
        try:
            q = input("\nyou> ").strip()
        except (EOFError, KeyboardInterrupt):
            break
        if q.lower() in {"exit", "quit"}:
            break
        if q:
            try:
                print("bot>", bot.ask(q))
            except OSError as e:  # model server errors (HTTPError/URLError are OSErrors)
                print(f"bot> The model backend failed ({e}). Restart with --offline to skip the model.")


if __name__ == "__main__":
    main()
