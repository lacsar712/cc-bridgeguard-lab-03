const BGChallengesView = {
  props: ["refreshKey"],
  data() {
    return { rows: [], error: '', filter: '' };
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
        <h2>挑战期锁 · 满期戳</h2>
        <p class="hint">跨链桥铸赎守卫 · 满期戳页 · 与原链释放页同票（bridgeguard-03）</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 挑战期锁</summary>
        <p>满期戳（ends_at）未到前，release_ready 恒为假，释放页同步灭灯。满期戳与原链释册跨表联查、账实同票。</p>
        <ul>
          <li>未满期：释放灯红色「禁释放」，无任何影子草案/审批匣绿灯</li>
          <li>满期或清锁：释放灯绿色「可释放」，由服务端按满期戳判定</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <table class="data-table" v-if="filtered.length">
        <thead>
          <tr><th>挑战锁号</th><th>意图</th><th>状态</th><th>满期戳 ends_at</th><th>释放就绪（同票）</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in filtered" :key="r.id">
            <td class="mono">{{ r.lock_code }}</td>
            <td>#{{ r.intent_id }}</td>
            <td><span class="badge">{{ r.status }}</span></td>
            <td class="mono">{{ new Date(r.ends_at * 1000).toLocaleString() }}</td>
            <td>
              <span v-if="r.release_ready" class="gate-tag green"><span class="gate-dot green"></span>可释放</span>
              <span v-else class="gate-tag red"><span class="gate-dot red"></span>禁释放</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">暂无记录</p>
    </section>
  `,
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
