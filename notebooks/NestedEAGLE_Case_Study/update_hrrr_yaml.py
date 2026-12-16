# Step 2 for HRRR processing: make sure yaml updates appropriately for hrrr run 

import yaml

from config import CONFIG

window = CONFIG["active_window"]
hrrr = CONFIG["hrrr"][window]

with open("hrrr.yaml", "r") as f:
    cfg = yaml.safe_load(f)

cfg["directories"]["zarr"] = hrrr["zarr_file"]

cfg["source"]["t0"]["start"] = (
    hrrr["init_start"]
    .replace("-","")
)

cfg["source"]["t0"]["start"] = (
    hrrr["init_start"]
    .replace("Z", "")
    .replace(":00:00", "")
)

cfg["source"]["t0"]["end"] = (
    hrrr["init_stop"]
    .replace("Z", "")
    .replace(":00:00", "")
)

cfg["source"]["fhr"]["start"] = hrrr["lead_start"]
cfg["source"]["fhr"]["end"] = hrrr["lead_stop"]
cfg["source"]["fhr"]["step"] = hrrr["lead_step"]

cfg["transforms"]["horizontal_regrid"]["target_grid_path"] = (
    hrrr["grid_file"]
)

with open("hrrr.yaml", "w") as f:
    yaml.safe_dump(cfg, f, sort_keys=False)

print(f"Updated hrrr.yaml for {window}")
print("zarr:", hrrr["zarr_file"])
print("grid:", hrrr["grid_file"])
print("init:", hrrr["init_start"])
print(
    "forecast hours:",
    hrrr["lead_start"],
    "to",
    hrrr["lead_stop"],
)