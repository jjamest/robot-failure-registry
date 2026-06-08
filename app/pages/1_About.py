import streamlit as st

from app.ui import FAVICON_PATH, inject_sidebar_logo

st.set_page_config(page_title="About - Robot Failure Registry", layout="wide", page_icon=str(FAVICON_PATH))

inject_sidebar_logo()

st.title("About")

st.markdown("""
The Robot Failure Registry is a structured, searchable database of documented failures in robotics. By aggregating data from academic literature and developer repositories, RFR provides a centralized reference for identifying, analyzing, and contextualizing systemic issues in robot manipulation, motion planning, and reinforcement learning.

#### Overview

Robotics research often emphasizes successful outcomes, leaving failure modes undocumented or obscured in auxiliary sections. RFR mitigates this bias by programmatically extracting failure data from diverse sources, creating a standardized index for researchers and engineers.

* Primary Objective: Enable comparative analysis of recurrent technical failures.
* Methodology: Automated extraction via a fixed taxonomy, verified by periodic human auditing.
* Target Audience: Robotics researchers, graduate students, and systems engineers.
            
#### Data Sources
RFR current aggregates data only from arXiv papers, with future planning to incorporate GitHub Issues.
We look at limitations, discussion, and future work sections.
            
#### Pipeline and Taxonomy

Entries are generated through an automated pipeline. No content is manually authored; all data is extracted from the source material and mapped to a predefined taxonomy.
* Ingestion: Source text is retrieved from the arXiv academic repository
* Classification: An LLM (claude-sonnet-4-6) processes the text, mapping findings to one of nine authorized failure categories.
* Standardization: Data is normalized into fields representing the incident, causal factors, attempted mitigations, and outcomes.
* Audit: A continuous quality assurance process compares extracted records against source texts.
            
Transparency metrics, including extraction accuracy and error analysis, are logged.
            
#### Scope and Limitations

* Reference Only: RFR is a retrieval system, not an advisory agent. It does not synthesize new solutions or offer recommendations.
* Provenance: Every record includes direct citations and links to original sources.
* Specialization: This tool assumes domain-level knowledge. Concepts are not defined; definitions and terminology are applied as they appear in the source literature.
""")
