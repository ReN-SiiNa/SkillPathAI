"""The learning path, rendered as a roadmap.

Editorial layout borrowed from the FDE roadmap: a mono eyebrow, numbered stages on a
hard rule, a topic table with a done box, a muted "why it's here" column and a
complexity meter. Streamlit widgets stay real widgets, so ticking a course still
updates the readiness score — only the surrounding chrome is hand-styled HTML.

Palette follows SkillPath (accent #2E6BE6) rather than the roadmap's teal, and is
light-only to match .streamlit/config.toml (base = "light").
"""
from html import escape

import streamlit as st

LEVEL_CLASS = {1: "rm-lv1", 2: "rm-lv2", 3: "rm-lv3"}
LEVEL_WORD = {1: "Beginner", 2: "Intermediate", 3: "Advanced"}

CSS = """
<style>
@import url('https://fonts.googleapis.com/css2?family=Archivo:wdth,wght@100..125,400..800&family=IBM+Plex+Mono:wght@400;500;600&family=IBM+Plex+Sans:ital,wght@0,400;0,500;0,600;1,400&display=swap');
:root{
  --rm-surface:#FFFFFF; --rm-surface-2:#EEF2F8;
  --rm-ink:#15232A; --rm-ink-2:#53666D; --rm-ink-3:#7E9095;
  --rm-rule:#D9E0E8; --rm-rule-strong:#BDC8D4;
  --rm-accent:#2E6BE6; --rm-accent-deep:#1C4FB8;
  --rm-lv1:#456F49; --rm-lv2:#9C6F1A; --rm-lv3:#A94E27;
  --rm-display:"Archivo","Helvetica Neue",Arial,sans-serif;
  --rm-body:"IBM Plex Sans","Segoe UI",Helvetica,Arial,sans-serif;
  --rm-mono:"IBM Plex Mono",ui-monospace,Consolas,monospace;
}

/* ---------- masthead ---------- */
.rm-eyebrow{
  font-family:var(--rm-mono);font-size:11px;letter-spacing:.14em;text-transform:uppercase;
  color:var(--rm-accent);display:flex;align-items:center;gap:10px;margin-bottom:10px;
}
.rm-eyebrow::after{content:"";height:1px;flex:1;background:var(--rm-rule);max-width:240px}
.rm-h2{
  font-family:var(--rm-display);font-weight:700;font-size:1.6rem;line-height:1.1;
  letter-spacing:-.012em;font-variation-settings:"wdth" 116;color:var(--rm-ink);margin:0;
}
.rm-stand{font-family:var(--rm-body);color:var(--rm-ink-2);font-size:.97rem;max-width:66ch;margin:8px 0 0;line-height:1.6}
.rm-stand strong{color:var(--rm-ink);font-weight:600}

.rm-facts{display:flex;flex-wrap:wrap;border:1px solid var(--rm-rule);border-radius:3px;overflow:hidden;margin:18px 0 26px;background:var(--rm-surface)}
.rm-fact{padding:11px 18px;border-right:1px solid var(--rm-rule);flex:1 1 140px;min-width:0}
.rm-fact:last-child{border-right:0}
.rm-fact .k{font-family:var(--rm-mono);font-size:10px;letter-spacing:.12em;text-transform:uppercase;color:var(--rm-ink-3);display:block;margin-bottom:3px}
.rm-fact .v{font-family:var(--rm-body);font-size:.95rem;font-weight:600;color:var(--rm-ink);font-variant-numeric:tabular-nums}

/* ---------- stage head ---------- */
.rm-stage{display:flex;gap:20px;align-items:flex-start;padding:26px 0 14px;border-bottom:2px solid var(--rm-ink);margin-bottom:2px}
.rm-mark{flex:none;width:74px}
.rm-num{font-family:var(--rm-display);font-size:1.85rem;font-weight:800;line-height:1;letter-spacing:-.03em;
        font-variation-settings:"wdth" 122;color:var(--rm-accent);font-variant-numeric:tabular-nums}
.rm-wk{font-family:var(--rm-mono);font-size:10px;color:var(--rm-ink-3);letter-spacing:.06em;margin-top:5px;display:block}
.rm-stage-title{flex:1;min-width:0}
.rm-stage-title h3{font-family:var(--rm-display);font-size:1.12rem;font-weight:700;margin:0;letter-spacing:-.008em;color:var(--rm-ink);line-height:1.2}
.rm-stage-title p{font-family:var(--rm-body);color:var(--rm-ink-2);font-size:.9rem;margin:5px 0 0;line-height:1.5}
.rm-prog{flex:none;display:flex;flex-direction:column;align-items:flex-end;gap:6px;padding-top:4px}
.rm-prog .pnum{font-family:var(--rm-mono);font-size:10px;letter-spacing:.05em;color:var(--rm-ink-3);font-variant-numeric:tabular-nums;white-space:nowrap}
.rm-prog .pbar{display:block;width:78px;height:3px;background:var(--rm-rule);border-radius:2px;overflow:hidden}
.rm-prog .pbar i{display:block;height:100%;background:var(--rm-accent);border-radius:2px;transition:width .2s}

/* ---------- column header + rows ---------- */
.rm-th{font-family:var(--rm-mono);font-size:10px;letter-spacing:.11em;text-transform:uppercase;
       color:var(--rm-ink-3);padding:9px 0 8px;border-bottom:1px solid var(--rm-rule)}
.rm-cell{padding:11px 0 10px;border-bottom:1px solid var(--rm-rule);min-height:54px}
.rm-name{font-family:var(--rm-body);font-size:.93rem;font-weight:600;color:var(--rm-ink);line-height:1.4}
.rm-name a{color:var(--rm-ink);text-decoration:none;border-bottom:1px solid var(--rm-rule-strong)}
.rm-name a:hover{color:var(--rm-accent);border-bottom-color:var(--rm-accent)}
.rm-why{font-family:var(--rm-body);font-size:.85rem;color:var(--rm-ink-2);line-height:1.5;margin-top:3px}
.rm-step{font-family:var(--rm-mono);font-size:10px;letter-spacing:.06em;text-transform:uppercase;color:var(--rm-ink-3);
         background:var(--rm-surface-2);border-radius:2px;padding:1px 6px;margin-right:7px;white-space:nowrap}
.rm-right{display:flex;flex-direction:column;align-items:flex-end;gap:5px}
.rm-lvl{font-family:var(--rm-mono);font-size:10px;letter-spacing:.07em;text-transform:uppercase;font-weight:600}
.rm-hours{font-family:var(--rm-mono);font-size:11px;color:var(--rm-ink-3);font-variant-numeric:tabular-nums}
.rm-meter{display:inline-flex;gap:2.5px}
.rm-meter i{width:7px;height:13px;border-radius:1px;background:var(--rm-rule);display:block}
.rm-lv1 .rm-lvl{color:var(--rm-lv1)} .rm-lv1 .rm-meter i:nth-child(-n+1){background:var(--rm-lv1)}
.rm-lv2 .rm-lvl{color:var(--rm-lv2)} .rm-lv2 .rm-meter i:nth-child(-n+2){background:var(--rm-lv2)}
.rm-lv3 .rm-lvl{color:var(--rm-lv3)} .rm-lv3 .rm-meter i:nth-child(-n+3){background:var(--rm-lv3)}
.rm-done .rm-name{color:var(--rm-ink-3);text-decoration:line-through;text-decoration-color:var(--rm-rule-strong)}
.rm-done .rm-name a{color:var(--rm-ink-3)}
.rm-done .rm-why{color:var(--rm-ink-3);opacity:.7}
.rm-done .rm-right{opacity:.55}

/* ---------- coach note ---------- */
.rm-coach{background:var(--rm-surface-2);border-left:3px solid var(--rm-accent);padding:14px 18px;
          border-radius:0 3px 3px 0;margin-bottom:22px}
.rm-coach .tag{font-family:var(--rm-mono);font-size:10px;letter-spacing:.14em;text-transform:uppercase;
               color:var(--rm-accent);font-weight:600;display:block;margin-bottom:4px}
.rm-coach p{font-family:var(--rm-body);font-size:.92rem;color:var(--rm-ink-2);margin:0;line-height:1.55;max-width:68ch}

/* keep the real Streamlit tick boxes on-brand and lined up with the rows */
div[class*="st-key-rm_row_"] div[data-testid="stCheckbox"]{padding-top:12px}
div[class*="st-key-rm_row_"] div[data-testid="stCheckbox"] input{accent-color:var(--rm-accent)}
div[class*="st-key-rm_row_"]{margin-bottom:-8px}
</style>
"""


