import yaml

from config import CONFIG

window_name = CONFIG["active_window"]

nested_window = CONFIG["verification_windows"][window_name]

for filename in [
    "wxvx_temperature.yaml",
    "wxvx_precip.yaml",
]:

    with open(filename, "r") as f:
        wxvx = yaml.safe_load(f)

    wxvx["cycles"]["start"] = CONFIG["nested_eagle"]["init_start"].replace("Z", "")
    wxvx["cycles"]["stop"] = CONFIG["nested_eagle"]["init_stop"].replace("Z", "")

    wxvx["leadtimes"]["start"] = str(nested_window["lead_start"])
    wxvx["leadtimes"]["stop"] = str(nested_window["lead_stop"])
    wxvx["leadtimes"]["step"] = f'{nested_window["lead_step"]}:00:00'

    with open(filename, "w") as f:
        yaml.safe_dump(wxvx, f, sort_keys=False)

    print(f"Updated {filename}")

hrrr_window = CONFIG["hrrr"][window_name]

hrrr_configs = {
    "wxvx_temperature_hrrr.yaml": {
        "workdir_base": "wxvx_output_prepbufr_hrrr",
    },
    "wxvx_precip_hrrr.yaml": {
        "workdir_base": "wxvx_output_stageiv_hrrr",
    },
}

for filename, settings in hrrr_configs.items():

    with open(filename, "r") as f:
        wxvx = yaml.safe_load(f)

    wxvx["cycles"]["start"] = hrrr_window["init_start"].replace("Z", "")
    wxvx["cycles"]["stop"] = hrrr_window["init_stop"].replace("Z", "")

    wxvx["leadtimes"]["start"] = str(hrrr_window["lead_start"])
    wxvx["leadtimes"]["stop"] = str(hrrr_window["lead_stop"])
    wxvx["leadtimes"]["step"] = f'{hrrr_window["lead_step"]}:00:00'

    wxvx["forecast"]["path"] = hrrr_window["zarr_file"]

    if window_name == "short_range":
        workdir = settings["workdir_base"]
    elif window_name == "medium_range":
        workdir = f'{settings["workdir_base"]}_middle'
    else:
        raise ValueError(f"Unknown active_window: {window_name}")

    wxvx["meta"]["workdir"] = workdir
    wxvx["meta"]["grids"] = f"{workdir}/grids"

    wxvx["paths"]["grids"]["forecast"] = f"{workdir}/grids/forecast"
    wxvx["paths"]["obs"] = f"{workdir}/obs"
    wxvx["paths"]["run"] = f"{workdir}/run"

    with open(filename, "w") as f:
        yaml.safe_dump(wxvx, f, sort_keys=False)

    print(f"Updated {filename}")

print(f"\nFinished updating all YAMLs for '{window_name}'")