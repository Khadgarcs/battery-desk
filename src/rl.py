"""Reinforcement learning (PPO) on top of the planner: it may move each bid price a few steps up or down.

Thousands of batteries trade random weeks of the past at once. The reward is the money earned minus what the
planner earned in the same quarter, so a copy of the planner scores zero."""
import numpy as np, torch
from torch import nn
from energy import GUARD, SEEN, DN, E, ETA, FREE, UP, WEAR
DEV = "cuda" if torch.cuda.is_available() else "cpu"
K, SHIFT = len(UP), 4
squash = lambda x: torch.sign(x) * torch.log1p(x.abs() / 20)

class Market:
    """The same quarter-hour rules as energy.simulate, for many batteries at once."""
    def __init__(s, d, P, KU, KD):
        f = lambda x, t=torch.float32: torch.tensor(np.ascontiguousarray(x), dtype=t, device=DEV)
        s.fu, s.pu, s.fd, s.pd, s.cu, s.cd, s.imb, s.nu, s.nd, s.uu, s.dd = (f(x) for x in d["F"])
        s.plan, s.KU, s.KD, s.price = f(P), f(KU, torch.long), f(KD, torch.long), f(d["price"])
        s.low, s.high = s.plan[:, 1] + s.plan[:, 2] / 3, s.plan[:, 1] + s.plan[:, 3] / 3
        ang = f(d["slot"]) * 2 * np.pi / 96
        x = torch.stack([s.fu[:, 0], squash(s.pu[:, 0]), s.fd[:, 0], squash(s.pd[:, 0]), squash(s.imb), s.cu / 10, s.cd / 10], 1)
        hist = [torch.roll(x, 3 + k, 0) for k in range(8)] + [torch.roll(s.mean16(x), 11, 0)]
        s.static = torch.cat(hist + [torch.roll(s.plan, -2 - 4 * k, 0) / 4 for k in (0, 1, 2, 4)]
                             + [torch.sin(ang)[:, None], torch.cos(ang)[:, None]], 1)
        s.grid = s.KU.shape[1]
    def mean16(s, x):
        c = torch.cumsum(torch.cat([torch.zeros(16, x.shape[1], device=DEV), x]), 0)
        return (c[16:] - c[:-16]) / 16
    def start(s, j):
        z = torch.zeros(len(j), device=DEV); q = torch.full_like(j, K - 1)
        return dict(j=j.clone(), soc=z + E / 2, A=[(z, z), (z, z)], B=[(q, q), (q, q)])
    def near(s, st):
        g = (st["soc"] / E * (s.grid - 1)).round().long().clamp(0, s.grid - 1)
        return s.KU[st["j"] + 2, g], s.KD[st["j"] + 2, g]
    def obs(s, st):
        ku, kd = s.near(st); j = st["j"]
        own = torch.stack([st["soc"] / E, *(a / 4 for p in st["A"] for a in p), *(b / K for p in st["B"] for b in p), ku / K, kd / K,
                           s.KU[j + 2, 12] / K, s.KU[j + 2, 28] / K, s.KD[j + 2, 12] / K, s.KD[j + 2, 28] / K], 1)
        return torch.cat([own, s.static[j]], 1)
    def step(s, st, ku, kd):
        """Fix the bids for quarter j + 2, then live through quarter j."""
        j, soc = st["j"], st["soc"]; i = j + 2; lock = lambda a, b: a * (b < K - 1)
        ou = sum(lock(st["A"][k][0], st["B"][k][0]) for k in (0, 1)); od = sum(lock(st["A"][k][1], st["B"][k][1]) for k in (0, 1))
        m = s.plan[i, 0]
        au = torch.floor(torch.minimum(m, (soc - ou / 4 / ETA - s.low[i]) * ETA) + 1e-5).clamp(min=0)
        ad = torch.floor(torch.minimum(m, (E - s.high[i] - soc - od / 4 * ETA) / ETA) + 1e-5).clamp(min=0)
        (xu, xd), (bu, bd) = st["A"][0], st["B"][0]
        m, n, u, d, cu, cd = s.plan[j].unbind(1); P = s.price[j]
        eu = torch.minimum(xu * s.fu[j, bu], s.cu[j]) / 4; ed = torch.minimum(xd * s.fd[j, bd], s.cd[j]) / 4
        fu, fd = n * s.nu[j] + u * s.uu[j], n * s.nd[j] + d * s.dd[j]; on = m > 0
        lo = torch.where(on, s.low[j] + 1.5 * cu / ETA + .25, 4.); hi = torch.where(on, E - s.high[j] - 1.5 * cd * ETA - .25, 6.)
        p = .34 * n + .1 * (u + d); p = torch.where(on, FREE, torch.where(p == 0, 1., p))
        seen = s.imb[(j - SEEN).clamp(min=0)]; buy, sell = p / 4 * ((soc < lo) & (seen < GUARD)), p / 4 * ((soc > hi) & (seen > -GUARD))
        out, inn = eu + fu + sell, ed + fd + buy
        a = ((soc + inn * ETA) * ETA / out.clamp(min=1e-9)).clamp(max=1); x = soc - out * a / ETA
        b = ((E - x) / (inn * ETA).clamp(min=1e-9)).clamp(max=1); new = (x + inn * b * ETA).clamp(0, E)
        im = s.imb[j]
        cash = a * eu * s.pu[j, bu] - b * ed * s.pd[j, bd] + im * (a * (fu + sell) - b * (fd + buy))
        cash = cash - ((1 - a) * eu + (1 - b) * ed) * im.abs().clamp(min=100) - WEAR * out * a
        fcr = (n * P[:, 0] + u * P[:, 1] + d * P[:, 2]) / 4; miss = torch.minimum(a, b) < 1 - 1e-6
        short = ((cu - xu).clamp(min=0) * P[:, 3] + (cd - xd).clamp(min=0) * P[:, 4]) / 4
        net = cash + fcr + (cu * P[:, 3] + cd * P[:, 4]) / 4 - 4 * (short + miss * fcr)
        return dict(j=j + 1, soc=new, A=[st["A"][1], (au, ad)], B=[st["B"][1], (ku, kd)]), net

