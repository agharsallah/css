"""Audio -> ARKit face animation with NVIDIA Audio2Face-3D (v2.3 "Mark", regression model), on the CPU.

Reimplements the parts of NVIDIA's Audio2Face-3D SDK (MIT) needed for offline use, with ONNX Runtime instead
of TensorRT, so no CUDA, TensorRT or C++ build is needed:

1. Audio, 16 kHz, times input_strength. For each output frame (30 fps) an 8320-sample window centred on the
   frame goes through the network together with the emotion input: 16 implicit values (the model's neutral
   reference frame: source_shot, source_frame) followed by 10 explicit emotions (all 0 = neutral).
2. The network gives 301 values per frame: 272 skin PCA coefficients, 10 tongue, 15 jaw, 4 eyes. The skin
   coefficients rebuild the face as vertex offsets from the neutral face (PCA mean + coefficients x shapes).
3. A blendshape solver finds the 52 ARKit weights (bs_skin.npz) that best reproduce those offsets: least
   squares on the frontal face vertices, with L1/L2 regularisation, temporal smoothing, left/right symmetry
   and bounds 0..1, as in the SDK's BlendshapeSolver (blendshape_solver_base.cpp).

The model files come from https://huggingface.co/nvidia/Audio2Face-3D-v2.3-Mark (NVIDIA Open Model License).
"""

import json
import os
from functools import cached_property
from pathlib import Path

import numpy as np
import onnxruntime as ort
from scipy.optimize import lsq_linear
from scipy.signal import resample_poly

# The model folder: A2F_MODEL, else ~/avatar-work/a2f/Audio2Face-3D-v2.3-Mark (see README).
DEFAULT_MODEL = Path(os.environ.get("A2F_MODEL", Path.home() / "avatar-work" / "a2f" / "Audio2Face-3D-v2.3-Mark"))
FPS = 30
LEVEL = 0.35


