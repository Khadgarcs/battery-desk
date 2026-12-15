"""A small transformer over the delivery day, trained on the money its bids would have earned."""
import numpy as np, pandas as pd, torch
from joblib import Parallel, delayed
from torch import nn
from battery import Battery, portfolios
from data import PRODUCTS

DEV = "cuda" if torch.cuda.is_available() else "cpu"

def corners(grid):
    """Mixes that can be optimal for some prices; the others never need to be considered."""
    r = np.random.default_rng(0).exponential(size=(200000, 3)) ** 2
    r[:, 0] -= .2 * r.mean()
    return grid[np.unique(np.concatenate([(c @ grid.T).argmax(1) for c in np.array_split(r[:40000], 80)]))]

class Net(nn.Module):
    def __init__(self, k, d=48, drop=.25):
        super().__init__()
        self.inp = nn.Sequential(nn.Dropout(.1), nn.Linear(k, d), nn.GELU(), nn.Dropout(drop))
        self.pos = nn.Parameter(torch.zeros(25, d))
        layer = nn.TransformerEncoderLayer(d, 4, 2 * d, drop, batch_first=True, norm_first=True, activation="gelu")
        self.enc = nn.TransformerEncoder(layer, 2, enable_nested_tensor=False)
        self.out = nn.Linear(d, 3)
        nn.init.zeros_(self.out.weight); nn.init.zeros_(self.out.bias)
    def forward(self, x, pad, base):
        h = self.enc(self.inp(x) + self.pos, src_key_padding_mask=pad)
        return base * torch.exp(self.out(h).clamp(-4, 4))      # learned correction of last week's average

def days(t, X, cost):
    """Arrays shaped day x 25 hours; short days are padded."""
    d = t.day.factorize()[0]; pos = t.groupby("day").cumcount().to_numpy()
    D = d.max() + 1
    def cube(v):
        a = np.full((D, 25, v.shape[1]), np.nan, np.float32); a[d, pos] = v; return a
    base = X[[f"{p}_avg7h" for p in PRODUCTS]].to_numpy() + .5
    return cube(X.to_numpy(np.float32)), cube(base), cube(t[PRODUCTS].to_numpy()), cube(cost[:, None]), d, pos

def train_predict(x, base, y, cost, tr, te, V, profit, half, seed, epochs=40):
    torch.manual_seed(seed); torch.set_num_threads(2); dev = DEV
    f = lambda a: np.sign(a) * np.log1p(np.abs(a))
    z = f(x); m, s = np.nanmean(z[tr], (0, 1)), np.nanstd(z[tr], (0, 1)) + 1e-3
    z = torch.tensor(np.nan_to_num(np.clip((z - m) / s, -5, 5)), device=dev)
    pad = torch.tensor(np.isnan(base[..., 0]), device=dev)
    B, Y, C = (torch.tensor(np.nan_to_num(a), device=dev) for a in (base, y, cost)); V = torch.tensor(V, dtype=torch.float32, device=dev)
    age = tr.max() - tr; w = torch.tensor(.5 ** (age / half), dtype=torch.float32, device=dev); tr_ = torch.tensor(tr, device=dev)
    scale = B.mean((1, 2), keepdim=True) + 1
    net = Net(x.shape[-1]).to(dev); steps = epochs * (len(tr) // 32)
    opt = torch.optim.AdamW(net.parameters(), 2e-3, weight_decay=.05)
    sched = torch.optim.lr_scheduler.OneCycleLR(opt, 2e-3, total_steps=steps, pct_start=.2)
    net.train()
    for _ in range(steps):
        i = tr_[torch.multinomial(w, 32)]
        p = net(z[i], pad[i], B[i]); k = (~pad[i]).unsqueeze(-1).float()
        # scale-free price loss
        loss = (k * (p - Y[i] * torch.log(p + 1e-3)) / scale[i]).sum() / k.sum() / 3
        if profit:
            run = torch.cat([C[i], torch.zeros_like(C[i]), torch.zeros_like(C[i])], -1)
            soft = torch.softmax(((p - run) / scale[i]) @ V.T / .15, -1)
            won = (soft * (((Y[i] - run) / scale[i]).clamp(max=20) @ V.T)).sum(-1, keepdim=True)
            loss = (1 - profit) * loss - profit * (k * won).sum() / k.sum() / 4
        opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), 1.); opt.step(); sched.step()
    net.eval()
    with torch.no_grad():
        te = torch.tensor(te, device=dev)
        return net(z[te], pad[te], B[te]).cpu().numpy()

def forecast_net(t, X, cost, span, every=28, profit=.7, half=365, seeds=4, jobs=8):
    x, base, y, c, d, pos = days(t, X, cost)
    V = corners(portfolios(Battery()))
    dates = pd.DatetimeIndex(t.day.unique()); t0 = dates[0]
    ok = ~np.isnan(np.where(np.isnan(base), 0, y)).any((1, 2)) & ~np.isnan(base[:, 0]).any(1) & (np.arange(len(dates)) > 20)
    todo = []
    for first in pd.date_range(*span, freq=f"{every}D"):
        tr = np.flatnonzero(ok & (dates < first - pd.Timedelta(days=1)))
        te = np.flatnonzero((dates >= first) & (dates < first + pd.Timedelta(days=every)) & (dates <= span[1]))
        todo += [(tr, te, s) for s in range(seeds)]
    r = Parallel(jobs)(delayed(train_predict)(x, base, y, c, tr, te, V, profit, half, s) for tr, te, s in todo)
    P = np.full(y.shape, np.nan); n = seeds
    for i in range(0, len(todo), n):
        P[todo[i][1]] = np.mean(r[i:i + n], 0)
    out = pd.DataFrame(P[d, pos], t.index, columns=PRODUCTS)
    return out[t.day.between(*span).to_numpy()]
