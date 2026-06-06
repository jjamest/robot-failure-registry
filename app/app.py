import os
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


def build_index(records):
    model = load_model()
    index, _ = build_faiss_index(records, model)
    return index


def main():
    st.title("Robot Failure Registry")
    st.caption("A searchable database of documented robotics failures from academic papers.")

    records = load_records()

    if "faiss_index" not in st.session_state or st.sidebar.button("Refresh index"):
        st.session_state["faiss_index"] = build_index(records)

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
        model = load_model()
        sem_results = semantic_search(query, filtered, st.session_state["faiss_index"], model)
        kw_results = keyword_filter(filtered, query)
        results = merge_results(sem_results, kw_results)
    else:
        results = filtered

    st.write(f"**{len(results)} results**")

    for r in results:
        with st.expander(f"{r.get('failure_type', '—')} — {r.get('robot_task', '—')} | {r.get('paper_title', 'Unknown paper')[:80]}"):
            if r.get("cause"):
                st.markdown(f"**Cause:** {r['cause']}")
            if r.get("attempted_solutions"):
                st.markdown(f"**Attempted solutions:** {r['attempted_solutions']}")
            if r.get("outcome"):
                st.markdown(f"**Outcome:** {r['outcome']}")
            if r.get("arxiv_id"):
                st.markdown(f"**Source:** [{r.get('paper_title', r['arxiv_id'])}](https://arxiv.org/abs/{r['arxiv_id']})")
            if r.get("keywords"):
                st.markdown(f"**Keywords:** {', '.join(r['keywords'])}")


if __name__ == "__main__":
    main()
