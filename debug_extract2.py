import os, json
from pathlib import Path
from dotenv import load_dotenv
import anthropic
from pipeline.prompts import build_extraction_prompt
from pipeline.extract import parse_claude_response

load_dotenv()

paper = json.loads(Path("data/cache/2511.06465.json").read_text())
print("Paper:", paper["arxiv_id"], paper["title"][:60])
print("Relevant text length:", len(paper["relevant_text"]))

system, user = build_extraction_prompt(paper["relevant_text"])
client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
msg = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=4096,
    system=system,
    messages=[{"role": "user", "content": user}]
)
print("stop_reason:", msg.stop_reason)
raw = msg.content[0].text
print("raw response (first 1000):", raw[:1000])
parsed = parse_claude_response(raw)
print("\nparsed records count:", len(parsed))
for r in parsed[:2]:
    print(" -", r.get("failure_type"), "|", r.get("robot_task"), "|", r.get("cause", "")[:80])
