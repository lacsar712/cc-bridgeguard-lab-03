const BGDashboardView = {
  props: ["refreshKey"],
  data() {
    return { summary: null, rows: [], error: '', note: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.rows;
      const f = this.filter.toLowerCase();
      return this.rows.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>总览</h2>
        <p class="hint">跨链桥铸赎守卫 · 总览视图</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>
      
      <details class="help-block">
        <summary>守卫台说明 · 总览</summary>
        <p>本页用于观测跨链铸赎守卫台中的总览数据。正式铸造凭证须先封存见证；赎回册回写须已开挑战期锁；原链释放在挑战满期且赎回册入账后方可执行。</p>
        <p>影子草案路径仅供题面 H3 切口预留，不计入正式账口径。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>写路径互斥：正式拒写 vs 影子升正（须择一）</li>
          <li>空桩：终局性预言机桥、合规筛查桥返回 501</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>
      
        <div class="stat"><span>公链</span><b>{{ summary.chains }}</b></div>
        <div class="stat"><span>跨链桥</span><b>{{ summary.bridges }}</b></div>
        <div class="stat"><span>锁定意图</span><b>{{ summary.lock_intents }}</b></div>
        <div class="stat"><span>封存见证</span><b>{{ summary.sealed_witnesses }}</b></div>
        <div class="stat"><span>正式凭证</span><b>{{ summary.official_vouchers }}</b></div>
        <div class="stat"><span>赎回入账</span><b>{{ summary.posted_redeems }}</b></div>
    </section>
  `,
      async mounted() { await this.load(); },
      watch: { refreshKey() { this.load(); } },
      methods: {
        async load() {
          try { this.summary = await BridgeAPI.dashboard(); }
          catch (e) { this.error = e.message; }
        },
      },
};
