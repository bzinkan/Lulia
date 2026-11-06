"""Swap scene SVG helpers for AI-generated illustrations (assets/img/) at build time.
Applied by `wsgen.py --img-art` BEFORE content modules import, so their
`from sci_visuals import dog` bindings pick up the patched versions.

Diagram helpers are intentionally NOT mapped (labels/precision): weather icons +
weather_week chart, thermometer, ball/ramp/wall_bounce/bridge force diagrams,
daylight_bar, beam_path/flashlight/dark_box light set, band_box/rice_drum evidence
diagrams, map_area, blocks_build, moon phases, ice_cube (solid state), wood_block,
cactus, air_puff, magnifier.
"""
from wsgen import img_tag


def _const(name, w):
    return lambda *a, **k: img_tag(name, w)


def apply():
    import sci_visuals as sv
    import g1sci_visuals as g1
    import g2sci_visuals as g2

    SV = {
        "dog": ("dog_friendly", 150), "fish": ("fish_bowl", 130),
        "water_cup": ("water_glass", 110), "food_bowl": ("food_bowl", 120),
        "push_kid": ("kid_pushing_box", 170), "pull_wagon": ("kid_pulling_wagon", 170),
        "shade_tree": ("shade_tree", 160), "umbrella": ("umbrella_red", 130),
        "kid_question": ("kid_thinking_question", 150), "puddle_sun": ("puddle_sunshine", 150),
        "house_fan": ("sandbox_canopy", 170), "nest": ("chick_nest_chirping", 150),
        "pond": ("habitat_pond", 170), "storm": ("weather_storm", 150),
        "tv_forecast": ("tv_weather_forecast", 160), "recycle_bin": ("recycling_kid", 150),
        "litter": ("litter_cleanup", 150), "faucet": ("faucet_running", 120),
        "burrow": ("animal_burrow", 150), "garden_row": ("garden_sprouts", 150),
    }
    G1 = {
        "night_sky": ("night_sky_moon", 170), "sunrise": ("sunrise_horizon", 170),
        "drum": ("kid_playing_drum", 150), "turtle": ("turtle_shell", 150),
        "helmet": ("bike_helmet", 140), "thorn_branch": ("rose_thorns", 140),
        "burr": ("burr_seed", 130), "flipper": ("swim_flippers", 140),
        "dog_pair": ("dog_mother_puppy", 180), "chick_call": ("chick_nest_chirping", 150),
        "string_phone": ("kids_string_phone", 170), "bell": ("school_bell", 140),
        "sketch_pad": ("kid_sketching", 160), "shovel": ("sand_shovel", 140),
    }
    G2 = {
        "melt_puddle": ("ice_cube_melting", 150), "cake": ("baked_cake", 150),
        "fried_egg": ("fried_egg_pan", 150), "sponge": ("sponge_yellow", 140),
        "metal_spoon": ("metal_spoon", 140), "volcano": ("volcano_erupting", 160),
        "quake_crack": ("earthquake_crack", 160), "canyon": ("canyon_river", 160),
        "sandbag_wall": ("sandbag_wall", 160), "ocean": ("ocean_waves", 160),
        "glacier": ("glacier_ice", 160), "bee_flower": ("bee_pollinating", 160),
    }

    # rice_drum (KEPT as SVG) internally calls drum() — rebuild it around the
    # ORIGINAL drum before drum gets patched.
    orig_drum = g1.drum
    from sci_visuals import _svg, INK

    def rice_drum():
        d = orig_drum()
        extra = "".join(f'<circle cx="{x}" cy="{y}" r="2" fill="{INK}"/>'
                        for x, y in [(26, 10), (34, 6), (44, 10), (38, 13)])
        return _svg(72, 56, d[d.find(">") + 1:-6] + extra, "rice jumping on a drum")

    g1.rice_drum = rice_drum

    for mod, mapping in ((sv, SV), (g1, G1), (g2, G2)):
        for fn, (img, w) in mapping.items():
            setattr(mod, fn, _const(img, w))

    # arg-aware scene helpers
    sv.plant = lambda state="healthy": img_tag(
        "plant_healthy_pot" if state == "healthy" else "plant_wilted_pot", 150)
    g2.erosion_hill = lambda protected=True: img_tag(
        "hillside_planted" if protected else "hillside_eroding", 160)
    _hab = {"forest": "habitat_forest", "desert": "habitat_desert", "pondside": "habitat_pond"}
    g2.habitat = lambda kind: img_tag(_hab.get(kind, "habitat_forest"), 170)
