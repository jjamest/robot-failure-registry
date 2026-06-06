# Product Requirements Document
## Robot Failure Registry

**Version:** 1.0
**Status:** Pre-implementation
**Owner:** Independent research project

---

## What This Is

Robotics researchers keep running into the same problems independently. A robot arm can't pick up a transparent cup. A policy trained in simulation falls apart on real hardware. A reward function gets gamed in a way nobody intended. There is no central place that documents these failures. Every researcher either rediscovers them from scratch or gets lucky stumbling onto a relevant paper.

The Robot Failure Registry is a searchable database of documented robotics failures extracted automatically from academic papers and GitHub Issues. Each entry records what broke, why it broke, what was tried to fix it, and whether it worked — all pulled from real sources with a direct link back to the original. Researchers can query the database to find precedents: other people hit the same problem, here is what caused it, here is what was attempted.

It is not a chatbot. It is not a recommendation engine. It is a structured reference database, closer in spirit to a medical case registry or a legal precedent database than to any AI assistant.

---

## The Problem It Solves

Published robotics research has a structural blind spot. Papers report successes. Failures get mentioned briefly in a Limitations section, if at all, and then disappear. The result is that the collective knowledge about what goes wrong in robotics — and why — is scattered across thousands of papers and GitHub threads, never aggregated, never searchable, never reusable.

A researcher spending three weeks debugging a sim-to-real transfer failure has no way to know whether fifty other researchers hit the same failure last year, what caused it, and what remedies were tried. The Robot Failure Registry addresses that gap directly.

---

## Who Uses It

**Primary user:** A robotics researcher or graduate student who has encountered a specific failure during their work and wants to know whether it has been documented before, what the known root causes are, and what solutions have been attempted.

**Secondary user:** A faculty member or lab lead reviewing the state of a problem area — for example, wanting to understand how broadly sim-to-real perception failures have been reported across the manipulation literature.

Neither user is a general public user. This is a technical reference tool for people already working in robotics or adjacent machine learning fields.

---

## What the Database Contains

Each entry in the database is a structured failure record with the following fields:

| Field | Description | Can be null? |
|---|---|---|
| `failure_type` | One of nine taxonomy categories (see below) | No |
| `robot_task` | The task the robot was attempting (e.g., grasping, navigation, locomotion) | No |
| `cause` | The root cause as stated in the source text | Yes |
| `attempted_solutions` | What was tried to fix the failure | Yes |
| `outcome` | Whether the fix worked, partially worked, or is unresolved | Yes |
| `source` | Citation and section reference | No |
| `source_type` | `arxiv` or `github` | No |
| `keywords` | Tags for search | No |

**The nine failure categories (taxonomy):**

All categories classify at the fault level — the root cause of the failure, not the observable symptom.

1. **Perception Failure** — The robot's sensing and recognition pipeline produced incorrect information. Sensor noise, object detection errors, depth estimation failures, occlusion.
2. **Planning Failure** — The planning system failed to produce a valid plan. Path planning timeouts, kinematic infeasibility, deadlocks, TAMP constraint failures.
3. **Control Failure** — A valid plan existed but the controller failed to execute it. Oscillation, gain instability, divergence under disturbance.
4. **Sim-to-Real Gap** — The system worked in simulation but failed on real hardware due to unmodeled physical properties. Contact dynamics, actuator latency, sensor noise, visual appearance.
5. **Distribution Shift** — The system encountered real-world conditions outside its training distribution, where both training and deployment are real environments.
6. **Reward Misspecification** — The RL reward function did not accurately capture the intended objective. Specification gaming, reward hacking, incomplete objectives. RL-specific.
7. **Data Quality Issue** — Training data was insufficient, mislabeled, or unrepresentative of the deployment task.
8. **Hardware Failure** — Physical robot components failed. Actuators, sensors as hardware, communication infrastructure, power systems.
9. **Task Specification Failure** — The task goal itself was defined incorrectly or ambiguously, upstream of any algorithmic choices.

---

## Data Sources

**arXiv papers** — The Limitations, Discussion, and Future Work sections of research papers in robot manipulation, motion planning, sim-to-real transfer, and reinforcement learning for robotics. Target: 500 papers minimum.

**GitHub Issues** — Bug reports and help requests from five major robotics repositories: ROS2, MoveIt2, Isaac Gym, Stable Baselines3, and Gymnasium. Target: 1,000 issues minimum.

