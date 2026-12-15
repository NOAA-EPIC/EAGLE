import logging
from collections.abc import Iterator
from contextlib import contextmanager
from functools import cache
from pathlib import Path
from threading import Lock

import cf_xarray as cfxr
import numpy as np
import xarray as xr
import xesmf  # type: ignore[import-untyped]
from anemoi.graphs.generate.utils import (  # type: ignore[import-untyped]
    get_coordinates_ordering,
)
from anemoi.transform.spatial import cutout_mask  # type: ignore[import-untyped]
from iotaa import Asset, collection, task  # provided by uwtools
from ufs2arco import sources  # type: ignore[import-untyped]
from uwtools.api.driver import AssetsTimeInvariant
from xarray import Dataset

LOCK = Lock()


class GridsAndMeshes(AssetsTimeInvariant):
    """
    Prepares grids and meshes.
    """

    # Public tasks

    @task
    def conus_data_grid(self):
        """
        The CONUS grid, provisioned to the rundir.
        """
        res = self.config["conus_grid_resolution_km"]
        if res == 3 or "hrrr_target_grid" not in self.config["filenames"]:
            yield self.taskname("CONUS data grid (skipping)")
            yield Asset(None, lambda: True)
            yield None
        else:
            path = self.rundir / self.config["filenames"]["hrrr_target_grid"]
            yield self.taskname(f"CONUS data grid {path}")
            yield Asset(path, path.is_file)
            yield None
            path.parent.mkdir(parents=True, exist_ok=True)
            _conus_data_grid(self.rundir, self._conus_data_grid_logfile, res).to_netcdf(
                path
            )

    @task
    def global_data_grid(self):
        """
        The global grid, provisioned to the rundir.
        """
        res = self.config["global_grid_resolution_deg"]
        if res == 0.25 or "global_target_grid" not in self.config["filenames"]:
            yield self.taskname("global data grid (skipping)")
            yield Asset(None, lambda: True)
            yield None
        else:
            path = self.rundir / self.config["filenames"]["global_target_grid"]
            yield self.taskname(f"global data grid {path}")
            yield Asset(path, path.is_file)
            yield None
            path.parent.mkdir(parents=True, exist_ok=True)
            ds = xesmf.util.grid_global(res, res, cf=True, lon1=360)
            ds = ds.drop_vars("latitude_longitude")
            ds = ds.sortby("lat", ascending=False)  # GFS goes north -> south
            ds.to_netcdf(path)

    @task
    def latent_mesh(self):
        """
        The latent mesh, provisioned to the rundir.
        """
        if "latent_mesh" not in self.config["filenames"]:
            yield self.taskname("latent mesh (skipping)")
            yield Asset(None, lambda: True)
            yield None
        else:
            path = self.rundir / self.config["filenames"]["latent_mesh"]
            yield self.taskname(f"latent mesh {path}")
            yield Asset(path, path.is_file)
            yield None
            path.parent.mkdir(parents=True, exist_ok=True)
            glon, glat = _global_latent_points(
                self.config["latent_mesh_global_resolution_deg"],
                self.config.get("latent_mesh_global_type", "regular"),
            )
            if "latent_mesh_conus_coarsen_factor" in self.config:
                res = self.config["conus_grid_resolution_km"]
                cmesh = _conus_latent_grid(
                    _conus_data_grid(self.rundir, self._conus_data_grid_logfile, res),
                    coarsen=self.config["latent_mesh_conus_coarsen_factor"],
                )
                coords = _combine_global_and_conus_meshes(glon, glat, cmesh)
            else:
                coords = _global_only_mesh(glon, glat)
            np.savez(path, lon=coords["lon"], lat=coords["lat"])

    @collection
    def provisioned_rundir(self):
        """
        Run directory provisioned with all required content.
        """
        yield self.taskname("provisioned run directory")
        tasks = []
        if "hrrr_target_grid" in self.config["filenames"]:
            tasks.append(self.conus_data_grid())
        if "global_target_grid" in self.config["filenames"]:
            tasks.append(self.global_data_grid())
        if "latent_mesh" in self.config["filenames"]:
            tasks.append(self.latent_mesh())
        yield tasks

    # Public methods

    @classmethod
    def driver_name(cls) -> str:
        return "grids_and_meshes"

    # Private methods

    @property
    def _conus_data_grid_logfile(self):
        if "hrrr_target_grid" in self.config["filenames"]:
            return (
                self.rundir / self.config["filenames"]["hrrr_target_grid"]
            ).with_suffix(".log")
        return self.rundir / "hrrr_target_grid.log"


# Private functions


def _combine_global_and_conus_meshes(
    glon: np.ndarray, glat: np.ndarray, cmesh: Dataset
) -> dict[str, np.ndarray]:
    mask = cutout_mask(
        lats=cmesh["lat"].values.flatten(),
        lons=cmesh["lon"].values.flatten(),
        global_lats=glat,
        global_lons=glon,
        min_distance_km=0,
    )
    # Combine.
    lon = np.concatenate([glon[mask], cmesh["lon"].values.flatten()])
    lat = np.concatenate([glat[mask], cmesh["lat"].values.flatten()])
    # Sort, following exactly what anemoi-graphs does for the data.
    coords = np.stack([lon, lat], axis=-1)
    order = get_coordinates_ordering(coords)
    lon = coords[order, 0]
    lat = coords[order, 1]
    return {"lon": lon, "lat": lat}


def _global_only_mesh(glon: np.ndarray, glat: np.ndarray) -> dict[str, np.ndarray]:
    coords = np.stack([glon, glat], axis=-1)
    order = get_coordinates_ordering(coords)
    return {"lon": coords[order, 0], "lat": coords[order, 1]}


