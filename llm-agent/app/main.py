"""Stub LLM agent — full implementation in step 10."""
import os
import time


def main() -> None:
    print(f"[stub] llm-agent starting, model={os.getenv('OPENROUTER_MODEL', '?')}", flush=True)
    while True:
        time.sleep(60)


if __name__ == "__main__":
    main()