These two sources are treated separately throughout the system because they fail differently. Academic prose is dense and structured. GitHub issues are terse and often lack resolution. Extraction accuracy is measured and reported separately for each source type.

---

## How Entries Are Created

Entries are not written by hand. An automated pipeline reads source text, sends it to a language model, and extracts structured fields against the taxonomy. The language model is constrained — it cannot invent new failure categories. Every `failure_type` output must match one of the nine taxonomy categories exactly.

Two separate extraction prompts handle the two source types, because the text structure differs enough that a single prompt underperforms on both.

The extraction pipeline produces a measured accuracy rate, reported per field and per taxonomy category. This accuracy figure is a public, citable part of the project — not hidden.

---

## What the Website Shows

A user arriving at the site sees a clean search interface with a single text input and a set of filters.

**Search** accepts free-text queries. Searching "depth sensor failure grasping" returns entries where the failure involved depth perception during a grasping task. Search uses both keyword matching and semantic similarity — a query phrased differently from how the original paper described the failure can still surface relevant results.

**Filters** narrow results by:
- Failure category (one of the nine taxonomy categories)
- Robot task (manipulation, navigation, locomotion, etc.)
- Source type (arXiv paper vs. GitHub Issue)

**Each result card** shows:
- Failure type (category label)
- Robot task
- Cause (if extracted)
- Attempted solutions (if any)
- Outcome (if documented)
- Direct link to the original source

The user can click through to the original paper or GitHub issue. The Registry does not paraphrase or interpret — it surfaces the structured record and points back to the primary source.

There is no chat interface. There are no AI-generated explanations. The intelligence in the system lives in the extraction pipeline and the taxonomy, not in query-time generation.

---

## What the Website Does Not Show

- Recommendations ("you might also like")
- Explanations of failure concepts
- Comparisons between papers
- Any generated content at query time

---

## Technical Architecture

```
Data Collection → Structured Extraction → Database → Retrieval + Frontend
   (Tier 1)            (Tier 2)           (Supabase)       (Tier 3)
```

**Tier 1 — Data Collection**
- arXiv public API → PDF download → pdfplumber text extraction → section isolation
- GitHub REST API → issue fetch from target repositories

**Tier 2 — Structured Extraction**
- Claude API for field extraction against taxonomy schema
- Separate prompts for arXiv and GitHub source types
- SQLite database for structured storage

**Tier 3 — Retrieval and Frontend**
- Keyword search via SQLite full-text search
- Semantic similarity search via sentence-transformers + FAISS
- Streamlit frontend with filtering and result display
- Deployed on Hugging Face Spaces

---

## Quality Standard

The extraction pipeline is validated by a formal accuracy audit: 100 randomly sampled entries reviewed by a human against the original source text. Accuracy is reported per field and per taxonomy category. The audit results and any taxonomy or prompt revisions they prompted are documented publicly in the repository.

This is the standard that distinguishes the project from a portfolio demo. The accuracy number and the error analysis behind it are part of the deliverable.

---

## Deliverables

1. **Taxonomy Document** — Written justification for each of the nine categories, with boundary definitions and literature citations. The primary research contribution.
2. **Extraction Accuracy Report** — Per-field, per-category accuracy from the formal audit, with documented error analysis and any revisions made in response.
3. **Public Database** — Deployed, searchable website with documented dataset statistics.
4. **GitHub Repository** — Clean, documented codebase with a README stating methodology, accuracy metrics, and findings.

---

## Out of Scope

- Mobile application
- User accounts or submission portal (entries are extracted, not submitted)
- Real-time updates or live paper monitoring
- Coverage of robotics domains outside the five target GitHub repositories and four arXiv keyword domains
- Any chatbot or generative AI interface at query time

---

## Timeline

8 weeks, beginning summer 2026.

| Week | Focus |
|---|---|
| 1 | Taxonomy finalized, stress-tested against real cases |
| 2 | Data collection pipeline (arXiv crawler + GitHub scraper) |
| 3 | Extraction prompt development and iteration |
| 4 | Bulk extraction and database population |
| 5 | Formal accuracy audit and error analysis |
| 6 | Retrieval layer and frontend |
| 7 | Analysis write-up and documentation |
| 8 | Deployment and final polish |

---
