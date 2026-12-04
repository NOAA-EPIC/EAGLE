#Step 1 for HRRR Processing

import xarray as xr
from ufs2arco import sources
from ufs2arco.transforms.horizontal_regrid import get_bounds
from pathlib import Path

#rename coords for netcdf to go into ufs2arco for regridding 
store_dir = Path.cwd()

# Get the parent grid
from config import CONFIG

window_name = CONFIG["active_window"]
hrrr_window = CONFIG["hrrr"][window_name]

src = sources.AWSHRRRArchive(
    t0={
        "start": hrrr_window["init_start"].replace(":00Z", ""),
        "end": hrrr_window["init_stop"].replace(":00Z", ""),
        "freq": "6h",
    },
    fhr={
        "start": hrrr_window["lead_start"],
        "end": hrrr_window["lead_stop"],
        "step": hrrr_window["lead_step"],
    },
    variables=["orog"],
)
uds = src.open_sample_dataset(
    dims={"t0": src.t0[0], "fhr": src.fhr[0]},
    open_static_vars=True,
    cache_dir=f"./cache/grid-creation",
    )
uds = uds.isel(t0=0, drop=True)
uds = uds.rename({"latitude": "lat", "longitude": "lon"})
uds = get_bounds(uds)
uds = uds.rename({"x_vertices": "x_b", "y_vertices": "y_b"})

    # Get 6km grid
centers = uds.isel(x_b=slice(1,-1,2), y_b=slice(1,-1,2))
centers = centers.drop_vars(["lat", "lon", "orog"])
centers = centers.rename({"lat_b": "lat", "lon_b": "lon", "x_b": "x", "y_b": "y"})

bounds = uds.isel(x_b=slice(0,-1,2), y_b=slice(0,-1,2))
bounds = bounds.drop_vars(["lat", "lon", "orog"])

cds = xr.merge([centers, bounds])
if window_name == "short_range":
    output_file = "hrrr_06km.nc"
elif window_name == "middle_range":
    output_file = "hrrr_06km_middle.nc"
else:
    raise ValueError(f"Unknown active_window: {window_name}")

cds.to_netcdf(store_dir / output_file)

print(f"Created {output_file}")
print(src.t0)
print(src.fhr)
