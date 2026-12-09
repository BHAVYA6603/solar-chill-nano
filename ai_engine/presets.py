"""Commodity storage presets for rural MSMEs, FPOs, dairy, and fisheries."""

from dataclasses import dataclass


@dataclass(frozen=True)
class CommodityPreset:
    """Target thermal and humidity operating band for a perishable category."""

    key: str
    name: str
    target_min_c: float
    target_max_c: float
    humidity_min_pct: float
    humidity_max_pct: float
    pcm_reserve_target_pct: float
    respiration_heat_w: float


COMMODITY_PRESETS: dict[str, CommodityPreset] = {
    "fruits_veg": CommodityPreset(
        key="fruits_veg",
        name="Fruits & Vegetables",
        target_min_c=3.0,
        target_max_c=6.5,
        humidity_min_pct=82.0,
        humidity_max_pct=93.0,
        pcm_reserve_target_pct=85.0,
        respiration_heat_w=18.0,
    ),
    "dairy": CommodityPreset(
        key="dairy",
        name="Dairy & Milk Collection",
        target_min_c=2.0,
        target_max_c=4.5,
        humidity_min_pct=75.0,
        humidity_max_pct=85.0,
        pcm_reserve_target_pct=95.0,
        respiration_heat_w=10.0,
    ),
    "fisheries": CommodityPreset(
        key="fisheries",
        name="Fisheries & Seafood",
        target_min_c=0.5,
        target_max_c=3.0,
        humidity_min_pct=88.0,
        humidity_max_pct=96.0,
        pcm_reserve_target_pct=95.0,
        respiration_heat_w=12.0,
    ),
    "flowers": CommodityPreset(
        key="flowers",
        name="Floriculture & Flowers",
        target_min_c=2.5,
        target_max_c=5.5,
        humidity_min_pct=85.0,
        humidity_max_pct=95.0,
        pcm_reserve_target_pct=80.0,
        respiration_heat_w=15.0,
    ),
    "pharma": CommodityPreset(
        key="pharma",
        name="Pharmaceuticals & Vaccines",
        target_min_c=2.0,
        target_max_c=8.0,
        humidity_min_pct=45.0,
        humidity_max_pct=65.0,
        pcm_reserve_target_pct=95.0,
        respiration_heat_w=6.0,
    ),
}


def get_preset(key: str) -> CommodityPreset:
    """Return a commodity preset by key, defaulting to fruits_veg if unknown."""
    return COMMODITY_PRESETS.get(key, COMMODITY_PRESETS["fruits_veg"])
