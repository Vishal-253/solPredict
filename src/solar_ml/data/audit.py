"""Inventory and profile raw files."""
import argparse
import json
from pathlib import Path
from shutil import copyfileobj
from zipfile import ZipFile

import pandas as pd

PV = ["Day", "Cosine of Day", "Hour", "Cosine of Hour", "Air Temperature",
      "Dewpoint", "Wind Speed", "Air Pressure", "Weather Condition", "Solar Radiation"]
for panel in range(1, 6):
    PV.extend([f"PV-{panel} Cosine Value of the Solar Incidence Angle", f"PV-{panel} Power"])
PV.append("Total PV Power")

SOURCES = {
    "orientation": ("https://doi.org/10.5281/zenodo.19245713", "CC BY 4.0",
                    "Radiation W/m² with field plane unresolved; W versus Wh target unresolved; 300 W panels documented in associated paper."),
    "folsom": ("https://doi.org/10.5281/zenodo.2826939", "CC BY (registry)",
               "UTC; GHI, DNI and DHI in W/m²; publisher quality-controlled, no CSV flag column."),
    "kaggle": ("https://www.kaggle.com/datasets/anikannal/solar-power-generation-data",
               "Publisher metadata lists copyright-authors",
               "Native power and irradiation scales retained; zone, coordinates and rating unverified."),
    "open_meteo": ("https://open-meteo.com/en/docs/historical-weather-api", "CC BY 4.0",
                   "Regional modeled fields; irradiance W/m² averaged over preceding hour; source wind km/h."),
}


def resolve_data_dir(value=None):
    choices = [Path(value)] if value else [Path("/dataset"), Path("dataset")]
    for path in choices:
        if path.is_dir():
            return path.resolve()
    raise FileNotFoundError(f"No data directory found among {choices}")


def inventory(root, extracted):
    for path in sorted(root.rglob("*")):
        if not path.is_file() or path.is_symlink():
            continue
        label = path.relative_to(root).as_posix()
        yield label, path
        if path.suffix.lower() == ".zip":
            destination = (extracted / label).resolve()
            if not destination.is_relative_to(extracted.resolve()):
                raise ValueError(f"Unsafe extraction path: {destination}")
            with ZipFile(path) as archive:
                for member in archive.infolist():
                    target = (destination / member.filename).resolve()
                    if not target.is_relative_to(destination):
                        raise ValueError(f"Unsafe archive member: {member.filename}")
                    if member.is_dir():
                        continue
                    target.parent.mkdir(parents=True, exist_ok=True)
                    with archive.open(member) as source, target.open("wb") as output:
                        copyfileobj(source, output)
                    yield f"{label}!/{member.filename}", target


def identify(path):
    if path.name == "PV_Data.xlsx":
        return "orientation"
    if path.name == "Folsom_irradiance.csv":
        return "folsom"
    if path.name.startswith(("Plant_1_", "Plant_2_")) and path.suffix == ".csv":
        return "kaggle"
    if path.name.startswith("open-meteo") and path.suffix in {".csv", ".json"}:
        return "open_meteo"
    return None


def kaggle_date_format(path):
    return "%d-%m-%Y %H:%M" if path.name == "Plant_1_Generation_Data.csv" else "%Y-%m-%d %H:%M:%S"


def orientation_raw(workbook):
    labels = list(workbook.parse("DATA DESCRIPTION", header=1, nrows=0).columns)
    data = workbook.parse("DATA", header=None)
    if labels != PV or data.shape[1] != len(PV):
        raise ValueError(f"Unexpected orientation schema: {labels}")
    return data.set_axis(labels, axis=1)


def summarize(frame, key=(), stamp=None):
    info = {"rows": len(frame), "fields": frame.dtypes.astype(str).to_dict(),
            "missing": frame.isna().sum().to_dict(), "duplicates": int(frame.duplicated().sum()),
            "sample": json.loads(frame.head(2).to_json(orient="records"))}
    numeric = frame.select_dtypes("number")
    info["range"] = json.loads(numeric.agg(["min", "max"]).T.to_json(orient="index"))
    if key:
        info["duplicate_keys"] = int(frame.duplicated(list(key)).sum())
    if stamp is not None:
        times = pd.Series(stamp).dropna().drop_duplicates().sort_values()
        steps = times.diff().dropna()
        info["bounds"] = [str(times.min()), str(times.max())]
        info["unparsed_times"] = int(pd.isna(stamp).sum())
        if len(steps):
            mode = steps.mode().iloc[0]
            info.update(cadence=str(mode), gaps=int((steps > mode).sum()))
    return info


