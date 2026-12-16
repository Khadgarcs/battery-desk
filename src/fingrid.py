"""Small client for Fingrid open data (CC BY 4.0). The key is never printed."""
import http.client, json, os, time, urllib.error, urllib.parse, urllib.request
BASE = "https://data.fingrid.fi/api"
_last = 0.0

def _key():
    k = os.environ.get("FINGRID_API_KEY")
    if not k and os.name == "nt":
        import winreg
        try:
            with winreg.OpenKey(winreg.HKEY_CURRENT_USER, "Environment") as h:
                k = winreg.QueryValueEx(h, "FINGRID_API_KEY")[0]
        except FileNotFoundError:
            pass
    if not k or not k.strip():
        raise SystemExit("FINGRID_API_KEY is not set")
    return k.strip()

def get(path, **params):
    """One GET, at most one call per 2.2 s, retrying on rate limits and server errors."""
    global _last
    url = f"{BASE}/{path}" + ("?" + urllib.parse.urlencode(params) if params else "")
    for attempt in range(6):
        time.sleep(max(0, _last + 2.2 - time.time()))
        _last = time.time()
        try:
            req = urllib.request.Request(url, headers={"x-api-key": _key()})
            with urllib.request.urlopen(req, timeout=90) as r:
                return json.load(r)
        except urllib.error.HTTPError as e:
            if e.code not in (429, 500, 502, 503, 504) or attempt == 5:
                raise RuntimeError(f"HTTP {e.code} for {path}") from None
        except (OSError, http.client.HTTPException, json.JSONDecodeError):  # dropped or cut-off answers too
            if attempt == 5:
                raise RuntimeError(f"no connection for {path}") from None
        time.sleep(5 * (attempt + 1))
