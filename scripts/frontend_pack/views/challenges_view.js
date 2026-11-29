const BGChallengesView = {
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
        <h2>挑战期锁</h2>
        <p class="hint">跨链桥铸赎守卫 · 挑战期锁视图</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>
      
      <details class="help-block">
        <summary>守卫台说明 · 挑战期锁</summary>
        <p>本页用于观测跨链铸赎守卫台中的挑战期锁数据。正式铸造凭证须先封存见证；赎回册回写须已开挑战期锁；原链释放在挑战满期且赎回册入账后方可执行。</p>
        <p>影子草案路径仅供题面 H3 切口预留，不计入正式账口径。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>写路径互斥：正式拒写 vs 影子升正（须择一）</li>
          <li>空桩：终局性预言机桥、合规筛查桥返回 501</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>
      
        <table class="data-table" v-if="filtered.length">
          <thead><tr><th>ID</th><th>详情</th><th>状态</th></tr></thead>
          <tbody>
            <tr v-for="r in filtered" :key="r.id">
              <td>{{ r.id }}</td>
              <td class="mono">{{ JSON.stringify(r).slice(0,120) }}…</td>
              <td>{{ r.status || r.voucher_kind || '—' }}</td>
            </tr>
          </tbody>
        </table>
        <p v-else class="hint">暂无记录</p>
    </section>
  `,
      data() { return { rows: [], error: '', note: '' }; },
      async mounted() { await this.reload(); },
      watch: { refreshKey() { this.reload(); } },
      methods: {
        async reload() {
          try {
            this.rows = await BridgeAPI.list_challenges();
            this.error = '';
          } catch (e) { this.error = e.message; }
        },
      },
};
