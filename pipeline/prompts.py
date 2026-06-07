VALID_FAILURE_TYPES = [
    "Perception Failure",
    "Planning Failure",
    "Control Failure",
    "Sim-to-Real Gap",
    "Distribution Shift",
    "Reward Misspecification",
    "Data Quality Issue",
    "Hardware Failure",
    "Task Specification Failure",
]

_DESCRIPTIONS = {
    "Perception Failure": "sensing/recognition pipeline produced incorrect information",
    "Planning Failure": "planning system failed to produce a valid plan",
    "Control Failure": "controller failed to execute a valid plan",
    "Sim-to-Real Gap": "worked in simulation but failed on real hardware",
    "Distribution Shift": "real-world conditions outside training distribution",
    "Reward Misspecification": "reward function did not capture intended objective (RL only)",
    "Data Quality Issue": "training data was insufficient, mislabeled, or unrepresentative",
    "Hardware Failure": "physical robot components failed",
    "Task Specification Failure": "task goal itself was defined incorrectly or ambiguously",
}

_CATEGORY_BLOCK = "\n".join(
    f"- {ft}: {_DESCRIPTIONS[ft]}" for ft in VALID_FAILURE_TYPES
)

SYSTEM_PROMPT = f"""You are a robotics research analyst extracting structured failure records from academic paper text.

You must classify each failure into EXACTLY one of these nine categories:
{_CATEGORY_BLOCK}

Rules:
1. Only use the exact category names listed above — no variations, no new categories.
2. A single paper may contain multiple distinct failures — return one record per failure.
3. Leave a field null if the source text does not support it. Do not infer or hallucinate.
4. For the "source" field: use the section heading closest to the passage (e.g. "Section: Limitations"). Use null if no heading is determinable.
5. Return ONLY a valid JSON array. No prose before or after.
6. If no failure records are present in the text, return an empty JSON array: []
"""

_FEW_SHOT_EXAMPLES = """
Example input:
"We observed that our depth estimation module consistently failed on transparent objects such as glass cups, returning near-zero depth values. This caused the grasping policy to plan grasps at incorrect distances. We attempted to augment our training data with transparent object scans, which partially resolved the issue."

Example output:
[
  {
    "failure_type": "Perception Failure",
    "robot_task": "grasping",
    "cause": "Depth estimation module returned near-zero depth values on transparent objects",
    "attempted_solutions": "Augmented training data with transparent object scans",
    "outcome": "Partially resolved",
    "source": "Section: Limitations",
    "source_type": "arxiv",
    "keywords": ["depth estimation", "transparent objects", "grasping", "perception"]
  }
]

Example input:
"Our policy, trained entirely in Isaac Gym, achieved 94% success in simulation. On the physical UR5 arm, success dropped to 31%. Post-hoc analysis showed that actuator latency in the real robot was not modeled in simulation. Domain randomization over latency values restored real-world performance to 78%."

Example output:
[
  {
    "failure_type": "Sim-to-Real Gap",
    "robot_task": "manipulation",
    "cause": "Actuator latency in physical robot not modeled in simulation",
    "attempted_solutions": "Domain randomization over actuator latency values",
    "outcome": "Partially resolved — real-world performance improved from 31% to 78%",
    "source": "Section: Discussion",
    "source_type": "arxiv",
    "keywords": ["sim-to-real", "actuator latency", "domain randomization", "Isaac Gym", "UR5"]
  }
]

Example input:
"We note that our navigation policy struggled in dynamic environments with moving pedestrians. Despite several attempts to address this with data augmentation and increased training steps, the failure persisted and remains an open problem."

Example output:
[
  {
    "failure_type": "Distribution Shift",
    "robot_task": "navigation",
    "cause": "Policy trained on static environments failed in dynamic environments with moving pedestrians",
    "attempted_solutions": "Data augmentation and increased training steps",
    "outcome": "Unresolved",
    "source": "Section: Limitations",
    "source_type": "arxiv",
    "keywords": ["navigation", "dynamic environments", "distribution shift", "pedestrians"]
  }
]
"""


def build_extraction_prompt(paper_text: str) -> tuple[str, str]:
    """Return (system_prompt, user_message) for the Claude API messages.create call.

    Usage:
        system, user = build_extraction_prompt(text)
        client.messages.create(system=system, messages=[{"role": "user", "content": user}], ...)
    """
    user_message = f"""{_FEW_SHOT_EXAMPLES}

Now extract all failure records from the following paper text. Return a JSON array only.

Paper text:
{paper_text}
"""
    return SYSTEM_PROMPT, user_message


SCREENING_SYSTEM_PROMPT = """You are screening academic robotics papers to determine whether they should be included in a database of real-world robotics failures.

A paper should be EXCLUDED if it primarily:
- Proposes a framework, method, or system and uses constructed or curated failure scenarios to demonstrate or evaluate it
- Introduces a dataset of failures that were synthetically generated or hand-crafted for research purposes
- Is a survey or literature review that summarizes other papers' failures rather than reporting original experimental failures
- Uses failure scenarios as controlled test cases designed by the authors rather than failures encountered during real experiments

A paper should be INCLUDED if it primarily:
- Reports results from real experiments where failures occurred organically during the research
- Documents limitations or failure modes encountered while developing or deploying a robotics system
- Analyzes failures that happened during actual robot operation, not constructed to illustrate a point

You will be given a paper title and abstract. Respond with a JSON object only:
{
  "decision": "include" or "exclude",
  "reason": "one sentence explaining the decision"
}

Do not include anything outside the JSON object.
"""


def build_screening_prompt(title: str, abstract: str) -> tuple[str, str]:
    """Return (system_prompt, user_message) for the Claude screening call.

    Usage:
        system, user = build_screening_prompt(title, abstract)
        client.messages.create(system=system, messages=[{"role": "user", "content": user}], ...)
    """
    user_message = f"""Title: {title}
Abstract: {abstract}
"""
    return SCREENING_SYSTEM_PROMPT, user_message
