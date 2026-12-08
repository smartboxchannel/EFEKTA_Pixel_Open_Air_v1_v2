"""ZHA quirk for EFEKTA Pixel Open Air (V1 and II).

Based on the attribute map in the author's Zigbee2MQTT converter:
https://github.com/smartboxchannel/EFEKTA_Pixel_Open_Air_v1_v2/tree/main/z2m_converter

Put this file into /config/custom_zha_quirks/ and add to configuration.yaml:

    zha:
      custom_quirks_path: /config/custom_zha_quirks/
"""

import logging

import zigpy.types as t
from zigpy.quirks import CustomCluster
from zigpy.quirks.v2 import QuirkBuilder
from zigpy.quirks.v2.homeassistant import EntityType
from zigpy.zcl.clusters.measurement import (
    CarbonDioxideConcentration,
    RelativeHumidity,
    TemperatureMeasurement,
)
from zigpy.zcl import ClusterType
from zigpy.zcl.clusters.general import Time
from zigpy.zcl.foundation import ZCLAttributeDef

_LOGGER = logging.getLogger(__name__)

# Zigbee manufacturer name as reported by the device. If the quirk does not
# apply, check "Zigbee info" on the device page in HA and add the exact string.
MANUFACTURERS = ("EfektaLab for you", "EfektaLab_for_you", "EfektaLab", "EFEKTA")


class EfektaCO2Cluster(CustomCluster, CarbonDioxideConcentration):
    """CO2 cluster (endpoint 1) with EFEKTA settings."""

    class AttributeDefs(CarbonDioxideConcentration.AttributeDefs):
        forced_recalibration = ZCLAttributeDef(id=0x0202, type=t.Bool, access="rw")
        backlight = ZCLAttributeDef(id=0x0211, type=t.Bool, access="rw")
        enable_gas = ZCLAttributeDef(id=0x0220, type=t.Bool, access="rw")
        high_gas = ZCLAttributeDef(id=0x0221, type=t.uint16_t, access="rw")
        low_gas = ZCLAttributeDef(id=0x0222, type=t.uint16_t, access="rw")
        invert_logic_gas = ZCLAttributeDef(id=0x0225, type=t.Bool, access="rw")
        night_backlight = ZCLAttributeDef(id=0x0401, type=t.Bool, access="rw")
        automatic_self_calibration = ZCLAttributeDef(
            id=0x0402, type=t.Bool, access="rw"
        )
        night_backlight_on = ZCLAttributeDef(id=0x0405, type=t.uint8_t, access="rw")
        night_backlight_off = ZCLAttributeDef(id=0x0406, type=t.uint8_t, access="rw")
        co2_error_read = ZCLAttributeDef(id=0x0444, type=t.uint16_t, access="r")
        contrast = ZCLAttributeDef(id=0x0445, type=t.uint8_t, access="rw")

    async def bind(self):
        """Also bind the Time client cluster to the coordinator.

        The display clock asks the bound coordinator for time (Zigbee2MQTT
        binds genTime on endpoint 1 for the same reason). zigpy answers
        Time cluster reads by itself, so only the binding is missing in ZHA.
        """
        result = await super().bind()
        time_cluster = self.endpoint.out_clusters.get(Time.cluster_id)
        if time_cluster is not None:
            try:
                await time_cluster.bind()
            except Exception as exc:  # noqa: BLE001
                _LOGGER.warning("EFEKTA: failed to bind Time cluster: %s", exc)
        else:
            _LOGGER.warning("EFEKTA: no Time client cluster on endpoint 1")
        return result


class EfektaTemperatureCluster(CustomCluster, TemperatureMeasurement):
    """Temperature cluster (endpoint 2) with offset in 0.1 °C."""

    class AttributeDefs(TemperatureMeasurement.AttributeDefs):
        temperature_offset = ZCLAttributeDef(id=0x0210, type=t.int16s, access="rw")


class EfektaHumidityCluster(CustomCluster, RelativeHumidity):
    """Humidity cluster (endpoint 2) with offset in 1 %."""

    class AttributeDefs(RelativeHumidity.AttributeDefs):
        humidity_offset = ZCLAttributeDef(id=0x0210, type=t.int16s, access="rw")


CO2 = EfektaCO2Cluster.cluster_id
CO2_ATTR = EfektaCO2Cluster.AttributeDefs


