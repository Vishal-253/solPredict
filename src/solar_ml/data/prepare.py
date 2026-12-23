"""Build normalized tables without joining independent data sources."""
import json

from .audit import identify, inventory
from .loaders import load_folsom, load_kaggle, load_open_meteo, load_orientation


def run(root, output, reports, extracted):
    if any(path.resolve().is_relative_to(root.resolve()) for path in (output, reports, extracted)):
        raise ValueError("Write derived files outside the raw directory")
    output.mkdir(parents=True, exist_ok=True)
    reports.mkdir(parents=True, exist_ok=True)
    sources = {}
    for _, path in inventory(root, extracted):
        kind = identify(path)
        if not kind:
            continue
        key = path.name if kind == "kaggle" else kind
        if key in sources:
            raise ValueError(f"Ambiguous input for {key}: {sources[key]}, {path}")
        sources[key] = path
    quality = {}
    for key, loader in (("orientation", load_orientation), ("folsom", load_folsom),
                        ("open_meteo", load_open_meteo)):
        if key not in sources:
            quality[key] = {"status": "missing input"}
            continue
        frame = loader(sources[key])
        quality[key] = {"rows": len(frame), "flags": frame.quality_flag.value_counts().to_dict()}
        frame.to_csv(output / f"{key}.csv.gz", index=False, compression={"method": "gzip", "compresslevel": 2})
    for plant in (1, 2):
        generation = sources.get(f"Plant_{plant}_Generation_Data.csv")
        weather = sources.get(f"Plant_{plant}_Weather_Sensor_Data.csv")
        key = f"kaggle_{plant}"
        if generation is None or weather is None:
            quality[key] = {"status": "missing generation or weather input"}
            continue
        frame, quality[key] = load_kaggle(generation, weather)
        frame.to_csv(output / f"{key}.csv.gz", index=False, compression={"method": "gzip", "compresslevel": 2})
    (reports / "data_quality.json").write_text(json.dumps(quality, indent=2))
