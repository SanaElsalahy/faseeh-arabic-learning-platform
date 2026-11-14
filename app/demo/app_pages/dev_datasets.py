import json

import pandas as pd
import streamlit as st

from app.config import CONTENT_ROOT
from app.content.models import CEFR_LEVELS
from app.data.importers.cli import validate
from app.demo.ui import content_stats, page_header

page_header("Datasets", eyebrow="Developer",
            subtitle="Approved learning content, where it comes from, and its licence. Content is "
                     "rebuilt with `python -m app.data.importers.cli import`.")

stats = content_stats()
total, sources, gaps = st.columns(3)
total.metric("Approved records", stats["total_records"], border=True)
sources.metric("Sources in use", len(stats["source_totals"]), border=True)
gaps.metric("Empty skill/level cells", len(stats["coverage_gaps"]), border=True)

st.subheader("Coverage by skill and CEFR level")
coverage = pd.DataFrame(stats["coverage"]).T[list(CEFR_LEVELS)]
coverage["total"] = coverage.sum(axis=1)
st.dataframe(coverage, alt="Approved records per skill and CEFR level")

left, right = st.columns(2, gap="large")
with left:
    st.subheader("Records by source")
    st.bar_chart(pd.Series(stats["source_totals"], name="records"), horizontal=True, height=260)
with right:
    st.subheader("How levels were set")
    basis = {}
    for skill_counts in stats["level_basis"].values():
        for key, value in skill_counts.items():
            basis[key] = basis.get(key, 0) + value
    st.dataframe(pd.DataFrame([{"basis": k.replace("_", " "), "records": v} for k, v in basis.items()]),
                 hide_index=True, alt="Records by how their level was set")
    st.caption("No record claims an official CEFR label: estimated = sentence length plus corpus "
               "evidence; source readability = BAREC expert level mapped to a band; curriculum design = team.")

st.subheader("Source inventory and licences")
manifest = json.loads((CONTENT_ROOT / "manifests" / "sources.json").read_text(encoding="utf-8"))["sources"]
st.dataframe(pd.DataFrame([{"source": v["name"], "licence": v["license"], "status": v["status"],
                            "redistribution": v["redistribution"], "used for": ", ".join(v.get("used_for", [])),
                            "url": v["url"]} for v in manifest.values()]),
             hide_index=True, alt="Dataset inventory with licences",
             column_config={"url": st.column_config.LinkColumn("Link")})

with st.container(border=True, horizontal=True, vertical_alignment="center"):
    st.markdown("**Validate content** · schema, licence gate, unique ids and audio files")
    run = st.button("Run validation", icon=":material/fact_check:", key="validate_btn")
if run:
    with st.spinner("Validating..."):
        result = validate(CONTENT_ROOT)
    if result["ok"]:
        st.success(f"All {result['stats']['total_records']} records are valid.", icon=":material/verified:")
    else:
        st.error(f"{len(result['errors'])} problem(s) found.", icon=":material/error:")
        st.dataframe(pd.DataFrame({"error": result["errors"][:200]}), hide_index=True, alt="Validation errors")
    if result["warnings"]:
        st.caption("Warnings: " + "; ".join(result["warnings"]))

quarantine = sorted((CONTENT_ROOT / "quarantine").glob("*.jsonl"))
if quarantine:
    with st.expander("Quarantined records", icon=":material/block:"):
        st.dataframe(pd.DataFrame([{"source": p.stem, "rows kept": sum(1 for _ in p.open(encoding="utf-8"))}
                                   for p in quarantine]), hide_index=True, alt="Quarantine files")
        st.caption("Only ids and reasons are stored for sources that may not be redistributed.")
