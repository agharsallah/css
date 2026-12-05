# /// script
# requires-python = ">=3.11"
# dependencies = ["huggingface_hub>=1.0", "pillow"]
# ///
"""Turn the 3D still (inputs/woman.png) into a photoreal portrait of the same made-up person, same pose and suit,
with Qwen-Image-Edit (Apache 2.0) on Hugging Face Inference Providers (billed to the logged-in account).

    uv run research/longcat-avatar/make_photoreal.py
"""
from pathlib import Path

from huggingface_hub import InferenceClient

HERE = Path(__file__).parent
PROMPT = (
    "Turn this 3D render into a real high-resolution photograph of a real person. Keep exactly the same pose, the "
    "hands clasped in front of the waist, the same dark pinstripe business suit, white top, the same framing and "
    "the plain light grey studio background. Natural skin texture with pores, realistic hair, soft even studio "
    "light, sharp focus on the face, friendly calm expression, looking into the camera. Professional corporate "
    "photo of a Swiss health-insurance customer adviser."
)

client = InferenceClient(provider="auto")
image = client.image_to_image(str(HERE / "inputs" / "woman.png"), prompt=PROMPT, model="Qwen/Qwen-Image-Edit")
out = HERE / "inputs" / "woman_photo.png"
image.save(out)
print(out, image.size)
