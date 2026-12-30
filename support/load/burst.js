import http from 'k6/http';
import { check } from 'k6';

const base = __ENV.BASE || 'http://127.0.0.1:8080';
export const options = {
  scenarios: { burst: { executor: 'per-vu-iterations', vus: 30, iterations: 1, maxDuration: '45s' } },
  thresholds: { http_req_failed: ['rate==0'], checks: ['rate==1'], iterations: ['count==30'] },
};

export default function () {
  const res = http.post(base + '/blogs', JSON.stringify({
    topic: 'Kubernetes for beginners ' + __VU, word_count: 300
  }), { headers: { 'Content-Type': 'application/json' }, timeout: '15s' });
  const ok = check(res, {
    'confirmed enqueue': r => r.status === 202 && /^[0-9a-f]{32}$/.test(r.json('job_id'))
  });
  if (ok) console.log('JOB_ID=' + res.json('job_id'));
}