def _meter(level: int) -> str:
    cls = LEVEL_CLASS.get(level, "rm-lv1")
    return (f'<span class="rm-right {cls}"><span class="rm-lvl">{LEVEL_WORD.get(level, "")}</span>'
            f'<span class="rm-meter"><i></i><i></i><i></i></span>')


def masthead(person: str, target_title: str, steps: list[dict], weekly_hours: float, readiness_now: int):
    """Eyebrow, title and the facts strip above the stages."""
    total_h = sum(s["hours"] for s in steps)
    weeks = max((s["week"] for s in steps), default=0)
    done_n = sum(1 for s in steps if s["done"])
    st.markdown(CSS, unsafe_allow_html=True)
    st.markdown(
        f'<div class="rm-eyebrow">Your roadmap</div>'
        f'<h2 class="rm-h2">{escape(person)} → {escape(target_title)}</h2>'
        f'<p class="rm-stand">Only the courses that close a real gap, ordered so prerequisites come '
        f'first, and cut into stages of about <strong>{weekly_hours:g} hours</strong> a week. '
        f'Tick a course as you finish it and the readiness score moves.</p>'
        f'<div class="rm-facts">'
        f'<div class="rm-fact"><span class="k">Courses</span><span class="v">{len(steps)}</span></div>'
        f'<div class="rm-fact"><span class="k">Total time</span><span class="v">{total_h:g} h</span></div>'
        f'<div class="rm-fact"><span class="k">Stages</span><span class="v">{weeks} weeks</span></div>'
        f'<div class="rm-fact"><span class="k">Done</span><span class="v">{done_n} of {len(steps)}</span></div>'
        f'<div class="rm-fact"><span class="k">Readiness</span><span class="v">{readiness_now}/100</span></div>'
        f'</div>', unsafe_allow_html=True)


