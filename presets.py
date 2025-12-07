# presets.py
# The Bria "Fast" model listens to prompts best. 
# We will append these strings to the user's prompt to FORCE the style change.

LIGHTING_PRESETS = {
    "studio_soft": {
        "suffix": ", professional studio photography, soft box lighting, clean white light, high key, product photography",
        "negative_prompt": "shadows, dark, gritty, neon, noise"
    },
    "neon_cyberpunk": {
        "suffix": ", cyberpunk aesthetic, neon blue and purple lighting, dark night atmosphere, glowing lights, blade runner style",
        "negative_prompt": "daylight, sun, natural light, white background"
    },
    "golden_hour": {
        "suffix": ", golden hour lighting, warm sun rays, sunset vibes, orange and teal, cinematic lighting, flare",
        "negative_prompt": "studio, artificial light, cold, blue, night"
    },
    "dramatic_rim": {
        "suffix": ", cinematic rim lighting, hard backlighting, silhouette, dramatic shadows, volumetric fog, mystery",
        "negative_prompt": "flat lighting, bright, washed out"
    }
}

CAMERA_PRESETS = {
    "wide_angle": {
        "suffix": ", shot on 16mm wide angle lens, fisheye effect, dynamic perspective, distorted edges",
    },
    "portrait_85mm": {
        "suffix": ", shot on 85mm portrait lens, shallow depth of field, bokeh background, blurred background, sharp subject",
    },
    "macro_detail": {
        "suffix": ", macro photography, extreme close up, high detail texture, f/2.8",
    }
}