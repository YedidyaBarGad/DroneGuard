"""Compares a photo with a map: DINOv2 features (Dino), and sliding a small grid of features over a large one (Area).
The rest of the photo-matching test in PROTOCOL.md is not in this repository."""
import pathlib, numpy as np


class Dino:
    def __init__(s, threads=4):
        import torch; from transformers import AutoModel
        torch.set_num_threads(threads); s.t = torch; s.dev = 'cuda' if torch.cuda.is_available() else 'cpu'
        s.m = AutoModel.from_pretrained(str(pathlib.Path(__file__).resolve().parent.parent / 'data/models/dinov2-small'), local_files_only=True).eval().to(s.dev)
    def run(s, batch):
        x = np.stack(batch)[..., ::-1].astype(np.float32) / 255
        x = s.t.from_numpy(((x - [.485, .456, .406]) / [.229, .224, .225]).astype(np.float32).transpose(0, 3, 1, 2).copy()).to(s.dev)
        with s.t.inference_mode(): f = s.m(pixel_values=x, interpolate_pos_encoding=True).last_hidden_state[:, 1:]
        f = s.t.nn.functional.normalize(f, dim=-1).cpu().numpy(); return f.reshape(len(f), x.shape[2] // 14, x.shape[3] // 14, -1)
    def map(s, img):                                                # overlapping windows; only the inner part of each is kept
        W, E = 518, 4; h, w = img.shape[0] // 14, img.shape[1] // 14; k = W // 14; out = np.zeros((h, w, 384), np.float32)
        starts = lambda n: sorted({min(a, max(n - k, 0)) for a in range(0, n, k - 2 * E)})
        for y in starts(h):
            for x in starts(w):
                f = s.run([img[y * 14:y * 14 + W, x * 14:x * 14 + W][:h * 14 - y * 14, :w * 14 - x * 14]])[0]
                a, b = (E if y else 0), (E if x else 0); out[y + a:y + f.shape[0], x + b:x + f.shape[1]] = f[a:, b:]
        return out


class Area:
    """A map feature grid prepared for fast sliding (exact normalised correlation through Fourier transforms)."""
    def __init__(s, A):
        import torch; from scipy.fft import next_fast_len
        s.t, s.shape = torch, A.shape[:2]; s.n = [next_fast_len(v, real=True) for v in s.shape]
        a = torch.from_numpy(np.ascontiguousarray(A)).to('cuda' if torch.cuda.is_available() else 'cpu').permute(2, 0, 1).double(); a = a - a.mean((1, 2), keepdim=True)     # a shift changes nothing but rounding
        s.F = torch.fft.rfft2(a, s=s.n).to(torch.complex64); s.box = {}
        s.I = torch.nn.functional.pad(a.cumsum(1).cumsum(2), (1, 0, 1, 0)); s.I2 = torch.nn.functional.pad((a ** 2).sum(0).cumsum(0).cumsum(1), (1, 0, 1, 0))
    def slide(s, Ts):
        """Several same-size templates -> similarity (-1..1) at every place each fits completely inside the map."""
        T = s.t.from_numpy(np.stack(Ts)).to(s.I2.device).permute(0, 3, 1, 2).float(); T = T - T.mean((2, 3), keepdim=True); h, w = T.shape[2:]
        if (h, w) not in s.box:
            f = lambda I: I[..., h:, w:] - I[..., :-h, w:] - I[..., h:, :-w] + I[..., :-h, :-w]
            s.box[h, w] = (f(s.I2) - (f(s.I) ** 2).sum(0) / (h * w)).clamp(min=1e-6).sqrt().float()
        R = s.t.fft.irfft2((s.F[None] * s.t.fft.rfft2(T, s=s.n).conj()).sum(1), s=s.n)[:, :s.shape[0] - h + 1, :s.shape[1] - w + 1]
        return (R / s.box[h, w] / (T ** 2).sum((1, 2, 3)).clamp(min=1e-6).sqrt()[:, None, None]).cpu().numpy()
