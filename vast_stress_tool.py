# -*- coding: utf-8 -*-
"""
QGIS Processing Toolbox Script
Name: VAST v2.2.1 PATCHED
License: GPL-2.0-or-later
"""

import os
import csv
import math
import statistics
import processing

from qgis.PyQt.QtCore import QVariant, QCoreApplication, QUrl
from qgis.PyQt.QtGui import QDesktopServices
from qgis.core import (
    QgsField,
    QgsFields,
    QgsFeature,
    QgsGeometry,
    QgsWkbTypes,
    QgsVectorLayer,
    QgsRasterLayer,
    QgsProject,
    QgsProcessing,
    QgsProcessingAlgorithm,
    QgsProcessingException,
    QgsProcessingParameterFeatureSource,
    QgsProcessingParameterRasterLayer,
    QgsProcessingParameterField,
    QgsProcessingParameterNumber,
    QgsProcessingParameterFolderDestination,
    QgsProcessingParameterEnum,
    QgsProcessingOutputString,
    QgsSpatialIndex,
    QgsVectorFileWriter,
    QgsGraduatedSymbolRenderer,
    QgsClassificationJenks,
    QgsSymbol
)
from qgis.analysis import QgsZonalStatistics


class VastStressTool(QgsProcessingAlgorithm):
    ROADS = 'ROADS'
    ROAD_NAME = 'ROAD_NAME'
    ROAD_WIDTH = 'ROAD_WIDTH'

    ADS = 'ADS'
    ADS_WEIGHT = 'ADS_WEIGHT'

    BUILDINGS = 'BUILDINGS'
    BLD_HEIGHT = 'BLD_HEIGHT'

    CANOPY = 'CANOPY'
    LST = 'LST'

    SEG_LEN = 'SEG_LEN'
    BUFFER_DIST = 'BUFFER_DIST'
    CANOPY_THR = 'CANOPY_THR'

    WEIGHTING_MODE = 'WEIGHTING_MODE'

    W_ADV = 'W_ADV'
    W_HWR_V = 'W_HWR_V'
    W_ENC = 'W_ENC'
    W_BCOV = 'W_BCOV'
    W_CAN_V = 'W_CAN_V'

    W_LST = 'W_LST'
    W_HWR_T = 'W_HWR_T'
    W_BCOV_T = 'W_BCOV_T'
    W_CAN_T = 'W_CAN_T'

    ALPHA = 'ALPHA'
    BETA = 'BETA'

    OUT_FOLDER = 'OUT_FOLDER'

    OUT_GPKG = 'OUT_GPKG'
    OUT_CSV = 'OUT_CSV'
    OUT_REPORT = 'OUT_REPORT'
    OUT_METADATA = 'OUT_METADATA'

    def tr(self, string):
        return QCoreApplication.translate('Processing', string)

    def initAlgorithm(self, config=None):
        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.ROADS, 'Input roads', [QgsProcessing.TypeVectorLine]
            )
        )

        self.addParameter(
            QgsProcessingParameterField(
                self.ROAD_NAME,
                'Road name field (optional)',
                parentLayerParameterName=self.ROADS,
                type=QgsProcessingParameterField.Any,
                optional=True
            )
        )

        self.addParameter(
            QgsProcessingParameterField(
                self.ROAD_WIDTH,
                'Road width field in meters (optional)',
                parentLayerParameterName=self.ROADS,
                type=QgsProcessingParameterField.Numeric,
                optional=True
            )
        )

        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.ADS, 'Input advertising points', [QgsProcessing.TypeVectorPoint]
            )
        )

        self.addParameter(
            QgsProcessingParameterField(
                self.ADS_WEIGHT,
                'Advertising weight field (optional)',
                parentLayerParameterName=self.ADS,
                type=QgsProcessingParameterField.Numeric,
                optional=True
            )
        )

        self.addParameter(
            QgsProcessingParameterFeatureSource(
                self.BUILDINGS, 'Input buildings with height', [QgsProcessing.TypeVectorPolygon]
            )
        )

        self.addParameter(
            QgsProcessingParameterField(
                self.BLD_HEIGHT,
                'Building height field',
                parentLayerParameterName=self.BUILDINGS,
                type=QgsProcessingParameterField.Numeric
            )
        )

        self.addParameter(
            QgsProcessingParameterRasterLayer(self.CANOPY, 'Input canopy height raster')
        )

        self.addParameter(
            QgsProcessingParameterRasterLayer(self.LST, 'Input LST raster')
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.SEG_LEN,
                'Segment length (meters)',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=100.0,
                minValue=10.0
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.BUFFER_DIST,
                'Corridor buffer distance from road centerline (meters)',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=15.0,
                minValue=1.0
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.CANOPY_THR,
                'Canopy threshold height for cover ratio (meters)',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=3.0,
                minValue=0.0
            )
        )

        self.addParameter(
            QgsProcessingParameterEnum(
                self.WEIGHTING_MODE,
                'Weighting mode',
                options=['Expert', 'PCA'],
                defaultValue=0
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_ADV,
                'Expert weight, visual, advertising pressure',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.35
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_HWR_V,
                'Expert weight, visual, height-to-width ratio',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.15
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_ENC,
                'Expert weight, visual, enclosure',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.15
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_BCOV,
                'Expert weight, visual, built coverage',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.10
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_CAN_V,
                'Expert weight, visual, canopy relief',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.25
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_LST,
                'Expert weight, thermal, positive LST anomaly',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.45
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_HWR_T,
                'Expert weight, thermal, height-to-width ratio',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.15
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_BCOV_T,
                'Expert weight, thermal, built coverage',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.15
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.W_CAN_T,
                'Expert weight, thermal, canopy relief',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.25
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.ALPHA,
                'Expert weighting, overall VSI contribution',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.60
            )
        )

        self.addParameter(
            QgsProcessingParameterNumber(
                self.BETA,
                'Expert weighting, overall TSI contribution',
                type=QgsProcessingParameterNumber.Double,
                defaultValue=0.40
            )
        )

        self.addParameter(
            QgsProcessingParameterFolderDestination(
                self.OUT_FOLDER, 'Output folder'
            )
        )

        self.addOutput(QgsProcessingOutputString(self.OUT_GPKG, 'Output GeoPackage'))
        self.addOutput(QgsProcessingOutputString(self.OUT_CSV, 'Output CSV'))
        self.addOutput(QgsProcessingOutputString(self.OUT_REPORT, 'Output report'))
        self.addOutput(QgsProcessingOutputString(self.OUT_METADATA, 'Output metadata'))

    def name(self):
        return 'vast_stress_tool'

    def displayName(self):
        return 'VAST — Visual-Ambient Street Stress Tool'

    def shortHelpString(self):
        return (
        "<p><b>Created By: Firman Afrianto, Maya Safira</b></p>"

        "<p><b>VAST — Visual Advertising Stress Tool</b> is a spatial analysis tool designed to measure "
        "<b>visual and thermal stress along urban streets</b> caused by excessive outdoor advertising, "
        "limited tree canopy, urban enclosure effects, and elevated surface temperature.</p>"

        "<p>The tool combines <b>spatial morphology, urban greenery, advertising density, and thermal conditions</b> "
        "to produce a composite <b>Street Environment Stress Index (SESI)</b>. The resulting outputs help planners "
        "identify corridors that require urban design intervention such as <b>tree planting, advertising regulation, "
        "façade management, or heat mitigation strategies</b>.</p>"

        "<p><b>Conceptual framework</b></p>"
        "<p>The analysis assumes that visual clutter from advertisements, limited canopy cover, "
        "high enclosure ratios from tall buildings, and elevated land surface temperature contribute "
        "to street-level environmental stress. These factors are quantified and normalized before "
        "being combined into a composite index.</p>"

        "<p>The model integrates two primary dimensions:</p>"
        "<ul>"
        "<li><b>Visual Stress</b> – caused by advertising density, enclosure ratio, building coverage, and lack of greenery.</li>"
        "<li><b>Thermal Stress</b> – caused by surface heat, reduced shading, and urban canyon effects.</li>"
        "</ul>"

        "<p>The final index is computed as:</p>"
        "<pre>SESI = (alpha × VisualStress) + (beta × ThermalStress)</pre>"

        "<p>Weights may be defined either through <b>expert-defined parameters</b> or "
        "<b>PCA-based statistical weighting</b> depending on the selected mode.</p>"

        "<p><b>Input datasets</b></p>"
        "<ul>"
        "<li><b>Road network</b>: line layer representing the street centerline.</li>"
        "<li><b>Advertising locations</b>: point layer representing billboards or outdoor advertisements.</li>"
        "<li><b>Buildings</b>: polygon layer with building heights.</li>"
        "<li><b>Canopy height raster</b>: used to estimate tree presence along the corridor.</li>"
        "<li><b>Land Surface Temperature (LST)</b>: raster representing thermal conditions.</li>"
        "</ul>"

        "<p><b>Processing steps</b></p>"
        "<ol>"
        "<li>Split road network into equal-length segments.</li>"
        "<li>Create street corridor buffers.</li>"
        "<li>Compute advertising density within corridors.</li>"
        "<li>Calculate building enclosure metrics.</li>"
        "<li>Estimate tree canopy coverage and deficit.</li>"
        "<li>Extract mean land surface temperature.</li>"
        "<li>Normalize indicators.</li>"
        "<li>Compute composite stress indices.</li>"
        "<li>Aggregate results by road corridor.</li>"
        "</ol>"

        "<p><b>Main Output Layers</b></p>"

        "<p><b>1. Street Stress Segments</b></p>"
        "<ul>"
        "<li><b>seg_id</b> – unique identifier of each street segment</li>"
        "<li><b>road_name</b> – name of the street from the input road layer</li>"
        "<li><b>adv_count</b> – number of advertisements within the corridor buffer</li>"
        "<li><b>adv_density</b> – density of advertisements per corridor area</li>"
        "<li><b>mean_bheight</b> – average building height along the corridor</li>"
        "<li><b>hwr</b> – height-to-width ratio representing street canyon enclosure</li>"
        "<li><b>bcov</b> – building coverage ratio within the corridor</li>"
        "<li><b>canopy_rel</b> – relative canopy coverage along the corridor</li>"
        "<li><b>tree_deficit</b> – inverse canopy indicator representing lack of shading</li>"
        "<li><b>mean_lst</b> – average land surface temperature extracted from raster</li>"
        "<li><b>adv_n</b> – normalized advertising density</li>"
        "<li><b>hwr_n</b> – normalized enclosure ratio</li>"
        "<li><b>bcov_n</b> – normalized building coverage</li>"
        "<li><b>can_n</b> – normalized canopy indicator</li>"
        "<li><b>lst_n</b> – normalized surface temperature</li>"
        "<li><b>visual_idx</b> – composite visual stress index</li>"
        "<li><b>thermal_idx</b> – composite thermal stress index</li>"
        "<li><b>sesi</b> – final Street Environment Stress Index</li>"
        "<li><b>sesi_class</b> – categorical class derived using Natural Breaks</li>"
        "</ul>"

        "<p><b>2. Corridor Summary Layer</b></p>"
        "<ul>"
        "<li><b>road_name</b> – corridor identifier</li>"
        "<li><b>mean_sesi</b> – average stress index across all segments</li>"
        "<li><b>max_sesi</b> – maximum stress value within the corridor</li>"
        "<li><b>adv_total</b> – total advertisements along the corridor</li>"
        "<li><b>canopy_mean</b> – average canopy coverage</li>"
        "<li><b>lst_mean</b> – mean corridor temperature</li>"
        "</ul>"

        "<p><b>3. Policy Recommendation Fields</b></p>"
        "<ul>"
        "<li><b>add_trees</b> – suggested tree planting priority</li>"
        "<li><b>reduce_billboards</b> – priority for advertising regulation</li>"
        "<li><b>facade_control</b> – suggested façade design management</li>"
        "<li><b>cool_pavement_priority</b> – need for thermal mitigation surfaces</li>"
        "<li><b>integrated_priority_score</b> – combined intervention priority index</li>"
        "</ul>"

        "<p><b>Additional Outputs</b></p>"
        "<ul>"
        "<li>Multilayer GeoPackage containing segments and corridor summaries</li>"
        "<li>CSV tables for statistical summaries</li>"
        "<li>Policy hotspot tables per street</li>"
        "<li>PNG charts showing stress distribution</li>"
        "<li>Metadata and analytical report</li>"
        "</ul>"

        "<p><b>Interpretation of SESI Classes</b></p>"
        "<ul>"
        "<li><b>Very Low</b> – minimal visual and thermal stress</li>"
        "<li><b>Low</b> – generally comfortable street environment</li>"
        "<li><b>Moderate</b> – emerging visual or thermal issues</li>"
        "<li><b>High</b> – noticeable environmental stress</li>"
        "<li><b>Very High</b> – critical street environment conditions</li>"
        "</ul>"

        "<p><b>Important Notes</b></p>"
        "<ul>"
        "<li>Advertising points represent observed locations and may not include temporary installations.</li>"
        "<li>Canopy threshold values should be adapted to local vegetation characteristics.</li>"
        "<li>LST should preferably represent daytime thermal conditions.</li>"
        "<li>The SESI index is a decision-support indicator and should be interpreted together with field observations.</li>"
        "</ul>"
    )



    def createInstance(self):
        return VastStressTool()

    def _safe_float(self, v, default=0.0):
        try:
            if v is None or v == '':
                return default
            return float(v)
        except Exception:
            return default

    def _norm(self, value, vmin, vmax):
        value = self._safe_float(value, 0.0)
        if vmin is None or vmax is None:
            return 0.0
        if math.isclose(vmax, vmin):
            return 0.0
        return (value - vmin) / (vmax - vmin)

    def _stress_class(self, sesi):
        if sesi < 0.20:
            return 'Very Low'
        elif sesi < 0.40:
            return 'Low'
        elif sesi < 0.60:
            return 'Moderate'
        elif sesi < 0.80:
            return 'High'
        return 'Very High'

    def _policy_flag(self, value, t1=0.60, t2=0.80):
        if value >= t2:
            return 'Very High'
        elif value >= t1:
            return 'High'
        return 'Normal'

    def _priority_class(self, value):
        if value >= 0.80:
            return 'Very High'
        elif value >= 0.60:
            return 'High'
        elif value >= 0.40:
            return 'Moderate'
        return 'Low'

    def _save_layer_to_gpkg(self, layer, gpkg_path, layer_name, overwrite_file=False):
        options = QgsVectorFileWriter.SaveVectorOptions()
        options.driverName = 'GPKG'
        options.layerName = layer_name
        if overwrite_file or (not os.path.exists(gpkg_path)):
            options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteFile
        else:
            options.actionOnExistingFile = QgsVectorFileWriter.CreateOrOverwriteLayer

        err = QgsVectorFileWriter.writeAsVectorFormatV3(
            layer,
            gpkg_path,
            self._context.transformContext(),
            options
        )
        if err[0] != QgsVectorFileWriter.NoError:
            raise QgsProcessingException(
                'Failed to save layer {} to GeoPackage: {}'.format(layer_name, err[1])
            )

    def _write_qml_graduated(self, qml_path, field_name, geom_type='line'):
        if geom_type == 'line':
            symbol_xml = """
      <symbol alpha="1" clip_to_extent="1" type="line" name="{idx}">
        <layer class="SimpleLine" enabled="1" pass="0" locked="0">
          <Option type="Map">
            <Option name="line_color" type="QString" value="{color}"/>
            <Option name="line_style" type="QString" value="solid"/>
            <Option name="line_width" type="QString" value="1.2"/>
            <Option name="line_width_unit" type="QString" value="MM"/>
          </Option>
          <prop k="line_color" v="{color}"/>
          <prop k="line_style" v="solid"/>
          <prop k="line_width" v="1.2"/>
          <prop k="line_width_unit" v="MM"/>
        </layer>
      </symbol>"""
        else:
            symbol_xml = """
      <symbol alpha="0.55" clip_to_extent="1" type="fill" name="{idx}">
        <layer class="SimpleFill" enabled="1" pass="0" locked="0">
          <Option type="Map">
            <Option name="color" type="QString" value="{color}"/>
            <Option name="outline_color" type="QString" value="110,110,110,255"/>
            <Option name="outline_style" type="QString" value="solid"/>
            <Option name="outline_width" type="QString" value="0.26"/>
            <Option name="outline_width_unit" type="QString" value="MM"/>
            <Option name="style" type="QString" value="solid"/>
          </Option>
          <prop k="color" v="{color}"/>
          <prop k="outline_color" v="110,110,110,255"/>
          <prop k="outline_width" v="0.26"/>
          <prop k="style" v="solid"/>
        </layer>
      </symbol>"""

        ranges = [
            ('0.00', '0.20', 'Very Low', '49,163,84,255'),
            ('0.20', '0.40', 'Low', '161,217,155,255'),
            ('0.40', '0.60', 'Moderate', '255,255,191,255'),
            ('0.60', '0.80', 'High', '253,174,97,255'),
            ('0.80', '1.00', 'Very High', '215,25,28,255'),
        ]

        symbols = []
        renderer_ranges = []

        for idx, (low, high, label, color) in enumerate(ranges):
            symbols.append(symbol_xml.format(idx=idx, color=color))
            renderer_ranges.append(
                '<range symbol="{idx}" lower="{low}" upper="{high}" render="true" label="{label}"/>'.format(
                    idx=idx, low=low, high=high, label=label
                )
            )

        qml = """<!DOCTYPE qgis PUBLIC 'http://mrcc.com/qgis.dtd' 'SYSTEM'>
<qgis styleCategories="Symbology" version="3.34.0">
  <renderer-v2 graduatedMethod="GraduatedColor" attr="{field}" enableorderby="0" type="graduatedSymbol" forceraster="0">
    <ranges>
{ranges}
    </ranges>
    <symbols>
{symbols}
    </symbols>
    <source-symbol>
      <symbol alpha="1" clip_to_extent="1" type="{stype}" name="0"/>
    </source-symbol>
    <colorramp type="gradient" name="[source]">
      <Option type="Map">
        <Option name="color1" type="QString" value="49,163,84,255"/>
        <Option name="color2" type="QString" value="215,25,28,255"/>
        <Option name="discrete" type="QString" value="0"/>
        <Option name="rampType" type="QString" value="gradient"/>
      </Option>
    </colorramp>
    <classificationMethod id="EqualInterval">
      <symmetricMode enabled="0" symmetryPoint="0"/>
      <labelFormat trimtrailingzeroes="0" precision="2" format="%1 - %2"/>
      <parameters/>
    </classificationMethod>
  </renderer-v2>
  <customproperties/>
</qgis>""".format(
            field=field_name,
            ranges='\n'.join(renderer_ranges),
            symbols='\n'.join(symbols),
            stype='line' if geom_type == 'line' else 'fill'
        )

        with open(qml_path, 'w', encoding='utf-8') as f:
            f.write(qml)

    def _make_charts(self, charts_dir, calc_rows_sorted, corridor_rows, feedback):
        try:
            import matplotlib
            matplotlib.use('Agg')
            import matplotlib.pyplot as plt
        except Exception as e:
            feedback.pushInfo('Matplotlib is not available. PNG charts skipped. Details: {}'.format(str(e)))
            return []

        created = []

        try:
            sesi_vals = [r['sesi'] for r in calc_rows_sorted]
            plt.figure(figsize=(8, 5))
            plt.hist(sesi_vals, bins=15)
            plt.xlabel('SESI')
            plt.ylabel('Segment Frequency')
            plt.title('SESI Distribution')
            out = os.path.normpath(os.path.join(charts_dir, 'chart_sesi_histogram.png'))
            plt.tight_layout()
            plt.savefig(out, dpi=200)
            plt.close()
            created.append(out)
        except Exception:
            pass

        try:
            classes = ['Very Low', 'Low', 'Moderate', 'High', 'Very High']
            counts = {c: 0 for c in classes}
            for r in calc_rows_sorted:
                counts[r['stress_cls']] = counts.get(r['stress_cls'], 0) + 1

            plt.figure(figsize=(8, 5))
            plt.bar(classes, [counts[c] for c in classes])
            plt.xlabel('Stress Class')
            plt.ylabel('Number of Segments')
            plt.title('Segments by Stress Class')
            out = os.path.normpath(os.path.join(charts_dir, 'chart_stress_class_bar.png'))
            plt.tight_layout()
            plt.savefig(out, dpi=200)
            plt.close()
            created.append(out)
        except Exception:
            pass

        try:
            top20 = calc_rows_sorted[:20]
            labels = [str(r['seg_id']) for r in top20]
            vals = [r['sesi'] for r in top20]

            plt.figure(figsize=(10, 6))
            plt.barh(labels[::-1], vals[::-1])
            plt.xlabel('SESI')
            plt.ylabel('Segment ID')
            plt.title('Top 20 Highest Stress Segments')
            out = os.path.normpath(os.path.join(charts_dir, 'chart_top20_segments.png'))
            plt.tight_layout()
            plt.savefig(out, dpi=220)
            plt.close()
            created.append(out)
        except Exception:
            pass

        try:
            top10 = sorted(corridor_rows, key=lambda x: x['integrated_priority_score'], reverse=True)[:10]
            labels = [r['road_name'][:35] if r['road_name'] else '(unnamed)' for r in top10]
            vals = [r['integrated_priority_score'] for r in top10]

            plt.figure(figsize=(10, 6))
            plt.barh(labels[::-1], vals[::-1])
            plt.xlabel('Integrated Priority Score')
            plt.ylabel('Road Corridor')
            plt.title('Top 10 Priority Corridors')
            out = os.path.normpath(os.path.join(charts_dir, 'chart_top10_corridors.png'))
            plt.tight_layout()
            plt.savefig(out, dpi=220)
            plt.close()
            created.append(out)
        except Exception:
            pass

        return created

    def _compute_pca_sesi(self, calc_rows, feedback):
        try:
            import numpy as np
            from sklearn.decomposition import PCA
            from sklearn.preprocessing import StandardScaler
        except Exception as e:
            feedback.pushInfo('PCA libraries not available. Falling back to Expert weighting. Details: {}'.format(str(e)))
            return None, None, False

        data_matrix = []
        for r in calc_rows:
            data_matrix.append([
                r['adv_n'],
                r['hwr_n'],
                r['enc_n'],
                r['bcov_n'],
                1.0 - r['can_rel'],
                r['lstan_n']
            ])

        if len(data_matrix) < 2:
            feedback.pushInfo('Not enough rows for PCA. Falling back to Expert weighting.')
            return None, None, False

        try:
            X = np.array(data_matrix, dtype=float)
            scaler = StandardScaler()
            X_scaled = scaler.fit_transform(X)

            pca = PCA(n_components=1)
            pc1 = pca.fit_transform(X_scaled).flatten()
            loadings = pca.components_[0].tolist()

            pc1_min = float(np.min(pc1))
            pc1_max = float(np.max(pc1))
            if abs(pc1_max - pc1_min) < 1e-12:
                sesi_vals = [0.0 for _ in pc1]
            else:
                sesi_vals = [float((v - pc1_min) / (pc1_max - pc1_min)) for v in pc1]

            return sesi_vals, loadings, True
        except Exception as e:
            feedback.pushInfo('PCA computation failed. Falling back to Expert weighting. Details: {}'.format(str(e)))
            return None, None, False

    def _apply_natural_breaks_style(self, layer, field_name, classes=5):
        try:
            from qgis.PyQt.QtGui import QColor

            if layer is None or not layer.isValid():
                return

            renderer = QgsGraduatedSymbolRenderer(field_name, [])
            renderer.setClassificationMethod(QgsClassificationJenks())
            renderer.updateClasses(layer, classes)

            # 5 fixed colors:
            # Very Low -> Red
            # Low -> Orange
            # Moderate -> Yellow
            # High -> Light Green
            # Very High -> Green
            colors = [
                QColor(215, 48, 39),    # red
                QColor(252, 141, 89),   # orange
                QColor(255, 255, 191),  # yellow
                QColor(145, 207, 96),   # light green
                QColor(26, 152, 80)     # green
            ]

            ranges = renderer.ranges()
            for i, r in enumerate(ranges):
                sym = r.symbol()
                if sym is not None and i < len(colors):
                    sym.setColor(colors[i])

            layer.setRenderer(renderer)
            layer.triggerRepaint()

        except Exception:
            pass

    def processAlgorithm(self, parameters, context, feedback):
        self._context = context

        roads_src = self.parameterAsSource(parameters, self.ROADS, context)
        ads_src = self.parameterAsSource(parameters, self.ADS, context)
        bld_src = self.parameterAsSource(parameters, self.BUILDINGS, context)
        canopy_rl = self.parameterAsRasterLayer(parameters, self.CANOPY, context)
        lst_rl = self.parameterAsRasterLayer(parameters, self.LST, context)

        if roads_src is None:
            raise QgsProcessingException('Invalid roads input.')
        if ads_src is None:
            raise QgsProcessingException('Invalid advertising points input.')
        if bld_src is None:
            raise QgsProcessingException('Invalid buildings input.')
        if canopy_rl is None or not canopy_rl.isValid():
            raise QgsProcessingException('Invalid canopy raster.')
        if lst_rl is None or not lst_rl.isValid():
            raise QgsProcessingException('Invalid LST raster.')

        roads_crs = roads_src.sourceCrs()
        if roads_crs.isGeographic():
            raise QgsProcessingException('Road layer is in geographic CRS. Reproject to a metric CRS first.')

        road_name_field = self.parameterAsString(parameters, self.ROAD_NAME, context)
        road_width_field = self.parameterAsString(parameters, self.ROAD_WIDTH, context)
        ads_weight_field = self.parameterAsString(parameters, self.ADS_WEIGHT, context)
        bld_height_field = self.parameterAsString(parameters, self.BLD_HEIGHT, context)

        seg_len = self.parameterAsDouble(parameters, self.SEG_LEN, context)
        buffer_dist = self.parameterAsDouble(parameters, self.BUFFER_DIST, context)
        canopy_thr = self.parameterAsDouble(parameters, self.CANOPY_THR, context)

        weighting_mode_idx = self.parameterAsEnum(parameters, self.WEIGHTING_MODE, context)
        weighting_mode_name = 'Expert' if weighting_mode_idx == 0 else 'PCA'

        w_adv = self.parameterAsDouble(parameters, self.W_ADV, context)
        w_hwr_v = self.parameterAsDouble(parameters, self.W_HWR_V, context)
        w_enc = self.parameterAsDouble(parameters, self.W_ENC, context)
        w_bcov = self.parameterAsDouble(parameters, self.W_BCOV, context)
        w_can_v = self.parameterAsDouble(parameters, self.W_CAN_V, context)

        w_lst = self.parameterAsDouble(parameters, self.W_LST, context)
        w_hwr_t = self.parameterAsDouble(parameters, self.W_HWR_T, context)
        w_bcov_t = self.parameterAsDouble(parameters, self.W_BCOV_T, context)
        w_can_t = self.parameterAsDouble(parameters, self.W_CAN_T, context)

        alpha = self.parameterAsDouble(parameters, self.ALPHA, context)
        beta = self.parameterAsDouble(parameters, self.BETA, context)

        if weighting_mode_name == 'Expert':
            feedback.pushInfo('Expert weighting mode selected.')
            feedback.pushInfo('Expert weights:')
            feedback.pushInfo('  Visual  -> adv={:.3f}, hwr={:.3f}, enc={:.3f}, bcov={:.3f}, can={:.3f}'.format(
                w_adv, w_hwr_v, w_enc, w_bcov, w_can_v
            ))
            feedback.pushInfo('  Thermal -> lst={:.3f}, hwr={:.3f}, bcov={:.3f}, can={:.3f}'.format(
                w_lst, w_hwr_t, w_bcov_t, w_can_t
            ))
            feedback.pushInfo('  Overall -> alpha={:.3f}, beta={:.3f}'.format(alpha, beta))

        out_folder = self.parameterAsString(parameters, self.OUT_FOLDER, context)
        out_folder = os.path.normpath(out_folder)

        vec_dir = os.path.normpath(os.path.join(out_folder, '01_vector'))
        tab_dir = os.path.normpath(os.path.join(out_folder, '02_tables'))
        rep_dir = os.path.normpath(os.path.join(out_folder, '03_reports'))
        sty_dir = os.path.normpath(os.path.join(out_folder, '04_styles'))
        cha_dir = os.path.normpath(os.path.join(out_folder, '05_charts'))
        tmp_dir = os.path.normpath(os.path.join(out_folder, '99_temp'))

        for d in [out_folder, vec_dir, tab_dir, rep_dir, sty_dir, cha_dir, tmp_dir]:
            os.makedirs(d, exist_ok=True)

        gpkg_path = os.path.normpath(os.path.join(vec_dir, 'street_stress.gpkg'))
        csv_path = os.path.normpath(os.path.join(tab_dir, 'street_stress_summary.csv'))
        corridor_csv = os.path.normpath(os.path.join(tab_dir, 'corridor_summary.csv'))
        hotspot_csv = os.path.normpath(os.path.join(tab_dir, 'hotspot_by_road.csv'))
        report_path = os.path.normpath(os.path.join(rep_dir, 'street_stress_report.txt'))
        meta_path = os.path.normpath(os.path.join(rep_dir, 'metadata.txt'))
        canopy_bin_path = os.path.normpath(os.path.join(tmp_dir, 'canopy_binary.tif'))

        qml_seg = os.path.normpath(os.path.join(sty_dir, 'street_stress_segments.qml'))
        qml_buf = os.path.normpath(os.path.join(sty_dir, 'street_stress_buffers.qml'))
        qml_cor = os.path.normpath(os.path.join(sty_dir, 'corridor_summary.qml'))

        if os.path.exists(gpkg_path):
            try:
                os.remove(gpkg_path)
            except Exception:
                pass

        feedback.pushInfo('1. Splitting roads into fixed-length segments...')

        split_res = processing.run(
            'native:splitlinesbylength',
            {
                'INPUT': parameters[self.ROADS],
                'LENGTH': seg_len,
                'OUTPUT': 'memory:'
            },
            context=context,
            feedback=feedback
        )
        split_layer = split_res['OUTPUT']

        original_features = list(roads_src.getFeatures())
        original_data = []
        for f in original_features:
            original_data.append({
                'geom': f.geometry(),
                'road_name': f[road_name_field] if road_name_field else None,
                'road_width': self._safe_float(f[road_width_field], 0.0) if road_width_field else 0.0
            })

        seg_layer = QgsVectorLayer(
            'LineString?crs={}'.format(roads_crs.authid()),
            'street_segments',
            'memory'
        )
        seg_dp = seg_layer.dataProvider()
        seg_dp.addAttributes([
            QgsField('seg_id', QVariant.Int),
            QgsField('road_name', QVariant.String, len=150),
            QgsField('seg_len', QVariant.Double, len=20, prec=3),
            QgsField('road_w_eff', QVariant.Double, len=20, prec=3)
        ])
        seg_layer.updateFields()

        seg_feats = []
        seg_id = 1
        split_features = list(split_layer.getFeatures())
        total_split = max(1, len(split_features))

        for i, sf in enumerate(split_features):
            if feedback.isCanceled():
                break

            geom = sf.geometry()
            if geom is None or geom.isEmpty():
                continue

            road_name = ''
            road_w_eff = 2.0 * buffer_dist

            for od in original_data:
                og = od['geom']
                if og and og.intersects(geom):
                    if od['road_name'] is not None:
                        road_name = str(od['road_name'])
                    if od['road_width'] > 0:
                        road_w_eff = od['road_width']
                    break

            nf = QgsFeature(seg_layer.fields())
            nf.setGeometry(geom)
            nf['seg_id'] = seg_id
            nf['road_name'] = road_name
            nf['seg_len'] = geom.length()
            nf['road_w_eff'] = max(road_w_eff, 0.001)
            seg_feats.append(nf)
            seg_id += 1

            if i % 100 == 0:
                feedback.setProgress(int((i / total_split) * 8))

        seg_dp.addFeatures(seg_feats)
        seg_layer.updateExtents()

        feedback.pushInfo('2. Creating corridor buffers...')

        buf_res = processing.run(
            'native:buffer',
            {
                'INPUT': seg_layer,
                'DISTANCE': buffer_dist,
                'SEGMENTS': 12,
                'END_CAP_STYLE': 0,
                'JOIN_STYLE': 0,
                'MITER_LIMIT': 2,
                'DISSOLVE': False,
                'OUTPUT': 'memory:'
            },
            context=context,
            feedback=feedback
        )
        buf_layer = buf_res['OUTPUT']

        buf_dp = buf_layer.dataProvider()
        buf_dp.addAttributes([
            QgsField('adv_count', QVariant.Int),
            QgsField('adv_wsum', QVariant.Double, len=20, prec=6),
            QgsField('adv_100m', QVariant.Double, len=20, prec=6),
            QgsField('bld_count', QVariant.Int),
            QgsField('bld_hmean', QVariant.Double, len=20, prec=6),
            QgsField('bld_hmax', QVariant.Double, len=20, prec=6),
            QgsField('bld_area', QVariant.Double, len=20, prec=6),
            QgsField('buf_area', QVariant.Double, len=20, prec=6),
            QgsField('built_cov', QVariant.Double, len=20, prec=6),
            QgsField('front_len', QVariant.Double, len=20, prec=6),
            QgsField('enclose', QVariant.Double, len=20, prec=6),
            QgsField('hwr', QVariant.Double, len=20, prec=6),
        ])
        buf_layer.updateFields()

        feedback.pushInfo('3. Building spatial indexes...')

        ads_feats = list(ads_src.getFeatures())
        ads_index = QgsSpatialIndex()
        for f in ads_feats:
            try:
                ads_index.addFeature(f)
            except Exception:
                ads_index.insertFeature(f)
        ads_map = {f.id(): f for f in ads_feats}

        bld_feats = list(bld_src.getFeatures())
        bld_index = QgsSpatialIndex()
        for f in bld_feats:
            try:
                bld_index.addFeature(f)
            except Exception:
                bld_index.insertFeature(f)
        bld_map = {f.id(): f for f in bld_feats}

        feedback.pushInfo('4. Computing advertising and building statistics...')

        buf_layer.startEditing()
        buf_features = list(buf_layer.getFeatures())
        total_buf = max(1, len(buf_features))

        for i, bf in enumerate(buf_features):
            if feedback.isCanceled():
                break

            g = bf.geometry()
            if g is None or g.isEmpty():
                continue

            seg_length = self._safe_float(bf['seg_len'], 0.0)
            road_w_eff = self._safe_float(bf['road_w_eff'], 2.0 * buffer_dist)
            buf_area = g.area()

            adv_count = 0
            adv_wsum = 0.0
            cands_ads = ads_index.intersects(g.boundingBox())

            for aid in cands_ads:
                af = ads_map.get(aid)
                if af is None:
                    continue
                ag = af.geometry()
                if ag and g.intersects(ag):
                    adv_count += 1
                    adv_wsum += self._safe_float(af[ads_weight_field], 1.0) if ads_weight_field else 1.0

            adv_100m = (adv_wsum / seg_length * 100.0) if seg_length > 0 else 0.0

            bld_count = 0
            h_sum = 0.0
            h_max = 0.0
            bld_area = 0.0
            front_len = 0.0

            cands_bld = bld_index.intersects(g.boundingBox())
            for bid in cands_bld:
                blf = bld_map.get(bid)
                if blf is None:
                    continue

                bg = blf.geometry()
                if bg is None or bg.isEmpty():
                    continue
                if not g.intersects(bg):
                    continue

                inter = g.intersection(bg)
                if inter is None or inter.isEmpty():
                    continue

                h = self._safe_float(blf[bld_height_field], 0.0)
                bld_count += 1
                h_sum += h
                h_max = max(h_max, h)

                try:
                    bld_area += inter.area()
                except Exception:
                    pass

                try:
                    bnd = bg.boundary()
                    inter_bnd = g.intersection(bnd)
                    if inter_bnd and not inter_bnd.isEmpty():
                        front_len += inter_bnd.length()
                except Exception:
                    try:
                        front_len += inter.length()
                    except Exception:
                        pass

            bld_hmean = (h_sum / bld_count) if bld_count > 0 else 0.0
            built_cov = (bld_area / buf_area) if buf_area > 0 else 0.0
            enclose = (front_len / seg_length) if seg_length > 0 else 0.0
            hwr = (bld_hmean / max(road_w_eff, 0.001))

            bf['adv_count'] = adv_count
            bf['adv_wsum'] = adv_wsum
            bf['adv_100m'] = adv_100m
            bf['bld_count'] = bld_count
            bf['bld_hmean'] = bld_hmean
            bf['bld_hmax'] = h_max
            bf['bld_area'] = bld_area
            bf['buf_area'] = buf_area
            bf['built_cov'] = built_cov
            bf['front_len'] = front_len
            bf['enclose'] = enclose
            bf['hwr'] = hwr
            buf_layer.updateFeature(bf)

            if i % 50 == 0:
                feedback.setProgress(8 + int((i / total_buf) * 20))

        buf_layer.commitChanges()

        feedback.pushInfo('5. Creating canopy binary raster...')

        processing.run(
            'gdal:rastercalculator',
            {
                'INPUT_A': canopy_rl.source(),
                'BAND_A': 1,
                'INPUT_B': None,
                'BAND_B': None,
                'INPUT_C': None,
                'BAND_C': None,
                'INPUT_D': None,
                'BAND_D': None,
                'INPUT_E': None,
                'BAND_E': None,
                'INPUT_F': None,
                'BAND_F': None,
                'FORMULA': 'A>={}'.format(float(canopy_thr)),
                'NO_DATA': 0,
                'RTYPE': 5,
                'EXTRA': '',
                'OUTPUT': canopy_bin_path
            },
            context=context,
            feedback=feedback
        )

        canopy_bin_rl = QgsRasterLayer(canopy_bin_path, 'canopy_binary')
        if not canopy_bin_rl.isValid():
            raise QgsProcessingException('Failed to create canopy binary raster.')

        feedback.pushInfo('6. Running zonal statistics for canopy and LST...')

        zs_can = QgsZonalStatistics(buf_layer, canopy_rl, 'canh_', 1, QgsZonalStatistics.Mean)
        zs_can.calculateStatistics(None)

        zs_ccov = QgsZonalStatistics(buf_layer, canopy_bin_rl, 'ccov_', 1, QgsZonalStatistics.Mean)
        zs_ccov.calculateStatistics(None)

        zs_lst_mean = QgsZonalStatistics(buf_layer, lst_rl, 'lst_', 1, QgsZonalStatistics.Mean)
        zs_lst_mean.calculateStatistics(None)

        zs_lst_max = QgsZonalStatistics(buf_layer, lst_rl, 'lmx_', 1, QgsZonalStatistics.Max)
        zs_lst_max.calculateStatistics(None)

        feedback.pushInfo('7. Adding final index and policy fields...')

        buf_dp = buf_layer.dataProvider()
        buf_dp.addAttributes([
            QgsField('adv_n', QVariant.Double, len=20, prec=6),
            QgsField('hwr_n', QVariant.Double, len=20, prec=6),
            QgsField('enc_n', QVariant.Double, len=20, prec=6),
            QgsField('bcov_n', QVariant.Double, len=20, prec=6),
            QgsField('canh_n', QVariant.Double, len=20, prec=6),

            QgsField('can_cov', QVariant.Double, len=20, prec=6),
            QgsField('can_hmean', QVariant.Double, len=20, prec=6),
            QgsField('can_rel', QVariant.Double, len=20, prec=6),

            QgsField('lst_mean', QVariant.Double, len=20, prec=6),
            QgsField('lst_max', QVariant.Double, len=20, prec=6),
            QgsField('lst_anom', QVariant.Double, len=20, prec=6),
            QgsField('lstan_n', QVariant.Double, len=20, prec=6),

            QgsField('vsi', QVariant.Double, len=20, prec=6),
            QgsField('tsi', QVariant.Double, len=20, prec=6),
            QgsField('sesi', QVariant.Double, len=20, prec=6),
            QgsField('stress_cls', QVariant.String, len=20),
            QgsField('rank_sesi', QVariant.Int),

            QgsField('priority_t', QVariant.String, len=20),
            QgsField('priority_ad', QVariant.String, len=20),
            QgsField('priority_th', QVariant.String, len=20),

            QgsField('act_tree', QVariant.Double, len=20, prec=6),
            QgsField('act_bill', QVariant.Double, len=20, prec=6),
            QgsField('act_fac', QVariant.Double, len=20, prec=6),
            QgsField('act_cool', QVariant.Double, len=20, prec=6),
            QgsField('act_int', QVariant.Double, len=20, prec=6),

            QgsField('tree_cls', QVariant.String, len=20),
            QgsField('bill_cls', QVariant.String, len=20),
            QgsField('fac_cls', QVariant.String, len=20),
            QgsField('cool_cls', QVariant.String, len=20),
            QgsField('int_cls', QVariant.String, len=20),
        ])
        buf_layer.updateFields()

        buf_features = list(buf_layer.getFeatures())

        adv_vals = [self._safe_float(f['adv_100m'], 0.0) for f in buf_features]
        hwr_vals = [self._safe_float(f['hwr'], 0.0) for f in buf_features]
        enc_vals = [self._safe_float(f['enclose'], 0.0) for f in buf_features]
        bcov_vals = [self._safe_float(f['built_cov'], 0.0) for f in buf_features]
        canh_vals = [self._safe_float(f['canh_mean'], 0.0) for f in buf_features]
        lst_vals = [self._safe_float(f['lst_mean'], 0.0) for f in buf_features if f['lst_mean'] is not None]

        adv_min, adv_max = (min(adv_vals), max(adv_vals)) if adv_vals else (0.0, 1.0)
        hwr_min, hwr_max = (min(hwr_vals), max(hwr_vals)) if hwr_vals else (0.0, 1.0)
        enc_min, enc_max = (min(enc_vals), max(enc_vals)) if enc_vals else (0.0, 1.0)
        bcov_min, bcov_max = (min(bcov_vals), max(bcov_vals)) if bcov_vals else (0.0, 1.0)
        canh_min, canh_max = (min(canh_vals), max(canh_vals)) if canh_vals else (0.0, 1.0)

        city_lst_mean = statistics.mean(lst_vals) if len(lst_vals) > 0 else 0.0

        feedback.pushInfo('8. Computing indices for each segment...')

        lst_anom_vals = []
        for f in buf_features:
            lm = self._safe_float(f['lst_mean'], 0.0)
            lst_anom_vals.append(max(lm - city_lst_mean, 0.0))
        lstan_min, lstan_max = (min(lst_anom_vals), max(lst_anom_vals)) if lst_anom_vals else (0.0, 1.0)

        buf_layer.startEditing()
        calc_rows = []

        for i, f in enumerate(buf_features):
            if feedback.isCanceled():
                break

            adv_raw = self._safe_float(f['adv_100m'], 0.0)
            hwr_raw = self._safe_float(f['hwr'], 0.0)
            enc_raw = self._safe_float(f['enclose'], 0.0)
            bcov_raw = self._safe_float(f['built_cov'], 0.0)

            can_cov = self._safe_float(f['ccov_mean'], 0.0)
            can_hmean = self._safe_float(f['canh_mean'], 0.0)
            canh_n = self._norm(can_hmean, canh_min, canh_max)
            can_rel = (0.6 * can_cov) + (0.4 * canh_n)

            lst_mean = self._safe_float(f['lst_mean'], 0.0)
            lst_max = self._safe_float(f['lmx_max'], 0.0)
            lst_anom = max(lst_mean - city_lst_mean, 0.0)

            adv_n = self._norm(adv_raw, adv_min, adv_max)
            hwr_n = self._norm(hwr_raw, hwr_min, hwr_max)
            enc_n = self._norm(enc_raw, enc_min, enc_max)
            bcov_n = self._norm(bcov_raw, bcov_min, bcov_max)
            lstan_n = self._norm(lst_anom, lstan_min, lstan_max)

            vsi = (
                (w_adv * adv_n) +
                (w_hwr_v * hwr_n) +
                (w_enc * enc_n) +
                (w_bcov * bcov_n) -
                (w_can_v * can_rel)
            )
            tsi = (
                (w_lst * lstan_n) +
                (w_hwr_t * hwr_n) +
                (w_bcov_t * bcov_n) -
                (w_can_t * can_rel)
            )

            vsi = max(0.0, min(1.0, vsi))
            tsi = max(0.0, min(1.0, tsi))
            sesi_expert = max(0.0, min(1.0, (alpha * vsi) + (beta * tsi)))

            priority_treeing = 'High' if (can_rel < 0.35 and sesi_expert >= 0.50) else ('Very High' if (can_rel < 0.20 and sesi_expert >= 0.65) else 'Normal')
            ad_control_priority = self._policy_flag(adv_n, 0.60, 0.80) if sesi_expert >= 0.40 else 'Normal'
            thermal_mitigation_priority = self._policy_flag(lstan_n, 0.55, 0.80) if sesi_expert >= 0.40 else 'Normal'

            add_trees_score = (
                0.45 * (1.0 - can_rel) +
                0.30 * lstan_n +
                0.25 * sesi_expert
            )
            add_trees_score = max(0.0, min(1.0, add_trees_score))

            reduce_billboards_score = (
                0.50 * adv_n +
                0.30 * vsi +
                0.20 * sesi_expert
            )
            reduce_billboards_score = max(0.0, min(1.0, reduce_billboards_score))

            facade_control_score = (
                0.40 * enc_n +
                0.35 * hwr_n +
                0.25 * bcov_n
            )
            facade_control_score = max(0.0, min(1.0, facade_control_score))

            cool_pavement_score = (
                0.50 * lstan_n +
                0.25 * bcov_n +
                0.25 * (1.0 - can_rel)
            )
            cool_pavement_score = max(0.0, min(1.0, cool_pavement_score))

            integrated_priority_score = (
                0.30 * sesi_expert +
                0.20 * add_trees_score +
                0.20 * reduce_billboards_score +
                0.15 * facade_control_score +
                0.15 * cool_pavement_score
            )
            integrated_priority_score = max(0.0, min(1.0, integrated_priority_score))

            tree_cls = self._priority_class(add_trees_score)
            bill_cls = self._priority_class(reduce_billboards_score)
            fac_cls = self._priority_class(facade_control_score)
            cool_cls = self._priority_class(cool_pavement_score)
            int_cls = self._priority_class(integrated_priority_score)

            f['adv_n'] = adv_n
            f['hwr_n'] = hwr_n
            f['enc_n'] = enc_n
            f['bcov_n'] = bcov_n
            f['canh_n'] = canh_n

            f['can_cov'] = can_cov
            f['can_hmean'] = can_hmean
            f['can_rel'] = can_rel

            f['lst_mean'] = lst_mean
            f['lst_max'] = lst_max
            f['lst_anom'] = lst_anom
            f['lstan_n'] = lstan_n

            f['vsi'] = vsi
            f['tsi'] = tsi
            f['sesi'] = sesi_expert
            f['stress_cls'] = self._stress_class(sesi_expert)

            f['priority_t'] = priority_treeing
            f['priority_ad'] = ad_control_priority
            f['priority_th'] = thermal_mitigation_priority

            f['act_tree'] = add_trees_score
            f['act_bill'] = reduce_billboards_score
            f['act_fac'] = facade_control_score
            f['act_cool'] = cool_pavement_score
            f['act_int'] = integrated_priority_score

            f['tree_cls'] = tree_cls
            f['bill_cls'] = bill_cls
            f['fac_cls'] = fac_cls
            f['cool_cls'] = cool_cls
            f['int_cls'] = int_cls

            buf_layer.updateFeature(f)

            calc_rows.append({
                'fid': f.id(),
                'seg_id': f['seg_id'],
                'road_name': f['road_name'] if f['road_name'] not in [None, 'NULL'] else '',
                'seg_len': self._safe_float(f['seg_len'], 0.0),
                'road_w_eff': self._safe_float(f['road_w_eff'], 0.0),
                'adv_count': int(self._safe_float(f['adv_count'], 0)),
                'adv_wsum': self._safe_float(f['adv_wsum'], 0.0),
                'adv_100m': adv_raw,
                'bld_count': int(self._safe_float(f['bld_count'], 0)),
                'bld_hmean': self._safe_float(f['bld_hmean'], 0.0),
                'bld_hmax': self._safe_float(f['bld_hmax'], 0.0),
                'built_cov': bcov_raw,
                'front_len': self._safe_float(f['front_len'], 0.0),
                'enclose': enc_raw,
                'hwr': hwr_raw,
                'can_cov': can_cov,
                'can_hmean': can_hmean,
                'can_rel': can_rel,
                'lst_mean': lst_mean,
                'lst_max': lst_max,
                'lst_anom': lst_anom,
                'adv_n': adv_n,
                'hwr_n': hwr_n,
                'enc_n': enc_n,
                'bcov_n': bcov_n,
                'lstan_n': lstan_n,
                'vsi': vsi,
                'tsi': tsi,
                'sesi': sesi_expert,
                'stress_cls': self._stress_class(sesi_expert),
                'priority_treeing': priority_treeing,
                'ad_control_priority': ad_control_priority,
                'thermal_mitigation_priority': thermal_mitigation_priority,
                'add_trees': add_trees_score,
                'reduce_billboards': reduce_billboards_score,
                'facade_control': facade_control_score,
                'cool_pavement_priority': cool_pavement_score,
                'integrated_priority_score': integrated_priority_score,
                'tree_cls': tree_cls,
                'bill_cls': bill_cls,
                'fac_cls': fac_cls,
                'cool_cls': cool_cls,
                'int_cls': int_cls
            })

            if i % 50 == 0:
                feedback.setProgress(28 + int((i / max(1, len(buf_features))) * 24))

        pca_used = False
        pca_loadings = None

        if weighting_mode_name == 'PCA':
            feedback.pushInfo('9. Running PCA weighting...')
            pca_sesi_vals, pca_loadings, pca_ok = self._compute_pca_sesi(calc_rows, feedback)
            if pca_ok:
                pca_used = True
                feedback.pushInfo('PCA weighting applied successfully.')
                feedback.pushInfo('PCA loadings for PC1:')
                feedback.pushInfo('  adv_n      : {:.6f}'.format(pca_loadings[0]))
                feedback.pushInfo('  hwr_n      : {:.6f}'.format(pca_loadings[1]))
                feedback.pushInfo('  enc_n      : {:.6f}'.format(pca_loadings[2]))
                feedback.pushInfo('  bcov_n     : {:.6f}'.format(pca_loadings[3]))
                feedback.pushInfo('  tree_deficit (1-can_rel): {:.6f}'.format(pca_loadings[4]))
                feedback.pushInfo('  lstan_n    : {:.6f}'.format(pca_loadings[5]))

                feat_list = list(buf_layer.getFeatures())
                for i, f in enumerate(feat_list):
                    pca_sesi = max(0.0, min(1.0, pca_sesi_vals[i]))
                    f['sesi'] = pca_sesi
                    f['stress_cls'] = self._stress_class(pca_sesi)
                    buf_layer.updateFeature(f)

                    calc_rows[i]['sesi'] = pca_sesi
                    calc_rows[i]['stress_cls'] = self._stress_class(pca_sesi)

                    add_trees_score = (
                        0.45 * (1.0 - calc_rows[i]['can_rel']) +
                        0.30 * calc_rows[i]['lstan_n'] +
                        0.25 * pca_sesi
                    )
                    add_trees_score = max(0.0, min(1.0, add_trees_score))

                    reduce_billboards_score = (
                        0.50 * calc_rows[i]['adv_n'] +
                        0.30 * calc_rows[i]['vsi'] +
                        0.20 * pca_sesi
                    )
                    reduce_billboards_score = max(0.0, min(1.0, reduce_billboards_score))

                    facade_control_score = (
                        0.40 * calc_rows[i]['enc_n'] +
                        0.35 * calc_rows[i]['hwr_n'] +
                        0.25 * calc_rows[i]['bcov_n']
                    )
                    facade_control_score = max(0.0, min(1.0, facade_control_score))

                    cool_pavement_score = (
                        0.50 * calc_rows[i]['lstan_n'] +
                        0.25 * calc_rows[i]['bcov_n'] +
                        0.25 * (1.0 - calc_rows[i]['can_rel'])
                    )
                    cool_pavement_score = max(0.0, min(1.0, cool_pavement_score))

                    integrated_priority_score = (
                        0.30 * pca_sesi +
                        0.20 * add_trees_score +
                        0.20 * reduce_billboards_score +
                        0.15 * facade_control_score +
                        0.15 * cool_pavement_score
                    )
                    integrated_priority_score = max(0.0, min(1.0, integrated_priority_score))

                    tree_cls = self._priority_class(add_trees_score)
                    bill_cls = self._priority_class(reduce_billboards_score)
                    fac_cls = self._priority_class(facade_control_score)
                    cool_cls = self._priority_class(cool_pavement_score)
                    int_cls = self._priority_class(integrated_priority_score)

                    calc_rows[i]['add_trees'] = add_trees_score
                    calc_rows[i]['reduce_billboards'] = reduce_billboards_score
                    calc_rows[i]['facade_control'] = facade_control_score
                    calc_rows[i]['cool_pavement_priority'] = cool_pavement_score
                    calc_rows[i]['integrated_priority_score'] = integrated_priority_score
                    calc_rows[i]['tree_cls'] = tree_cls
                    calc_rows[i]['bill_cls'] = bill_cls
                    calc_rows[i]['fac_cls'] = fac_cls
                    calc_rows[i]['cool_cls'] = cool_cls
                    calc_rows[i]['int_cls'] = int_cls

                    priority_treeing = 'High' if (calc_rows[i]['can_rel'] < 0.35 and pca_sesi >= 0.50) else ('Very High' if (calc_rows[i]['can_rel'] < 0.20 and pca_sesi >= 0.65) else 'Normal')
                    ad_control_priority = self._policy_flag(calc_rows[i]['adv_n'], 0.60, 0.80) if pca_sesi >= 0.40 else 'Normal'
                    thermal_mitigation_priority = self._policy_flag(calc_rows[i]['lstan_n'], 0.55, 0.80) if pca_sesi >= 0.40 else 'Normal'

                    calc_rows[i]['priority_treeing'] = priority_treeing
                    calc_rows[i]['ad_control_priority'] = ad_control_priority
                    calc_rows[i]['thermal_mitigation_priority'] = thermal_mitigation_priority

                    f['priority_t'] = priority_treeing
                    f['priority_ad'] = ad_control_priority
                    f['priority_th'] = thermal_mitigation_priority

                    f['act_tree'] = add_trees_score
                    f['act_bill'] = reduce_billboards_score
                    f['act_fac'] = facade_control_score
                    f['act_cool'] = cool_pavement_score
                    f['act_int'] = integrated_priority_score
                    f['tree_cls'] = tree_cls
                    f['bill_cls'] = bill_cls
                    f['fac_cls'] = fac_cls
                    f['cool_cls'] = cool_cls
                    f['int_cls'] = int_cls
                    buf_layer.updateFeature(f)
            else:
                weighting_mode_name = 'Expert'
                feedback.pushInfo('PCA failed. Fallback to Expert weighting.')
                feedback.pushInfo('Expert weights:')
                feedback.pushInfo('  Visual  -> adv={:.3f}, hwr={:.3f}, enc={:.3f}, bcov={:.3f}, can={:.3f}'.format(
                    w_adv, w_hwr_v, w_enc, w_bcov, w_can_v
                ))
                feedback.pushInfo('  Thermal -> lst={:.3f}, hwr={:.3f}, bcov={:.3f}, can={:.3f}'.format(
                    w_lst, w_hwr_t, w_bcov_t, w_can_t
                ))
                feedback.pushInfo('  Overall -> alpha={:.3f}, beta={:.3f}'.format(alpha, beta))

        calc_rows_sorted = sorted(calc_rows, key=lambda x: x['sesi'], reverse=True)
        rank_map = {}
        for idx, row in enumerate(calc_rows_sorted, start=1):
            rank_map[row['fid']] = idx

        for f in buf_layer.getFeatures():
            rnk = rank_map.get(f.id(), None)
            if rnk is not None:
                f['rank_sesi'] = rnk
                buf_layer.updateFeature(f)

        buf_layer.commitChanges()

        feedback.pushInfo('10. Building final segment layer...')

        seg_fields = QgsFields()
        field_defs = [
            ('seg_id', QVariant.Int, None),
            ('road_name', QVariant.String, None),
            ('seg_len', QVariant.Double, 3),
            ('road_w_eff', QVariant.Double, 3),
            ('adv_count', QVariant.Int, None),
            ('adv_wsum', QVariant.Double, 6),
            ('adv_100m', QVariant.Double, 6),
            ('bld_count', QVariant.Int, None),
            ('bld_hmean', QVariant.Double, 6),
            ('bld_hmax', QVariant.Double, 6),
            ('built_cov', QVariant.Double, 6),
            ('front_len', QVariant.Double, 6),
            ('enclose', QVariant.Double, 6),
            ('hwr', QVariant.Double, 6),
            ('can_cov', QVariant.Double, 6),
            ('can_hmean', QVariant.Double, 6),
            ('can_rel', QVariant.Double, 6),
            ('lst_mean', QVariant.Double, 6),
            ('lst_max', QVariant.Double, 6),
            ('lst_anom', QVariant.Double, 6),
            ('adv_n', QVariant.Double, 6),
            ('hwr_n', QVariant.Double, 6),
            ('enc_n', QVariant.Double, 6),
            ('bcov_n', QVariant.Double, 6),
            ('lstan_n', QVariant.Double, 6),
            ('vsi', QVariant.Double, 6),
            ('tsi', QVariant.Double, 6),
            ('sesi', QVariant.Double, 6),
            ('stress_cls', QVariant.String, None),
            ('rank_sesi', QVariant.Int, None),
            ('priority_t', QVariant.String, None),
            ('priority_ad', QVariant.String, None),
            ('priority_th', QVariant.String, None),
            ('act_tree', QVariant.Double, 6),
            ('act_bill', QVariant.Double, 6),
            ('act_fac', QVariant.Double, 6),
            ('act_cool', QVariant.Double, 6),
            ('act_int', QVariant.Double, 6),
            ('tree_cls', QVariant.String, None),
            ('bill_cls', QVariant.String, None),
            ('fac_cls', QVariant.String, None),
            ('cool_cls', QVariant.String, None),
            ('int_cls', QVariant.String, None),
        ]

        for name, typ, prec in field_defs:
            if typ == QVariant.String:
                seg_fields.append(QgsField(name, typ, len=150))
            elif typ == QVariant.Int:
                seg_fields.append(QgsField(name, typ))
            else:
                seg_fields.append(QgsField(name, typ, len=20, prec=prec if prec is not None else 6))

        out_seg_layer = QgsVectorLayer(
            'LineString?crs={}'.format(roads_crs.authid()),
            'street_stress_segments',
            'memory'
        )
        out_seg_dp = out_seg_layer.dataProvider()
        out_seg_dp.addAttributes(seg_fields)
        out_seg_layer.updateFields()

        seg_geom_map = {f['seg_id']: f.geometry() for f in seg_layer.getFeatures()}
        buf_by_seg = {f['seg_id']: f for f in buf_layer.getFeatures()}

        seg_out_feats = []
        for sid, geom in seg_geom_map.items():
            bf = buf_by_seg.get(sid, None)
            if bf is None:
                continue
            of = QgsFeature(out_seg_layer.fields())
            of.setGeometry(geom)
            for fld in seg_fields.names():
                try:
                    of[fld] = bf[fld]
                except Exception:
                    pass
            seg_out_feats.append(of)

        out_seg_dp.addFeatures(seg_out_feats)
        out_seg_layer.updateExtents()

        feedback.pushInfo('11. Aggregating by road corridor...')

        corridor_dict = {}
        for r in calc_rows_sorted:
            rn = r['road_name'].strip() if r['road_name'] else ''
            if rn == '':
                rn = '(unnamed)'

            if rn not in corridor_dict:
                corridor_dict[rn] = {
                    'road_name': rn,
                    'n_segments': 0,
                    'sum_len': 0.0,
                    'sum_adv': 0.0,
                    'sum_adv_count': 0,
                    'sum_bcov': 0.0,
                    'sum_hwr': 0.0,
                    'sum_can_rel': 0.0,
                    'sum_lst_anom': 0.0,
                    'sum_vsi': 0.0,
                    'sum_tsi': 0.0,
                    'sum_sesi': 0.0,
                    'max_sesi': 0.0,
                    'high_segments': 0,
                    'veryhigh_segments': 0,
                    'tree_high': 0,
                    'ad_high': 0,
                    'th_high': 0,
                    'sum_act_tree': 0.0,
                    'sum_act_bill': 0.0,
                    'sum_act_fac': 0.0,
                    'sum_act_cool': 0.0,
                    'sum_act_int': 0.0
                }

            d = corridor_dict[rn]
            d['n_segments'] += 1
            d['sum_len'] += r['seg_len']
            d['sum_adv'] += r['adv_100m']
            d['sum_adv_count'] += r['adv_count']
            d['sum_bcov'] += r['built_cov']
            d['sum_hwr'] += r['hwr']
            d['sum_can_rel'] += r['can_rel']
            d['sum_lst_anom'] += r['lst_anom']
            d['sum_vsi'] += r['vsi']
            d['sum_tsi'] += r['tsi']
            d['sum_sesi'] += r['sesi']
            d['max_sesi'] = max(d['max_sesi'], r['sesi'])

            if r['stress_cls'] == 'High':
                d['high_segments'] += 1
            if r['stress_cls'] == 'Very High':
                d['veryhigh_segments'] += 1
            if r['priority_treeing'] in ['High', 'Very High']:
                d['tree_high'] += 1
            if r['ad_control_priority'] in ['High', 'Very High']:
                d['ad_high'] += 1
            if r['thermal_mitigation_priority'] in ['High', 'Very High']:
                d['th_high'] += 1

            d['sum_act_tree'] += r['add_trees']
            d['sum_act_bill'] += r['reduce_billboards']
            d['sum_act_fac'] += r['facade_control']
            d['sum_act_cool'] += r['cool_pavement_priority']
            d['sum_act_int'] += r['integrated_priority_score']

        corridor_rows = []
        for rn, d in corridor_dict.items():
            n = max(1, d['n_segments'])
            add_trees = d['sum_act_tree'] / n
            reduce_billboards = d['sum_act_bill'] / n
            facade_control = d['sum_act_fac'] / n
            cool_pavement_priority = d['sum_act_cool'] / n
            integrated_priority_score = d['sum_act_int'] / n
            mean_sesi = d['sum_sesi'] / n

            corridor_rows.append({
                'road_name': rn,
                'n_segments': d['n_segments'],
                'length_m': d['sum_len'],
                'mean_adv_100m': d['sum_adv'] / n,
                'total_adv_count': d['sum_adv_count'],
                'mean_built_cov': d['sum_bcov'] / n,
                'mean_hwr': d['sum_hwr'] / n,
                'mean_can_rel': d['sum_can_rel'] / n,
                'mean_lst_anom': d['sum_lst_anom'] / n,
                'mean_vsi': d['sum_vsi'] / n,
                'mean_tsi': d['sum_tsi'] / n,
                'mean_sesi': mean_sesi,
                'max_sesi': d['max_sesi'],
                'high_segments': d['high_segments'],
                'veryhigh_segments': d['veryhigh_segments'],
                'hotspot_segments': d['high_segments'] + d['veryhigh_segments'],
                'priority_treeing': 'High' if d['tree_high'] >= max(1, math.ceil(0.3 * n)) else 'Normal',
                'ad_control_priority': 'High' if d['ad_high'] >= max(1, math.ceil(0.3 * n)) else 'Normal',
                'thermal_mitigation_priority': 'High' if d['th_high'] >= max(1, math.ceil(0.3 * n)) else 'Normal',
                'corridor_class': self._stress_class(mean_sesi),
                'add_trees': add_trees,
                'reduce_billboards': reduce_billboards,
                'facade_control': facade_control,
                'cool_pavement_priority': cool_pavement_priority,
                'integrated_priority_score': integrated_priority_score,
                'tree_cls': self._priority_class(add_trees),
                'bill_cls': self._priority_class(reduce_billboards),
                'fac_cls': self._priority_class(facade_control),
                'cool_cls': self._priority_class(cool_pavement_priority),
                'int_cls': self._priority_class(integrated_priority_score),
            })

        corridor_rows = sorted(corridor_rows, key=lambda x: x['integrated_priority_score'], reverse=True)

        corridor_layer = QgsVectorLayer(
            'LineString?crs={}'.format(roads_crs.authid()),
            'corridor_summary',
            'memory'
        )
        cor_dp = corridor_layer.dataProvider()
        cor_dp.addAttributes([
            QgsField('road_name', QVariant.String, len=150),
            QgsField('n_segments', QVariant.Int),
            QgsField('length_m', QVariant.Double, len=20, prec=3),
            QgsField('mean_adv_10', QVariant.Double, len=20, prec=6),
            QgsField('tot_adv', QVariant.Int),
            QgsField('mean_bcov', QVariant.Double, len=20, prec=6),
            QgsField('mean_hwr', QVariant.Double, len=20, prec=6),
            QgsField('mean_can', QVariant.Double, len=20, prec=6),
            QgsField('mean_lsta', QVariant.Double, len=20, prec=6),
            QgsField('mean_vsi', QVariant.Double, len=20, prec=6),
            QgsField('mean_tsi', QVariant.Double, len=20, prec=6),
            QgsField('mean_sesi', QVariant.Double, len=20, prec=6),
            QgsField('max_sesi', QVariant.Double, len=20, prec=6),
            QgsField('hotspots', QVariant.Int),
            QgsField('priority_t', QVariant.String, len=20),
            QgsField('priority_ad', QVariant.String, len=20),
            QgsField('priority_th', QVariant.String, len=20),
            QgsField('corr_class', QVariant.String, len=20),
            QgsField('add_trees', QVariant.Double, len=20, prec=6),
            QgsField('red_bill', QVariant.Double, len=20, prec=6),
            QgsField('fac_ctrl', QVariant.Double, len=20, prec=6),
            QgsField('cool_pave', QVariant.Double, len=20, prec=6),
            QgsField('int_prior', QVariant.Double, len=20, prec=6),
            QgsField('tree_cls', QVariant.String, len=20),
            QgsField('bill_cls', QVariant.String, len=20),
            QgsField('fac_cls', QVariant.String, len=20),
            QgsField('cool_cls', QVariant.String, len=20),
            QgsField('int_cls', QVariant.String, len=20),
        ])
        corridor_layer.updateFields()

        seg_by_road = {}
        for sf in out_seg_layer.getFeatures():
            rn = sf['road_name'] if sf['road_name'] not in [None, '', 'NULL'] else '(unnamed)'
            seg_by_road.setdefault(rn, []).append(sf.geometry())

        cor_feats = []
        for row in corridor_rows:
            geoms = seg_by_road.get(row['road_name'], [])
            geom_union = None
            if len(geoms) == 1:
                geom_union = geoms[0]
            elif len(geoms) > 1:
                try:
                    geom_union = QgsGeometry.unaryUnion(geoms)
                except Exception:
                    geom_union = geoms[0]

            if geom_union is None or geom_union.isEmpty():
                continue

            ft = QgsFeature(corridor_layer.fields())
            ft.setGeometry(geom_union)
            ft['road_name'] = row['road_name']
            ft['n_segments'] = row['n_segments']
            ft['length_m'] = row['length_m']
            ft['mean_adv_10'] = row['mean_adv_100m']
            ft['tot_adv'] = row['total_adv_count']
            ft['mean_bcov'] = row['mean_built_cov']
            ft['mean_hwr'] = row['mean_hwr']
            ft['mean_can'] = row['mean_can_rel']
            ft['mean_lsta'] = row['mean_lst_anom']
            ft['mean_vsi'] = row['mean_vsi']
            ft['mean_tsi'] = row['mean_tsi']
            ft['mean_sesi'] = row['mean_sesi']
            ft['max_sesi'] = row['max_sesi']
            ft['hotspots'] = row['hotspot_segments']
            ft['priority_t'] = row['priority_treeing']
            ft['priority_ad'] = row['ad_control_priority']
            ft['priority_th'] = row['thermal_mitigation_priority']
            ft['corr_class'] = row['corridor_class']
            ft['add_trees'] = row['add_trees']
            ft['red_bill'] = row['reduce_billboards']
            ft['fac_ctrl'] = row['facade_control']
            ft['cool_pave'] = row['cool_pavement_priority']
            ft['int_prior'] = row['integrated_priority_score']
            ft['tree_cls'] = row['tree_cls']
            ft['bill_cls'] = row['bill_cls']
            ft['fac_cls'] = row['fac_cls']
            ft['cool_cls'] = row['cool_cls']
            ft['int_cls'] = row['int_cls']
            cor_feats.append(ft)

        cor_dp.addFeatures(cor_feats)
        corridor_layer.updateExtents()

        feedback.pushInfo('12. Saving multilayer GeoPackage...')

        self._save_layer_to_gpkg(out_seg_layer, gpkg_path, 'street_stress_segments', overwrite_file=True)
        self._save_layer_to_gpkg(buf_layer, gpkg_path, 'street_stress_buffers', overwrite_file=False)
        self._save_layer_to_gpkg(corridor_layer, gpkg_path, 'corridor_summary', overwrite_file=False)

        feedback.pushInfo('13. Writing main CSV summary...')

        csv_headers = [
            'seg_id', 'road_name', 'seg_len', 'road_w_eff',
            'adv_count', 'adv_wsum', 'adv_100m',
            'bld_count', 'bld_hmean', 'bld_hmax', 'built_cov',
            'front_len', 'enclose', 'hwr',
            'can_cov', 'can_hmean', 'can_rel',
            'lst_mean', 'lst_max', 'lst_anom',
            'adv_n', 'hwr_n', 'enc_n', 'bcov_n', 'lstan_n',
            'vsi', 'tsi', 'sesi', 'stress_cls', 'rank_sesi',
            'priority_treeing', 'ad_control_priority', 'thermal_mitigation_priority',
            'add_trees', 'reduce_billboards', 'facade_control',
            'cool_pavement_priority', 'integrated_priority_score',
            'tree_cls', 'bill_cls', 'fac_cls', 'cool_cls', 'int_cls'
        ]

        with open(csv_path, 'w', newline='', encoding='utf-8-sig') as fcsv:
            writer = csv.writer(fcsv)
            writer.writerow(csv_headers)
            for row in calc_rows_sorted:
                writer.writerow([
                    row['seg_id'],
                    row['road_name'],
                    round(row['seg_len'], 3),
                    round(row['road_w_eff'], 3),
                    row['adv_count'],
                    round(row['adv_wsum'], 6),
                    round(row['adv_100m'], 6),
                    row['bld_count'],
                    round(row['bld_hmean'], 6),
                    round(row['bld_hmax'], 6),
                    round(row['built_cov'], 6),
                    round(row['front_len'], 6),
                    round(row['enclose'], 6),
                    round(row['hwr'], 6),
                    round(row['can_cov'], 6),
                    round(row['can_hmean'], 6),
                    round(row['can_rel'], 6),
                    round(row['lst_mean'], 6),
                    round(row['lst_max'], 6),
                    round(row['lst_anom'], 6),
                    round(row['adv_n'], 6),
                    round(row['hwr_n'], 6),
                    round(row['enc_n'], 6),
                    round(row['bcov_n'], 6),
                    round(row['lstan_n'], 6),
                    round(row['vsi'], 6),
                    round(row['tsi'], 6),
                    round(row['sesi'], 6),
                    row['stress_cls'],
                    rank_map.get(row['fid'], None),
                    row['priority_treeing'],
                    row['ad_control_priority'],
                    row['thermal_mitigation_priority'],
                    round(row['add_trees'], 6),
                    round(row['reduce_billboards'], 6),
                    round(row['facade_control'], 6),
                    round(row['cool_pavement_priority'], 6),
                    round(row['integrated_priority_score'], 6),
                    row['tree_cls'],
                    row['bill_cls'],
                    row['fac_cls'],
                    row['cool_cls'],
                    row['int_cls']
                ])

        feedback.pushInfo('14. Writing corridor and hotspot tables...')

        with open(corridor_csv, 'w', newline='', encoding='utf-8-sig') as fcsv:
            writer = csv.writer(fcsv)
            writer.writerow([
                'road_name', 'n_segments', 'length_m', 'mean_adv_100m', 'total_adv_count',
                'mean_built_cov', 'mean_hwr', 'mean_can_rel', 'mean_lst_anom',
                'mean_vsi', 'mean_tsi', 'mean_sesi', 'max_sesi',
                'high_segments', 'veryhigh_segments', 'hotspot_segments',
                'priority_treeing', 'ad_control_priority', 'thermal_mitigation_priority',
                'corridor_class',
                'add_trees', 'reduce_billboards', 'facade_control',
                'cool_pavement_priority', 'integrated_priority_score',
                'tree_cls', 'bill_cls', 'fac_cls', 'cool_cls', 'int_cls'
            ])
            for r in corridor_rows:
                writer.writerow([
                    r['road_name'],
                    r['n_segments'],
                    round(r['length_m'], 3),
                    round(r['mean_adv_100m'], 6),
                    r['total_adv_count'],
                    round(r['mean_built_cov'], 6),
                    round(r['mean_hwr'], 6),
                    round(r['mean_can_rel'], 6),
                    round(r['mean_lst_anom'], 6),
                    round(r['mean_vsi'], 6),
                    round(r['mean_tsi'], 6),
                    round(r['mean_sesi'], 6),
                    round(r['max_sesi'], 6),
                    r['high_segments'],
                    r['veryhigh_segments'],
                    r['hotspot_segments'],
                    r['priority_treeing'],
                    r['ad_control_priority'],
                    r['thermal_mitigation_priority'],
                    r['corridor_class'],
                    round(r['add_trees'], 6),
                    round(r['reduce_billboards'], 6),
                    round(r['facade_control'], 6),
                    round(r['cool_pavement_priority'], 6),
                    round(r['integrated_priority_score'], 6),
                    r['tree_cls'],
                    r['bill_cls'],
                    r['fac_cls'],
                    r['cool_cls'],
                    r['int_cls']
                ])

        hotspot_rows = [r for r in corridor_rows if r['hotspot_segments'] > 0]
        with open(hotspot_csv, 'w', newline='', encoding='utf-8-sig') as fcsv:
            writer = csv.writer(fcsv)
            writer.writerow([
                'road_name', 'hotspot_segments', 'mean_sesi', 'max_sesi',
                'priority_treeing', 'ad_control_priority', 'thermal_mitigation_priority',
                'add_trees', 'reduce_billboards', 'facade_control',
                'cool_pavement_priority', 'integrated_priority_score', 'int_cls'
            ])
            for r in hotspot_rows:
                writer.writerow([
                    r['road_name'],
                    r['hotspot_segments'],
                    round(r['mean_sesi'], 6),
                    round(r['max_sesi'], 6),
                    r['priority_treeing'],
                    r['ad_control_priority'],
                    r['thermal_mitigation_priority'],
                    round(r['add_trees'], 6),
                    round(r['reduce_billboards'], 6),
                    round(r['facade_control'], 6),
                    round(r['cool_pavement_priority'], 6),
                    round(r['integrated_priority_score'], 6),
                    r['int_cls']
                ])

        feedback.pushInfo('15. Creating QML styles...')

        self._write_qml_graduated(qml_seg, 'sesi', 'line')
        self._write_qml_graduated(qml_buf, 'sesi', 'polygon')
        self._write_qml_graduated(qml_cor, 'mean_sesi', 'line')

        feedback.pushInfo('16. Creating PNG charts...')

        created_charts = self._make_charts(cha_dir, calc_rows_sorted, corridor_rows, feedback)

        feedback.pushInfo('17. Writing report...')

        sesi_vals = [r['sesi'] for r in calc_rows_sorted]
        vsi_vals = [r['vsi'] for r in calc_rows_sorted]
        tsi_vals = [r['tsi'] for r in calc_rows_sorted]

        def _safe_mean(vals):
            return statistics.mean(vals) if len(vals) > 0 else 0.0

        top_n = min(20, len(calc_rows_sorted))
        top_rows = calc_rows_sorted[:top_n]
        top_corridors = corridor_rows[:10]

        cls_counts = {}
        for r in calc_rows_sorted:
            cls_counts[r['stress_cls']] = cls_counts.get(r['stress_cls'], 0) + 1

        with open(report_path, 'w', encoding='utf-8') as frep:
            frep.write('VAST V2.2.1 PATCHED REPORT\n')
            frep.write('=' * 72 + '\n\n')
            frep.write('General summary\n')
            frep.write('Number of segments: {}\n'.format(len(calc_rows_sorted)))
            frep.write('Number of corridors: {}\n'.format(len(corridor_rows)))
            frep.write('Weighting mode requested: {}\n'.format('PCA' if weighting_mode_idx == 1 else 'Expert'))
            frep.write('Weighting mode used: {}\n'.format('PCA' if pca_used else 'Expert'))
            frep.write('Mean VSI: {:.4f}\n'.format(_safe_mean(vsi_vals)))
            frep.write('Mean TSI: {:.4f}\n'.format(_safe_mean(tsi_vals)))
            frep.write('Mean SESI: {:.4f}\n'.format(_safe_mean(sesi_vals)))
            frep.write('Citywide corridor mean LST: {:.4f}\n'.format(city_lst_mean))
            frep.write('Canopy threshold: {:.2f} m\n\n'.format(canopy_thr))

            frep.write('Stress class distribution\n')
            for k in ['Very Low', 'Low', 'Moderate', 'High', 'Very High']:
                frep.write('{}: {}\n'.format(k, cls_counts.get(k, 0)))
            frep.write('\n')

            if pca_used and pca_loadings is not None:
                frep.write('PCA loadings for PC1\n')
                frep.write('adv_n: {:.6f}\n'.format(pca_loadings[0]))
                frep.write('hwr_n: {:.6f}\n'.format(pca_loadings[1]))
                frep.write('enc_n: {:.6f}\n'.format(pca_loadings[2]))
                frep.write('bcov_n: {:.6f}\n'.format(pca_loadings[3]))
                frep.write('tree_deficit (1-can_rel): {:.6f}\n'.format(pca_loadings[4]))
                frep.write('lstan_n: {:.6f}\n'.format(pca_loadings[5]))
                frep.write('\n')

            frep.write('Top {} highest stress segments\n'.format(top_n))
            frep.write('-' * 72 + '\n')
            for i, r in enumerate(top_rows, start=1):
                frep.write(
                    '{}. seg_id={} | road_name={} | SESI={:.4f} | VSI={:.4f} | TSI={:.4f} | adv_100m={:.4f} | can_rel={:.4f} | lst_anom={:.4f} | add_trees={:.4f} | reduce_billboards={:.4f} | facade_control={:.4f} | cool_pavement={:.4f}\n'.format(
                        i,
                        r['seg_id'],
                        r['road_name'],
                        r['sesi'],
                        r['vsi'],
                        r['tsi'],
                        r['adv_100m'],
                        r['can_rel'],
                        r['lst_anom'],
                        r['add_trees'],
                        r['reduce_billboards'],
                        r['facade_control'],
                        r['cool_pavement_priority']
                    )
                )

            frep.write('\nTop 10 priority corridors\n')
            frep.write('-' * 72 + '\n')
            for i, r in enumerate(top_corridors, start=1):
                frep.write(
                    '{}. {} | priority_score={:.4f} | mean_SESI={:.4f} | max_SESI={:.4f} | add_trees={:.4f} | reduce_billboards={:.4f} | facade_control={:.4f} | cool_pavement={:.4f} | class={}\n'.format(
                        i,
                        r['road_name'],
                        r['integrated_priority_score'],
                        r['mean_sesi'],
                        r['max_sesi'],
                        r['add_trees'],
                        r['reduce_billboards'],
                        r['facade_control'],
                        r['cool_pavement_priority'],
                        r['int_cls']
                    )
                )

        with open(meta_path, 'w', encoding='utf-8') as fmeta:
            fmeta.write('VAST v2.2.1 PATCHED metadata\n')
            fmeta.write('=' * 72 + '\n')
            fmeta.write('CRS roads: {}\n'.format(roads_crs.authid()))
            fmeta.write('Segment length: {}\n'.format(seg_len))
            fmeta.write('Buffer distance: {}\n'.format(buffer_dist))
            fmeta.write('Canopy threshold: {}\n'.format(canopy_thr))
            fmeta.write('Requested weighting mode: {}\n'.format('PCA' if weighting_mode_idx == 1 else 'Expert'))
            fmeta.write('Used weighting mode: {}\n'.format('PCA' if pca_used else 'Expert'))
            fmeta.write('Expert visual weights: adv={}, hwr_v={}, enc={}, bcov={}, can_v={}\n'.format(
                w_adv, w_hwr_v, w_enc, w_bcov, w_can_v
            ))
            fmeta.write('Expert thermal weights: lst={}, hwr_t={}, bcov_t={}, can_t={}\n'.format(
                w_lst, w_hwr_t, w_bcov_t, w_can_t
            ))
            fmeta.write('Expert alpha: {}\n'.format(alpha))
            fmeta.write('Expert beta: {}\n'.format(beta))
            if pca_used and pca_loadings is not None:
                fmeta.write('PCA loadings PC1: {}\n'.format(', '.join(['{:.6f}'.format(v) for v in pca_loadings])))
            fmeta.write('Output GeoPackage: {}\n'.format(gpkg_path))
            fmeta.write('Output CSV: {}\n'.format(csv_path))
            fmeta.write('Corridor summary CSV: {}\n'.format(corridor_csv))
            fmeta.write('Hotspot summary CSV: {}\n'.format(hotspot_csv))
            fmeta.write('QML segment: {}\n'.format(qml_seg))
            fmeta.write('QML buffer: {}\n'.format(qml_buf))
            fmeta.write('QML corridor: {}\n'.format(qml_cor))
            for ch in created_charts:
                fmeta.write('Chart: {}\n'.format(ch))

        feedback.pushInfo('GeoPackage: {}'.format(gpkg_path))
        feedback.pushInfo('Main CSV: {}'.format(csv_path))
        feedback.pushInfo('Corridor CSV: {}'.format(corridor_csv))
        feedback.pushInfo('Hotspot CSV: {}'.format(hotspot_csv))
        feedback.pushInfo('Report TXT: {}'.format(report_path))
        feedback.pushInfo('Metadata TXT: {}'.format(meta_path))
        feedback.pushInfo('Open output folder manually if log links are not clickable:')
        feedback.pushInfo(out_folder)

        try:
            seg_uri = "{}|layername=street_stress_segments".format(gpkg_path)
            buf_uri = "{}|layername=street_stress_buffers".format(gpkg_path)
            cor_uri = "{}|layername=corridor_summary".format(gpkg_path)

            seg_vl = QgsVectorLayer(seg_uri, "VAST - Street Stress Segments", "ogr")
            buf_vl = QgsVectorLayer(buf_uri, "VAST - Street Stress Buffers", "ogr")
            cor_vl = QgsVectorLayer(cor_uri, "VAST - Corridor Summary", "ogr")

            if seg_vl.isValid():
                QgsProject.instance().addMapLayer(seg_vl)
                self._apply_natural_breaks_style(seg_vl, 'sesi', 5)

            if buf_vl.isValid():
                QgsProject.instance().addMapLayer(buf_vl)
                self._apply_natural_breaks_style(buf_vl, 'sesi', 5)

            if cor_vl.isValid():
                QgsProject.instance().addMapLayer(cor_vl)
                self._apply_natural_breaks_style(cor_vl, 'mean_sesi', 5)

        except Exception as e:
            feedback.pushInfo('Auto-load of GeoPackage layers failed: {}'.format(str(e)))

        try:
            QDesktopServices.openUrl(QUrl.fromLocalFile(out_folder))
        except Exception as e:
            feedback.pushInfo('Could not open output folder automatically: {}'.format(str(e)))

        feedback.pushInfo('18. Finished. All outputs have been saved successfully.')

        return {
            self.OUT_GPKG: gpkg_path,
            self.OUT_CSV: csv_path,
            self.OUT_REPORT: report_path,
            self.OUT_METADATA: meta_path
        }