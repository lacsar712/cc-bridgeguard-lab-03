const BGDashboardView = {
  props: ["refreshKey"],
  data() {
    return { summary: null, error: "", filter: "" };
  },
  computed: {
    cards() {
      const s = this.summary || {};
      return [
        { label: "公链", value: s.chains ?? "—" },
        { label: "跨链桥", value: s.bridges ?? "—" },
        { label: "锁定意图", value: s.lock_intents ?? "—" },
        { label: "封存见证", value: s.sealed_witnesses ?? "—" },
        { label: "正式凭证", value: s.official_vouchers ?? "—" },
        { label: "赎回入账", value: s.posted_redeems ?? "—" },
      ];
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>运行总览</h2>
        <p class="hint">观测公链、桥路由、见证封存与铸造/赎回口径是否同账</p>
      </header>

      <details class="help-block">
        <summary>守卫口径说明</summary>
        <p>正式铸造凭证须先封存见证；赎回册回写须已开挑战期锁；原链释放在挑战满期且赎回册入账后方可执行。</p>
        <p>影子草案路径仅供题面 H3 切口预留，不计入正式账口径。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>写路径互斥：正式拒写 vs 影子升正（须择一）</li>
          <li>空桩：终局性预言机桥、合规筛查桥返回 501</li>
        </ul>
      </details>

      <p v-if="error" class="err">{{ error }}</p>

      <div class="stat-grid">
        <div class="stat" v-for="c in cards" :key="c.label">
          <span>{{ c.label }}</span>
          <b>{{ c.value }}</b>
        </div>
      </div>
    </section>
  `,
  async mounted() {
    await this.load();
  },
  watch: {
    refreshKey() {
      this.load();
    },
  },
  methods: {
    async load() {
      try {
        this.summary = await BridgeAPI.dashboard();
        this.error = "";
      } catch (e) {
        this.error = e.message;
      }
    },
  },
};
