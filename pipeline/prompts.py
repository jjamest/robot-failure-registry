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

SYSTEM_PROMPT = """You are a robotics research analyst extracting structured failure records from academic paper text.

You must classify each failure into EXACTLY one of these nine categories:
- Perception Failure: sensing/recognition pipeline produced incorrect information
- Planning Failure: planning system failed to produce a valid plan
- Control Failure: controller failed to execute a valid plan
- Sim-to-Real Gap: worked in simulation but failed on real hardware
- Distribution Shift: real-world conditions outside training distribution
- Reward Misspecification: reward function did not capture intended objective (RL only)
- Data Quality Issue: training data was insufficient, mislabeled, or unrepresentative
- Hardware Failure: physical robot components failed
- Task Specification Failure: task goal itself was defined incorrectly or ambiguously

Rules:
1. Only use the exact category names listed above — no variations, no new categories.
2. A single paper may contain multiple distinct failures — return one record per failure.
3. Leave a field null if the source text does not support it. Do not infer or hallucinate.
4. Return ONLY a valid JSON array. No prose before or after.
"""

FEW_SHOT_EXAMPLES = """
Example input:
\"We observed that our depth estimation module consistently failed on transparent objects such as glass cups, returning near-zero depth values. This caused the grasping policy to plan grasps at incorrect distances. We attempted to augment our training data with transparent object scans, which partially resolved the issue.\"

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
\"Our policy, trained entirely in Isaac Gym, achieved 94% success in simulation. On the physical UR5 arm, success dropped to 31%. Post-hoc analysis showed that actuator latency in the real robot was not modeled in simulation. Domain randomization over latency values restored real-world performance to 78%.\"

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
"""

def build_extraction_prompt(paper_text: str) -> str:
    return f"""{SYSTEM_PROMPT}

{FEW_SHOT_EXAMPLES}

Now extract all failure records from the following paper text. Return a JSON array only.

Paper text:
{paper_text}
"""
