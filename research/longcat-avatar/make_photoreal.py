# /// script
# requires-python = ">=3.11"
# dependencies = ["huggingface_hub>=1.0", "pillow"]
# ///
"""Turn a 3D still of our avatar into a photoreal portrait of the same made-up person, same pose and suit,
with Qwen-Image-Edit (Apache 2.0) on Hugging Face Inference Providers (billed to the logged-in account).

    uv run research/longcat-avatar/make_photoreal.py [woman|man]
    inputs/<who>.png -> inputs/<who>_photo.png
"""
import sys
from pathlib import Path

from huggingface_hub import InferenceClient

HERE = Path(__file__).parent
CLOTHES = {
    "woman": "the same dark pinstripe business suit, white top",
    "man": "the same dark navy business suit, light grey shirt and dark patterned tie",
}
ROLE = {"woman": "female", "man": "male"}
# The 3D man's face reads as East Asian to the edit model; the team wants a Central European adviser.
PERSON = {"woman": "", "man": (
    "Replace his face and hair completely with those of a different person: a Central European (Swiss) man in his "
    "late thirties with a Caucasian face, light skin, blue-grey eyes, short light brown hair. ")}

who = sys.argv[1] if len(sys.argv) > 1 else "woman"
prompt = PERSON[who] + (
    "Turn this 3D render into a real high-resolution photograph of a real person. Keep exactly the same pose, the "
    f"hands clasped in front of the waist, {CLOTHES[who]}, the same framing and the plain light grey studio "
    "background. Natural skin texture with pores, realistic hair, soft even studio light, sharp focus on the face, "
    f"friendly calm expression, looking into the camera. Professional corporate photo of a {ROLE[who]} Swiss "
    "health-insurance customer adviser."
)

client = InferenceClient(provider="auto")
if who == "man":
    # Editing the 3D still kept its East Asian-looking face whatever the prompt said; the team wants a Central
    # European adviser, so the man is generated from the description instead (Qwen-Image, Apache 2.0).
    image = client.text_to_image(
        "Professional corporate studio photograph, front view, of a friendly Central European (Swiss) man in his "
        "late thirties, Caucasian, light skin, short light brown hair, clean-shaven, calm confident smile, looking "
        "straight into the camera. Dark navy business suit, light grey shirt, dark navy tie with small red dots. He "
        "stands upright, hands loosely clasped in front of his waist. Framed from the knees up, the head near the "
        "top of the image, plain light grey seamless studio background, soft even light, sharp focus, natural skin "
        "texture, realistic photo.",
        model="Qwen/Qwen-Image", width=896, height=1184)
else:
    image = client.image_to_image(str(HERE / "inputs" / f"{who}.png"), prompt=prompt, model="Qwen/Qwen-Image-Edit")
out = HERE / "inputs" / f"{who}_photo.png"
image.save(out)
print(out, image.size)