@cache
def _conus_data_grid(rundir: Path, logfile: Path, resolution_km: int = 15) -> Dataset:
    with LOCK:
        with _logging_to_file(logfile):
            hrrr = sources.AWSHRRRArchive(
                t0={"start": "2015-01-15T00", "end": "2015-01-15T06", "freq": "6h"},
                fhr={"start": 0, "end": 0, "step": 6},
                variables=["orog"],
            )
        hds = hrrr.open_sample_dataset(
            dims={"t0": hrrr.t0[0], "fhr": hrrr.fhr[0]},
            open_static_vars=True,
            cache_dir=str(rundir / "cache" / "conus-data-grid"),
        )
        hds = hds.rename({"latitude": "lat", "longitude": "lon"})
        # Get bounds as vertices.
        hds = hds.cf.add_bounds(["lat", "lon"])
        for key in ["lat", "lon"]:
            corners = cfxr.bounds_to_vertices(
                bounds=hds[f"{key}_bounds"],
                bounds_dim="bounds",
                order=None,
            )
            hds = hds.assign_coords({f"{key}_b": corners})
            hds = hds.drop_vars(f"{key}_bounds")
        hds = hds.rename({"x_vertices": "x_b", "y_vertices": "y_b"})
        stride = resolution_km // 3
        # Get the nodes and bounds by subsampling.
        trim = stride - 1
        if trim > 0:
            hds = hds.isel(
                x=slice(None, -trim),
                y=slice(None, -trim),
                x_b=slice(None, -trim),
                y_b=slice(None, -trim),
            )
        cds: Dataset
        if stride % 2 == 1:
            # Odd stride: centers align with original centers (e.g. 15km, stride=5)
            cds = hds.isel(
                x=slice(stride // 2, None, stride),
                y=slice(stride // 2, None, stride),
                x_b=slice(0, None, stride),
                y_b=slice(0, None, stride),
            ).drop_vars("orog")
        else:
            # Even stride: centers align with original vertices (e.g. 6km, stride=2)
            centers = hds.isel(
                x_b=slice(stride // 2, None, stride),
                y_b=slice(stride // 2, None, stride),
            )
            centers = centers.drop_vars(["lat", "lon", "orog"]).rename(
                {"lat_b": "lat", "lon_b": "lon", "x_b": "x", "y_b": "y"}
            )
            bounds = hds.isel(x_b=slice(0, None, stride), y_b=slice(0, None, stride))
            cds = xr.merge([centers, bounds.drop_vars(["lat", "lon", "orog"])])
        return cds


def _conus_latent_grid(cds: Dataset, trim: int = 10, coarsen: int = 2) -> Dataset:
    mesh = cds[["lat_b", "lon_b"]].isel(
        x_b=slice(trim, -trim - 1, coarsen),
        y_b=slice(trim, -trim - 1, coarsen),
    )
    return mesh.rename(
        {
            "lat_b": "lat",
            "lon_b": "lon",
            "x_b": "x",
            "y_b": "y",
        }
    )


def _global_latent_grid(resolution_deg: float) -> Dataset:
    """
    For the high-res version, this will process the original grid. However, since the
    data grid is on an xESMF generated grid, it works out just fine to generate another
    xESMF grid here.
    """
    mesh: Dataset = xesmf.util.grid_global(
        resolution_deg, resolution_deg, cf=True, lon1=360
    )
    return mesh.drop_vars("latitude_longitude")


def _global_latent_points(
    resolution_deg: float, grid_type: str = "regular"
) -> tuple[np.ndarray, np.ndarray]:
    """
    Flat (lon, lat) arrays for the global latent mesh.

    - regular: a regular lat/lon grid with the given spacing.
    - octahedral: an octahedral reduced Gaussian grid O<N>, the anemoi "o" grids, with
      N = round(90 / resolution_deg), e.g. 0.9375 deg -> o96. Nodes are spread roughly
      evenly over the sphere instead of converging at the poles.
    """
    if grid_type == "octahedral":
        return _octahedral_grid(round(90 / resolution_deg))
    gmesh = _global_latent_grid(resolution_deg)
    glon, glat = np.meshgrid(gmesh["lon"], gmesh["lat"])
    return glon.flatten(), glat.flatten()


def _octahedral_grid(n: int) -> tuple[np.ndarray, np.ndarray]:
    """
    Coordinates of the octahedral reduced Gaussian grid O<n>.

    2n Gaussian latitudes (roots of the Legendre polynomial of degree 2n); counting
    from either pole, row i (1-based) has 4i + 16 equally spaced longitudes from 0.
    """
    nodes, _ = np.polynomial.legendre.leggauss(2 * n)
    lats = np.degrees(np.arcsin(nodes))[::-1]  # north -> south
    counts = [4 * i + 16 for i in range(1, n + 1)]
    counts = counts + counts[::-1]
    lon = np.concatenate([np.arange(c) * 360.0 / c for c in counts])
    lat = np.concatenate([np.full(c, la) for la, c in zip(lats, counts, strict=True)])
    return lon, lat


@contextmanager
def _logging_to_file(path: Path) -> Iterator:
    logger = logging.getLogger()
    # Save, then remove, original handlers:
    handlers = list(logger.handlers)
    for handler in handlers:
        logger.removeHandler(handler)
    # Add a file handler, then yield to the caller:
    file_handler = logging.FileHandler(path)
    logger.addHandler(file_handler)
    yield
    # Remove the file handler, then restore original handlers:
    logger.removeHandler(file_handler)
    for handler in handlers:
        logger.addHandler(handler)