class Policy(nn.Module):
    def __init__(s, k, w=256):
        super().__init__()
        body = lambda: nn.Sequential(nn.Linear(k, w), nn.LayerNorm(w), nn.GELU(), nn.Linear(w, w), nn.GELU())
        s.pi, s.v = body(), nn.Sequential(body(), nn.Linear(w, 1)); s.head = nn.Linear(w, 2 * (2 * SHIFT + 1))
        nn.init.zeros_(s.head.weight); nn.init.zeros_(s.head.bias)
        with torch.no_grad(): s.head.bias.view(2, -1)[:, SHIFT] = 3.
    def dist(s, o):
        return torch.distributions.Categorical(logits=s.head(s.pi(o)).view(len(o), 2, -1))

def apply(mk, st, act):
    ku, kd = mk.near(st)
    return (ku + act[:, 0] - SHIFT).clamp(0, K - 1), (kd + act[:, 1] - SHIFT).clamp(0, K - 1)

def train(mk, lo, hi, seed=0, envs=2048, updates=300, T=96, gamma=.99, lam=.95, lr=3e-4, ent=.003, drop=.1, log=None):
    """PPO on the quarters lo..hi."""
    torch.manual_seed(seed); n = mk.static.shape[1] + 15; net = Policy(n).to(DEV)
    opt = torch.optim.AdamW(net.parameters(), lr, weight_decay=.01); week = 96 * 7; scale = 10.
    fresh = lambda m: torch.randint(lo, hi - week - 4, (m,), device=DEV)
    st = mk.start(fresh(envs)); ref = mk.start(st["j"]); age = torch.randint(0, week, (envs,), device=DEV)
    st["j"] = ref["j"] = st["j"]
    for up in range(updates):
        O, Ac, L, R, V, Dn = [], [], [], [], [], []
        with torch.no_grad():
            for _ in range(T):
                o = mk.obs(st); q = net.dist(o); a = q.sample(); v = net.v(o)[:, 0]
                st, r = mk.step(st, *apply(mk, st, a)); ref, r0 = mk.step(ref, *mk.near(ref)); age = age + 1
                done = (age >= week) | (st["j"] >= hi - 4)
                O.append(o); Ac.append(a); L.append(q.log_prob(a).sum(1)); R.append(((r - r0) / scale).clamp(-20, 20)); V.append(v); Dn.append(done)
                if done.any():
                    f = mk.start(torch.where(done, fresh(envs), st["j"])); age = torch.where(done, 0, age)
                    mix = lambda x, y: torch.where(done, y, x)
                    for z in (st, ref):
                        z["j"] = f["j"]; z["soc"] = mix(z["soc"], f["soc"])
                        for key in "AB": z[key] = [tuple(mix(x, y) for x, y in zip(p, g)) for p, g in zip(z[key], f[key])]
            V.append(net.v(mk.obs(st))[:, 0]); g = torch.zeros(envs, device=DEV); G = [None] * T
            for k in range(T - 1, -1, -1):
                keep = ~Dn[k]; g = R[k] + gamma * V[k + 1] * keep - V[k] + gamma * lam * keep * g; G[k] = g
        O, Ac, L, G, Vo = torch.cat(O), torch.cat(Ac), torch.cat(L), torch.cat(G), torch.cat(V[:-1]); ret = G + Vo; G = (G - G.mean()) / (G.std() + 1e-6)
        for _ in range(3):
            for i in torch.randperm(len(O), device=DEV).split(16384):
                o = O[i] * (torch.rand_like(O[i]) > drop); q = net.dist(o); lp = q.log_prob(Ac[i]).sum(1); z = torch.exp(lp - L[i])
                loss = -torch.minimum(z * G[i], z.clamp(.85, 1.15) * G[i]).mean() - ent * q.entropy().sum(1).mean() + .5 * (net.v(o)[:, 0] - ret[i]).pow(2).clamp(max=100).mean()
                opt.zero_grad(); loss.backward(); nn.utils.clip_grad_norm_(net.parameters(), .5); opt.step()
        for p in opt.param_groups: p["lr"] = lr * (1 - up / updates)
        if log and (up % log[0] == log[0] - 1): log[1](up + 1, net, torch.stack(R).mean().item() * scale)
    return net

@torch.no_grad()
def trade(mk, nets, lo, hi):
    """Let the policies (averaged) trade lo..hi once, in order. With no policies it is the planner."""
    st = mk.start(torch.tensor([lo], device=DEV)); out = []
    for n in nets: n.eval()
    for _ in range(hi - lo):
        if nets:
            o = mk.obs(st); p = sum(n.dist(o).probs for n in nets); st, r = mk.step(st, *apply(mk, st, p.argmax(-1)))
        else: st, r = mk.step(st, *mk.near(st))
        out.append(r)
    return torch.cat(out).cpu().numpy()
