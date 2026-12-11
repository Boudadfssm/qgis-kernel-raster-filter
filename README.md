# QGIS-Kernel-Raster-Filter

A QGIS plugin (compatible with QGIS 3.22+ and QGIS 4.x / Qt6) to apply custom convolution filters (kernels) to raster layers using an interactive matrix table in the Processing dialog.

## Features

- Enter and edit square odd-sized kernel matrices (e.g., `3x3`, `5x5`) directly inside the QGIS algorithm table.
- Optional weight normalization and configurable boundary handling modes (`reflect`, `nearest`, `mirror`, `wrap`, `constant`).
- Processes all raster bands automatically while masking `NoData` cells prior to convolution to avoid edge artifacts.
- Built on `numpy`, `scipy`, and `GDAL`.

## Usage

1. Load a raster layer in QGIS.
2. Go to **Raster > Kernel Raster Filter > Run Kernel Filter** (or open **Raster Kernel Filter** from the Processing Toolbox).
3. Select your input raster and fill in the **Kernel Matrix** table.
4. Configure normalization / boundary options if needed and run the algorithm.

## Example Kernel (3x3 Sharpen)

| C1 | C2 | C3 |
| :---: | :---: | :---: |
| `0` | `-1` | `0` |
| `-1` | `5` | `-1` |
| `0` | `-1` | `0` |

## License

This project is licensed under the GNU General Public License v3.0 (see `LICENSE`).
