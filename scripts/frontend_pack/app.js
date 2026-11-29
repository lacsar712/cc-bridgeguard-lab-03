const { createApp, ref, computed, onMounted } = Vue;
const NAV = [{"id": "dashboard", "title": "总览"}, {"id": "chains", "title": "公链台账"}, {"id": "bridges", "title": "跨链桥"}, {"id": "intents", "title": "锁定意图"}, {"id": "witnesses", "title": "见证封存"}, {"id": "mints", "title": "铸造凭证"}, {"id": "challenges", "title": "挑战期锁"}, {"id": "redeems", "title": "赎回册"}, {"id": "releases", "title": "原链释放"}, {"id": "relayers", "title": "中继节点"}, {"id": "reconcile", "title": "对账跑批"}, {"id": "risk", "title": "风险旗标"}, {"id": "history", "title": "沿革审计"}, {"id": "stubs", "title": "空桩模块"}, {"id": "locks", "title": "写闸争用"}, {"id": "audit", "title": "审计日志"}];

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
    const page = ref('dashboard');
    const refreshKey = ref(0);
    const loginForm = ref({ username: 'admin', password: 'bridge123' });
    const err = ref('');
    const health = ref(null);
    const title = computed(() => (NAV.find(x => x.id === page.value) || {}).title || '');

    async function tryMe() {
      if (!BridgeAPI.getToken()) return;
      try { user.value = await BridgeAPI.me(); err.value = ''; }
      catch (e) { BridgeAPI.setToken(''); user.value = null; }
    }

    async function pullHealth() {
      try { health.value = await BridgeAPI.health(); } catch (e) { health.value = null; }
    }

    async function doLogin() {
      try {
        const res = await BridgeAPI.login(loginForm.value.username, loginForm.value.password);
        BridgeAPI.setToken(res.token);
        user.value = res;
        page.value = 'dashboard';
        refreshKey.value++;
        await pullHealth();
      } catch (e) { err.value = e.message; }
    }

    async function doLogout() {
      try { await BridgeAPI.logout(); } catch (e) {}
      BridgeAPI.setToken('');
      user.value = null;
    }

    onMounted(async () => { await tryMe(); await pullHealth(); });

    return { user, page, refreshKey, loginForm, err, health, title, NAV, doLogin, doLogout, pullHealth };
  },
  template: `
    <div class="shell" v-if="!user">
      <div class="login-card">
        <h1>跨链桥铸赎守卫台</h1>
        <p class="hint">其它垂类 · web3 跨链桥资产铸赎</p>
        <input v-model="loginForm.username" placeholder="账号" />
        <input v-model="loginForm.password" type="password" placeholder="密码" />
        <button @click="doLogin">登录</button>
        <p class="err" v-if="err">{{ err }}</p>
      </div>
    </div>
    <div class="shell logged" v-else>
      <aside class="side">
        <div class="brand">BridgeGuard</div>
        <button v-for="n in NAV" :key="n.id" :class="{ active: page === n.id }" @click="page=n.id">{{ n.title }}</button>
        <button class="ghost" @click="doLogout">退出</button>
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
}).mount('#app');
