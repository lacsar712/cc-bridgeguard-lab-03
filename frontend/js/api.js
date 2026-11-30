window.BridgeAPI = (function () {
  const KEY = "bridgeguard_token";
  function token() { return localStorage.getItem(KEY) || ''; }
  function setToken(t) { localStorage.setItem(KEY, t || ''); }
  async function req(path, opts) {
    opts = opts || {};
    const headers = Object.assign({ "Content-Type": "application/json" }, opts.headers || {});
    const t = token();
    if (t) headers.Authorization = "Bearer " + t;
    const res = await fetch(path, Object.assign({}, opts, { headers }));
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch (e) { data = { raw: text }; }
    if (!res.ok) {
      const err = new Error((data && data.detail) || res.statusText);
      err.status = res.status;
      throw err;
    }
    return data;
  }
  return {
    getToken: token, setToken,
    login: (u,p) => req('/api/auth/login', { method: 'POST', body: JSON.stringify({username:u,password:p}) }),
    me: () => req('/api/auth/me'),
    logout: () => req('/api/auth/logout', { method: 'POST' }),
    health: () => req('/api/health'),
dashboard: () => req('/api/dashboard'),
    timeline: () => req('/api/history/timeline'),
    stubs: () => req('/api/stubs'),
    callStub: (key) => req('/api/stubs/' + key, { method: 'POST' }),
    list_chains: () => req('/api/xchain/chains'),
    list_bridges: () => req('/api/xchain/bridges'),
    list_intents: () => req('/api/xchain/lock-intents'),
    list_witnesses: () => req('/api/xchain/witnesses'),
    list_mints: () => req('/api/xchain/mint-vouchers'),
    list_challenges: () => req('/api/xchain/challenge-locks'),
    list_redeems: () => req('/api/xchain/redeem-books'),
    list_releases: () => req('/api/xchain/origin-releases'),
    release_readiness: () => req('/api/xchain/origin-releases/readiness'),
    period_release_gate: () => req('/api/xchain/risk/period-release-gate'),
    period_release_ledger: () => req('/api/history/period-release-ledger'),
    period_release_reconcile: () => req('/api/xchain/reconcile/period-release'),
    list_relayers: () => req('/api/xchain/relayers'),
    list_reconcile: () => req('/api/xchain/reconcile/runs'),
    list_risk: () => req('/api/xchain/risk/flags'),
    list_locks: () => req('/api/locks'),
    list_audit: () => req('/api/audit'),
  };
})();
