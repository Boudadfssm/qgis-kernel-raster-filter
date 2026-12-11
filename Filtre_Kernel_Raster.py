import os
from qgis.core import QgsApplication, QgsProcessingProvider, QgsRasterLayer
from qgis.PyQt.QtGui import QIcon
from qgis.PyQt.QtWidgets import QAction
from qgis import processing

from .FiltreKernelRasterAlgorithm import KernelRasterFilterAlgorithm


class KernelRasterFilterProvider(QgsProcessingProvider):
    def loadAlgorithms(self, *args):
        self.addAlgorithm(KernelRasterFilterAlgorithm())

    def id(self):
        return 'kernel_filters'

    def name(self):
        return 'Kernel Filters'

    def icon(self):
        return QIcon(':/images/themes/default/processingToolbox.svg')


class KernelRasterFilterPlugin:
    def __init__(self, iface):
        self.iface = iface
        self.provider = None
        self.action = None
        self._added_to_menu = False
        self._added_to_toolbar = False

    def initProcessing(self):
        if self.provider is None:
            self.provider = KernelRasterFilterProvider()
            QgsApplication.processingRegistry().addProvider(self.provider)

    def initGui(self):
        self.initProcessing()

        plugin_dir = os.path.dirname(__file__)
        icon_path = os.path.join(plugin_dir, 'icon.png')
        icon = (
            QIcon(icon_path)
            if os.path.exists(icon_path)
            else QIcon(':/images/themes/default/processingAlgorithm.svg')
        )

        self.action = QAction(icon, 'Run Kernel Filter', self.iface.mainWindow())
        self.action.triggered.connect(self.run)
        self.action.setStatusTip(
            'Apply a convolution kernel filter to the active raster layer'
        )

        self.iface.addPluginToRasterMenu('Kernel Raster Filter', self.action)
        self._added_to_menu = True

        raster_toolbar = self.iface.rasterToolBar()
        if raster_toolbar is not None:
            raster_toolbar.addAction(self.action)
            self._added_to_toolbar = True

    def unload(self):
        if self.action is not None:
            if self._added_to_menu:
                self.iface.removePluginRasterMenu('Kernel Raster Filter', self.action)
                self._added_to_menu = False

            if self._added_to_toolbar:
                raster_toolbar = self.iface.rasterToolBar()
                if raster_toolbar is not None:
                    raster_toolbar.removeAction(self.action)
                self._added_to_toolbar = False

            self.action.deleteLater()
            self.action = None

        if self.provider is not None:
            QgsApplication.processingRegistry().removeProvider(self.provider)
            self.provider = None

    def run(self):
        active_layer = self.iface.activeLayer()
        initial_params = {}
        if active_layer and isinstance(active_layer, QgsRasterLayer):
            initial_params['INPUT_RASTER'] = active_layer
        processing.execAlgorithmDialog('kernel_filters:kernelrasterfilter', initial_params)
