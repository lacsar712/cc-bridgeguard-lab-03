const BGReleasesView = {
  props: ["refreshKey"],
  data() {
    return { readiness: [], releases: [], error: '', filter: '' };
  },
  computed: {
    filtered() {
      if (!this.filter) return this.readiness;
      const f = this.filter.toLowerCase();
      return this.readiness.filter(r => JSON.stringify(r).toLowerCase().includes(f));
    },
    blockedCount() {
      return this.readiness.filter(r => !r.release_green).length;
    },
  },
  template: `
    <section class="panel bridge-panel">
      <header class="panel-head">
        <h2>原链释放</h2>
        <p class="hint">跨链桥铸赎守卫 · 原链释放视图 · 挑战未满期禁止释放（bridgeguard-03）</p>
        <input class="filter" v-model="filter" placeholder="筛选关键字…" />
      </header>

      <details class="help-block">
        <summary>守卫台说明 · 原链释放</summary>
        <p>原链释放在挑战满期且赎回册入账后方可执行。未满期行只亮红灯并明示阻断原因，禁止把审批匣/影子草案当成页面绿灯。</p>
        <ul>
          <li>域：其它垂类行业 / web3 跨链桥资产铸赎</li>
          <li>写路径口径：未满期整笔拒写回滚（甲侧），正式释册零落笔，不混用影子草案</li>
          <li>满期戳与释册跨表同票对照；并发占位键 period-release-mutex:&lt;意图号&gt;</li>
        </ul>
      </details>
      <p v-if="error" class="err">{{ error }}</p>

      <div class="grid-cards">
        <div class="stat"><span class="muted">就绪评估意图</span><strong>{{ readiness.length }}</strong></div>
        <div class="stat"><span class="muted">未满期阻断</span><strong>{{ blockedCount }}</strong></div>
      </div>

      <h3 class="section-title">释放就绪评估（满期戳同票，禁假绿）</h3>
      <table class="data-table" v-if="filtered.length">
        <thead>
          <tr><th>意图号</th><th>挑战满期戳</th><th>赎回册</th><th>阻断原因</th><th>释放灯</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in filtered" :key="r.intent_id">
            <td class="mono">{{ r.intent_code }}</td>
            <td class="mono">{{ r.ends_at ? new Date(r.ends_at * 1000).toLocaleString() : '—' }}</td>
            <td>{{ r.redeem_posted ? '已入账 #' + r.redeem_book_id : '未入账' }}</td>
            <td>
              <span v-if="r.blockers.length" class="gate-blocker">{{ r.blockers.join('、') }}</span>
              <span v-else class="muted">无</span>
            </td>
            <td>
              <span v-if="r.release_green" class="gate-tag green"><span class="gate-dot green"></span>可释放</span>
              <span v-else class="gate-tag red"><span class="gate-dot red"></span>禁释放</span>
            </td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">暂无记录</p>

      <h3 class="section-title">正式释册（release_orders）</h3>
      <table class="data-table" v-if="releases.length">
        <thead>
          <tr><th>释册号</th><th>意图</th><th>状态</th><th>释出时间</th><th>交易引用</th></tr>
        </thead>
        <tbody>
          <tr v-for="r in releases" :key="r.id">
            <td class="mono">{{ r.release_code }}</td>
            <td>#{{ r.intent_id }}</td>
            <td><span class="badge">{{ r.status }}</span></td>
            <td class="mono">{{ r.released_at ? new Date(r.released_at * 1000).toLocaleString() : '—' }}</td>
            <td class="mono">{{ r.tx_ref || '—' }}</td>
          </tr>
        </tbody>
      </table>
      <p v-else class="hint">暂无正式释册</p>
    </section>
  `,
  async mounted() { await this.reload(); },
  watch: { refreshKey() { this.reload(); } },
  methods: {
    async reload() {
      try {
        const [ready, rel] = await Promise.all([
          BridgeAPI.release_readiness(),
          BridgeAPI.list_releases(),
        ]);
        this.readiness = ready;
        this.releases = rel;
        this.error = '';
      } catch (e) { this.error = e.message; }
    },
  },
};
