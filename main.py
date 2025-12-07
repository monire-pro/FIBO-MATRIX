import asyncio
import os
import random
import httpx
import base64
from typing import Optional
from fastapi import FastAPI, HTTPException, UploadFile, File, Response
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from dotenv import load_dotenv

# --- CONFIGURATION ---
load_dotenv()
BRIA_API_KEY = os.getenv("BRIA_API_KEY")

# Official Bria Endpoints
BRIA_T2I_ENDPOINT = "https://engine.prod.bria-api.com/v1/text-to-image/fast/2.3"
BRIA_CUTOUT_ENDPOINT = "https://engine.prod.bria-api.com/v1/product/cutout" 
BRIA_BG_REPLACE_ENDPOINT = "https://engine.prod.bria-api.com/v1/background/replace"

# Presets Fallback
try:
    from presets import LIGHTING_PRESETS, CAMERA_PRESETS
except ImportError:
    LIGHTING_PRESETS = {
        "studio_soft": {"suffix": ", professional studio photography, soft lighting, white background, high key"},
        "neon_cyberpunk": {"suffix": ", cyberpunk aesthetic, neon blue and purple lighting, dark night city street, wet pavement, blade runner style"},
        "golden_hour": {"suffix": ", golden hour lighting, warm sun rays, sunset vibes, nature background, lens flare"},
        "dramatic_rim": {"suffix": ", cinematic rim lighting, hard backlighting, silhouette, volumetric fog, mystery, dark background"}
    }
    CAMERA_PRESETS = {
        "wide_angle": {"suffix": ", shot on 16mm wide angle lens, fisheye effect"},
        "portrait_85mm": {"suffix": ", shot on 85mm portrait lens, shallow depth of field"},
    }

app = FastAPI(title="FIBO Matrix Enterprise")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

class MatrixRequest(BaseModel):
    prompt: str
    base_seed: Optional[int] = None
    aspect_ratio: str = "1:1"
    variable_axis: str
    product_image_url: Optional[str] = None 

# --- 1. PRODUCT UPLOAD & CUTOUT ---
@app.post("/upload-product")
async def upload_product(file: UploadFile = File(...)):
    if not BRIA_API_KEY:
        raise HTTPException(500, "API Key missing")

    try:
        # Read file and convert to base64
        file_content = await file.read()
        base64_image = base64.b64encode(file_content).decode("utf-8")

        async with httpx.AsyncClient() as client:
            headers = {"api_token": BRIA_API_KEY, "Content-Type": "application/json"}
            payload = {"file": base64_image, "sync": True}
            
            print("✂️ Sending to Cutout API...")
            response = await client.post(BRIA_CUTOUT_ENDPOINT, json=payload, headers=headers, timeout=60.0)
            
            if response.status_code != 200:
                print(f"❌ Cutout Error: {response.text}")
                raise HTTPException(400, f"Bria Cutout Failed: {response.text}")

            data = response.json()
            result_url = data.get("result_url") or data.get("result", [{}])[0].get("url")
            
            if not result_url:
                 raise HTTPException(400, "No URL returned from Cutout API")

            return {"product_url": result_url}
            
    except Exception as e:
        print(f"Upload Exception: {e}")
        raise HTTPException(500, str(e))

