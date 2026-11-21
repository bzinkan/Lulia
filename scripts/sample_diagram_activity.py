"""Write sample Label the Diagram activity pages (no database, no model call)
to look at in a browser: local_artifacts/diagram_library/activity_<id>.html.

    python scripts/sample_diagram_activity.py [out_dir]
"""
import json
import sys
from pathlib import Path

from src.lms_agents.tools import diagram_activity
from src.lms_agents.tools.interactive_generator import _build_activity_html

out = Path(sys.argv[1] if len(sys.argv) > 1 else "local_artifacts/diagram_library")
out.mkdir(parents=True, exist_ok=True)

samples = {
    "plant_cell": diagram_activity.content_for_diagram(
        "plant_cell", ["cell wall", "cell membrane", "nucleus", "cytoplasm",
                       "chloroplast", "vacuole", "mitochondrion", "golgi apparatus"]),
    "water_cycle": diagram_activity.content_for_topic("the water cycle"),
    "flowering_plant": diagram_activity.content_for_topic("parts of a flowering plant: flower, petal, leaf, stem, root, soil"),
}
for name, content in samples.items():
    html = _build_activity_html("label_diagram", content, f"sample-{name}", "http://localhost:8000")
    path = out / f"activity_{name}.html"
    path.write_text(html, encoding="utf-8")
    print(path, f"{len(html) // 1024} KB", json.dumps([q["options"] for q in content["questions"][:2]]))
