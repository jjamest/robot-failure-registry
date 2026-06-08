import html
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

import streamlit as st
from dotenv import load_dotenv
from supabase import create_client
from sentence_transformers import SentenceTransformer

from app.search import build_faiss_index, semantic_search, keyword_filter, merge_results
from app.ui import FAVICON_PATH, inject_sidebar_logo

load_dotenv()

FAILURE_TYPES = [
    "Perception Failure", "Planning Failure", "Control Failure",
    "Sim-to-Real Gap", "Distribution Shift", "Reward Misspecification",
    "Data Quality Issue", "Hardware Failure", "Task Specification Failure",
]

st.set_page_config(
    page_title="Robot Failure Registry",
    layout="wide",
    page_icon=str(FAVICON_PATH),
    initial_sidebar_state="expanded",
)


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

    inject_sidebar_logo()

    st.markdown("""
    <style>
    /* Align the "Press Enter to apply" hint with the search input instead of
       letting it float flush to the widget's right edge. */
    div[data-testid="stTextInput"] [data-testid="InputInstructions"] {
        justify-content: flex-end;
        align-items: center;
        height: 100%;
        padding: 0 12px 0 0;
        margin: 0;
        font-size: 0.75rem;
        opacity: 0.6;
    }
    div[data-testid="stTextInput"] div[data-baseweb="base-input"] {
        position: relative;
    }
    div[data-testid="stTextInput"] [data-testid="InputInstructions"] {
        position: absolute;
        top: 0;
        right: 0;
        bottom: 0;
    }

    /* Split view: when an entry is open, the results list and the detail
       panel each get their own fixed-height, independently scrollable area —
       so scrolling far down the list doesn't carry the panel out of view,
       and vice versa. */
    div[class*="st-key-results_scroll"] {
        max-height: calc(100vh - 14rem);
        overflow-y: auto;
    }
    div[class*="st-key-detail_panel"] {
        animation: panelSlideIn 0.22s cubic-bezier(0.16, 1, 0.3, 1);
        border-left: 1px solid rgba(150,150,160,0.18);
        box-shadow: -12px 0 24px -12px rgba(0,0,0,0.25);
        padding-left: 1.5rem;
        padding-bottom: 3rem;
        overflow: visible;
    }
    div[class*="st-key-detail_panel"] * {
        white-space: normal !important;
        overflow-wrap: anywhere;
        word-break: break-word;
    }
    @keyframes panelSlideIn {
        from { transform: translateX(100%); opacity: 0; }
        to   { transform: translateX(0);    opacity: 1; }
    }
    /* --- Registry table: grid-aligned rows with clickable overlay --- */
    .registry-grid-row {
        display: grid;
        grid-template-columns: 200px 200px 1fr;
        align-items: center;
    }
    .registry-header-row {
        font-size: 0.72rem;
        font-weight: 700;
        text-transform: uppercase;
        letter-spacing: 0.06em;
        color: #888;
        padding: 0 14px 8px 14px;
    }
    .registry-header-row span {
        padding-right: 14px;
    }

    /* Each row is an st.container(key=f"row_{id}") -> wrapper gets class st-key-row_<id>.
       Stack its two children (markdown content + button) into the same grid cell so the
       button overlaps the content as a full-row click target, with no absolute positioning. */
    div[class*="st-key-row_"] {
        display: grid !important;
    }
    div[class*="st-key-row_"] > [data-testid="stElementContainer"] {
        grid-area: 1 / 1;
    }
    div[class*="st-key-row_"] div.stButton {
        height: 100%;
    }
    .registry-row-content {
        padding: 10px 14px;
        border-bottom: 1px solid rgba(150,150,160,0.14);
        font-size: 0.85rem;
        transition: background-color 0.1s ease;
        pointer-events: none;
    }
    .registry-row-content span {
        overflow: hidden;
        white-space: nowrap;
        text-overflow: ellipsis;
        padding-right: 14px;
    }
    .registry-cell-failure { color: #7eb8f7; font-weight: 600; }
    .registry-cell-task    { color: #c3e88d; }
    .registry-cell-paper   { color: inherit; opacity: 0.85; }

    .registry-row-content.registry-row-selected {
        background-color: rgba(100,160,255,0.14);
        border-radius: 6px;
    }
    div[class*="st-key-row_"]:hover .registry-row-content {
        background-color: rgba(150,150,160,0.08);
        border-radius: 6px;
    }

    /* Transparent button overlay spans the full row for a single click target.
       It shares the row's grid cell with the visual content (see grid-area rule above),
       so it naturally covers the same area without absolute positioning. */
    div[class*="st-key-row_"] div.stButton button[data-testid="stBaseButton-secondary"] {
        width: 100% !important;
        height: 100% !important;
        min-height: 100% !important;
        margin: 0 !important;
        opacity: 0 !important;
        cursor: pointer;
        border: none !important;
        background: transparent !important;
        box-shadow: none !important;
        padding: 0 !important;
    }
    </style>
    """, unsafe_allow_html=True)

    records = load_records()
    model = load_model()

    # Rebuild index if records changed
    fingerprint = _records_fingerprint(records)
    if (
        "faiss_index" not in st.session_state
        or st.session_state.get("faiss_fingerprint") != fingerprint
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
        list_col, detail_col = st.columns([1, 1])
    else:
        list_col = st.container()
        detail_col = None

    with list_col:
        results_scroll = st.container(key="results_scroll") if selected_id else st.container()
        with results_scroll:
            # Table header — grid columns must mirror .registry-row-content
            st.markdown(
                '<div class="registry-grid-row registry-header-row">'
                '<span>Failure Type</span>'
                '<span>Robot Task</span>'
                '<span>Paper</span>'
                '</div>',
                unsafe_allow_html=True,
            )

            for r in results:
                failure_type = html.escape(r.get("failure_type") or "—")
                robot_task   = html.escape(r.get("robot_task") or "—")
                paper_title  = html.escape(r.get("paper_title") or "Unknown paper")
                is_selected  = r["id"] == selected_id

                row_class = "registry-row-content" + (" registry-row-selected" if is_selected else "")
                with st.container(key=f"row_{r['id']}"):
                    st.markdown(
                        f'<div class="registry-grid-row {row_class}">'
                        f'  <span class="registry-cell-failure">{failure_type}</span>'
                        f'  <span class="registry-cell-task">{robot_task}</span>'
                        f'  <span class="registry-cell-paper">{paper_title}</span>'
                        f'</div>',
                        unsafe_allow_html=True,
                    )
                    if st.button("", key=f"card_{r['id']}"):
                        st.session_state["selected_id"] = r["id"]
                        st.rerun()

    if detail_col is not None:
        selected_record = next((r for r in records if r["id"] == selected_id), None)
        with detail_col:
            with st.container(key="detail_panel"):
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

                    if paper and paper.get("authors"):
                        st.markdown(f"**Authors:** {', '.join(paper['authors'])}")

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
