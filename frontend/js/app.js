const { createApp, ref, computed, onMounted } = Vue;
const NAV = [
  { id: "dashboard", title: "总览" },
  { id: "chains", title: "公链台账" },
  { id: "bridges", title: "跨链桥" },
  { id: "intents", title: "锁定意图" },
  { id: "witnesses", title: "见证封存" },
  { id: "mints", title: "铸造凭证" },
  { id: "challenges", title: "挑战期锁" },
  { id: "redeems", title: "赎回册" },
  { id: "releases", title: "原链释放" },
  { id: "relayers", title: "中继节点" },
  { id: "reconcile", title: "对账跑批" },
  { id: "risk", title: "风险旗标" },
  { id: "history", title: "沿革审计" },
  { id: "stubs", title: "空桩模块" },
  { id: "locks", title: "写闸争用" },
  { id: "audit", title: "审计日志" },
];

createApp({
  components: {
    dashboard: BGDashboardView,
    chains: BGChainsView,
    bridges: BGBridgesView,
    intents: BGIntentsView,
    witnesses: BGWitnessesView,
    mints: BGMintsView,
    challenges: BGChallengesView,
    redeems: BGRedeemsView,
    releases: BGReleasesView,
    relayers: BGRelayersView,
    reconcile: BGReconcileView,
    risk: BGRiskView,
    history: BGHistoryView,
    stubs: BGStubsView,
    locks: BGLocksView,
    audit: BGAuditView,
  },
  setup() {
    const user = ref(null);
    const page = ref("dashboard");
    const refreshKey = ref(0);
    const loginForm = ref({ username: "admin", password: "bridge123" });
    const err = ref("");
    const health = ref(null);
    const title = computed(() => (NAV.find((x) => x.id === page.value) || {}).title || "");

    async function tryMe() {
      if (!BridgeAPI.getToken()) return;
      try {
        user.value = await BridgeAPI.me();
        err.value = "";
      } catch (e) {
        BridgeAPI.setToken("");
        user.value = null;
      }
    }

    async function pullHealth() {
      try {
        health.value = await BridgeAPI.health();
      } catch (e) {
        health.value = null;
      }
    }

    async function doLogin() {
      try {
        const res = await BridgeAPI.login(loginForm.value.username, loginForm.value.password);
        BridgeAPI.setToken(res.token);
        user.value = res;
        page.value = "dashboard";
        refreshKey.value++;
        await pullHealth();
        err.value = "";
      } catch (e) {
        err.value = e.message;
      }
    }

    async function doLogout() {
      try {
        await BridgeAPI.logout();
      } catch (e) {}
      BridgeAPI.setToken("");
      user.value = null;
    }

    onMounted(async () => {
      await tryMe();
      await pullHealth();
    });

    return { user, page, refreshKey, loginForm, err, health, title, NAV, doLogin, doLogout, pullHealth };
  },
  template: `
    <div class="login-shell" v-if="!user">
      <div class="login-card">
        <div class="eyebrow">其它垂类 · Web3</div>
        <h1 class="brand-mark">BridgeGuard</h1>
        <p class="brand-sub">跨链桥铸赎守卫台 · 见证封存后才可铸造，挑战满期后方可释放</p>
        <div class="field">
          <label>账号</label>
          <input v-model="loginForm.username" autocomplete="username" @keyup.enter="doLogin" />
        </div>
        <div class="field">
          <label>密码</label>
          <input v-model="loginForm.password" type="password" autocomplete="current-password" @keyup.enter="doLogin" />
        </div>
        <button class="btn primary" @click="doLogin">进入守卫台</button>
        <p class="err" v-if="err">{{ err }}</p>
        <p class="login-hint">演示账号 admin / bridge123 · operator / mint123 · viewer / view123</p>
      </div>
    </div>
    <div class="shell logged" v-else>
      <aside class="side">
        <div class="brand">BridgeGuard</div>
        <div class="brand-desc">跨链桥铸赎守卫</div>
        <nav>
          <button
            v-for="n in NAV"
            :key="n.id"
            type="button"
            :class="{ active: page === n.id }"
            @click="page = n.id"
          >{{ n.title }}</button>
        </nav>
        <button class="btn ghost logout" type="button" @click="doLogout">退出登录</button>
      </aside>
      <main class="main">
        <header class="top">
          <h1>{{ title }}</h1>
          <span v-if="health" class="pill">{{ health.product }}</span>
        </header>
        <component :is="page" :refreshKey="refreshKey" />
      </main>
    </div>
  `,
}).mount("#app");
