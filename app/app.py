import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
from dotenv import load_dotenv
from supabase import create_client
from sentence_transformers import SentenceTransformer

from app.search import build_faiss_index, semantic_search, keyword_filter, merge_results

load_dotenv()

FAILURE_TYPES = [
    "Perception Failure", "Planning Failure", "Control Failure",
    "Sim-to-Real Gap", "Distribution Shift", "Reward Misspecification",
    "Data Quality Issue", "Hardware Failure", "Task Specification Failure",
]

st.set_page_config(page_title="Robot Failure Registry", layout="wide")


@st.cache_resource
def load_model():
    return SentenceTransformer("all-MiniLM-L6-v2")


@st.cache_data(ttl=300)
def load_records():
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    result = client.table("failure_records").select("*").execute()
    return result.data


@st.cache_data(ttl=300)
def load_paper(arxiv_id: str) -> dict | None:
    client = create_client(os.environ["SUPABASE_URL"], os.environ["SUPABASE_KEY"])
    result = client.table("papers").select("*").eq("arxiv_id", arxiv_id).limit(1).execute()
    return result.data[0] if result.data else None


def _records_fingerprint(records: list[dict]) -> str:
    return str(len(records)) + "".join(str(r.get("id", "")) for r in records[:5])


def main():
    st.title("Robot Failure Registry")
    st.caption("A searchable database of documented robotics failures from academic papers.")

    st.markdown("""
    <style>
    div[data-testid="column"]:nth-child(2) {
        animation: slideIn 0.2s ease;
    }
    @keyframes slideIn {
        from { transform: translateX(30px); opacity: 0; }
        to   { transform: translateX(0);   opacity: 1; }
    }
    </style>
    """, unsafe_allow_html=True)

    records = load_records()
    model = load_model()

    # Rebuild index if records changed or user clicked Refresh
    fingerprint = _records_fingerprint(records)
    refresh_clicked = st.sidebar.button("Refresh index")
    if (
        "faiss_index" not in st.session_state
        or st.session_state.get("faiss_fingerprint") != fingerprint
        or refresh_clicked
    ):
        st.session_state["faiss_index"] = None  # placeholder; built per-query on filtered set
        st.session_state["faiss_fingerprint"] = fingerprint

    # --- Sidebar filters ---
    st.sidebar.header("Filters")
    selected_types = st.sidebar.multiselect("Failure category", FAILURE_TYPES)
    all_tasks = sorted({r["robot_task"] for r in records if r.get("robot_task")})
    selected_tasks = st.sidebar.multiselect("Robot task", all_tasks)

    # --- Search input ---
    query = st.text_input("Search failures", placeholder="e.g. depth sensor failure grasping")

    # --- Apply filters ---
    filtered = records
    if selected_types:
        filtered = [r for r in filtered if r.get("failure_type") in selected_types]
    if selected_tasks:
        filtered = [r for r in filtered if r.get("robot_task") in selected_tasks]

    # --- Search ---
    if query.strip():
        # Build FAISS index from filtered subset to avoid positional index mismatch
        filtered_index, _ = build_faiss_index(filtered, model)
        sem_results = semantic_search(query, filtered, filtered_index, model)
        kw_results = keyword_filter(filtered, query)
        results = merge_results(sem_results, kw_results)
    else:
        results = filtered

    st.write(f"**{len(results)} results**")

    selected_id = st.session_state.get("selected_id")

    if selected_id:
        list_col, detail_col = st.columns([2, 1])
    else:
        list_col = st.container()
        detail_col = None

    with list_col:
        for r in results:
            label = f"**{r.get('failure_type', '—')}** — {r.get('robot_task', '—')}  \n{r.get('paper_title', 'Unknown paper')[:80]}"
            if st.button(label, key=f"card_{r['id']}"):
                st.session_state["selected_id"] = r["id"]
                st.rerun()

    if detail_col is not None:
        selected_record = next((r for r in records if r["id"] == selected_id), None)
        with detail_col:
            if st.button("✕ Close", key="close_panel"):
                st.session_state.pop("selected_id", None)
                st.rerun()

            if selected_record is None:
                st.session_state.pop("selected_id", None)
                st.rerun()

            if selected_record:
                arxiv_id = selected_record.get("arxiv_id")
                paper = load_paper(arxiv_id) if arxiv_id else None

                st.subheader(selected_record.get("paper_title", "Unknown paper"))
                if arxiv_id:
                    st.markdown(f"[View on arXiv](https://arxiv.org/abs/{arxiv_id})")

                if paper and paper.get("abstract"):
                    st.markdown("**Abstract**")
                    st.markdown(paper["abstract"])

                st.divider()
                if selected_record.get("cause"):
                    st.markdown(f"**Cause:** {selected_record['cause']}")
                if selected_record.get("attempted_solutions"):
                    st.markdown(f"**Attempted solutions:** {selected_record['attempted_solutions']}")
                if selected_record.get("outcome"):
                    st.markdown(f"**Outcome:** {selected_record['outcome']}")
                if isinstance(selected_record.get("keywords"), list) and selected_record["keywords"]:
                    st.markdown(f"**Keywords:** {', '.join(selected_record['keywords'])}")

                if arxiv_id:
                    siblings = [r for r in records if r.get("arxiv_id") == arxiv_id and r["id"] != selected_id]
                    if siblings:
                        st.divider()
                        st.markdown(f"**Other failures from this paper ({len(siblings)})**")
                        for s in siblings:
                            if st.button(
                                f"{s.get('failure_type', '—')} — {s.get('robot_task', '—')}",
                                key=f"sibling_{s['id']}"
                            ):
                                st.session_state["selected_id"] = s["id"]
                                st.rerun()


if __name__ == "__main__":
    main()
