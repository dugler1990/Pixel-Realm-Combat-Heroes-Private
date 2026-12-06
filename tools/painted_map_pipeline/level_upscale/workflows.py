"""Redraw workflows: workflow name -> function(input image name, output prefix, prompt, recipe settings) -> ComfyUI graph.
A recipe (config.RECIPES) names its workflow. Another model = another function here + a recipe; nothing else changes."""
from config import RECIPES


def flux_jasperai_img2img(img, prefix, text, r):
    """Recipe "b2": img2img (denoise) of the pass-1 tile with Flux.1-dev, held by the jasperai Upscaler ControlNet
    (cn_strength) on that same tile; the tile's prompt. 07/02's step4_refine_pod.py graph, unchanged."""
    return {
        "1": {"class_type": "UNETLoader", "inputs": {"unet_name": "flux1-dev.safetensors", "weight_dtype": "default"}},
        "2": {"class_type": "DualCLIPLoader", "inputs": {"clip_name1": "clip_l.safetensors", "clip_name2": "t5xxl_fp16.safetensors", "type": "flux"}},
        "3": {"class_type": "VAELoader", "inputs": {"vae_name": "ae.safetensors"}},
        "4": {"class_type": "LoadImage", "inputs": {"image": img}},
        "5": {"class_type": "ControlNetLoader", "inputs": {"control_net_name": "jasperai_flux1dev_upscaler.safetensors"}},
        "8": {"class_type": "CLIPTextEncode", "inputs": {"clip": ["2", 0], "text": text}},
        "7": {"class_type": "FluxGuidance", "inputs": {"conditioning": ["8", 0], "guidance": r["guidance"]}},
        "9": {"class_type": "ConditioningZeroOut", "inputs": {"conditioning": ["8", 0]}},
        "6": {"class_type": "ControlNetApplyAdvanced", "inputs": {"positive": ["7", 0], "negative": ["9", 0], "control_net": ["5", 0],
              "image": ["4", 0], "strength": r["cn_strength"], "start_percent": 0.0, "end_percent": 1.0, "vae": ["3", 0]}},
        "10": {"class_type": "VAEEncode", "inputs": {"pixels": ["4", 0], "vae": ["3", 0]}},
        "11": {"class_type": "KSampler", "inputs": {"model": ["1", 0], "seed": r["seed"], "steps": r["steps"], "cfg": 1.0, "sampler_name": r["sampler"],
               "scheduler": r["scheduler"], "positive": ["6", 0], "negative": ["6", 1], "latent_image": ["10", 0], "denoise": r["denoise"]}},
        "12": {"class_type": "VAEDecode", "inputs": {"samples": ["11", 0], "vae": ["3", 0]}},
        "13": {"class_type": "SaveImage", "inputs": {"filename_prefix": prefix, "images": ["12", 0]}},
    }


WORKFLOWS = {"flux_jasperai_img2img": flux_jasperai_img2img}


def graph(recipe, img, prefix, text):
    """The ComfyUI graph for one tile drawn with the named recipe."""
    r = RECIPES[recipe]
    return WORKFLOWS[r["workflow"]](img, prefix, text, r)