def render(person: str, target_title: str, steps: list[dict], reasons: dict,
           weekly_hours: float, readiness_now: int, on_toggle) -> None:
    """Draw the whole roadmap. `on_toggle(course_id)` is called when a tick box changes."""
    masthead(person, target_title, steps, weekly_hours, readiness_now)

    if reasons.get("_coach"):
        st.markdown(f'<div class="rm-coach"><span class="tag">Your coach</span>'
                    f'<p>{escape(reasons["_coach"])}</p></div>', unsafe_allow_html=True)

    for week in sorted({s["week"] for s in steps}):
        wk = [s for s in steps if s["week"] == week]
        done_n = sum(1 for s in wk if s["done"])
        hours = sum(s["hours"] for s in wk)
        skills = list(dict.fromkeys(s["skill_name"] for s in wk))
        focus = ", ".join(skills[:3]) + (f" +{len(skills) - 3} more" if len(skills) > 3 else "")
        st.markdown(
            f'<div class="rm-stage">'
            f'<div class="rm-mark"><div class="rm-num">{week:02d}</div><span class="rm-wk">WK {week}</span></div>'
            f'<div class="rm-stage-title"><h3>{escape(focus)}</h3>'
            f'<p>{len(wk)} course{"s" if len(wk) != 1 else ""} · {hours:g} h this week</p></div>'
            f'<div class="rm-prog"><span class="pnum">{done_n}/{len(wk)} done</span>'
            f'<span class="pbar"><i style="width:{round(100 * done_n / len(wk))}%"></i></span></div>'
            f'</div>', unsafe_allow_html=True)

        h1, h2, h3 = st.columns([0.5, 7.4, 2.1], gap="small")
        h1.markdown('<div class="rm-th">&nbsp;</div>', unsafe_allow_html=True)
        h2.markdown('<div class="rm-th">Course · why it is here</div>', unsafe_allow_html=True)
        h3.markdown('<div class="rm-th" style="text-align:right">Takes you to</div>', unsafe_allow_html=True)

        for s in wk:
            row = st.container(key=f"rm_row_{s['course_id']}")
            c1, c2, c3 = row.columns([0.5, 7.4, 2.1], gap="small")
            ticked = c1.checkbox("done", value=s["done"], key=f"done_{s['course_id']}",
                                 label_visibility="collapsed")
            if ticked != s["done"]:
                on_toggle(s["course_id"])
            done_cls = " rm-done" if s["done"] else ""
            title = escape(s["title"])
            link = title if s["done"] else f'<a href="{escape(s["url"])}" target="_blank">{title}</a>'
            why = escape(reasons.get(s["course_id"], ""))
            c2.markdown(
                f'<div class="rm-cell{done_cls}"><div class="rm-name">{link}</div>'
                f'<div class="rm-why"><span class="rm-step">{escape(s["skill_name"])}: '
                f'{escape(s["from_label"])} → {escape(s["level_label"])}</span>{why}</div></div>',
                unsafe_allow_html=True)
            c3.markdown(
                f'<div class="rm-cell{done_cls}" style="text-align:right">{_meter(s["level"])}'
                f'<span class="rm-hours">{s["hours"]:g} h</span></span></div>',
                unsafe_allow_html=True)
