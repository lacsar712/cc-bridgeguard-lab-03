const BGHistoryView = {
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
        <h2>沿革审计</h2>
        <p class="hint">跨链桥铸赎守卫 · 沿革审计视图</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>
      
      <details class="help-block">
        <summary>守卫台说明 · 沿革审计</summary>
        <p>本页用于观测跨链铸赎守卫台中的沿革审计数据。正式铸造凭证须先封存见证；赎回册回写须已开挑战期锁；原链释放在挑战满期且赎回册入账后方可执行。</p>
        <p>影子草案路径仅供题面 H3 切口预留，不计入正式账口径。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>写路径互斥：正式拒写 vs 影子升正（须择一）</li>
          <li>空桩：终局性预言机桥、合规筛查桥返回 501</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>
      
        <h3>审计</h3>
        <ul class="dense"><li v-for="a in timeline.audits" :key="a.id">{{ a.action }} · {{ a.target }}</li></ul>
        <h3>沿革</h3>
        <ul class="dense"><li v-for="c in timeline.changes" :key="c.id">{{ c.entity_type }}#{{ c.entity_id }}</li></ul>
    </section>
  `,
      data() { return { timeline: null, error: '' }; },
      async mounted() { await this.load(); },
      methods: {
        async load() { this.timeline = await BridgeAPI.timeline(); },
      },
};