class Audio2Face:
    def __init__(self, model_dir=DEFAULT_MODEL):
        d = Path(model_dir)
        self.dir = d
        self.info = json.loads((d / "network_info.json").read_text())
        ms = json.loads((d / "a2f_ms_config.json").read_text())
        self.face = ms["face_params"]
        self.bs = json.loads((d / "bs_skin_config.json").read_text())["blendshape_params"]
        # GPU through DirectML (any DirectX 12 GPU, no CUDA needed), else CPU. ~1.3 vs ~30 ms per frame.
        providers = [p for p in ("DmlExecutionProvider", "CPUExecutionProvider") if p in ort.get_available_providers()]
        opts = ort.SessionOptions()
        opts.log_severity_level = 3  # no warnings about shape ops kept on the CPU
        self.session = ort.InferenceSession(str(d / "network.onnx"), opts, providers=providers)
        p = self.info["params"]
        self.n_skin, self.n_tongue = p["num_shapes_skin"], p["num_shapes_tongue"]
        self.buf_len = self.info["audio_params"]["buffer_len"]
        self.buf_ofs = self.info["audio_params"]["buffer_ofs"]
        self.rate = self.info["audio_params"]["samplerate"]

    # --- emotion input ------------------------------------------------------------------------------------
    @cached_property
    def emotion(self):
        db = np.load(self.dir / "implicit_emo_db.npz")
        names = [n.decode() for n in db["emo_spec_names"]]
        i = names.index(self.face["source_shot"])
        start = int(db["emo_spec_start"][i]) + int(self.face["source_frame"])
        implicit = db["emo_db"][start]
        explicit = np.asarray(self.face["emotion"], dtype=np.float32)
        return np.concatenate([implicit, explicit]).astype(np.float32)

    # --- geometry -----------------------------------------------------------------------------------------
    @cached_property
    def pca(self):
        z = np.load(self.dir / "model_data.npz")
        mean = z["shapes_mean_skin"].reshape(-1)
        mat = z["shapes_matrix_skin"].reshape(self.n_skin, -1)
        return mean, mat

    def network(self, audio16):
        """Raw network output (frames x 301) for 16 kHz float audio."""
        # Loudness: bring every clip to the same level (standard deviation LEVEL) before input_strength.
        # Measured on ElevenLabs answers: as delivered (std ~0.11) the mouth opens too little, normalised
        # to std 1 far too much; LEVEL 0.35 gives natural opening (jawOpen up to ~0.4) and the best
        # correlation between mouth opening and loudness (0.65, no delay).
        audio = audio16.astype(np.float32)
        audio = audio / (audio.std() + 1e-7) * LEVEL * float(self.face["input_strength"])
        n_frames = int(np.ceil(len(audio) / self.rate * FPS)) + 1
        pad = np.zeros(self.buf_len, np.float32)
        padded = np.concatenate([pad, audio, pad])
        windows = np.stack([
            padded[self.buf_len + round(f * self.rate / FPS) - self.buf_ofs:][: self.buf_len]
            for f in range(n_frames)])
        out = []
        for s in range(0, n_frames, 64):
            w = windows[s:s + 64]
            emo = np.repeat(self.emotion[None, None, :], len(w), axis=0)
            out.append(self.session.run(["result"], {"input": w[:, None, :], "emotion": emo})[0][:, 0, :])
        return np.concatenate(out)

    def skin_offsets(self, result):
        """Network output -> skin vertex offsets from the neutral face (frames x verts*3).

        The PCA mean is the face itself in absolute positions (it differs slightly from the solver's neutral
        face, which would add a constant expression), so the offset is coefficients x shapes."""
        _, mat = self.pca
        return (result[:, : self.n_skin] @ mat) * float(self.face["skin_strength"])

    # --- blendshape solve ---------------------------------------------------------------------------------
    @cached_property
    def solver(self):
        z = np.load(self.dir / "bs_skin.npz")
        names = [n.decode() for n in z["poseNames"]][1:]  # [0] is "neutral"
        neutral = z["neutral"]
        mask = z["frontalMask"]
        active = [i for i, a in enumerate(self.bs["bsSolveActivePoses"]) if a]
        cols = [z[names[i]][mask].reshape(-1) for i in active]  # poses are stored as offsets already
        A = np.stack(cols, axis=1).astype(np.float64)  # (rows, n_active)
        bb = neutral.max(0) - neutral.min(0)
        scale = (float(np.linalg.norm(bb)) / self.bs["templateBBSize"]) ** 2
        n = len(active)
        # symmetry pairs: rows with +1/-1 on the two poses of a pair
        sym = self.bs["bsSolveSymmetryPoses"]
        pos = {i: k for k, i in enumerate(active)}
        groups = {}
        for i, g in enumerate(sym):
            if g >= 0 and i in pos:
                groups.setdefault(g, []).append(pos[i])
        S = np.zeros((len(groups), n))
        for r, (a, b) in enumerate(v for v in groups.values() if len(v) == 2):
            S[r, a], S[r, b] = 1, -1
        l1 = self.bs["strengthL1regularization"] ** 2 * 0.25 * scale
        l2 = self.bs["strengthL2regularization"] * 10 * scale
        tmp = self.bs["strengthTemporalSmoothing"] * 100 * scale
        sy = self.bs["strengthSymmetry"] * 10 * scale
        return {"names": [names[i] for i in active], "A": A, "mask": mask, "S": S,
                "l1": l1, "l2": l2, "tmp": tmp, "sy": sy}

    def solve(self, offsets):
        """Skin offsets (frames x verts*3) -> ARKit weights (frames x n_active), each in 0..1."""
        s = self.solver
        A, n = s["A"], s["A"].shape[1]
        idx = (s["mask"][:, None] * 3 + np.arange(3)[None, :]).reshape(-1)
        # The quadratic form of the SDK (ATA + regularisation), solved as a bounded least-squares problem:
        # minimise |A w - d|^2 + l2|w|^2 + tmp|w - w_prev|^2 + sy|S w|^2 + l1 (sum w)^2, 0 <= w <= 1.
        reg = np.vstack([np.sqrt(s["l2"]) * np.eye(n), np.sqrt(s["tmp"]) * np.eye(n),
                         np.sqrt(s["sy"]) * s["S"], np.sqrt(s["l1"]) * np.ones((1, n))])
        R = np.linalg.cholesky(A.T @ A + reg.T @ reg).T
        Rinv_T = np.linalg.inv(R.T)
        prev = np.zeros(n)
        out = np.zeros((len(offsets), n))
        for f, off in enumerate(offsets):
            rhs = A.T @ off[idx].astype(np.float64) + s["tmp"] * prev
            out[f] = prev = lsq_linear(R, Rinv_T @ rhs, bounds=(0, 1), method="bvls").x
        return out

    # --- all together -------------------------------------------------------------------------------------
    def animate(self, audio, rate):
        """Mono float audio at any sample rate -> (names, weights frames x names, fps)."""
        if rate != self.rate:
            g = np.gcd(int(rate), self.rate)
            audio = resample_poly(audio, self.rate // g, int(rate) // g)
        result = self.network(audio)
        weights = self.solve(self.skin_offsets(result))
        return self.solver["names"], weights, FPS
