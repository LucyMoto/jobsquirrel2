import sys, os
sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import cv_builder as B
B.OUT = os.environ.get("CV_OUT", os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "documents", "archetypes"))
os.makedirs(B.OUT, exist_ok=True)

ROLES = B.load_archetypes()


def tools_line():
    """The shared 'Tools & technologies' line: only the candidate's own evidenced
    tools from config/cv.json (never a fixed list). Skills that were only ever
    listed, with no documented use, are left out."""
    import cvdata
    skills = cvdata.facts().get("skills", [])
    if skills:
        names = [s["name"] for s in skills
                 if set(s.get("evidence", [])) & {"professional", "project"}]
        return ", ".join(names) + "." if names else ""
    return "; ".join(str(x) for x in B._CV.get("skills", [])[:3])

def main():
    import sys
    if "-h" in sys.argv or "--help" in sys.argv:
        print("usage: build_archetypes.py\n"
              "Builds the archetype CVs and motivation letters into documents/archetypes/\n"
              "(override with CV_OUT). Identity and archetypes come from config/.")
        return
    tools = tools_line()
    for r in ROLES:
        if tools:
            r["skills"].append(("Tools & technologies", tools))
        B.render_cv(r)
        B.render_motivation(r)
        import cv_fill
        if not cv_fill.deliver_pdf():
            continue
        try:
            import cv_target
            cv_target.to_pdf(os.path.join(B.OUT, f"{B.CV_PREFIX}_CV_{r['key']}.docx"))
        except Exception as exc:
            print(f"WARN: PDF not generated for {r['key']}: {exc}")
        else:
            print(f"wrote {os.path.join(B.OUT, B.CV_PREFIX + '_CV_' + r['key'] + '.pdf')}")
    print("done")


if __name__ == "__main__":
    main()