def _build(model: str, forced_recalibration: bool) -> None:
    builder = QuirkBuilder(MANUFACTURERS[0], model)
    for manufacturer in MANUFACTURERS[1:]:
        builder = builder.applies_to(manufacturer, model)

    builder = (
        # The display clock reads time from the coordinator. zigpy answers
        # these reads only if the device declares a Time client cluster,
        # which this firmware does not, so ZHA used to drop the request.
        builder.adds(Time, cluster_type=ClusterType.Client, endpoint_id=1)
        .replaces(EfektaCO2Cluster, endpoint_id=1)
        .replaces(EfektaTemperatureCluster, endpoint_id=2)
        .replaces(EfektaHumidityCluster, endpoint_id=2)
        # Display
        .switch(
            CO2_ATTR.backlight.name,
            CO2,
            endpoint_id=1,
            attribute_initialized_from_cache=False,
            translation_key="backlight",
            fallback_name="Backlight",
        )
        .switch(
            CO2_ATTR.night_backlight.name,
            CO2,
            endpoint_id=1,
            attribute_initialized_from_cache=False,
            translation_key="night_backlight",
            fallback_name="Night backlight off",
        )
        .number(
            CO2_ATTR.night_backlight_on.name,
            CO2,
            endpoint_id=1,
            min_value=0,
            max_value=23,
            step=1,
            unit="h",
            attribute_initialized_from_cache=False,
            translation_key="night_backlight_on",
            fallback_name="Night mode start hour",
        )
        .number(
            CO2_ATTR.night_backlight_off.name,
            CO2,
            endpoint_id=1,
            min_value=0,
            max_value=23,
            step=1,
            unit="h",
            attribute_initialized_from_cache=False,
            translation_key="night_backlight_off",
            fallback_name="Night mode end hour",
        )
        .number(
            CO2_ATTR.contrast.name,
            CO2,
            endpoint_id=1,
            min_value=0,
            max_value=40,
            step=1,
            attribute_initialized_from_cache=False,
            translation_key="contrast",
            fallback_name="Display contrast",
        )
        # Offsets
        .number(
            EfektaTemperatureCluster.AttributeDefs.temperature_offset.name,
            EfektaTemperatureCluster.cluster_id,
            endpoint_id=2,
            min_value=-50,
            max_value=50,
            step=0.1,
            multiplier=0.1,
            unit="°C",
            attribute_initialized_from_cache=False,
            translation_key="temperature_offset",
            fallback_name="Temperature offset",
        )
        .number(
            EfektaHumidityCluster.AttributeDefs.humidity_offset.name,
            EfektaHumidityCluster.cluster_id,
            endpoint_id=2,
            min_value=-50,
            max_value=50,
            step=1,
            unit="%",
            attribute_initialized_from_cache=False,
            translation_key="humidity_offset",
            fallback_name="Humidity offset",
        )
        # CO2 sensor calibration
        .switch(
            CO2_ATTR.automatic_self_calibration.name,
            CO2,
            endpoint_id=1,
            attribute_initialized_from_cache=False,
            translation_key="automatic_self_calibration",
            fallback_name="Automatic self calibration",
        )
        .sensor(
            CO2_ATTR.co2_error_read.name,
            CO2,
            endpoint_id=1,
            entity_type=EntityType.DIAGNOSTIC,
            translation_key="co2_error_read",
            fallback_name="CO2 read errors",
        )
        # Gas control (bind to a relay)
        .switch(
            CO2_ATTR.enable_gas.name,
            CO2,
            endpoint_id=1,
            attribute_initialized_from_cache=False,
            translation_key="enable_gas",
            fallback_name="CO2 relay control",
        )
        .switch(
            CO2_ATTR.invert_logic_gas.name,
            CO2,
            endpoint_id=1,
            attribute_initialized_from_cache=False,
            translation_key="invert_logic_gas",
            fallback_name="CO2 relay inverted logic",
        )
        .number(
            CO2_ATTR.high_gas.name,
            CO2,
            endpoint_id=1,
            min_value=400,
            max_value=5000,
            step=1,
            unit="ppm",
            attribute_initialized_from_cache=False,
            translation_key="high_gas",
            fallback_name="CO2 high threshold",
        )
        .number(
            CO2_ATTR.low_gas.name,
            CO2,
            endpoint_id=1,
            min_value=400,
            max_value=5000,
            step=1,
            unit="ppm",
            attribute_initialized_from_cache=False,
            translation_key="low_gas",
            fallback_name="CO2 low threshold",
        )
    )

    if forced_recalibration:
        # Keep the sensor in fresh air for ~60 min, then press.
        builder = builder.write_attr_button(
            CO2_ATTR.forced_recalibration.name,
            1,
            CO2,
            endpoint_id=1,
            translation_key="forced_recalibration",
            fallback_name="Calibrate CO2 to 400 ppm (fresh air)",
        )

    builder.add_to_registry()


_build("EFEKTA_Pixel_Open_Air", forced_recalibration=True)
_build("EFEKTA_Pixel_Open_Air_II", forced_recalibration=False)