def inspect(path, dataset):
    if path.suffix.lower() == ".xlsx":
        with pd.ExcelFile(path, engine="openpyxl") as workbook:
            if dataset == "orientation":
                frame = orientation_raw(workbook)
                hours = pd.to_timedelta((frame.Day - 1) * 24 + frame.Hour, unit="h")
                return {"sheet_names": workbook.sheet_names,
                        "DATA": summarize(frame, ["Day", "Hour"], hours),
                        "DATA DESCRIPTION": summarize(workbook.parse("DATA DESCRIPTION", header=1))}
            return {name: summarize(workbook.parse(name)) for name in workbook.sheet_names}
    if path.suffix.lower() == ".json":
        with path.open(encoding="utf-8") as stream:
            payload = json.load(stream)
        if dataset == "open_meteo":
            frame = pd.DataFrame(payload["hourly"])
            return {"metadata": {k: v for k, v in payload.items() if k != "hourly"},
                    **summarize(frame, ["time"], pd.to_datetime(frame.time))}
        return {"top_level": type(payload).__name__,
                "keys": list(payload) if isinstance(payload, dict) else None}
    if path.suffix.lower() == ".csv":
        if dataset == "open_meteo":
            metadata = pd.read_csv(path, nrows=1).iloc[0].to_dict()
            frame = pd.read_csv(path, skiprows=3)
            return {"metadata": metadata, **summarize(frame, ["time"], pd.to_datetime(frame.time))}
        frame = pd.read_csv(path)
        if dataset == "folsom":
            stamp = pd.to_datetime(frame.timeStamp, format="%Y-%m-%d %H:%M:%S", utc=True)
            return summarize(frame, ["timeStamp"], stamp)
        if dataset == "kaggle":
            stamp = pd.to_datetime(frame.DATE_TIME, format=kaggle_date_format(path))
            return summarize(frame, ["DATE_TIME", "PLANT_ID", "SOURCE_KEY"], stamp)
        return summarize(frame)
    if path.suffix.lower() in {".txt", ".md"} or path.name.lower().startswith("readme"):
        with path.open(encoding="utf-8", errors="replace") as stream:
            return {"excerpt": stream.read(4000)}
    return {"exclusion": "No tabular adapter"}


def run(root, reports, extracted):
    if any(path.resolve().is_relative_to(root.resolve()) for path in (reports, extracted)):
        raise ValueError("Use output and extraction directories outside the raw dataset")
    reports.mkdir(parents=True, exist_ok=True)
    entries = []
    for name, path in inventory(root, extracted):
        dataset = identify(path)
        source, license_info, units = SOURCES.get(dataset, (None, None, None))
        entries.append({"path": name, "bytes": path.stat().st_size, "dataset": dataset,
                        "source": source, "license": license_info, "units_and_semantics": units,
                        **inspect(path, dataset)})
    (reports / "manifest.json").write_text(json.dumps({"root": str(root), "files": entries}, indent=2))
    lines = ["# Dataset audit", "", f"Raw directory: {root}", "",
             "| File | Rows | Time bounds | Cadence | Duplicate rows | Duplicate keys | Gaps |",
             "| --- | ---: | --- | --- | ---: | ---: | ---: |"]
    for item in entries:
        stats = item.get("DATA", item)
        bounds = " → ".join(stats.get("bounds", []))
        lines.append(f"| {item['path']} | {stats.get('rows', '')} | {bounds} | {stats.get('cadence', '')} | "
                     f"{stats.get('duplicates', '')} | {stats.get('duplicate_keys', '')} | {stats.get('gaps', '')} |")
    lines += ["", "Orientation bounds are ordinal hour offsets. Kaggle bounds use unresolved local clock labels.",
              "", "The manifest records actual fields, dtypes, samples, numeric ranges and missingness.", ""]
    for key, (source, license_info, units) in SOURCES.items():
        lines += [f"## {key}", "", f"{units} License metadata: {license_info}. [Publisher]({source})", ""]
    lines += ["The orientation workbook has headerless DATA and a DATA DESCRIPTION sheet. The year, timezone, "
              "and row-aligned azimuth schedule are unavailable. The paper gives fixed panel tilts of 30°, 60°, 45°, 30°, and 15°, a fixed 180° azimuth for PV-1, and the study site at 38.029947°N, 32.505357°E. The paper reports errors in Wh, while the release describes W or Wh. The field labeled Dewpoint is excluded "
              "from modeling pending reconciliation with its observed range. [Associated paper](https://peerj.com/articles/cs-4068/)", "",
              "Open-Meteo coordinates identify an exported grid location. There are no campus records, standalone "
              "README, auxiliary Folsom inputs, or prototype hardware measurements in this folder.", ""]
    (reports / "data_audit.md").write_text("\n".join(lines))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir")
    parser.add_argument("--reports", type=Path, default=Path("reports"))
    parser.add_argument("--extract-dir", type=Path, default=Path("artifacts/extracted"))
    args = parser.parse_args()
    run(resolve_data_dir(args.data_dir), args.reports, args.extract_dir)
