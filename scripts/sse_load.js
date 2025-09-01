// node scripts/sse_load.js 100
import EventSource from 'eventsource';
const BASE = process.env.BASE_URL || 'http://localhost:8080';
const TOKEN = process.env.JWT_TOKEN;
const N = parseInt(process.argv[2] || '100', 10);

if (!TOKEN) { console.error('JWT_TOKEN required'); process.exit(1); }

let open = 0, messages = 0;
for (let i=0;i<N;i++){
  const es = new EventSource(`${BASE}/subscribe?stream=state.matched&domain=rail&graph_id=LNW&fps=2`, {
    headers: { Authorization: `Bearer ${TOKEN}` }
  });
  es.onopen = () => { open++; if (open % 10 === 0) console.log('open', open); };
  es.onmessage = () => { messages++; };
  es.onerror = (e) => { console.error('SSE error', e?.status || ''); es.close(); };
}
setInterval(()=>console.log(`connections=${open}, messages=${messages}`), 2000);