# --- 2. THE HYBRID GENERATOR ---
async def generate_single_variant(client, payload, variant_name, has_product=False):
    """
    Handles switching between T2I and Background Replace.
    """
    try:
        headers = {"api_token": BRIA_API_KEY, "Content-Type": "application/json"}
        
        # LOGIC SWITCH
        if has_product and payload.get("product_image_url"):
            # 🟢 PRODUCT MODE (Background Replace)
            endpoint = BRIA_BG_REPLACE_ENDPOINT
            
            # ⚠️ CRITICAL FIX: Randomize seed for backgrounds so they actually look different
            # We keep the product locked (via image_url), but randomize the generation seed
            variant_seed = (payload.get("seed") or 0) + random.randint(1, 100000)
            
            final_payload = {
                "image_url": payload["product_image_url"],
                "bg_prompt": payload["prompt"], # 'prompt' from our request goes to 'bg_prompt'
                "sync": True,
                "num_results": 1,
                "seed": variant_seed 
            }
        else:
            # 🔵 CREATIVE MODE (Text to Image)
            # Here we WANT strict seed locking to keep the composition identical
            endpoint = BRIA_T2I_ENDPOINT
            final_payload = {
                "prompt": payload["prompt"],
                "num_results": 1,
                "sync": True, 
                "seed": payload.get("seed"),
                "aspect_ratio": payload.get("aspect_ratio", "1:1"),
                "negative_prompt": payload.get("negative_prompt", "")
            }

        print(f"🚀 Sending {variant_name} to {endpoint}...")
        response = await client.post(endpoint, json=final_payload, headers=headers, timeout=90.0)
        
        if response.status_code != 200:
            print(f"⚠️ API Error {response.status_code}: {response.text}")
            return {
                "variant_name": variant_name,
                "image_url": "https://via.placeholder.com/512?text=API+Error",
                "error": f"{response.status_code}: {response.text[:50]}...",
                "parameters": final_payload
            }
            
        data = response.json()
        
        # Robust URL extraction
        image_url = None
        if "result_url" in data: 
            image_url = data["result_url"]
        elif "output_url" in data: 
            image_url = data["output_url"]
        elif "result" in data and isinstance(data["result"], list):
            item = data["result"][0]
            if isinstance(item, str): image_url = item
            elif isinstance(item, list) and len(item) > 0: image_url = item[0]
            elif isinstance(item, dict): image_url = item.get("url") or item.get("urls", [None])[0]
        
        return {
            "variant_name": variant_name,
            "image_url": image_url or "https://via.placeholder.com/512?text=Parse+Error",
            "parameters": final_payload
        }

    except Exception as e:
        print(f"❌ Logic Error {variant_name}: {e}")
        return {
            "variant_name": variant_name,
            "image_url": "https://via.placeholder.com/512?text=System+Error",
            "error": str(e),
            "parameters": {}
        }

@app.post("/generate-matrix")
async def generate_matrix(request: MatrixRequest):
    if not BRIA_API_KEY: raise HTTPException(500, "API Key missing in .env")

    locked_seed = request.base_seed if request.base_seed else random.randint(100000, 999999)
    # Check if a valid product URL exists
    has_product = True if request.product_image_url and len(request.product_image_url) > 5 else False

    tasks = []
    async with httpx.AsyncClient() as client:
        target_presets = LIGHTING_PRESETS if request.variable_axis == "lighting" else CAMERA_PRESETS
        
        for name, settings in target_presets.items():
            suffix = settings.get("suffix", "")
            
            # If product mode, we want the prompt to describe the background mostly
            augmented_prompt = f"{request.prompt} {suffix}"
            
            variant_payload = {
                "prompt": augmented_prompt,
                "seed": locked_seed,
                "aspect_ratio": request.aspect_ratio,
                "negative_prompt": settings.get("negative_prompt", ""),
                "product_image_url": request.product_image_url
            }
            
            tasks.append(generate_single_variant(client, variant_payload, name, has_product))

        results = await asyncio.gather(*tasks)

    return {
        "matrix_id": locked_seed,
        "base_prompt": request.prompt,
        "results": results,
        "mode": "PRODUCT_PLACEMENT" if has_product else "CREATIVE_GENERATION"
    }

# Proxy for safe downloads
@app.get("/proxy-image")
async def proxy_image(url: str):
    if not url: raise HTTPException(400, "URL required")
    async with httpx.AsyncClient() as client:
        try:
            resp = await client.get(url)
            return Response(content=resp.content, media_type="image/png")
        except:
             raise HTTPException(404, "Image not found")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)