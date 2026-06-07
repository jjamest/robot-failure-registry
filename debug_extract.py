import os, json
from pathlib import Path
from dotenv import load_dotenv
import anthropic
from pipeline.prompts import build_extraction_prompt
from pipeline.extract import parse_claude_response

load_dotenv()

# Pick the sim-to-real paper
cache_files = sorted(Path("data/cache").glob("*.json"))
paper = json.loads(cache_files[0].read_text())
print("Paper:", paper["arxiv_id"], paper["title"][:60])
print("Relevant text length:", len(paper["relevant_text"]))
print("Relevant text preview:\n", paper["relevant_text"][:800])
print("\n---\n")

system, user = build_extraction_prompt(paper["relevant_text"])
client = anthropic.Anthropic(api_key=os.environ["ANTHROPIC_API_KEY"])
msg = client.messages.create(
    model="claude-sonnet-4-6",
    max_tokens=2048,
    system=system,
    messages=[{"role": "user", "content": user}]
)
print("stop_reason:", msg.stop_reason)
raw = msg.content[0].text
print("raw response:", raw[:1000])
print("\nparsed:", parse_claude_response(raw))
