import math
import os
import traceback
import numpy as np
from osgeo import gdal
from qgis.core import (
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterBoolean,
    QgsProcessingParameterEnum,
    QgsProcessingParameterMatrix,
    QgsProcessingParameterRasterDestination,
    QgsProcessingParameterRasterLayer,
)
from qgis.PyQt.QtCore import QCoreApplication
from qgis.PyQt.QtGui import QIcon
from scipy.ndimage import convolve


class KernelRasterFilterAlgorithm(QgsProcessingAlgorithm):
    INPUT_RASTER = 'INPUT_RASTER'
    KERNEL_MATRIX = 'KERNEL_MATRIX'
    NORMALIZE = 'NORMALIZE'
    BOUNDARY_MODE = 'BOUNDARY_MODE'
    OUTPUT_RASTER = 'OUTPUT_RASTER'

    BOUNDARY_MODES = ['reflect', 'nearest', 'mirror', 'wrap', 'constant']

    def tr(self, string):
        return QCoreApplication.translate('KernelRasterFilter', string)

    def createInstance(self):
        return KernelRasterFilterAlgorithm()

    def name(self):
        return 'kernelrasterfilter'

    def displayName(self):
        return self.tr('Raster Kernel Filter')

    def group(self):
        return self.tr('Convolution')

    def groupId(self):
        return 'convolution'

    def shortHelpString(self) -> str:
        return self.tr(
            '<b>Applies a custom convolution filter to all raster bands.</b><br>'
            'Enter the kernel weights directly in the table as a square odd-sized '
            'matrix (e.g., 3x3, 5x5).<br><br>'
            '<b>Example (3x3 sharpen):</b><br>'
            'Row 1: 0, -1, 0<br>'
            'Row 2: -1, 5, -1<br>'
            'Row 3: 0, -1, 0'
        )

    def icon(self):
        plugin_dir = os.path.dirname(__file__)
        icon_path = os.path.join(plugin_dir, 'icon.png')
        return QIcon(icon_path) if os.path.exists(icon_path) else QIcon()

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterRasterLayer(
                self.INPUT_RASTER, self.tr('Input Raster')
            )
        )
        default_kernel_3x3 = [
            0.0, -1.0, 0.0,
            -1.0, 5.0, -1.0,
            0.0, -1.0, 0.0,
        ]
        self.addParameter(
            QgsProcessingParameterMatrix(
                self.KERNEL_MATRIX,
                self.tr('Kernel Matrix'),
                numberRows=3,
                headers=['C1', 'C2', 'C3'],
                defaultValue=default_kernel_3x3,
            )
        )
        self.addParameter(
            QgsProcessingParameterBoolean(
                self.NORMALIZE,
                self.tr('Normalize kernel by sum of weights (when non-zero)'),
                defaultValue=False,
            )
        )
        self.addParameter(
            QgsProcessingParameterEnum(
                self.BOUNDARY_MODE,
                self.tr('Boundary handling mode'),
                options=self.BOUNDARY_MODES,
                defaultValue=0,
            )
        )
        self.addParameter(
            QgsProcessingParameterRasterDestination(
                self.OUTPUT_RASTER, self.tr('Filtered Raster')
            )
        )

    def _parse_matrix(self, raw_matrix, normalize: bool) -> np.ndarray:
        if not raw_matrix:
            raise ValueError('Kernel matrix is empty.')

        if isinstance(raw_matrix[0], (list, tuple)):
            rows = []
            for row in raw_matrix:
                parsed_row = [float(val) for val in row if str(val).strip() != '']
                if parsed_row:
                    rows.append(parsed_row)
            if not rows:
                raise ValueError('Kernel matrix contains no valid numbers.')
            ncols = len(rows[0])
            if any(len(r) != ncols for r in rows):
                raise ValueError('All rows in the kernel matrix must have the same length.')
            nrows = len(rows)
            if nrows != ncols:
                raise ValueError(f'Kernel must be square. Got {nrows}x{ncols}.')
            kernel = np.array(rows, dtype=np.float64)
        else:
            values = [float(val) for val in raw_matrix if str(val).strip() != '']
            if not values:
                raise ValueError('Kernel matrix contains no valid numbers.')
            count = len(values)
            root = math.isqrt(count)
            if root * root != count:
                raise ValueError(
                    f'Kernel must be square (e.g., 3x3=9, 5x5=25). Found {count} values.'
                )
            kernel = np.array(values, dtype=np.float64).reshape((root, root))

        size = kernel.shape[0]
        if size % 2 == 0:
            raise ValueError(
                f'Kernel size should be odd so it has a clear center pixel. Got {size}x{size}.'
            )

        if normalize:
            weight_sum = np.sum(kernel)
            if not np.isclose(weight_sum, 0.0):
                kernel = kernel / weight_sum

        return kernel

    def processAlgorithm(self, parameters, context, feedback):
        raster_layer = self.parameterAsRasterLayer(parameters, self.INPUT_RASTER, context)
        raw_matrix = self.parameterAsMatrix(parameters, self.KERNEL_MATRIX, context)
        normalize = self.parameterAsBool(parameters, self.NORMALIZE, context)
        mode_idx = self.parameterAsEnum(parameters, self.BOUNDARY_MODE, context)
        output_path = self.parameterAsOutputLayer(parameters, self.OUTPUT_RASTER, context)

        if not raster_layer:
            raise QgsProcessingException(self.tr('No raster layer selected.'))

        raster_path = raster_layer.dataProvider().dataSourceUri().split('|')[0]
        if not raster_path or not os.path.exists(raster_path):
            raise QgsProcessingException(self.tr('Source raster file not found on disk.'))

        try:
            kernel = self._parse_matrix(raw_matrix, normalize)
            feedback.pushInfo(f'Kernel loaded: {kernel.shape[0]}x{kernel.shape[1]}')
        except Exception as e:
            raise QgsProcessingException(self.tr(f'Invalid kernel matrix: {e}'))

        boundary_mode = self.BOUNDARY_MODES[mode_idx]
        ds = None
        out_ds = None

        try:
            ds = gdal.Open(raster_path, gdal.GA_ReadOnly)
            if ds is None:
                raise QgsProcessingException(self.tr('GDAL opening error.'))

            band_count = ds.RasterCount
            cols, rows = ds.RasterXSize, ds.RasterYSize
            gt = ds.GetGeoTransform()
            proj = ds.GetProjection()

            feedback.pushInfo(f'Dimensions: {cols}x{rows}, Bands: {band_count}')

            driver = gdal.GetDriverByName('GTiff')
            out_ds = driver.Create(output_path, cols, rows, band_count, gdal.GDT_Float32)
            if out_ds is None:
                raise QgsProcessingException(self.tr('Failed to create output GeoTIFF.'))

            if gt:
                out_ds.SetGeoTransform(gt)
            if proj:
                out_ds.SetProjection(proj)

            for i in range(1, band_count + 1):
                if feedback.isCanceled():
                    break

                feedback.setProgress(int(i / max(band_count, 1) * 100))
                feedback.pushInfo(f'Processing band {i}/{band_count}...')

                band = ds.GetRasterBand(i)
                data = band.ReadAsArray().astype(np.float64)
                nodata = band.GetNoDataValue()

                if nodata is not None:
                    if np.isnan(nodata):
                        nodata_mask = np.isnan(data)
                    else:
                        nodata_mask = np.isclose(data, nodata)
                    clean_data = np.where(nodata_mask, 0.0, data)
                    result = convolve(clean_data, kernel, mode=boundary_mode)
                    result = np.where(nodata_mask, nodata, result)
                else:
                    result = convolve(data, kernel, mode=boundary_mode)

                out_band = out_ds.GetRasterBand(i)
                out_band.WriteArray(result.astype(np.float32))
                out_band.SetRasterColorInterpretation(band.GetRasterColorInterpretation())
                if nodata is not None:
                    out_band.SetNoDataValue(float(nodata))

            out_ds.FlushCache()

            if not feedback.isCanceled():
                feedback.pushInfo('Finished successfully!')

        except QgsProcessingException:
            raise
        except Exception as e:
            feedback.pushDebugInfo(traceback.format_exc())
            raise QgsProcessingException(self.tr(f'Processing error: {e}'))
        finally:
            out_ds = None
            ds = None

        return {self.OUTPUT_RASTER: output_path}
